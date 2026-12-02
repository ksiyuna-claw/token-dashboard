import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard_flow as flow
import dashboard_quota as dq
import hashlib
import json


class FlowQuotaTests(unittest.TestCase):
    def test_account_panel_validation_and_tab_cleanup(self):
        cases = [
            ({'label': '1,234 个 Google Flow 点数'}, 1234),
            ({'label': '0 Google Flow credits'}, 0),
            ({'label': '12,34 个 Google Flow 点数'}, None),
            ({'label': '生成将消耗 10 个点数'}, None),
            ({'status': 'account'}, None),
        ]
        for panel, credits in cases:
            with self.subTest(panel=panel), patch.object(flow, '_browser', side_effect=[
                {'targetId': 'own-tab'}, {'result': panel, 'url': flow.FLOW_URL}, {'ok': True},
            ]) as browser:
                if credits is None:
                    with self.assertRaises(ValueError):
                        flow.read_flow_credits('me@example.com')
                else:
                    self.assertEqual(flow.read_flow_credits('me@example.com')[0], credits)
                self.assertEqual(browser.call_args.args, ('close', 'own-tab'))

    def test_last_success_survives_restart_and_wrong_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            account = 'me@example.com'
            stamp = int(time.time() * 1000) - 86400000
            provider = dict(id='google_flow', quotaType='google_flow_credits', account=account)
            expected = dict(credits=0, quotaFetchedAt=stamp)
            path = Path(tmp) / 'google_flow_quota.json'
            # The old production format still hydrates even when long expired.
            path.write_text(json.dumps(dict(expected, owner=hashlib.sha256(account.encode()).hexdigest())))
            with patch.object(dq, 'read_flow_credits', side_effect=ValueError('账号不符')) as read:
                self.assertEqual(dq.fetch_quota(provider, Path(tmp)/'agy.json'), (200, expected))
                read.assert_not_called()
                status, fallback = dq.fetch_quota(provider, Path(tmp)/'agy.json', force=True)
                self.assertEqual(status, 200)
                self.assertEqual((fallback['credits'], fallback['quotaFetchedAt']), (0, stamp))
                self.assertIn('刷新失败', fallback['refreshError'])
                self.assertEqual(dq.fetch_quota(provider, Path(tmp)/'agy.json'), (status, fallback))
                self.assertEqual(dq.fetch_quota(dict(provider, account='other@example.com'), Path(tmp)/'agy.json'),
                                 (200, {'noSnapshot': True}))
                read.assert_called_once()

    def test_manual_cards_only_read_disk_until_explicit_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            for pid in dq.MANUAL_QUOTA_IDS:
                p = dict(id=pid, quotaType='example', account='owner@example.com')
                snap = Path(tmp) / 'agy.json'
                reading = {'quotaFetchedAt': 10000, 'credits': 12}
                with patch.object(dq, '_fetch_live_quota', return_value=(200, reading)) as live:
                    self.assertEqual(dq.fetch_quota(p, snap), (200, {'noSnapshot': True}))
                    live.assert_not_called()
                    self.assertEqual(dq.fetch_quota(p, snap, force=True), (200, reading))
                    self.assertEqual(dq.fetch_quota(p, snap), (200, reading))
                    live.assert_called_once()
