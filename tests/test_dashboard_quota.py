"""Unit tests for dashboard_quota, statusLine snapshot writer, and server quota routing."""
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard_quota as dq
import token_dashboard_server as server

STATUSLINE_SCRIPT = Path('/Users/kuangsiyu/.gemini/antigravity-cli/quota_snapshot_statusline.py')


def _load_statusline_module():
    spec = importlib.util.spec_from_file_location('quota_snapshot_statusline', STATUSLINE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DashboardQuotaTests(unittest.TestCase):
    def test_provider_ordering_places_codex_first_antigravity_second_deepseek_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            oc_json = root / 'openclaw.json'
            auth_json = root / 'auth-profiles.json'
            codex_json = root / 'codex_auth.json'
            (root / 'config.json').write_text(json.dumps({
                'runpod_key': 'rp_' + '1' * 20,
                'tikhub_key': 'th_' + '2' * 24,
            }), encoding='utf-8')
            oc_json.write_text(json.dumps({
                'models': {
                    'providers': {
                        'deepseek': {'baseUrl': 'https://api.deepseek.com', 'apiKey': 'sk-ds-' + 'a' * 20},
                        'kimi': {'baseUrl': 'https://api.kimi.com/coding/v1', 'apiKey': 'sk-km-' + 'b' * 20},
                        'zhipu': {'baseUrl': 'https://open.bigmodel.cn/api/coding/paas/v4', 'apiKey': 'zp-' + 'c' * 20},
                        'zai': {'baseUrl': 'https://open.bigmodel.cn/api/coding/paas/v4', 'apiKey': 'zp-' + 'c' * 20},
                        'neurospark': {'baseUrl': 'https://api.neuro-spark.ai/v1', 'apiKey': 'ns-' + 'd' * 20},
                    }
                }
            }), encoding='utf-8')
            auth_json.write_text(json.dumps({'profiles': {}}), encoding='utf-8')
            codex_json.write_text(json.dumps({'tokens': {'access_token': 'tok_' + 'x' * 30}}), encoding='utf-8')

            providers = dq.get_providers(str(oc_json), str(auth_json), str(root), codex_auth_path=str(codex_json))
            ids = [p['id'] for p in providers]
            self.assertEqual(ids[0], 'codex')
            self.assertEqual(ids[1], 'antigravity')
            self.assertEqual(ids[-1], 'deepseek')
            self.assertNotIn('zai', ids)
            self.assertEqual(ids, ['codex', 'antigravity', 'kimi', 'zhipu', 'neurospark', 'runpod', 'tikhub', 'deepseek'])

    def test_secondary_quota_is_bound_to_owner_and_keeps_last_success(self):
        with tempfile.TemporaryDirectory() as directory:
            primary = Path(directory) / 'antigravity_quota.json'
            provider = {'account': 'secondary@example.com'}
            with patch.object(dq, '_query_secondary_usage', return_value={'gemini-weekly': {'remaining_fraction': 0.9}}) as read:
                _, first = dq.secondary_antigravity_quota(provider, primary, refresh=True)
                self.assertEqual(first['buckets'][0]['usedPercent'], 10)
                dq.secondary_antigravity_quota(provider, primary, refresh=True, automatic=True)
                read.assert_called_once()
            self.assertFalse(primary.exists())
            with patch.object(dq, 'ANTIGRAVITY_REFRESH_COOLDOWN', 0), patch.object(
                dq, '_query_secondary_usage', side_effect=ValueError('副号不匹配')
            ):
                _, last = dq.secondary_antigravity_quota(provider, primary, refresh=True)
                self.assertEqual(last['updatedAt'], first['updatedAt'])
                self.assertIn('副号不匹配', last['refreshError'])
            _, other = dq.secondary_antigravity_quota({'account': 'another@example.com'}, primary)
            self.assertFalse(other['available'])

    def test_fetch_antigravity_missing_file_returns_available_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            status, payload = dq.fetch_antigravity(os.path.join(tmp, 'missing.json'))
            self.assertEqual(status, 200)
            self.assertFalse(payload['available'])
            self.assertEqual(payload['reason'], 'no_snapshot')

    def test_fetch_antigravity_parses_buckets_and_credits_and_ignores_invalid_bucket(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / 'antigravity_quota.json'
            snap.write_text(json.dumps({
                'updatedAt': 1_700_000_000_000,
                'planTier': 'Ultra',
                'source': 'antigravity-cli-statusline',
                'quota': {
                    'gemini-weekly': {
                        'remaining_fraction': 0.875,
                        'reset_time': '2026-12-01T08:00:00Z',
                        'reset_in_seconds': 500000,
                    },
                    'gemini-5h': {
                        'remaining_fraction': 0.5,
                        'reset_in_seconds': 14400,
                        'disabled': True,
                    },
                    '3p-5h': {
                        'remaining_fraction': 1.0,
                        'reset_time': '1970-01-01T00:00:00Z',
                        'reset_in_seconds': 0,
                    },
                    '3p-weekly': {
                        'remaining_fraction': 1.0,
                        'reset_time': '1970-01-01T00:00:00Z',
                        'reset_in_seconds': 0,
                    },
                    'ai-credits': {
                        'remaining_amount': 42.5,
                    },
                    'broken-bucket': {
                        'remaining_fraction': 1.5,
                    },
                },
            }), encoding='utf-8')
            status, payload = dq.fetch_antigravity(str(snap), now_ms=1_700_000_120_000)
            self.assertEqual(status, 200)
            self.assertTrue(payload['available'])
            self.assertEqual(payload['planTier'], 'Ultra')
            self.assertEqual(payload['ageSec'], 120)
            self.assertEqual(len(payload['buckets']), 4)
            b5h, bwk, tp5h, tpwk = payload['buckets']
            self.assertEqual(b5h['id'], 'gemini-5h')
            self.assertEqual(b5h['unit'], 3)
            self.assertEqual(b5h['usedPercent'], 50.0)
            self.assertTrue(b5h['disabled'])
            self.assertEqual(b5h['resetAtMs'], 1_700_000_000_000 + 14400 * 1000)
            self.assertEqual(bwk['id'], 'gemini-weekly')
            self.assertEqual(bwk['unit'], 6)
            self.assertEqual(bwk['usedPercent'], 12.5)
            self.assertEqual(tp5h['label'], 'Claude/GPT 5小时窗口')
            self.assertIsNone(tp5h['resetAtMs'])
            self.assertEqual(tpwk['label'], 'Claude/GPT 周额度')
            self.assertIsNone(tpwk['resetAtMs'])
            self.assertEqual(len(payload['credits']), 1)
            self.assertEqual(payload['credits'][0]['remainingAmount'], 42.5)

    def test_fetch_antigravity_fail_closed_on_corrupt_or_empty_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.json'
            bad.write_text('{not-json', encoding='utf-8')
            status, payload = dq.fetch_antigravity(str(bad))
            self.assertEqual(status, 502)
            self.assertIn('error', payload)

            bad.write_text(json.dumps({
                'updatedAt': 1_700_000_000_000,
                'quota': {'bad': {'remaining_fraction': -0.1}},
            }), encoding='utf-8')
            status2, payload2 = dq.fetch_antigravity(str(bad))
            self.assertEqual(status2, 502)
            self.assertIn('error', payload2)

    def test_quota_cache_hit_and_stale_fallback(self):
        store = {}
        cache = dq.QuotaCache(ttl_seconds=60, store=store, lock=threading.Lock())
        calls = []

        def ok_fetcher():
            calls.append('ok')
            return {'balance': 12.34}

        status1, data1 = cache.get_or_fetch('testp', ok_fetcher)
        self.assertEqual(status1, 200)
        self.assertEqual(data1['balance'], 12.34)
        self.assertGreater(data1['quotaFetchedAt'], 0)
        status2, data2 = cache.get_or_fetch('testp', ok_fetcher)
        self.assertEqual((status2, data2), (200, data1))
        self.assertEqual(len(calls), 1)

        # Force cache expiry and simulate upstream failure -> stale fallback
        store['testp'] = (time.time() - 120, {'balance': 12.34})
        status3, data3 = cache.get_or_fetch('testp', lambda: (_ for _ in ()).throw(TimeoutError('slow')), timeout_label='TestAPI')
        self.assertEqual(status3, 200)
        self.assertTrue(data3['cached'])
        self.assertEqual(data3['balance'], 12.34)
        self.assertEqual(data3['quotaFetchedAt'], int(store['testp'][0] * 1000))

        # No stale cache + timeout -> 504
        status4, data4 = cache.get_or_fetch('missing_p', lambda: (_ for _ in ()).throw(TimeoutError('slow')), timeout_label='TestAPI')
        self.assertEqual(status4, 504)
        self.assertFalse(data4['cached'])

    def test_manual_refresh_bypasses_ttl_and_coalesces_rapid_clicks(self):
        store = {'provider': (time.time() - 60, {'balance': 7})}
        cache = dq.QuotaCache(ttl_seconds=300, store=store, lock=threading.Lock())
        status, old = cache.get_or_fetch('provider', lambda: {'balance': 9})
        self.assertEqual((status, old['balance']), (200, 7))

        status, fresh = cache.get_or_fetch('provider', lambda: {'balance': 9}, force=True)
        self.assertEqual((status, fresh['balance']), (200, 9))
        self.assertGreater(fresh['quotaFetchedAt'], old['quotaFetchedAt'])

        status, recent = cache.get_or_fetch('provider', lambda: {'balance': 10}, force=True)
        self.assertEqual((status, recent), (200, fresh))

    def test_refresh_waits_for_idle_cli_write_then_enforces_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dq, '_ag_last_refresh_ts', 0):
            snap = Path(tmp) / 'quota.json'
            binary = Path(tmp) / 'agy'
            binary.write_text("""#!/bin/sh
test "$#" = 0 && test -t 0 || exit 2
echo $$ > "$ANTIGRAVITY_QUOTA_SNAPSHOT_PATH.pid"
sleep 0.2
echo '{"updatedAt":42,"quota":{"gemini":{"remaining_fraction":0.6}}}' > "$ANTIGRAVITY_QUOTA_SNAPSHOT_PATH"
exec sleep 60
""")
            binary.chmod(0o700)
            status, fresh = dq.refresh_antigravity_snapshot(snap, binary, now_fn=lambda: 1000)
            self.assertEqual(status, 200)
            self.assertTrue(fresh['snapshotUpdated'])
            self.assertEqual(fresh['attempts'], 1)
            self.assertEqual(fresh['buckets'][0]['usedPercent'], 40)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(Path(str(snap) + '.pid').read_text()), 0)

            binary.unlink()
            _, cached = dq.refresh_antigravity_snapshot(snap, binary, now_fn=lambda: 1005)
            self.assertTrue(cached['throttled'])
            self.assertEqual(cached['cooldownRemainingSec'], 10)

    def test_refresh_timeout_and_early_exit_preserve_snapshot_without_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dq, '_ag_last_refresh_ts', 0):
            snap = Path(tmp) / 'quota.json'
            snap.write_text(json.dumps({'updatedAt': 42, 'quota': {'gemini': {'remaining_fraction': 0.6}}}))
            binary = Path(tmp) / 'agy'
            binary.write_text('#!/bin/sh\ntouch "$ANTIGRAVITY_QUOTA_SNAPSHOT_PATH"\nexec sleep 60\n')
            binary.chmod(0o700)
            _, stale = dq.refresh_antigravity_snapshot(snap, binary, timeout_sec=0.3)
            self.assertFalse(stale['snapshotUpdated'])
            self.assertIn('超时', stale['refreshError'])
            self.assertEqual(stale['updatedAt'], 42)
            self.assertEqual(stale['buckets'][0]['usedPercent'], 40)

            binary.write_text('#!/bin/sh\nexit 0\n')
            _, retry = dq.refresh_antigravity_snapshot(snap, binary)
            self.assertFalse(retry['throttled'])
            self.assertFalse(retry['snapshotUpdated'])
            self.assertIn('未收到新快照', retry['refreshError'])

    def test_automatic_antigravity_refresh_reuses_fresh_and_recent_failure(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(dq, '_ag_last_refresh_ts', 0), patch.object(dq, '_ag_retry_after', 0), \
             patch.object(dq, '_wait_for_agy_snapshot', return_value=(None, '超时')) as wait:
            snap = Path(tmp) / 'quota.json'
            snap.write_text(json.dumps({'updatedAt': 1_000_000, 'quota': {'gemini': {'remaining_fraction': 0.6}}}))

            _, fresh = dq.refresh_antigravity_snapshot(snap, now_fn=lambda: 1299, automatic=True)
            self.assertEqual(fresh['updatedAt'], 1_000_000)
            wait.assert_not_called()

            for now in (1300, 1301):
                _, stale = dq.refresh_antigravity_snapshot(snap, now_fn=lambda: now, automatic=True)
                self.assertIn('显示上次快照', stale['refreshError'])
                self.assertEqual(stale['updatedAt'], 1_000_000)
            wait.assert_called_once()

            # The manual button can retry immediately even after an automatic failure.
            dq.refresh_antigravity_snapshot(snap, now_fn=lambda: 1302)
            self.assertEqual(wait.call_count, 2)

    def test_codex_valid_pct_contract(self):
        for valid in (0, 0.0, 14, 99.5, 100):
            self.assertTrue(dq.codex_valid_pct(valid))
        for invalid in (None, False, True, '14', -1, float('nan'), float('inf'), float('-inf')):
            self.assertFalse(dq.codex_valid_pct(invalid))


class StatuslineWriterTests(unittest.TestCase):
    def test_sanitize_drops_pii_and_preserves_old_snapshot_on_empty_quota(self):
        mod = _load_statusline_module()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'antigravity_quota.json'
            sample = {
                'email': 'secret@example.com',
                'cwd': '/private/path',
                'transcript_path': '/private/transcript.jsonl',
                'conversation_title': 'Secret Title',
                'plan_tier': 'Pro',
                'version': '1.5.16',
                'quota': {
                    'gemini-weekly': {
                        'remaining_fraction': 0.91,
                        'reset_time': '2026-12-01T00:00:00Z',
                        'reset_in_seconds': 400000,
                    }
                },
            }
            proc = subprocess.run(
                ['python3', str(STATUSLINE_SCRIPT), '--out', str(target)],
                input=json.dumps(sample),
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, '')
            saved = json.loads(target.read_text(encoding='utf-8'))
            self.assertEqual(saved['planTier'], 'Pro')
            self.assertNotIn('email', saved)
            self.assertNotIn('cwd', saved)
            self.assertNotIn('transcript_path', saved)
            self.assertEqual(saved['quota']['gemini-weekly']['remaining_fraction'], 0.91)

            # Empty quota during startup must NOT overwrite valid snapshot
            proc2 = subprocess.run(
                ['python3', str(STATUSLINE_SCRIPT), '--out', str(target)],
                input=json.dumps({'agent_state': 'initializing', 'quota': {}}),
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc2.returncode, 0)
            saved2 = json.loads(target.read_text(encoding='utf-8'))
            self.assertEqual(saved2['quota'], saved['quota'])

            # Malformed stdin still exits 0 without stdout noise
            proc3 = subprocess.run(
                ['python3', str(STATUSLINE_SCRIPT), '--out', str(target)],
                input='{bad-json',
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc3.returncode, 0)
            self.assertEqual(proc3.stdout, '')

    def test_default_snapshot_path_points_to_zhitai_data_dir(self):
        mod = _load_statusline_module()
        self.assertEqual(
            mod.DEFAULT_SNAPSHOT_PATH,
            '/Volumes/ZHITAI/codex_project/token-dashboard/data/antigravity_quota.json',
        )


class ServerRoutingAndHealthTests(unittest.TestCase):
    def test_td_data_dir_resolves_from_project_dir(self):
        expected_data_dir = os.path.join(server._PROJECT_DIR, 'data')
        self.assertEqual(server._TD_DATA_DIR, expected_data_dir)
        self.assertEqual(
            server._SYS_TASK_STATE_FILE,
            os.path.join(expected_data_dir, 'system_tasks_state.json'),
        )

    def test_hermes_health_uses_ps_snapshot_instead_of_extra_ps_call(self):
        fake_rows = [(4321, 1, 5400, 12345, 'python -m hermes_cli.main gateway')]
        with patch.object(server, '_ps_snapshot', return_value=fake_rows), \
             patch.object(server.subprocess, 'check_output', side_effect=AssertionError('should not spawn ps')):
            info = server._hermes_health()
        self.assertTrue(info['running'])
        self.assertEqual(info['pid'], 4321)
        self.assertEqual(info['uptimeHours'], 1.5)

    def test_query_string_stripped_for_providers_route(self):
        handler = server.H.__new__(server.H)
        handler.path = '/providers?t=12345'
        handler.client_address = ('127.0.0.1', 54321)
        handler.headers = {}
        handler.wfile = io.BytesIO()
        captured = {}

        def fake_send_json(status, data, extra_headers=None):
            captured['status'] = status
            captured['data'] = data

        handler._send_json = fake_send_json
        with patch.object(server, '_get_providers', return_value=[{
            'id': 'antigravity',
            'label': 'Antigravity（Google AI 订阅）',
            'baseUrl': 'https://antigravity.google',
            'apiKey': 'local-snapshot',
            'quotaType': 'antigravity_quota',
        }]):
            handler.do_GET()

        self.assertEqual(captured['status'], 200)
        self.assertEqual(len(captured['data']), 1)
        self.assertNotIn('apiKey', captured['data'][0])

    def test_post_antigravity_refresh_route_local_and_auth_guard(self):
        handler = server.H.__new__(server.H)
        handler.path = '/quota/antigravity/refresh'
        handler.client_address = ('127.0.0.1', 54322)
        handler.headers = {}
        handler.wfile = io.BytesIO()
        captured = {}

        def fake_send_json(status, data, extra_headers=None):
            captured['status'] = status
            captured['data'] = data

        handler._send_json = fake_send_json
        with patch.object(server, '_dq_refresh_antigravity', return_value=(200, {'available': True, 'refreshed': True})) as refresh:
            handler.do_POST()
            refresh.assert_called_once_with(server._ANTIGRAVITY_SNAPSHOT_PATH, automatic=False)
            handler.path += '?mode=auto'
            handler.do_POST()
            refresh.assert_called_with(server._ANTIGRAVITY_SNAPSHOT_PATH, automatic=True)
        self.assertEqual(captured['status'], 200)
        self.assertTrue(captured['data']['refreshed'])

        # Remote tunnel request without session cookie must hit auth challenge (302)
        remote = server.H.__new__(server.H)
        remote.path = '/quota/antigravity/refresh?mode=auto'
        remote.client_address = ('198.51.100.1', 12345)
        remote.headers = {'CF-Connecting-IP': '198.51.100.1'}
        remote.wfile = io.BytesIO()
        remote_responses = []
        remote.send_response = lambda code: remote_responses.append(code)
        remote.send_header = lambda k, v: None
        remote.end_headers = lambda: None
        remote.do_POST()
        self.assertEqual(remote_responses, [302])

    def test_system_health_zhitai_mounted_and_unmounted(self):
        from types import SimpleNamespace
        fake_ps = subprocess.CompletedProcess(['/bin/ps'], 0, stdout='  100 10.0 1024 python\n', stderr='')
        fake_vm = subprocess.CompletedProcess(['/usr/bin/vm_stat'], 0, stdout='Pages active: 1000.\nPages free: 1000.\n', stderr='')
        fake_sw = subprocess.CompletedProcess(['/usr/sbin/sysctl'], 0, stdout='total = 0.00M  used = 0.00M\n', stderr='')
        fake_up = subprocess.CompletedProcess(['/usr/bin/uptime'], 0, stdout='load averages: 1.10 1.20 1.30\n', stderr='')

        def fake_disk(path):
            if path == '/Volumes/ZHITAI':
                return SimpleNamespace(total=954 * 1073741824, used=300 * 1073741824, free=654 * 1073741824)
            return SimpleNamespace(total=228 * 1073741824, used=150 * 1073741824, free=78 * 1073741824)

        with patch.object(server.subprocess, 'run', side_effect=[fake_ps, fake_vm, fake_sw, fake_up]), \
             patch.object(server.os.path, 'ismount', side_effect=lambda p: p == '/Volumes/ZHITAI'), \
             patch.object(server.shutil, 'disk_usage', side_effect=fake_disk):
            h_mounted = server._get_system_health.__wrapped__() if hasattr(server._get_system_health, '__wrapped__') else server._get_system_health()
        self.assertTrue(h_mounted['zhitai_mounted'])
        self.assertEqual(h_mounted['zhitai_pct'], 31)
        self.assertEqual(h_mounted['zhitai_free_gb'], 654.0)

        with patch.object(server.subprocess, 'run', side_effect=[fake_ps, fake_vm, fake_sw, fake_up]), \
             patch.object(server.os.path, 'ismount', return_value=False), \
             patch.object(server.os.path, 'isdir', return_value=False), \
             patch.object(server.shutil, 'disk_usage', side_effect=fake_disk):
            h_unmounted = server._get_system_health.__wrapped__() if hasattr(server._get_system_health, '__wrapped__') else server._get_system_health()
        self.assertFalse(h_unmounted['zhitai_mounted'])
        self.assertIsNone(h_unmounted['zhitai_pct'])

    def test_cron_and_system_task_metadata_coverage(self):
        for job in ('人生规划月报', '会话数据每周维护（sessions cleanup）', '巨猫-每周数据回收（皮皮虾）', '聚光萤五平台日采'):
            self.assertIn(job, server.CRON_PURPOSE)
        self.assertIn('session_heads', server._crontab_purpose('5 3 * * 0 /usr/bin/python3 .../prune_session_heads.py'))
        self.assertIn('07:30', server._crontab_purpose('30 7 * * * /bin/bash /Volumes/ZHITAI/codex_project/虾厂运维系统/自动守护/scripts/cloud_backup.sh'))
        self.assertIn('已停用', server._crontab_purpose('30 7 * * * /Volumes/ZHITAI/openclaw-backup/backup.sh'))
        self.assertIn('健康巡检', server._crontab_purpose('*/15 * * * * /opt/homebrew/bin/python3 /Volumes/ZHITAI/codex_project/虾厂运维系统/自动守护/scripts/health_check.py'))
        self.assertIn('tmp 目录自动清理', server._crontab_purpose('55 6 * * * /opt/homebrew/bin/python3 /Volumes/ZHITAI/codex_project/虾厂运维系统/自动守护/scripts/clean_workspace_tmp.py'))
        for lbl in ('ai.openclaw.heima-site', 'com.shrimp.zhipu-asr-proxy', 'local.jgy-board-deep-read'):
            self.assertIn(lbl, server.LAUNCH_PURPOSE)
        task_names = {t['name'] for t in server.DEFAULT_SYSTEM_TASKS}
        self.assertNotIn('Twitter KOL监控', task_names)
        self.assertNotIn('智泰硬盘全量备份', task_names)
        self.assertIn('虾厂运维·云端两层备份', task_names)
        self.assertIn('虾厂运维·Gateway定时重启', task_names)
        self.assertIn('虾厂运维·周日session清理', task_names)
        self.assertIn('聚光萤·云端服务监控', task_names)


if __name__ == '__main__':
    unittest.main()
