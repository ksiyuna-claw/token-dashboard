from pathlib import Path
from urllib.parse import urlsplit
import unittest

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'http://localhost:18888'
ASSETS = ROOT / 'public/teleprompter'
# Keep UI regression tests offline, with the same partial/final events as Vosk.
STUB_ENGINE = """
window.Vosk = { Model: class {
  constructor() {
    this.ready = false; this.worker = {terminate() {}};
    this.KaldiRecognizer = class {
      constructor() { this.events = {}; window.testRecognizer = this; }
      on(name, fn) { this.events[name] = fn; }
      acceptWaveformFloat() {}
      remove() {}
    };
  }
  on(name, fn) {
    if (name === 'load') setTimeout(() => { this.ready = true; fn({result:true}); }, 5);
  }
  terminate() { this.ready = false; }
} };
"""


class TeleprompterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = sync_playwright().start()
        cls.browser = cls.runtime.chromium.launch(channel='chrome', args=[
            '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
        ])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.runtime.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 390, 'height': 844}, permissions=['microphone'])
        self.addCleanup(self.context.close)
        self.requests = []
        self.errors = []

        def serve(route):
            path = urlsplit(route.request.url).path
            self.requests.append(path)
            if path == '/':
                route.fulfill(path=ROOT / 'templates/token_dashboard.html', content_type='text/html; charset=utf-8')
            elif path.endswith('/assets/vosk-0.0.8.js'):
                route.fulfill(body=STUB_ENGINE, content_type='text/javascript')
            elif path.startswith('/teleprompter/'):
                route.fulfill(path=ASSETS / path.removeprefix('/teleprompter/'))
            elif path == '/providers':
                route.fulfill(json=[])
            else:
                route.fulfill(json={})

        self.context.route('**/*', serve)
        self.context.add_init_script("""
          const open = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
          window.micOpens = 0;
          navigator.mediaDevices.getUserMedia = async opts => {
            window.micOpens++;
            const stream = await open(opts);
            window.testTrack = stream.getAudioTracks()[0];
            return stream;
          };
        """)
        self.page = self.context.new_page()
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.goto(ORIGIN + '/#teleprompter', wait_until='domcontentloaded')
        self.ui = self.page.frame_locator('#prompter-frame')

    def test_timed_speed_pause_resume_end_and_draft(self):
        draft = '\n'.join('第%d句今天准备拍一条口播视频。' % i for i in range(12))
        self.ui.locator('#draft').fill(draft)
        self.ui.locator('input[value=timed]').check()
        self.ui.locator('#speed-edit').fill('20')
        self.ui.locator('#start').click()
        viewport = self.ui.locator('#viewport')
        self.page.locator('#page-teleprompter.reading').wait_for()
        rate = """async el => {
            const top = el.scrollTop, time = performance.now();
            await new Promise(done => setTimeout(done, 600));
            return 1000 * (el.scrollTop - top) / (performance.now() - time);
        }"""
        slow = viewport.evaluate(rate)
        self.assertTrue(12 < slow < 28, slow)
        self.ui.locator('#speed-read').fill('100')
        fast = viewport.evaluate(rate)
        self.assertTrue(75 < fast < 120, fast)
        self.ui.locator('#toggle').click()
        held = viewport.evaluate('e => e.scrollTop')
        self.page.wait_for_timeout(300)
        self.assertEqual(viewport.evaluate('e => e.scrollTop'), held)
        self.ui.locator('.cue').last.click()
        self.ui.locator('#toggle').click()
        self.ui.get_by_text('已到稿末。', exact=True).wait_for(timeout=6000)
        self.assertEqual(viewport.evaluate('() => window.micOpens'), 0)
        self.assertFalse(any('/assets/' in path for path in self.requests))
        self.assertEqual(viewport.evaluate('() => document.documentElement.scrollWidth - innerWidth'), 0)
        self.ui.locator('#edit').click()
        self.page.reload(wait_until='domcontentloaded')
        self.ui.locator('#draft:not([readonly])').wait_for()
        self.assertEqual(self.ui.locator('#draft').input_value(), draft)
        self.assertEqual(self.ui.locator('#speed-edit').input_value(), '100')
        self.assertTrue(self.ui.locator('input[value=timed]').is_checked())
        self.assertEqual(self.errors, [])

    def test_follow_ignores_silence_repeats_and_detours_and_stops_microphone(self):
        phrases = ['今天我们讲讲如何面对镜头', '先举一个生活中的例子', '把这件事讲清楚就够了', '今天收工']
        self.ui.locator('#draft').fill('\n'.join(phrases))
        self.ui.locator('#start').click()
        self.ui.get_by_text('正在听 · 请从高亮句开始讲', exact=True).wait_for()
        frame = self.page.frame(url=lambda url: urlsplit(url).path == '/teleprompter/index.html')

        def hear(words, final=False):
            frame.evaluate("""([words, final]) => final
              ? testRecognizer.events.result({result: {text: words}})
              : testRecognizer.events.partialresult({result: {partial: words}})""", [words, final])

        cue = self.ui.locator('.cue.current')
        self.assertEqual(cue.inner_text(), phrases[0])
        hear(phrases[0], True)
        self.assertEqual(cue.inner_text(), phrases[1])
        hear(phrases[0], True)
        hear('等一下我先去把窗户关上', True)
        self.page.wait_for_timeout(220)
        self.assertEqual(cue.inner_text(), phrases[1])
        hear('刚才讲到哪了先举一个生活中的例子')
        self.assertEqual(cue.inner_text(), phrases[2])
        self.ui.locator('#previous').click()
        self.assertEqual(cue.inner_text(), phrases[1])
        self.ui.locator('#read-mode').select_option('timed')
        self.assertEqual(frame.evaluate('testTrack.readyState'), 'ended')
        self.ui.locator('#read-mode').select_option('voice')
        self.ui.locator('#toggle').click()
        self.ui.get_by_text('正在听 · 请从高亮句开始讲', exact=True).wait_for()
        self.page.evaluate("location.hash='#review'")
        frame.wait_for_function("testTrack.readyState === 'ended'")
        self.assertEqual(self.page.locator('#page-teleprompter.reading').count(), 0)
        self.assertEqual(self.errors, [])

    def test_drag_guide_precision_controls_reflow_and_restore(self):
        draft = '\n'.join('第%d句我们先看看这个比较长的例子可以怎么讲给大家听。' % i for i in range(15))
        self.ui.locator('#draft').fill(draft)
        self.ui.locator('input[value=timed]').check()
        self.ui.get_by_role('button', name='减小滚动速度').click()
        self.assertEqual(self.ui.locator('#speed-edit').input_value(), '41')
        self.ui.locator('#start').click()
        self.ui.locator('#toggle').click()
        self.ui.locator('#next').click()
        guide = self.ui.locator('#guide')
        view = self.ui.locator('#viewport')
        self.page.locator('#page-teleprompter.reading').wait_for()
        bounds, line = view.bounding_box(), guide.bounding_box()
        x, y = line['x'] + 10, line['y'] + line['height'] / 2
        initial = view.evaluate('e => e.scrollTop')
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x, bounds['y'] + bounds['height'] * .6, steps=8)
        self.page.mouse.up()
        self.assertAlmostEqual(float(guide.get_attribute('aria-valuenow')), 60, delta=.5)
        self.assertAlmostEqual(view.evaluate('e => e.scrollTop'), initial, delta=1)
        # A touch drag on the full line also works away from the little handle.
        cdp = self.context.new_cdp_session(self.page)
        cdp.send('Emulation.setTouchEmulationEnabled', {'enabled': True})
        line = guide.bounding_box()
        for kind, height in [('touchStart', line['y'] + line['height'] / 2),
                             ('touchMove', bounds['y'] + bounds['height'] * .4)]:
            cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x + 120, 'y': height}]})
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        self.assertAlmostEqual(float(guide.get_attribute('aria-valuenow')), 40, delta=.6)
        guide.press('ArrowDown')
        height = float(guide.get_attribute('aria-valuenow'))
        self.assertAlmostEqual(height, 41, delta=.6)
        self.assertTrue(self.ui.locator('.cue.current').inner_text().startswith('第1句'))
        self.ui.get_by_role('button', name='关闭红线').click()
        self.assertTrue(guide.is_hidden())
        self.ui.get_by_role('button', name='增大滚动速度').click()
        self.ui.get_by_role('button', name='增大字号').click()
        self.ui.locator('#width').fill('60')
        self.ui.get_by_role('button', name='减小文字宽度').click()
        self.assertEqual(self.ui.locator('#size').input_value(), '37')
        self.assertEqual(self.ui.locator('#width').input_value(), '59')
        self.assertEqual(self.ui.locator('#speed-read').input_value(), '42')

        # Put a middle row of a wrapped cue at the guide, then widen the column.
        frame = self.page.frame(url=lambda url: urlsplit(url).path == '/teleprompter/index.html')
        offset = frame.evaluate("""() => {
            const el = document.querySelector('.cue.current'), node = el.firstChild;
            const where = i => { const r = new Range(); r.setStart(node,i); r.setEnd(node,i+1); return r.getBoundingClientRect().top; };
            let i = 1; while (i < node.length && where(i) === where(0)) i++;
            const v = document.querySelector('#viewport');
            const y = v.getBoundingClientRect().top + parseFloat(document.querySelector('#guide').style.top);
            v.scrollTop += where(i) + 3 - y;
            return i;
        }""")
        self.ui.locator('#width').fill('85')
        distance = frame.evaluate("""i => {
            const node = document.querySelector('.cue.current').firstChild, r = new Range();
            r.setStart(node,i); r.setEnd(node,i+1);
            return document.querySelector('#viewport').getBoundingClientRect().top +
                parseFloat(document.querySelector('#guide').style.top) - r.getBoundingClientRect().top;
        }""", offset)
        self.assertAlmostEqual(distance, 3, delta=2)
        self.page.reload(wait_until='domcontentloaded')
        self.ui.locator('#start').click()
        self.assertTrue(guide.is_hidden())
        self.assertEqual(self.ui.locator('#width').input_value(), '85')
        self.assertEqual(self.ui.locator('#size').input_value(), '37')
        self.ui.get_by_role('button', name='开启红线').click()
        self.assertEqual(float(guide.get_attribute('aria-valuenow')), height)
        guide.press('Home')
        guide.press('ArrowUp')
        self.assertEqual(guide.get_attribute('aria-valuenow'), '3')
        guide.press('End')
        guide.press('ArrowDown')
        self.assertEqual(guide.get_attribute('aria-valuenow'), '97')
        self.assertEqual(self.errors, [])

    def test_rotating_a_paused_reader_keeps_the_same_cue_at_the_guide(self):
        draft = '\n'.join('第%d句今天再来讲一个真实发生的事情。' % i for i in range(1, 15))
        self.ui.locator('#draft').fill(draft)
        self.ui.locator('input[value=timed]').check()
        self.ui.locator('#start').click()
        self.ui.locator('#toggle').click()
        for _ in range(4):
            self.ui.locator('#next').click()
        frame = self.page.frame(url=lambda url: urlsplit(url).path == '/teleprompter/index.html')
        for width, height in [(844, 390), (1280, 720), (320, 568), (390, 844)]:
            self.page.set_viewport_size({'width': width, 'height': height})
            frame.wait_for_function('([w,h]) => innerWidth === w && innerHeight === h', arg=[width, height])
            frame.evaluate('new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))')
            cue = self.ui.locator('.cue.current')
            self.assertEqual(cue.get_attribute('data-index'), '4')
            distance = cue.evaluate("""el => {
                const guide = document.querySelector('#guide').getBoundingClientRect();
                return el.getBoundingClientRect().top - (guide.top + guide.height / 2);
            }""")
            self.assertAlmostEqual(distance, 0, delta=2)
        self.assertEqual(self.errors, [])

    def test_existing_draft_and_display_settings_survive_upgrade(self):
        self.page.evaluate("""() => localStorage.setItem('dashboard.prompter.v1', JSON.stringify({
            draft: '昨天保存的口播稿。', mode: 'timed', speed: 68, size: 44, mirror: true
        }))""")
        self.page.reload(wait_until='domcontentloaded')
        self.ui.locator('#draft:not([readonly])').wait_for()
        self.assertEqual(self.ui.locator('#draft').input_value(), '昨天保存的口播稿。')
        self.assertEqual(self.ui.locator('#speed-edit').input_value(), '68')
        self.ui.locator('#start').click()
        self.assertEqual(self.ui.locator('#size').input_value(), '44')
        self.assertEqual(self.ui.locator('#mirror').get_attribute('aria-pressed'), 'true')
        self.assertTrue(self.ui.locator('#guide').is_visible())

    def test_voice_transition_speed_controls_only_recognized_movement(self):
        phrases = ['我们今天来讲一个具体的事情', '镜头前有时候会忘词', '这时就可以接着再讲', '最后收工']
        self.ui.locator('#draft').fill('\n'.join(phrases))
        self.ui.get_by_role('button', name='增大换行速度').click()
        self.assertEqual(self.ui.locator('output[for=speed-edit]').inner_text(), '1.05×')
        self.ui.locator('#start').click()
        self.ui.get_by_text('正在听 · 请从高亮句开始讲', exact=True).wait_for()
        frame = self.page.frame(url=lambda url: urlsplit(url).path == '/teleprompter/index.html')
        durations = []
        for speed in [50, 200]:
            self.ui.locator('#speed-read').fill(str(speed))
            durations.append(frame.evaluate("""words => {
                const el = document.querySelector('#viewport'), start = performance.now();
                testRecognizer.events.result({result:{text:words}});
                const cue = document.querySelector('.cue.current');
                const goal = Math.round(el.scrollTop + cue.getBoundingClientRect().top - el.getBoundingClientRect().top -
                    parseFloat(document.querySelector('#guide').style.top));
                return new Promise(resolve => {
                    function sample(time) {
                        if (Math.abs(el.scrollTop-goal) < 1 || time-start > 2000) resolve(time-start);
                        else requestAnimationFrame(sample);
                    }
                    requestAnimationFrame(sample);
                });
            }""", phrases[0]))
            self.ui.locator('#previous').click()
        self.assertLess(durations[0], 2000)
        self.assertGreater(durations[0], durations[1] * 2)
        before = self.ui.locator('#viewport').evaluate('el => el.scrollTop')
        self.page.wait_for_timeout(250)
        self.assertEqual(self.ui.locator('#viewport').evaluate('el => el.scrollTop'), before)
        self.ui.locator('#read-mode').select_option('timed')
        self.assertEqual(self.ui.locator('#speed-read').input_value(), '42')
        self.ui.locator('#read-mode').select_option('voice')
        self.assertEqual(self.ui.locator('#speed-read').input_value(), '200')
        self.assertTrue(self.ui.get_by_role('button', name='增大换行速度').is_disabled())
        self.assertEqual(self.errors, [])
