import { alignSpeech, prepareScript, spokenText } from './alignment.js?v=2';
import { SpeechSession } from './speech.js?v=2';

const $ = id => document.getElementById(id);
const editor = $('editor'), reader = $('reader'), viewport = $('viewport'), lines = $('lines');
const draft = $('draft'), status = $('status'), storageKey = 'dashboard.prompter.v1';
const retakeButton = $('retake-go');
function readSaved() {
  try { return JSON.parse(localStorage.getItem(storageKey)) || {}; } catch (_) { return {}; }
}
const saved = readSaved();
function setting(value, fallback, min, max) {
  return Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : fallback;
}
let mode = saved.mode === 'timed' ? 'timed' : 'voice';
let speed = setting(saved.speed, 42, 8, 160);
let followSpeed = setting(saved.followSpeed, 100, 50, 200);
let size = setting(saved.size, innerWidth < 550 ? 36 : 52, 24, 84);
let widthPercent = setting(saved.widthPercent, null, 30, 100);
let guidePercent = setting(saved.guidePercent, 30, 3, 97);
let guideVisible = saved.guideVisible !== false;
let mirror = saved.mirror === true;
draft.value = typeof saved.draft === 'string' ? saved.draft : '';
let retakeIndex = Number.isSafeInteger(saved.retakeIndex) && saved.retakeIndex >= 0 ? saved.retakeIndex : null;

let script = { text: '', cues: [] }, elements = [], current = 0, cursor = 0;
let state = 'paused', speech = null, tick = 0, lastFrame = 0, scrollPosition = 0;
let lastTranscript = '', completed = false, stored = true;
let followFrame = 0, followTarget = null;
let timedCueFraction = 0;
let layoutWidth = 0, layoutHeight = 0;

function updateDraftInfo() {
  const count = draft.value.trim().replace(/\s/gu, '').length;
  $('draft-info').textContent = count + ' 字' + (count ? (stored ? ' · 已保存在本机' : ' · 浏览器存储不可用') : '');
  $('start').disabled = !spokenText(draft.value);
}

function save(change = 'settings') {
  try {
    const next = { ...readSaved() };
    if (change === 'retake') {
      // A second tab may already be working on another script.
      if (next.draft !== draft.value) return;
      next.retakeIndex = retakeIndex;
    } else {
      if (change === 'draft') Object.assign(next, { draft: draft.value, retakeIndex });
      Object.assign(next, { mode, speed, followSpeed, size, widthPercent, guidePercent, guideVisible, mirror });
    }
    localStorage.setItem(storageKey, JSON.stringify(next));
    stored = true;
  } catch (_) { stored = false; }
  updateDraftInfo();
}

// Each range and its two buttons share the browser's step size and boundary handling.
function adjustment(containerId, inputId, change) {
  const host = $(containerId);
  host.append($('adjuster-template').content.cloneNode(true));
  const input = host.querySelector('input'), label = host.querySelector('label'), output = host.querySelector('output');
  const [minus, plus] = host.querySelectorAll('button');
  input.id = label.htmlFor = inputId;
  output.setAttribute('for', inputId);
  input.oninput = () => change(input.valueAsNumber);
  input.onchange = () => save();
  for (const button of [minus, plus]) {
    button.onclick = () => {
      input.stepUp(Number(button.dataset.step));
      change(input.valueAsNumber);
      save();
    };
  }
  return (title, min, max, step, value, display) => {
    label.textContent = title;
    input.min = min;
    input.max = max;
    input.step = step;
    input.value = value;
    input.setAttribute('aria-valuetext', display);
    output.value = display;
    minus.setAttribute('aria-label', '减小' + title);
    plus.setAttribute('aria-label', '增大' + title);
    minus.disabled = value <= min;
    plus.disabled = value >= max;
  };
}

function changeSpeed(value) {
  if (mode === 'timed') speed = value;
  else followSpeed = value;
  controls();
}
const editSpeed = adjustment('setup-speed', 'speed-edit', changeSpeed);
const readSpeed = adjustment('read-speed', 'speed-read', changeSpeed);
const readSize = adjustment('read-size', 'size', value => reflowText(() => { size = value; }));
const readWidth = adjustment('read-width', 'width', value => reflowText(() => { widthPercent = value; }));

function updateWidth() {
  // Preserve the original 900 px column until the reader explicitly chooses a width.
  const gutter = 2 * parseFloat(getComputedStyle(viewport).paddingLeft);
  const available = Math.max(1, (viewport.clientWidth || innerWidth) - gutter);
  const width = widthPercent ?? setting(Math.round(100 * (900 - gutter) / available), 100, 30, 100);
  lines.style.setProperty('--read-width', width + '%');
  readWidth('文字宽度', 30, 100, 1, width, width + '%');
}

function controls() {
  for (const radio of document.querySelectorAll('input[name=mode]')) radio.checked = radio.value === mode;
  $('read-mode').value = mode;
  $('start').textContent = mode === 'voice' ? '开始语音跟随' : '开始匀速滚动';
  $('setup-note').textContent = mode === 'voice'
    ? '普通话在本机识别，首次加载约 50 MB。声音不上传、不保存。'
    : '全程无需麦克风，阅读中也能调节速度。';
  for (const draw of [editSpeed, readSpeed]) {
    if (mode === 'timed') draw('滚动速度', 8, 160, 1, speed, speed + ' 像素/秒');
    else draw('换行速度', 50, 200, 5, followSpeed, (followSpeed / 100).toFixed(2) + '×');
  }
  readSize('字号', 24, 84, 1, size, size + ' px');
  updateWidth();
  lines.style.setProperty('--read-size', size + 'px');
  $('guide').hidden = !guideVisible;
  $('guide-toggle').textContent = guideVisible ? '关闭红线' : '开启红线';
  $('guide-toggle').setAttribute('aria-pressed', String(guideVisible));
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

function anchor() { return Math.round(viewport.clientHeight * guidePercent / 100); }
function referenceY() { return viewport.getBoundingClientRect().top + anchor(); }

function applyGuide() {
  const height = anchor();
  $('guide').style.top = height + 'px';
  $('guide').setAttribute('aria-valuenow', String(guidePercent));
  $('guide').setAttribute('aria-valuetext', '距阅读区顶部 ' + guidePercent + '%');
  // Equal and opposite padding changes move the text with the guide without changing scroll progress.
  lines.style.paddingBlockStart = height + 'px';
  lines.style.paddingBlockEnd = (viewport.clientHeight - height) + 'px';
}

function glyphTop(el, offset) {
  const node = el.firstChild;
  const range = document.createRange();
  range.setStart(node, offset);
  range.setEnd(node, offset + (node.data.codePointAt(offset) > 0xffff ? 2 : 1));
  return range.getBoundingClientRect().top;
}

function voiceOffset(cue) {
  let unread = cursor - cue.start, offset = 0, last = 0;
  for (const char of cue.label) {
    const length = spokenText(char).length;
    if (length) {
      if (unread < length) return offset;
      unread -= length;
      last = offset;
    }
    offset += char.length;
  }
  return last;
}

function cancelGlide() {
  cancelAnimationFrame(followFrame);
  followFrame = 0;
  followTarget = null;
}

function frameCue(smooth = false) {
  if (!elements.length) return;
  const el = elements[current];
  const offset = mode === 'voice' ? voiceOffset(script.cues[current]) : 0;
  const wrapped = offset ? glyphTop(el, offset) - glyphTop(el, 0) : 0;
  const start = viewport.scrollTop;
  const y = Math.max(0, Math.min(viewport.scrollHeight - viewport.clientHeight,
    Math.round(start + el.getBoundingClientRect().top + wrapped - referenceY())));
  if (smooth && followTarget === y) return;
  cancelGlide();
  if (!smooth || Math.abs(y - start) < 1 || matchMedia('(prefers-reduced-motion: reduce)').matches) {
    viewport.scrollTop = y;
    scrollPosition = viewport.scrollTop;
    return;
  }
  // A recognized change of row starts this finite movement. Silence never schedules a new destination.
  followTarget = y;
  const duration = Math.min(450, 150 + Math.abs(y - start) * .6);
  let previous = performance.now(), progress = 0;
  function glide(time) {
    progress = Math.min(1, progress + Math.max(0, time - previous) * followSpeed / (duration * 100));
    previous = time;
    viewport.scrollTop = y - (y - start) * (1 - progress) ** 2;
    if (progress < 1) followFrame = requestAnimationFrame(glide);
    else { followTarget = null; followFrame = 0; }
  }
  followFrame = requestAnimationFrame(glide);
}

function layout() {
  if (reader.hidden) return;
  layoutWidth = viewport.clientWidth;
  layoutHeight = viewport.clientHeight;
  applyGuide();
  updateWidth();
  if (mode === 'voice') {
    frameCue();
  } else if (elements[current]) {
    const rect = elements[current].getBoundingClientRect();
    viewport.scrollTop += rect.top + timedCueFraction * rect.height - referenceY();
    scrollPosition = viewport.scrollTop;
    syncTimedPosition();
  }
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

function syncTimedPosition() {
  if (reader.hidden || mode !== 'timed' || !elements.length) return;
  // A resize can deliver a scroll event before ResizeObserver restores the cue in the new layout.
  if (viewport.clientWidth !== layoutWidth || viewport.clientHeight !== layoutHeight) return;
  const reference = referenceY();
  const index = cueAt(i => elements[i].getBoundingClientRect().bottom > reference + 1);
  if (index !== current) mark(index);
  const box = elements[index].getBoundingClientRect();
  timedCueFraction = Math.max(0, Math.min(1, (reference - box.top) / box.height));
  if (Math.abs(viewport.scrollTop - scrollPosition) > 2) scrollPosition = viewport.scrollTop;
}

function reflowText(change) {
  // In timed mode remember the first character of the visual row at the guide.
  // A cue can wrap to many rows at large font sizes or in a narrow column.
  const timed = !reader.hidden && mode === 'timed' && elements.length;
  let el, offset = 0, fraction = 0;
  if (timed) {
    const reference = referenceY();
    el = elements[cueAt(i => elements[i].getBoundingClientRect().bottom > reference + 1)];
    let top = glyphTop(el, 0), index = 0;
    for (const char of el.textContent) {
      const y = glyphTop(el, index);
      if (y > reference && y > top + 1) break;
      if (y > top + 1) { top = y; offset = index; }
      index += char.length;
    }
    fraction = (reference - top) / parseFloat(getComputedStyle(el).lineHeight);
  }
  change();
  controls();
  if (timed) {
    viewport.scrollTop += glyphTop(el, offset) + fraction * parseFloat(getComputedStyle(el).lineHeight) - referenceY();
    scrollPosition = viewport.scrollTop;
    syncTimedPosition();
  } else if (!reader.hidden) frameCue();
}

function seek(index) {
  const target = Math.max(0, Math.min(elements.length - 1, index));
  if (!elements[target]) return;
  completed = false;
  cursor = script.cues[target].start;
  timedCueFraction = 0;
  lastFrame = 0;
  lastTranscript = '';
  speech?.reset();
  mark(target);
  frameCue();
  if (state === 'paused') status.textContent = '已定位，点继续从这里开始。';
  controls();
}

function setRetakePoint(index) {
  elements[retakeIndex]?.classList.remove('retake');
  retakeIndex = index;
  elements[index]?.classList.add('retake');
  if (retakeButton) {
    retakeButton.disabled = index === null;
    $('retake-label').textContent = index === null ? '回到重拍点' : '回到第 ' + (index + 1) + ' 句';
  }
}

function markForRetake() {
  syncTimedPosition();
  setRetakePoint(current);
  save('retake');
}

function returnToRetake() {
  if (retakeIndex === null) return;
  const wasFinished = completed;
  seek(retakeIndex);
  if (wasFinished) play();
  else if (state === 'running' && mode === 'voice') status.textContent = '正在听 · 从重拍点开始讲';
}

function pause(message = '已暂停。') {
  cancelGlide();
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
  if (next !== cursor) {
    cursor = next;
    const index = cueAt(i => script.cues[i].end > cursor);
    if (current !== index) mark(index);
    frameCue(cursor < script.text.length);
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
  if (reader.hidden || state !== 'paused') return;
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
  if (!reader.hidden) return;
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
  setRetakePoint(elements[retakeIndex] ? retakeIndex : null);
  current = cursor = timedCueFraction = 0;
  completed = false;
  editor.hidden = true;
  reader.hidden = false;
  hostReading(true);
  mark(0);
  viewport.scrollTop = 0;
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
    timedCueFraction = 0;
    completed = false;
    frameCue();
  }
  controls();
  save();
}

function saveChangedDraft() {
  if (retakeIndex !== null) setRetakePoint(null);
  save('draft');
}

draft.addEventListener('input', saveChangedDraft);
document.querySelectorAll('[name=mode]').forEach(radio => radio.onchange = () => setMode(radio.value));
$('read-mode').onchange = event => setMode(event.target.value);
$('start').onclick = openReader;
$('edit').onclick = editDraft;
$('toggle').onclick = () => state === 'paused' ? play() : pause();
$('previous').onclick = () => seek(current - 1);
$('next').onclick = () => seek(current + 1);
$('retake-set')?.addEventListener('click', markForRetake);
retakeButton?.addEventListener('click', returnToRetake);
lines.onclick = event => {
  const cue = event.target.closest('.cue');
  if (cue) seek(Number(cue.dataset.index));
};
viewport.addEventListener('scroll', syncTimedPosition, { passive: true });
$('guide-toggle').onclick = () => { guideVisible = !guideVisible; controls(); save(); };
const guide = $('guide');
function moveGuide(percent) {
  guidePercent = setting(Math.round(percent * 10) / 10, 30, 3, 97);
  applyGuide();
}
let guideDrag = null;
guide.onpointerdown = event => {
  if (guideDrag || event.button !== 0 || !event.isPrimary) return;
  const origin = viewport.getBoundingClientRect().top;
  guideDrag = { id: event.pointerId, offset: event.clientY - origin - anchor() };
  guide.setPointerCapture(event.pointerId);
  guide.focus({ preventScroll: true });
  event.preventDefault();
};
guide.onpointermove = event => {
  if (guideDrag?.id !== event.pointerId) return;
  const position = event.clientY - viewport.getBoundingClientRect().top - guideDrag.offset;
  moveGuide(100 * position / Math.max(1, viewport.clientHeight));
};
guide.onlostpointercapture = () => {
  guideDrag = null;
  save();
};
guide.onkeydown = event => {
  const positions = { ArrowUp: guidePercent - 1, ArrowDown: guidePercent + 1, Home: 3, End: 97 };
  if (!(event.key in positions)) return;
  event.preventDefault();
  event.stopPropagation();
  moveGuide(positions[event.key]);
  save();
};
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
    const text = (await file.text()).replace(/\r\n?/g, '\n');
    if (draft.value.trim() && !confirm('用导入的文件替换当前口播稿？')) return;
    if (draft.value !== text) {
      draft.value = text;
      saveChangedDraft();
    }
    $('edit-message').textContent = '';
  } catch (_) { $('edit-message').textContent = '读取失败，请把文件中的台词粘贴到口播稿。'; }
};
document.addEventListener('keydown', event => {
  if (reader.hidden || event.ctrlKey || event.metaKey || event.altKey || event.isComposing || event.repeat) return;
  if (event.key === 'Escape' && !document.fullscreenElement) { editDraft(); return; }
  if (event.target.closest('select,textarea,[contenteditable="true"],input:not([type=range])')) return;
  const key = event.key.toLowerCase();
  if (key === 'm' || key === 'r') {
    event.preventDefault();
    if (key === 'm') markForRetake();
    else returnToRetake();
    return;
  }
  if (event.target.closest('button,input')) return;
  if (![' ', 'ArrowDown', 'ArrowUp'].includes(event.key)) return;
  event.preventDefault();
  if (event.key === ' ') $('toggle').click();
  else seek(current + (event.key === 'ArrowDown' ? 1 : -1));
});
function applyExternalDraft(text, title = '', updatedAt = '') {
  if (typeof text !== 'string' || !text.trim()) return;
  if (!reader.hidden) editDraft();
  const normalized = text.replace(/\r\n?/g, '\n');
  draft.value = normalized;
  if (retakeIndex !== null) setRetakePoint(null);
  try {
    const next = { ...readSaved(), draft: normalized, retakeIndex: null, mode, speed, followSpeed, size, widthPercent, guidePercent, guideVisible, mirror };
    if (updatedAt) {
      next.syncedAt = updatedAt;
      next.syncedDraft = normalized;
    }
    localStorage.setItem(storageKey, JSON.stringify(next));
    stored = true;
  } catch (_) { stored = false; }
  updateDraftInfo();
  $('edit-message').textContent = title ? `已载入审核台稿件：${title}` : '已从审核台载入最新台本。';
}

async function syncFromReviewServer() {
  try {
    const resp = await fetch('/review/teleprompter', { cache: 'no-store' });
    if (!resp.ok || resp.redirected) return;
    const data = await resp.json();
    if (!data || typeof data.text !== 'string' || !data.text.trim()) return;
    const latest = readSaved();
    const serverTime = String(data.updated_at || '');
    const serverText = data.text.replace(/\r\n?/g, '\n');
    if (serverTime && latest.syncedAt === serverTime && draft.value === serverText) return;
    const isUnmodified = !draft.value.trim() || (typeof latest.syncedDraft === 'string' && draft.value === latest.syncedDraft);
    if (isUnmodified) {
      applyExternalDraft(serverText, data.title || '', serverTime);
    } else if (draft.value !== serverText) {
      const msg = $('edit-message');
      msg.textContent = `审核台有新定稿${data.title ? '（' + data.title + '）' : ''}：`;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = '载入新稿';
      btn.style.marginLeft = '8px';
      btn.onclick = () => {
        if (confirm('用审核台最新定稿替换当前口播稿？')) applyExternalDraft(serverText, data.title || '', serverTime);
      };
      msg.append(btn);
    }
  } catch (_) {}
}

window.addEventListener('message', event => {
  if (event.origin !== location.origin || event.source !== parent) return;
  if (event.data === 'prompter-leave') {
    editDraft();
  } else if (event.data && event.data.type === 'prompter-load-draft') {
    applyExternalDraft(event.data.draft, event.data.title || '', event.data.updatedAt || '');
  }
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden && !reader.hidden && state !== 'paused') pause('页面已切到后台。回到这里后点继续。');
});
window.addEventListener('pagehide', () => pause());
new ResizeObserver(layout).observe(viewport);
controls();
updateDraftInfo();
draft.readOnly = false;
syncFromReviewServer();
