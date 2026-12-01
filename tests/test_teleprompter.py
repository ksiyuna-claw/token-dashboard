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
        frame = self.page.frame(url=ORIGIN + '/teleprompter/index.html')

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
