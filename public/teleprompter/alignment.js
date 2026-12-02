// Match a short suffix of a recognition result against the script near the reading position.
// Interim results rewrite earlier words. Re-score the whole suffix every time.
export function spokenText(text) {
  return text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
}

export function prepareScript(draft) {
  const cues = [];
  let text = '';
  for (const line of draft.replace(/\r\n?/g, '\n').split('\n')) {
    let chunk = '';
    const first = cues.length;
    function flush() {
      const label = chunk.trim();
      chunk = '';
      const normalized = spokenText(label);
      if (!normalized) return;
      const start = text.length;
      text += normalized;
      cues.push({ label, start, end: text.length, paragraph: first === cues.length });
    }
    for (const char of line) {
      chunk += char;
      if (/[。！？!?；;]/u.test(char) || (chunk.length >= 10 && /[，,：:\s]/u.test(char)) || chunk.length >= 28) flush();
    }
    flush();
  }
  return { text, cues };
}

export function alignSpeech(text, cursor, transcript, final = false) {
  const heard = spokenText(transcript).slice(-24);
  if (heard.length < 3) {
    // A short closing line such as “谢谢” can complete a take once the recognizer commits it.
    return final && heard && text.slice(cursor) === heard ? text.length : cursor;
  }
  const start = Math.max(0, cursor - 180);
  const near = text.slice(start, cursor + 320);
  let bestEnd = cursor;
  let bestScore = 0;
  for (const size of new Set([heard.length, Math.min(heard.length, 12), Math.min(heard.length, 6)])) {
    const suffix = heard.slice(-size);
    // Semi-global edit distance: a phrase may start anywhere in the local window.
    let row = new Uint16Array(near.length + 1);
    let next = new Uint16Array(near.length + 1);
    for (let i = 1; i <= size; i++) {
      next[0] = i;
      for (let j = 1; j <= near.length; j++) {
        const replace = row[j - 1] + Number(suffix[i - 1] !== near[j - 1]);
        next[j] = Math.min(replace, next[j - 1] + 1, row[j] + 1);
      }
      [row, next] = [next, row];
    }
    for (let j = 1; j <= near.length; j++) {
      if ((near[j - 1] !== suffix[size - 1] && (!final || size < 9)) || row[j] > Math.floor(size / 3)) continue;
      const end = start + j;
      const gap = Math.max(0, end - size - cursor);
      const evidence = size - 2.6 * row[j];
      if ((gap > 4 && evidence < 5) || (gap > 20 && evidence < 7) || (gap > 55 && evidence < 8)) continue;
      // Rewinding needs a committed phrase clearly behind the reader. A repeated
      // just-finished line or a shifting partial must not pull the text back.
      const behind = Math.max(0, cursor - end);
      if (behind && (!final || behind < 7 || evidence < 7)) continue;
      const distance = gap + behind;
      if (distance > 150 && evidence < 9) continue;
      const score = evidence - Math.log2(1 + distance) * .42;
      if (score > bestScore || (score === bestScore && Math.abs(end - cursor) < Math.abs(bestEnd - cursor))) {
        bestScore = score;
        bestEnd = end;
      }
    }
  }
  return bestEnd;
}
