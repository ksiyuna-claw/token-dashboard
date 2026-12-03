"""Playwright UI tests for Antigravity quota card, cron agent names, and XSS escaping."""
import asyncio
from collections import Counter
from contextlib import asynccontextmanager
import datetime
from pathlib import Path
import tempfile
import time
import unittest
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

TEMPLATE = Path(__file__).resolve().parents[1] / 'templates/token_dashboard.html'
ORIGIN = 'http://token-dashboard.test'


@asynccontextmanager
async def quota_page(providers, quotas, cron_payload=None, refresh_handler=None, quota_handler=None, use_clock=False):
    async with async_playwright() as playwright:
        with tempfile.TemporaryDirectory(prefix='dashboard-quota-chrome-') as profile:
            context = await playwright.chromium.launch_persistent_context(
                profile,
                channel='chrome',
                headless=True,
                service_workers='block',
                args=['--disable-background-networking', '--no-first-run'],
                viewport={'width': 1280, 'height': 900},
            )

            async def handle(route):
                url = urlsplit(route.request.url)
                if url.netloc != 'token-dashboard.test':
                    await route.abort()
                elif url.path == '/':
                    await route.fulfill(content_type='text/html; charset=utf-8', body=TEMPLATE.read_bytes())
                elif url.path == '/providers':
                    await route.fulfill(json=providers)
                elif url.path == '/quota/antigravity/refresh' and route.request.method == 'POST':
                    if url.query == 'mode=auto' and quota_handler:
                        await quota_handler(route, 'antigravity', url.query)
                    else:
                        payload = refresh_handler() if refresh_handler and not url.query else quotas.get('antigravity', {})
                        await route.fulfill(json=payload)
                elif url.path.startswith('/quota/'):
                    pid = url.path[len('/quota/'):].removesuffix('/refresh')
                    if quota_handler:
                        await quota_handler(route, pid, url.query)
                    else:
                        await route.fulfill(json=quotas.get(pid, {'error': 'missing'}))
                elif url.path == '/agent-status':
                    now = time.time_ns() // 1_000_000
                    await route.fulfill(json={'now': now, 'lastConfirmedAt': now, 'statusFresh': True, 'agents': []})
                elif url.path == '/sessions-json':
                    await route.fulfill(json={'sessions': []})
                elif url.path == '/health-json':
                    await route.fulfill(json={'cpu_pct': 5.0, 'mem_used_gb': 4.0, 'mem_total_gb': 16.0, 'mem_pct': 25.0, 'disk_pct': 40})
                elif url.path == '/cron-json':
                    await route.fulfill(json=cron_payload or {'openclawCron': [], 'crontab': [], 'launchAgents': [], 'heartbeats': []})
                else:
                    await route.fulfill(json={})

            await context.route('**/*', handle)
            try:
                page = context.pages[0]
                if use_clock:
                    await page.clock.install()
                await page.goto(ORIGIN, wait_until='domcontentloaded')
                yield page
            finally:
                await context.close()


class QuotaPageTests(unittest.IsolatedAsyncioTestCase):
    async def test_swap_preserves_antigravity_columns_and_survives_reload(self):
        providers = [
            dict(id='codex', label='Codex', baseUrl='', quotaType='codex_usage'),
            dict(id='antigravity', label='Antigravity', baseUrl='', quotaType='antigravity_quota'),
        ]
        quotas = {'codex': {'primaryWindow': {'usedPercent': 25}},
                  'antigravity': {'available': True, 'buckets': [
                      {'id': 'gemini', 'usedPercent': 15}, {'id': '3p', 'usedPercent': 5}]}}
        async with quota_page(providers, quotas) as page:
            await page.locator('[data-page="quota"]').click()
            grid = page.locator('#providerGrid')
            codex = grid.locator('[data-provider-card="codex"]')
            ag = grid.locator('[data-provider-card="antigravity"]')
            await ag.get_by_text('15%', exact=True).wait_for()
            await codex.get_by_text('25%', exact=True).wait_for()
            widths = [(await card.bounding_box())['width'] for card in [codex, ag]]
            await codex.locator('.quota-move').drag_to(ag)
            self.assertAlmostEqual((await ag.bounding_box())['width'], widths[1], delta=1)
            self.assertAlmostEqual((await codex.bounding_box())['width'], widths[0], delta=1)
            cols = ag.locator('.ag-col')
            self.assertEqual((await cols.nth(0).bounding_box())['y'], (await cols.nth(1).bounding_box())['y'])
            self.assertEqual(await grid.locator('.card').first.get_attribute('data-provider-card'), 'antigravity')
            await ag.get_by_role('button', name='刷新 Antigravity').click()
            await ag.get_by_role('button', name='刷新 Antigravity').wait_for()
            await page.reload()
            await ag.get_by_text('15%', exact=True).wait_for()
            self.assertAlmostEqual((await ag.bounding_box())['width'], widths[1], delta=1)
            await page.get_by_role('button', name='恢复默认顺序').click()
            self.assertEqual((await ag.bounding_box())['width'], widths[1])
            await page.set_viewport_size({'width': 390, 'height': 844})
            await codex.locator('.quota-move').click()
            await ag.locator('.quota-move').click()
            self.assertEqual(await grid.locator('.card').first.get_attribute('data-provider-card'), 'antigravity')
            self.assertEqual((await ag.bounding_box())['width'], (await codex.bounding_box())['width'])

    async def test_drag_insert_between_cards_and_balanced_two_card_rows(self):
        providers = [
            dict(id='codex', label='Codex', baseUrl='', quotaType='codex_usage', refreshMode='auto'),
            dict(id='antigravity', label='Antigravity · 本地账号', baseUrl='', quotaType='antigravity_quota', refreshMode='auto'),
            dict(id='antigravity02', label='Antigravity02 · ksiyuna01', baseUrl='', quotaType='antigravity_quota', refreshMode='auto'),
            dict(id='zhipu', label='智谱', baseUrl='', quotaType='zhipu_quota', refreshMode='auto'),
            dict(id='neurospark', label='NeuroSpark', baseUrl='', quotaType='neurospark_usage', refreshMode='auto'),
            dict(id='runpod', label='RunPod', baseUrl='', quotaType='runpod_gpu', refreshMode='auto'),
            dict(id='tikhub', label='TikHub', baseUrl='', quotaType='tikhub_balance', refreshMode='auto'),
            dict(id='deepseek', label='DeepSeek', baseUrl='', quotaType='deepseek_balance', refreshMode='auto'),
            dict(id='google_billing', label='Google Gemini', baseUrl='', quotaType='gcp_billing', refreshMode='manual'),
            dict(id='tencent_billing', label='腾讯云', baseUrl='', quotaType='tencent_billing', refreshMode='manual'),
            dict(id='kimi', label='Kimi', baseUrl='', quotaType='kimi_coding_plan', refreshMode='manual'),
            dict(id='google_flow', label='Google Flow', baseUrl='', quotaType='google_flow_credits', refreshMode='manual'),
        ]
        future_ms = int(time.time() * 1000) + 100_000_000
        quotas = {
            'codex': {'primaryWindow': {'usedPercent': 20}},
            'antigravity': {'available': True, 'updatedAt': int(time.time() * 1000),
                            'buckets': [{'id': 'gemini', 'usedPercent': 10}, {'id': '3p', 'usedPercent': 0}]},
            'antigravity02': {'available': True, 'updatedAt': int(time.time() * 1000),
                              'buckets': [{'id': 'gemini', 'usedPercent': 5}, {'id': '3p', 'usedPercent': 0}]},
            'zhipu': {'code': 200, 'data': {'level': 'max', 'limits': [{'type': 'TOKENS_LIMIT', 'unit': 6, 'percentage': 30, 'nextResetTime': future_ms}]}},
            'neurospark': {'totalSpend': 1.0, 'todaySpend': 0.0, 'totalCalls': 10, 'todayCalls': 0},
            'runpod': {'balance': 5.0, 'runningCount': 0, 'podCount': 0, 'pods': []},
            'tikhub': {'balance': 3.0, 'freeCredit': 0, 'active': True},
            'deepseek': {'is_available': True, 'balance_infos': [{'currency': 'CNY', 'total_balance': '10.00'}]},
            'google_billing': {'noSnapshot': True},
            'tencent_billing': {'noSnapshot': True},
            'kimi': {'noSnapshot': True},
            'google_flow': {'noSnapshot': True},
        }
        async with quota_page(providers, quotas) as page:
            await page.locator('[data-page="quota"]').click()
            grid = page.locator('#providerGrid')
            await grid.locator('[data-provider-card="deepseek"]').get_by_text('10.00', exact=False).wait_for()

            # 8 auto cards balance into 4 rows of 2 cards (no 3+1 orphan row)
            async def card_box(pid):
                return await grid.locator(f'[data-provider-card="{pid}"]').bounding_box()

            ns_box, rp_box, th_box, ds_box = [await card_box(pid) for pid in ('neurospark', 'runpod', 'tikhub', 'deepseek')]
            self.assertAlmostEqual(ns_box['y'], rp_box['y'], delta=2.0)
            self.assertAlmostEqual(th_box['y'], ds_box['y'], delta=2.0)
            self.assertGreater(th_box['y'], ns_box['y'] + 20)
            self.assertAlmostEqual(ns_box['width'], rp_box['width'], delta=2.0)
            self.assertAlmostEqual(th_box['width'], ds_box['width'], delta=2.0)
            self.assertAlmostEqual(ns_box['width'], ds_box['width'], delta=2.0)

            # Drag deepseek onto the LEFT edge of runpod -> inserts between neurospark and runpod (shifts, not swap!)
            runpod_box = await card_box('runpod')
            await grid.locator('[data-provider-card="deepseek"] .quota-move').drag_to(
                grid.locator('[data-provider-card="runpod"]'),
                target_position={'x': 12, 'y': runpod_box['height'] / 2},
            )
            auto_ids = await grid.locator('.card').evaluate_all(
                '(cards) => cards.slice(0, 8).map(c => c.dataset.providerCard)'
            )
            self.assertEqual(auto_ids, [
                'codex', 'antigravity', 'antigravity02', 'zhipu',
                'neurospark', 'deepseek', 'runpod', 'tikhub',
            ])

            # Drag neurospark onto the RIGHT edge of runpod -> inserts between runpod and tikhub
            await grid.locator('[data-provider-card="runpod"]').scroll_into_view_if_needed()
            runpod_box = await card_box('runpod')
            await grid.locator('[data-provider-card="neurospark"] .quota-move').drag_to(
                grid.locator('[data-provider-card="runpod"]'),
                target_position={'x': runpod_box['width'] - 12, 'y': runpod_box['height'] / 2},
            )
            auto_ids = await grid.locator('.card').evaluate_all(
                '(cards) => cards.slice(0, 8).map(c => c.dataset.providerCard)'
            )
            self.assertEqual(auto_ids, [
                'codex', 'antigravity', 'antigravity02', 'zhipu',
                'deepseek', 'runpod', 'neurospark', 'tikhub',
            ])
            # Still balanced 2+2 rows after insertion and after reload
            ds2, rp2, ns2, th2 = [await card_box(pid) for pid in ('deepseek', 'runpod', 'neurospark', 'tikhub')]
            self.assertAlmostEqual(ds2['y'], rp2['y'], delta=2.0)
            self.assertAlmostEqual(ns2['y'], th2['y'], delta=2.0)
            self.assertEqual(await grid.locator('.card.dragging').count(), 0)

            await page.reload()
            await grid.locator('[data-provider-card="deepseek"]').get_by_text('10.00', exact=False).wait_for()
            reloaded_ids = await grid.locator('.card').evaluate_all(
                '(cards) => cards.slice(0, 8).map(c => c.dataset.providerCard)'
            )
            self.assertEqual(reloaded_ids, auto_ids)

            # Cross-group drag (auto -> manual) is ignored
            await grid.locator('[data-provider-card="deepseek"] .quota-move').drag_to(
                grid.locator('[data-provider-card="kimi"]'),
                target_position={'x': 12, 'y': 20},
            )
            after_cross = await grid.locator('.card').evaluate_all(
                '(cards) => cards.slice(0, 8).map(c => c.dataset.providerCard)'
            )
            self.assertEqual(after_cross, auto_ids)

    async def test_flow_keeps_balance_and_success_time_on_failure(self):
        provider = dict(id='google_flow', label='Google Flow', baseUrl='https://flow.google.com/', quotaType='google_flow_credits', refreshMode='manual')
        payload = {'credits': 4321, 'quotaFetchedAt': 1700000000000}
        async with quota_page([provider], {'google_flow': payload}) as page:
            await page.locator('[data-page="quota"]').click()
            card = page.locator('[data-provider-card="google_flow"]')
            await card.get_by_text('4,321 点').wait_for()
            when = await card.get_by_role('status').inner_text()
            self.assertIn('最近成功读取', when)
            payload.update(cached=True, refreshError='刷新失败 · Flow 账号已退出')
            await card.get_by_role('button', name='刷新 Google Flow').click()
            await card.get_by_text('刷新失败', exact=False).wait_for()
            self.assertIn(when, await card.get_by_role('status').inner_text())
            self.assertTrue(await card.get_by_text('4,321 点').is_visible())

    async def test_manual_group_does_not_poll_or_retry_after_failed_click(self):
        providers = [dict(id='google_flow', label='Google Flow', baseUrl='', quotaType='google_flow_credits',
                          refreshMode='manual'),
                     dict(id='auto', label='API', baseUrl='', quotaType='tikhub_balance', refreshMode='auto')]
        calls = Counter()

        async def handle(route, pid, query):
            calls[(pid, route.request.method)] += 1
            if pid == 'auto':
                await route.fulfill(json={'balance': 2})
            elif route.request.method == 'GET':
                await route.fulfill(json={'noSnapshot': True})
            else:
                await route.fulfill(json={'error': '刷新失败'}, status=502)

        async with quota_page(providers, {}, quota_handler=handle, use_clock=True) as page:
            await page.locator('[data-page="quota"]').click()
            card = page.locator('[data-provider-card="google_flow"]')
            await card.get_by_text('暂无上次读数', exact=False).wait_for()
            self.assertIn('需手动刷新', await card.inner_text())
            self.assertEqual(await page.locator('#providerGrid h3').all_text_contents(), ['自动刷新', '手动刷新'])
            await page.clock.fast_forward(305000)
            await page.evaluate('fetchProviderQuotas()')
            self.assertEqual(calls[('google_flow', 'GET')], 1)
            self.assertEqual(calls[('google_flow', 'POST')], 0)
            await card.get_by_role('button', name='刷新 Google Flow').click()
            await card.get_by_text('刷新失败').wait_for()
            await page.clock.fast_forward(305000)
            await page.evaluate('fetchProviderQuotas()')
            self.assertEqual(calls[('google_flow', 'POST')], 1)
            self.assertGreaterEqual(calls[('auto', 'GET')], 2)

    async def test_kimi_empty_and_ratio_quota_on_refresh(self):
        providers = [dict(id='kimi', label='Kimi', baseUrl='https://api.kimi.com', quotaType='kimi_coding_plan')]
        quotas = {'kimi': {'quotaFetchedAt': 1000}}
        async with quota_page(providers, quotas) as page:
            await page.locator('[data-page="quota"]').click()
            card = page.locator('[data-provider-card="kimi"]')
            await card.get_by_text('会员已过期').wait_for()
            self.assertIn('查询于', await card.inner_text())
            self.assertNotIn('0%', await card.inner_text())
            quotas['kimi'] = {'usages': {'limit_5h': {'used_ratio': 0.125},
                                         'limit7d': {'usedRatio': 0}}, 'quotaFetchedAt': 2000}
            await card.get_by_role('button', name='刷新 Kimi').click()
            await card.get_by_text('12.5%', exact=True).wait_for()
            self.assertNotIn('会员已过期', await card.inner_text())
            self.assertIn('周额度', await card.inner_text())
            self.assertIn('0%', await card.inner_text())

    async def test_quota_auto_refresh_only_on_visible_quota_tab(self):
        providers = [
            {'id': 'antigravity', 'label': 'Antigravity', 'baseUrl': 'https://antigravity.google',
             'quotaType': 'antigravity_quota'},
            {'id': 'codex', 'label': 'Codex', 'baseUrl': 'https://chatgpt.com', 'quotaType': 'codex_usage'},
        ]
        calls = Counter()

        async def quota_handler(route, provider_id, query):
            calls[(provider_id, route.request.method, query)] += 1
            timestamp = await page.evaluate('Date.now()')
            await route.fulfill(json={
                'available': True, 'updatedAt': timestamp, 'ageSec': 0,
                'buckets': [{'id': 'gemini', 'label': 'Gemini 5小时窗口', 'unit': 3, 'usedPercent': 25}],
            } if provider_id == 'antigravity' else {
                'allowed': True, 'plan': 'plus', 'quotaFetchedAt': timestamp,
                'primaryWindow': {'usedPercent': 25, 'limitWindowSeconds': 18000},
            })

        async with quota_page(providers, {}, quota_handler=quota_handler, use_clock=True) as page:
            requests = []
            page.on('request', lambda request: requests.append(urlsplit(request.url).path))
            await page.clock.fast_forward(316_000)
            await page.evaluate('fetchProviderQuotas()')
            self.assertNotIn('/providers', requests)
            self.assertEqual(calls, Counter())

            quota_tab = page.locator('[data-page="quota"]')
            await quota_tab.click()
            await page.evaluate('fetchProviderQuotas()')
            one_round = Counter({('antigravity', 'POST', 'mode=auto'): 1, ('codex', 'GET', ''): 1})
            self.assertEqual(calls, one_round)
            self.assertEqual(requests.count('/providers'), 1)

            await page.locator('[data-page="monitor"]').click()
            await page.clock.fast_forward(316_000)
            await page.evaluate('fetchProviderQuotas()')
            self.assertEqual(calls, one_round)
            self.assertEqual(requests.count('/providers'), 1)

            await quota_tab.click()
            await page.evaluate('fetchProviderQuotas()')
            self.assertEqual(calls, one_round + one_round)

            await page.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, value: true})")
            await page.clock.fast_forward(316_000)
            await page.evaluate('fetchProviderQuotas()')
            self.assertEqual(calls, one_round + one_round)
            self.assertEqual(requests.count('/providers'), 2)

            await page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
            await page.evaluate('fetchProviderQuotas()')
            self.assertEqual(calls, one_round + one_round + one_round)

    async def test_antigravity_no_snapshot_and_active_snapshot_plus_xss_and_linxia(self):
        providers = [
            {'id': 'codex', 'label': 'Codex（ChatGPT订阅）', 'baseUrl': 'https://chatgpt.com', 'quotaType': 'codex_usage'},
            {'id': 'antigravity', 'label': 'Antigravity（Google AI 订阅）', 'baseUrl': 'https://antigravity.google', 'quotaType': 'antigravity_quota'},
        ]
        quotas = {
            'codex': {
                'plan': 'prolite',
                'allowed': True,
                'primaryWindow': {'usedPercent': 14, 'limitWindowSeconds': 604800, 'resetAt': int(time.time()) + 360000},
                'secondaryWindow': None,
            },
            'antigravity': {
                'available': False,
                'reason': 'no_snapshot',
                'hint': '暂无快照 · 在终端打开一次 agy 即可自动同步',
            },
        }
        cron_payload = {
            'openclawCron': [{
                'id': 'c1',
                'name': 'linxia-job<img src=x onerror="window.__xss=1">',
                'agentId': 'linxia',
                'purpose': '测试<script>window.__xss=2</script>',
                'enabled': True,
                'schedule': '0 * * * *',
                'scheduleHuman': '每小时',
                'lastRunStatus': 'ok',
                'lastRunAtMs': None,
                'nextRunAtMs': None,
                'consecutiveErrors': 0,
            }],
            'crontab': [],
            'launchAgents': [],
            'heartbeats': [],
        }

        errors = []
        refresh_calls = []

        def handle_refresh():
            refresh_calls.append(len(refresh_calls) + 1)
            if len(refresh_calls) == 1:
                quotas['antigravity']['updatedAt'] = int(time.time() * 1000)
                quotas['antigravity']['ageSec'] = 1
                quotas['antigravity']['buckets'][0]['usedPercent'] = 33.3
                out = dict(quotas['antigravity'])
                out['refreshed'] = True
                out['snapshotUpdated'] = True
                out['throttled'] = False
                return out
            if len(refresh_calls) == 2:
                out = dict(quotas['antigravity'])
                out['refreshed'] = False
                out['snapshotUpdated'] = False
                out['throttled'] = True
                out['cooldownRemainingSec'] = 12
                return out
            out = dict(quotas['antigravity'])
            out['refreshed'] = False
            out['snapshotUpdated'] = False
            out['throttled'] = False
            return out

        async with quota_page(providers, quotas, cron_payload=cron_payload, refresh_handler=handle_refresh) as page:
            page.on('pageerror', lambda err: errors.append(str(err)))
            self.assertTrue(await page.locator('#page-monitor').is_visible())
            self.assertFalse(await page.locator('#page-quota').is_visible())
            await page.locator('#pageTabs button[data-page="quota"]').click()
            self.assertTrue(await page.locator('#page-quota').is_visible())
            self.assertFalse(await page.locator('#page-monitor').is_visible())
            await page.get_by_text('暂无快照', exact=False).wait_for()
            cards_text = await page.locator('#providerGrid').inner_text()
            self.assertIn('Antigravity（Google AI 订阅）', cards_text)
            self.assertIn('暂无快照', cards_text)
            self.assertLess(cards_text.index('Codex'), cards_text.index('Antigravity'))
            self.assertTrue(await page.locator('#btnRefreshAntigravity').is_visible())
            ag_classes_empty = await page.locator('[data-provider-card="antigravity"]').get_attribute('class')
            self.assertIn('card-wide', ag_classes_empty or '')

            # Verify linxia resolves to 磷虾 and XSS did not execute (cron moved to #page-ops tab)
            self.assertEqual(await page.locator('#summaryGrid').count(), 0)
            await page.locator('#pageTabs button[data-page="ops"]').click()
            await page.wait_for_function("document.querySelectorAll('#cronOpenclawBody tr').length >= 1")
            await page.locator('#foldOpenclaw > summary').click()
            cron_text = await page.locator('#cronOpenclawBody').inner_text()
            self.assertIn('磷虾', cron_text)
            self.assertIsNone(await page.evaluate('window.__xss'))
            await page.locator('#pageTabs button[data-page="quota"]').click()

            # Switch Antigravity mock to full snapshot with buckets + credits + freshness tag
            snap_ts = int(time.time() * 1000) - 180_000
            quotas['antigravity'] = {
                'available': True,
                'planTier': 'Pro<img src=x onerror="window.__xss=3">',
                'updatedAt': snap_ts,
                'ageSec': 180,
                'buckets': [
                    {
                        'id': 'gemini-5h',
                        'label': 'Gemini 5小时窗口',
                        'unit': 3,
                        'usedPercent': 22.5,
                        'remainingFraction': 0.775,
                        'resetAtMs': int(time.time() * 1000) + 10_000_000,
                        'disabled': False,
                    },
                    {
                        'id': 'gemini-weekly',
                        'label': 'Gemini 周额度',
                        'unit': 6,
                        'usedPercent': 6.2,
                        'resetAtMs': int(time.time() * 1000) + 500_000_000,
                        'disabled': False,
                    },
                    {
                        'id': '3p-5h',
                        'label': 'Claude/GPT 5小时窗口',
                        'unit': 3,
                        'usedPercent': 0.0,
                        'remainingFraction': 1,
                        'resetAtMs': None,
                        'disabled': False,
                    },
                    {
                        'id': '3p-weekly',
                        'label': 'Claude/GPT 周额度',
                        'unit': 6,
                        'usedPercent': 5.0,
                        'remainingFraction': 0.95,
                        'resetAtMs': None,
                        'disabled': False,
                    },
                ],
                'credits': [
                    {'id': 'ai-credits', 'label': 'AI Credits 余额', 'remainingAmount': 42}
                ],
            }
            await page.evaluate("queueQuotaCheck(quotaCards.get('antigravity'))")
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('Gemini 周额度')")
            updated_text = await page.locator('#providerGrid').inner_text()
            self.assertIn('快照 · 3分钟前', updated_text)
            self.assertIn('Gemini 5小时窗口', updated_text)
            self.assertNotIn('剩余', updated_text)
            self.assertIn('周期已过', updated_text)
            self.assertIn('距恢复', updated_text)
            self.assertIn('待确认', updated_text)
            self.assertEqual(updated_text.count('22.5%'), 1)
            self.assertIn('同步于 ', updated_text)
            self.assertIn('22.5%', updated_text)
            self.assertIn('Gemini 周额度', updated_text)
            self.assertIn('6.2%', updated_text)
            self.assertIn('Claude/GPT 5小时窗口', updated_text)
            self.assertIn('Claude/GPT 周额度', updated_text)
            claude_rows = page.locator('[data-provider-card="antigravity"] .ag-col').nth(1).locator('.quota-cycle')
            full_row, used_row = await claude_rows.all_inner_texts()
            self.assertIn('0%', full_row)
            self.assertIn('暂无恢复倒计时', full_row)
            self.assertNotIn('待确认', full_row)
            self.assertIn('5%', used_row)
            self.assertIn('待确认', used_row)
            self.assertNotIn('暂无恢复倒计时', used_row)
            self.assertIn('AI Credits 余额', updated_text)
            self.assertIn('42', updated_text)

            ag_classes = await page.locator('[data-provider-card="antigravity"]').get_attribute('class')
            self.assertIn('card-wide', ag_classes or '')
            ag_cols = page.locator('[data-provider-card="antigravity"] .ag-cols .ag-col')
            self.assertEqual(await ag_cols.count(), 2)
            col0_box = await ag_cols.nth(0).bounding_box()
            col1_box = await ag_cols.nth(1).bounding_box()
            self.assertIsNotNone(col0_box)
            self.assertIsNotNone(col1_box)
            self.assertLess(col0_box['x'], col1_box['x'])

            # Clicking refresh button triggers POST /quota/antigravity/refresh and updates card in-place
            await page.locator('#btnRefreshAntigravity').click()
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('已实时同步最新余量')")
            refreshed_text = await page.locator('#providerGrid').inner_text()
            self.assertIn('33.3%', refreshed_text)
            self.assertNotIn('已恢复 恢复', refreshed_text)

            # Second immediate click shows cooldown feedback cleanly
            await page.locator('#btnRefreshAntigravity').click()
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('12秒冷却')")

            # Third click simulates agy shutdown race (snapshotUpdated=false) -> honest warning, never false green success
            await page.locator('#btnRefreshAntigravity').click()
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('未收到新的额度快照')")
            stale_text = await page.locator('#providerGrid').inner_text()
            self.assertIn('未收到新的额度快照', stale_text)
            self.assertNotIn('已实时同步最新余量', stale_text)
            self.assertEqual(len(refresh_calls), 3)

            # Once 3p has active consumption (>0%), expand to full progress row
            quotas['antigravity']['buckets'][2]['usedPercent'] = 15.0
            await page.evaluate("queueQuotaCheck(quotaCards.get('antigravity'))")
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('Claude/GPT 5小时窗口')")
            expanded_text = await page.locator('#providerGrid').inner_text()
            self.assertIn('15%', expanded_text)
            self.assertIsNone(await page.evaluate('window.__xss'))
            self.assertEqual(errors, [])

    async def test_gcp_billing_card_states_and_four_column_bottom_row(self):
        providers = [
            {'id': 'codex', 'label': 'Codex（ChatGPT订阅）', 'baseUrl': 'https://chatgpt.com', 'quotaType': 'codex_usage'},
            {'id': 'antigravity', 'label': 'Antigravity（Google AI 订阅）', 'baseUrl': 'https://antigravity.google', 'quotaType': 'antigravity_quota'},
            {'id': 'kimi', 'label': 'Kimi（Moonshot）', 'baseUrl': 'https://api.kimi.com', 'quotaType': 'kimi_coding_plan'},
            {'id': 'zhipu', 'label': '智谱 BigModel（国内）', 'baseUrl': 'https://open.bigmodel.cn', 'quotaType': 'zhipu_quota'},
            {'id': 'neurospark', 'label': 'NeuroSpark（Claude/GLM中转）', 'baseUrl': 'https://api.neuro-spark.ai', 'quotaType': 'neurospark_usage'},
            {'id': 'google_billing', 'label': 'Google Gemini（付费 API）', 'baseUrl': 'https://console.cloud.google.com/billing', 'quotaType': 'gcp_billing'},
            {'id': 'runpod', 'label': 'RunPod GPU云（数字人口播）', 'baseUrl': 'https://api.runpod.io', 'quotaType': 'runpod_gpu'},
            {'id': 'tikhub', 'label': 'TikHub（社媒数据采集）', 'baseUrl': 'https://api.tikhub.io', 'quotaType': 'tikhub_balance'},
            {'id': 'deepseek', 'label': 'DeepSeek', 'baseUrl': 'https://api.deepseek.com', 'quotaType': 'deepseek_balance'},
        ]
        future_ms = int(time.time() * 1000) + 100_000_000
        kimi_reset_iso = datetime.datetime.fromtimestamp(time.time() + 5 * 86400, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        quotas = {
            'codex': {'plan': 'prolite', 'allowed': True, 'primaryWindow': {'usedPercent': 19, 'limitWindowSeconds': 604800, 'resetAt': int(time.time()) + 300000}, 'secondaryWindow': None},
            'antigravity': {
                'available': True, 'updatedAt': int(time.time() * 1000), 'ageSec': 5,
                'buckets': [
                    {'id': 'gemini-5h', 'label': 'Gemini 5小时窗口', 'unit': 3, 'usedPercent': 18.4, 'resetAtMs': future_ms, 'disabled': False},
                    {'id': '3p-weekly', 'label': 'Claude/GPT 周额度', 'unit': 6, 'usedPercent': 95.6, 'resetAtMs': future_ms, 'disabled': False},
                ],
                'credits': [],
            },
            'kimi': {'usage': {'limit': '100', 'used': '45', 'resetTime': kimi_reset_iso}, 'limits': []},
            'zhipu': {'code': 200, 'data': {'level': 'max', 'limits': [{'type': 'TOKENS_LIMIT', 'unit': 6, 'percentage': 43, 'nextResetTime': future_ms}]}},
            'neurospark': {'totalSpend': 1.32, 'todaySpend': 0.0, 'totalCalls': 64, 'todayCalls': 0},
            'google_billing': {
                'available': False,
                'reason': 'waiting_first_export',
                'dataset': 'billing_export<img src=x onerror="window.__xss_gb=1">',
                'hint': '已连通 · 首份账单生成中（2~24h）',
            },
            'runpod': {'balance': 8.20, 'runningCount': 0, 'podCount': 0, 'pods': []},
            'tikhub': {'balance': 4.88, 'freeCredit': 0, 'active': True},
            'deepseek': {'is_available': False, 'balance_infos': [{'currency': 'CNY', 'total_balance': '0.00'}]},
        }
        errors = []
        async with quota_page(providers, quotas) as page:
            page.on('pageerror', lambda err: errors.append(str(err)))
            await page.locator('#pageTabs button[data-page="quota"]').click()
            await page.wait_for_function("document.querySelectorAll('#providerGrid .card').length === 9")
            await page.get_by_text('待首次出账', exact=False).wait_for()
            await page.locator('#pageBadgeQuota').filter(has_text='⚠️').wait_for()
            self.assertIn('⚠️', await page.locator('#pageBadgeQuota').inner_text())
            grid_text = await page.locator('#providerGrid').inner_text()
            self.assertIn('Google Gemini（付费 API）', grid_text)
            self.assertIn('待首次出账', grid_text)
            self.assertIn('首份账单生成中', grid_text)
            self.assertIsNone(await page.evaluate('window.__xss_gb'))

            # Verify bottom 4 cards share the exact same row (y coordinate) and width
            quarter_cards = page.locator('#providerGrid .card.card-quarter')
            self.assertEqual(await quarter_cards.count(), 4)
            boxes = [await quarter_cards.nth(i).bounding_box() for i in range(4)]
            self.assertTrue(all(boxes))
            for i in range(3):
                self.assertAlmostEqual(boxes[i]['y'], boxes[i + 1]['y'], delta=2.0)
                self.assertLess(boxes[i]['x'], boxes[i + 1]['x'])

            # Switch to populated BigQuery billing data (Nov 2026 bill breakdown) and verify all separated lines
            quotas['google_billing'] = {
                'available': True,
                'dataset': 'billing_export',
                'invoiceMonth': '2026-11',
                'currency': 'JPY',
                'apiGross': 138.6769,
                'apiCredits': 138.6769,
                'apiPromoCredits': 128.8207,
                'apiDiscountCredits': 9.8562,
                'apiNet': 0.0,
                'todayApiGross': 0.0,
                'billAdjustment': 727.0,
                'billTax': 73.0,
            }
            await page.evaluate("queueQuotaCheck(quotaCards.get('google_billing'))")
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('¥138.68')")
            paid_text = await page.locator('[data-provider-card="google_billing"]').inner_text()
            self.assertIn('Gemini API 使用费（JPY）', paid_text)
            self.assertIn('¥138.68', paid_text)
            self.assertIn('赠金与折扣抵扣', paid_text)
            self.assertIn('-¥138.68', paid_text)
            self.assertIn('促销赠金 ¥128.82 + 折扣 ¥9.86', paid_text)
            self.assertIn('API 净费用', paid_text)
            self.assertIn('¥0.00', paid_text)
            self.assertIn('账单调整（非 API）', paid_text)
            self.assertIn('¥727.00', paid_text)
            self.assertIn('税费', paid_text)
            self.assertIn('¥73.00', paid_text)
            self.assertIn('赠金与折扣全额抵扣', paid_text)
            self.assertNotIn('已扣预付', paid_text)

            # Positive API net cost never infers '已扣预付', displays today cost, and escapes invoiceMonth
            quotas['google_billing'] = {
                'available': True,
                'dataset': 'billing_export',
                'invoiceMonth': '2026-11<img src=x onerror="window.__xss_gb2=1">',
                'currency': 'JPY',
                'apiGross': 200.5,
                'apiCredits': 50.5,
                'apiPromoCredits': 40.5,
                'apiDiscountCredits': 10.0,
                'apiNet': 150.0,
                'todayApiGross': 12.3,
                'billAdjustment': 0.0,
                'billTax': 15.0,
            }
            await page.evaluate("queueQuotaCheck(quotaCards.get('google_billing'))")
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('¥200.50')")
            net_pos_text = await page.locator('[data-provider-card="google_billing"]').inner_text()
            self.assertIn('¥200.50', net_pos_text)
            self.assertIn('今日 ¥12.30', net_pos_text)
            self.assertIn('¥150.00', net_pos_text)
            self.assertIn('¥15.00', net_pos_text)
            self.assertIn('本月有 API 净费用', net_pos_text)
            self.assertNotIn('已扣预付', net_pos_text)
            self.assertIsNone(await page.evaluate('window.__xss_gb2'))
            self.assertEqual(errors, [])

    async def test_ten_card_layout_with_tencent_billing_balance_and_readonly_fallback(self):
        providers = [
            {'id': 'codex', 'label': 'Codex（ChatGPT订阅）', 'baseUrl': 'https://chatgpt.com', 'quotaType': 'codex_usage'},
            {'id': 'antigravity', 'label': 'Antigravity（Google AI 订阅）', 'baseUrl': 'https://antigravity.google', 'quotaType': 'antigravity_quota'},
            {'id': 'kimi', 'label': 'Kimi（Moonshot）', 'baseUrl': 'https://api.kimi.com', 'quotaType': 'kimi_coding_plan'},
            {'id': 'zhipu', 'label': '智谱 BigModel（国内）', 'baseUrl': 'https://open.bigmodel.cn', 'quotaType': 'zhipu_quota'},
            {'id': 'neurospark', 'label': 'NeuroSpark（Claude/GLM中转）', 'baseUrl': 'https://api.neuro-spark.ai', 'quotaType': 'neurospark_usage'},
            {'id': 'google_billing', 'label': 'Google Gemini（付费 API）', 'baseUrl': 'https://console.cloud.google.com/billing', 'quotaType': 'gcp_billing'},
            {'id': 'tencent_billing', 'label': '腾讯云（聚萤科技）', 'baseUrl': 'https://console.cloud.tencent.com/expense', 'quotaType': 'tencent_billing'},
            {'id': 'runpod', 'label': 'RunPod GPU云（数字人口播）', 'baseUrl': 'https://api.runpod.io', 'quotaType': 'runpod_gpu'},
            {'id': 'tikhub', 'label': 'TikHub（社媒数据采集）', 'baseUrl': 'https://api.tikhub.io', 'quotaType': 'tikhub_balance'},
            {'id': 'deepseek', 'label': 'DeepSeek', 'baseUrl': 'https://api.deepseek.com', 'quotaType': 'deepseek_balance'},
        ]
        future_ms = int(time.time() * 1000) + 100_000_000
        kimi_safe_iso = datetime.datetime.fromtimestamp(time.time() + 5 * 86400, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        quotas = {
            'codex': {'plan': 'prolite', 'allowed': True, 'primaryWindow': {'usedPercent': 19, 'limitWindowSeconds': 604800, 'resetAt': int(time.time()) + 300000}, 'secondaryWindow': None},
            'antigravity': {
                'available': True, 'updatedAt': int(time.time() * 1000), 'ageSec': 5,
                'buckets': [
                    {'id': 'gemini-5h', 'label': 'Gemini 5小时窗口', 'unit': 3, 'usedPercent': 18.4, 'resetAtMs': future_ms, 'disabled': False},
                    {'id': '3p-weekly', 'label': 'Claude/GPT 周额度', 'unit': 6, 'usedPercent': 5.0, 'resetAtMs': future_ms, 'disabled': False},
                ],
                'credits': [],
            },
            'kimi': {'usage': {'limit': '100', 'used': '10', 'resetTime': kimi_safe_iso}, 'limits': []},
            'zhipu': {'code': 200, 'data': {'level': 'max', 'limits': [{'type': 'TOKENS_LIMIT', 'unit': 6, 'percentage': 10, 'nextResetTime': future_ms}]}},
            'neurospark': {'totalSpend': 1.32, 'todaySpend': 0.0, 'totalCalls': 64, 'todayCalls': 0},
            'google_billing': {'available': False, 'reason': 'waiting_first_export', 'dataset': 'billing_export', 'hint': '已连通 · 首份账单生成中（2~24h）'},
            'tencent_billing': {
                'available': True,
                'month': '2026-11',
                'balanceAvailable': True,
                'balanceCny': 35.3,
                'freezeCny': 0.0,
                'oweCny': 0.0,
                'monthRealBill': 0.0,
                'monthCost': 12.98,
                'products': [{'name': '轻量应用服务器<img src=x onerror="window.__xss_tc=1">', 'cost': 7.05}],
            },
            'runpod': {'balance': 8.20, 'runningCount': 0, 'podCount': 0, 'pods': []},
            'tikhub': {'balance': 4.88, 'freeCredit': 0, 'active': True},
            'deepseek': {'is_available': False, 'balance_infos': [{'currency': 'CNY', 'total_balance': '0.00'}]},
        }
        errors = []
        async with quota_page(providers, quotas) as page:
            page.on('pageerror', lambda err: errors.append(str(err)))
            await page.locator('#pageTabs button[data-page="quota"]').click()
            await page.wait_for_function("document.querySelectorAll('#providerGrid .card').length === 10")
            await page.get_by_text('账户余额（CNY）', exact=True).wait_for()
            self.assertEqual(await page.locator('#pageBadgeQuota').inner_text(), '10')
            tc_text = await page.locator('[data-provider-card="tencent_billing"]').inner_text()
            self.assertIn('账户余额（CNY）', tc_text)
            self.assertIn('¥35.30', tc_text)
            self.assertIn('本月成本 ¥12.98', tc_text)
            self.assertIn('余额实时', tc_text)
            self.assertIsNone(await page.evaluate('window.__xss_tc'))

            ids = await page.locator('#providerGrid > .card').evaluate_all(
                '(cards) => cards.map(card => card.dataset.providerCard)')
            self.assertEqual(ids[2:7], ['google_billing', 'tencent_billing', 'zhipu', 'neurospark', 'kimi'])
            # Row 2: google_billing + tencent_billing as 2 half-width cards
            half_cards = page.locator('#providerGrid .card.card-half')
            self.assertEqual(await half_cards.count(), 2)
            hb0 = await half_cards.nth(0).bounding_box()
            hb1 = await half_cards.nth(1).bounding_box()
            self.assertAlmostEqual(hb0['y'], hb1['y'], delta=2.0)
            self.assertLess(hb0['x'], hb1['x'])

            # Row 4: runpod, tikhub, deepseek share bottom row
            all_cards = page.locator('#providerGrid .card')
            b_boxes = [await all_cards.nth(idx).bounding_box() for idx in (7, 8, 9)]
            self.assertAlmostEqual(b_boxes[0]['y'], b_boxes[1]['y'], delta=2.0)
            self.assertAlmostEqual(b_boxes[1]['y'], b_boxes[2]['y'], delta=2.0)

            # Fallback state without balance permission shows read-only bill summary cleanly
            quotas['tencent_billing']['balanceAvailable'] = False
            quotas['tencent_billing']['balanceCny'] = None
            await page.evaluate("queueQuotaCheck(quotaCards.get('tencent_billing'))")
            await page.wait_for_function("document.getElementById('providerGrid').innerText.includes('纯只读账单')")
            fb_text = await page.locator('[data-provider-card="tencent_billing"]').inner_text()
            self.assertIn('本月成本（CNY）', fb_text)
            self.assertIn('¥12.98', fb_text)
            self.assertEqual(errors, [])


    async def test_quota_cards_render_independently_and_retry_only_failed_provider(self):
        providers = [
            {'id': name, 'label': name, 'baseUrl': 'https://example.test', 'quotaType': 'tikhub_balance'}
            for name in ('slow', 'fast', 'third', 'fourth')
        ]
        release_slow = asyncio.Event()
        counts = Counter()
        active = peak = 0
        seen_queries = []

        async def handle_quota(route, pid, query):
            nonlocal active, peak
            counts[pid] += 1
            seen_queries.append((pid, query))
            active += 1
            peak = max(peak, active)
            try:
                if pid == 'slow':
                    await asyncio.wait_for(release_slow.wait(), timeout=10)
                await asyncio.sleep(0.05)
                if pid == 'fast' and counts[pid] == 2:
                    await route.fulfill(status=502, json={'error': '供应商暂不可用'})
                else:
                    await route.fulfill(json={'balance': counts[pid], 'quotaFetchedAt': time.time() * 1000})
            finally:
                active -= 1

        async with quota_page(providers, {}, quota_handler=handle_quota, use_clock=True) as page:
            await page.locator('[data-page="quota"]').click()
            fast = page.locator('[data-provider-card="fast"]')
            await fast.get_by_text('$1.00', exact=True).wait_for()
            self.assertIn('正在查询', await page.locator('[data-provider-card="slow"]').inner_text())
            release_slow.set()
            await page.locator('[data-provider-card="slow"]').get_by_text('$1.00', exact=True).wait_for()
            await page.locator('[data-provider-card="fourth"]').get_by_text('$1.00', exact=True).wait_for()
            self.assertEqual(peak, 3)

            await fast.get_by_role('button', name='刷新 fast').click()
            await fast.get_by_text('供应商暂不可用', exact=False).wait_for()
            self.assertIn('$1.00', await fast.inner_text())
            self.assertIn('上次数据', await fast.inner_text())
            self.assertIn(('fast', 'refresh=1'), seen_queries)

            await page.clock.fast_forward(31000)
            await fast.get_by_text('$3.00', exact=True).wait_for()
            self.assertEqual(counts, Counter({'fast': 3, 'slow': 1, 'third': 1, 'fourth': 1}))
            self.assertNotIn('上次数据', await fast.inner_text())

            await page.locator('[data-page="monitor"]').click()
            await page.locator('[data-page="quota"]').click()
            self.assertEqual(sum(counts.values()), 6)


if __name__ == '__main__':
    unittest.main()
