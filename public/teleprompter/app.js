import { alignSpeech, prepareScript, spokenText } from './alignment.js?v=1';
import { SpeechSession } from './speech.js?v=1';

const $ = id => document.getElementById(id);
const editor = $('editor'), reader = $('reader'), viewport = $('viewport'), lines = $('lines');
const draft = $('draft'), status = $('status'), storageKey = 'dashboard.prompter.v1';
let saved = {};
try { saved = JSON.parse(localStorage.getItem(storageKey)) || {}; } catch (_) { /* private browsing */ }
function setting(value, fallback, min, max) {
  return Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : fallback;
}
let mode = saved.mode === 'timed' ? 'timed' : 'voice';
let speed = setting(saved.speed, 42, 8, 160);
let size = setting(saved.size, innerWidth < 550 ? 36 : 52, 24, 84);
let mirror = saved.mirror === true;
draft.value = typeof saved.draft === 'string' ? saved.draft : '';

let script = { text: '', cues: [] }, elements = [], current = 0, cursor = 0;
let state = 'paused', speech = null, tick = 0, lastFrame = 0, scrollPosition = 0;
let lastTranscript = '', completed = false, stored = true;

function updateDraftInfo() {
  const count = draft.value.trim().replace(/\s/gu, '').length;
  $('draft-info').textContent = count + ' 字' + (count ? (stored ? ' · 已保存在本机' : ' · 浏览器存储不可用') : '');
  $('start').disabled = !spokenText(draft.value);
}

function save() {
  try {
    localStorage.setItem(storageKey, JSON.stringify({ draft: draft.value, mode, speed, size, mirror }));
    stored = true;
  } catch (_) { stored = false; }
  updateDraftInfo();
}

function controls() {
  for (const radio of document.querySelectorAll('input[name=mode]')) radio.checked = radio.value === mode;
  $('read-mode').value = mode;
  $('start').textContent = mode === 'voice' ? '开始语音跟随' : '开始匀速滚动';
  $('setup-note').textContent = mode === 'voice'
    ? '普通话在本机识别，首次加载约 50 MB。声音不上传、不保存。'
    : '全程无需麦克风，阅读中也能调节速度。';
  $('setup-speed').hidden = $('read-speed').hidden = mode !== 'timed';
  for (const id of ['speed-edit', 'speed-read']) {
    $(id).value = speed;
    document.querySelector('output[for="' + id + '"]').value = speed + ' 像素/秒';
  }
  $('size').value = size;
  document.querySelector('output[for="size"]').value = String(size);
  lines.style.setProperty('--read-size', size + 'px');
  lines.classList.toggle('mirrored', mirror);
  $('mirror').setAttribute('aria-pressed', String(mirror));
  $('toggle').textContent = state === 'loading' ? '取消启动' : state === 'running' ? '暂停' : completed ? '从头开始' : '继续';
}

function hostReading(active) {
  if (parent !== window) parent.postMessage({ type: 'prompter-reading', active }, location.origin);
}

function mark(index) {
  if (!elements.length) return;
  // Only visit the cues whose state changed, even with long scripts and frequent ASR results.
  for (let i = Math.min(current, index); i <= Math.max(current, index); i++) {
    elements[i].classList.toggle('past', i < index);
    elements[i].classList.toggle('current', i === index);
    if (i === index) elements[i].setAttribute('aria-current', 'true');
    else elements[i].removeAttribute('aria-current');
  }
  current = index;
  $('position').textContent = (index + 1) + ' / ' + elements.length;
  $('previous').disabled = index === 0;
  $('next').disabled = index === elements.length - 1;
}

function anchor() { return Math.round(viewport.clientHeight * .30); }
function frameCue(smooth = false) {
  if (!elements.length) return;
  const el = elements[current];
  const y = viewport.scrollTop + el.getBoundingClientRect().top - viewport.getBoundingClientRect().top - anchor();
  viewport.scrollTo({ top: y, behavior: smooth && !matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'instant' });
  scrollPosition = viewport.scrollTop;
}

function layout() {
  if (reader.hidden) return;
  lines.style.paddingBlockStart = anchor() + 'px';
  lines.style.paddingBlockEnd = (viewport.clientHeight - anchor()) + 'px';
  frameCue();
}

function cueAt(test) {
  let low = 0, high = elements.length - 1;
  while (low < high) {
    const mid = (low + high) >>> 1;
    if (test(mid)) high = mid;
    else low = mid + 1;
  }
  return low;
}

function seek(index) {
  const target = Math.max(0, Math.min(elements.length - 1, index));
  if (!elements[target]) return;
  completed = false;
  cursor = script.cues[target].start;
  lastTranscript = '';
  speech?.reset();
  mark(target);
  frameCue();
  if (state === 'paused') status.textContent = '已定位，点继续从这里开始。';
  controls();
}

function pause(message = '已暂停。') {
  cancelAnimationFrame(tick);
  tick = 0;
  lastFrame = 0;
  speech?.close();
  speech = null;
  state = 'paused';
  status.textContent = message;
  controls();
}

function finish() {
  completed = true;
  pause('已到稿末。');
}

function onSpeech(value, final) {
  const heard = spokenText(value);
  if (heard === lastTranscript && !final) return;
  lastTranscript = final ? '' : heard;
  const next = alignSpeech(script.text, cursor, value, final);
  if (next > cursor) {
    cursor = next;
    const index = cueAt(i => script.cues[i].end > cursor);
    if (current !== index) { mark(index); frameCue(true); }
    status.textContent = '跟随中 · ' + value.replace(/\s+/g, '').slice(-22);
    if (cursor === script.text.length) finish();
  } else if (heard.length >= 4) {
    status.textContent = '保持当前位置 · 听到“' + value.replace(/\s+/g, '').slice(-20) + '”';
  }
}

function advance(time) {
  if (state !== 'running' || mode !== 'timed') return;
  if (lastFrame) scrollPosition += speed * Math.min((time - lastFrame) / 1000, .12);
  lastFrame = time;
  viewport.scrollTop = scrollPosition;
  if (scrollPosition >= viewport.scrollHeight - viewport.clientHeight) { finish(); return; }
  tick = requestAnimationFrame(advance);
}

function play() {
  if (completed) seek(0);
  if (mode === 'timed') {
    state = 'running';
    scrollPosition = viewport.scrollTop;
    lastFrame = 0;
    status.textContent = '匀速滚动中';
    tick = requestAnimationFrame(advance);
  } else {
    state = 'loading';
    lastTranscript = '';
    const session = new SpeechSession({
      onText: onSpeech,
      onStatus: message => { status.textContent = message; },
      onReady: () => {
        state = 'running';
        status.textContent = '正在听 · 请从高亮句开始讲';
        controls();
      },
      onError: message => pause(message),
    });
    speech = session;
    session.start();
  }
  controls();
}

function openReader() {
  script = prepareScript(draft.value);
  if (!script.cues.length) return;
  elements = script.cues.map((cue, index) => {
    const item = document.createElement('p');
    item.className = cue.paragraph ? 'cue paragraph' : 'cue';
    item.dataset.index = index;
    item.textContent = cue.label;
    return item;
  });
  lines.replaceChildren(...elements);
  current = cursor = 0;
  completed = false;
  editor.hidden = true;
  reader.hidden = false;
  hostReading(true);
  mark(0);
  layout();
  viewport.focus({ preventScroll: true });
  play();
}

function editDraft() {
  if (reader.hidden) return;
  pause();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  reader.hidden = true;
  editor.hidden = false;
  hostReading(false);
  $('start').focus({ preventScroll: true });
}

function setMode(next) {
  if (next === mode) return;
  pause('已切换模式。点继续从当前句开始。');
  mode = next;
  if (!reader.hidden) {
    cursor = script.cues[current].start;
    completed = false;
    frameCue();
  }
  controls();
  save();
}

draft.addEventListener('input', save);
document.querySelectorAll('[name=mode]').forEach(radio => radio.onchange = () => setMode(radio.value));
$('read-mode').onchange = event => setMode(event.target.value);
$('start').onclick = openReader;
$('edit').onclick = editDraft;
$('toggle').onclick = () => state === 'paused' ? play() : pause();
$('previous').onclick = () => seek(current - 1);
$('next').onclick = () => seek(current + 1);
lines.onclick = event => {
  const cue = event.target.closest('.cue');
  if (cue) seek(Number(cue.dataset.index));
};
viewport.addEventListener('scroll', () => {
  if (reader.hidden || mode !== 'timed' || !elements.length) return;
  const reference = viewport.getBoundingClientRect().top + anchor();
  const index = cueAt(i => elements[i].getBoundingClientRect().bottom > reference + 1);
  if (index !== current) mark(index);
  if (Math.abs(viewport.scrollTop - scrollPosition) > 2) scrollPosition = viewport.scrollTop;
}, { passive: true });
for (const id of ['speed-edit', 'speed-read']) {
  $(id).oninput = event => { speed = Number(event.target.value); controls(); save(); };
}
$('size').oninput = event => { size = Number(event.target.value); controls(); layout(); save(); };
$('mirror').onclick = () => { mirror = !mirror; controls(); save(); };
$('full').hidden = !document.fullscreenEnabled;
$('full').onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch (_) { status.textContent = '当前浏览器已使用占满窗口的阅读视图。'; }
};
document.addEventListener('fullscreenchange', () => {
  $('full').textContent = document.fullscreenElement ? '退出全屏' : '全屏';
  layout();
});
$('import').onclick = () => $('file').click();
$('file').onchange = async event => {
  const file = event.target.files[0];
  event.target.value = '';
  if (!file) return;
  try {
    const text = await file.text();
    if (draft.value.trim() && !confirm('用导入的文件替换当前口播稿？')) return;
    draft.value = text;
    save();
    $('edit-message').textContent = '';
  } catch (_) { $('edit-message').textContent = '读取失败，请把文件中的台词粘贴到口播稿。'; }
};
document.addEventListener('keydown', event => {
  if (reader.hidden || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === 'Escape' && !document.fullscreenElement) { editDraft(); return; }
  if (event.target.closest('button,input,select') || event.repeat) return;
  if (![' ', 'ArrowDown', 'ArrowUp'].includes(event.key)) return;
  event.preventDefault();
  if (event.key === ' ') $('toggle').click();
  else seek(current + (event.key === 'ArrowDown' ? 1 : -1));
});
window.addEventListener('message', event => {
  if (event.origin === location.origin && event.source === parent && event.data === 'prompter-leave') editDraft();
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden && !reader.hidden && state !== 'paused') pause('页面已切到后台。回到这里后点继续。');
});
window.addEventListener('pagehide', () => pause());
new ResizeObserver(layout).observe(viewport);
controls();
updateDraftInfo();
draft.readOnly = false;
