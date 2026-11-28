// Build plan — n8n Code node.
// Reads the Whisper transcript (words.json) and the solution script
// (script.json), keys each solution line to the exact moment the teacher
// says it, and writes plan.json for the render engine.
// Runs with NODE_FUNCTION_ALLOW_BUILTIN=fs (self-hosted n8n).
//
// How the timing is found (the "thinking" step):
//   1. The question is read first in every narration, so match the
//      question's own words against the transcript and start the cursor
//      where the question ends — solution lines never match the question.
//   2. Each line's START is the densest window for its first tokens
//      (fewest filler words between them), not the first occurrence.
//   3. Each line's END is its last matched token, capped at the next
//      line's start and at 12s after its start — lines can't swallow the
//      next line's words, because consecutive lines share the same tokens.

const fs = require('fs');
const JOB = '/tmp/annotate-job';

const words = JSON.parse(fs.readFileSync(JOB + '/words.json', 'utf8')).words;
const script = JSON.parse(fs.readFileSync(JOB + '/script.json', 'utf8'));

// ---------- notation parsing (same rules as the browser tool) ----------
// "x^2" -> sup, "x_2" -> sub. Segments split on " = ", separator kept at the
// start of the following segment.
function parseItems(text) {
  const items = [];
  let buf = '';
  const flush = () => { if (buf) { items.push(['t', buf]); buf = ''; } };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '^' || c === '_') {
      flush();
      const kind = c === '^' ? 'sup' : 'sub';
      let tok = '';
      if (text[i + 1] === '{') {
        const e = text.indexOf('}', i + 2);
        tok = text.slice(i + 2, e); i = e;
      } else { tok = text[i + 1] || ''; i = i + 1; }
      items.push([kind, tok]);
    } else buf += c;
  }
  flush();
  return items;
}
const plain = (items) => items.map((it) => it[1]).join('');

function splitSegments(text) {
  const parts = text.split(' = ');
  const segs = [parts[0]];
  for (let i = 1; i < parts.length; i++) segs.push(' = ' + parts[i]);
  return segs.map((s) => ({ items: parseItems(s) }));
}

// ---------- transcript matching ----------
const WORD_NUM = { zero: '0', one: '1', two: '2', three: '3', four: '4',
  five: '5', six: '6', seven: '7', eight: '8', nine: '9', ten: '10',
  square: '2', squared: '2', cube: '3', cubed: '3' };
function norm(w) {
  w = (w || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  return WORD_NUM[w] || w;
}
// content tokens of a text: the numbers / letters that are actually said
function contentTokens(text) {
  const toks = [];
  for (const raw of text.replace(/\^/g, ' ').replace(/_/g, ' ').split(/[^A-Za-z0-9]+/)) {
    const t = norm(raw);
    if (t && t !== 'answer' && t !== 'option') toks.push(t);
  }
  return toks;
}
const normWords = words.map((w) => norm(w.word));

// 1. where does the question end? Match the question's tokens in order.
function matchTokens(tokens, fromIdx) {
  let idx = fromIdx;
  let first = null, last = null;
  for (const tok of tokens) {
    let found = -1;
    for (let i = idx; i < normWords.length; i++) {
      if (normWords[i] === tok) { found = i; break; }
    }
    if (found < 0) break;
    if (first === null) first = found;
    last = found;
    idx = found + 1;
  }
  return { first, last };
}
const qToks = contentTokens(script.question + ' ' + (script.options || []).join(' '));
const qMatch = matchTokens(qToks, 0);
let cursor = 0;
if (qMatch.last !== null) cursor = qMatch.last + 1;

// 2. each line's START: densest window for its first 3 tokens.
function findStart(tokens, fromIdx) {
  const head = tokens.slice(0, 3);
  let best = null;
  for (let i = fromIdx; i < normWords.length; i++) {
    if (normWords[i] !== head[0]) continue;
    // walk the head tokens forward from i
    let idx = i, last = i, matched = 1;
    for (let k = 1; k < head.length; k++) {
      let found = -1;
      for (let j = idx + 1; j < normWords.length; j++) {
        if (normWords[j] === head[k]) { found = j; break; }
      }
      if (found < 0) break;
      matched++;
      last = found;
      idx = found;
    }
    const fillers = (last - i + 1) - matched;
    const score = matched * 2 - fillers * 0.5 - (words[last].start - words[i].start) * 0.1;
    if (!best || score > best.score) best = { idx: i, score };
  }
  return best ? best.idx : -1;
}

const RED = [193, 39, 45, 255];
const starts = [];
let scan = cursor;
script.lines.forEach((ln) => {
  const toks = contentTokens(ln.text);
  const s = findStart(toks, scan);
  starts.push(s < 0 ? null : s);
  if (s >= 0) scan = s + 1;
});

// 3. each line's END: last token matched within 12s of its start and
//    before the next line's start.
const lines = [];
script.lines.forEach((ln, li) => {
  const isAnswerLine = ln.text.indexOf('Answer:') === 0;
  const isResultLine = li === script.lines.length - 2;
  let segs = splitSegments(ln.text);
  if (isResultLine) {
    const last = segs[segs.length - 1];
    const lastText = plain(last.items);
    const m = lastText.match(/^(.*?)([0-9]+)\s*$/);
    if (m && m[1]) {
      segs[segs.length - 1] = { items: parseItems(m[1]) };
      segs.push({ items: parseItems(m[2]), color: RED });
    }
  }
  if (isAnswerLine) {
    const m = ln.text.match(/^(.*?Option\s+)(\([A-D]\))\s*$/);
    if (m) {
      segs = [
        { items: parseItems(m[1]) },
        { items: parseItems(m[2]), name: script.answer.replace(/[()]/g, '') },
      ];
    }
  }
  const toks = contentTokens(ln.text);
  let startT, endT;
  const sIdx = starts[li];
  const nextStartT = (li + 1 < starts.length && starts[li + 1] !== null)
    ? words[starts[li + 1]].start : Infinity;
  if (sIdx === null) {
    startT = (lines.length ? lines[lines.length - 1].keys.slice(-1)[0][0] : 0) + 0.5;
    endT = startT + 2.0;
  } else {
    startT = words[sIdx].start;
    const limit = Math.min(startT + 12, nextStartT);
    let idx = sIdx, lastT = startT;
    for (const tok of toks) {
      let found = -1;
      for (let j = idx; j < normWords.length; j++) {
        if (words[j].start > limit) break;
        if (normWords[j] === tok) { found = j; break; }
      }
      if (found < 0) break;
      lastT = words[found].end;
      idx = found + 1;
    }
    endT = Math.max(lastT, startT + 0.8);
  }
  const totalChars = segs.reduce((a, s) => a + plain(s.items).length, 0) || 1;
  const keys = [[+startT.toFixed(2), 0]];
  let acc = 0;
  for (let i = 0; i < segs.length - 1; i++) {
    acc += plain(segs[i].items).length;
    keys.push([+(startT + (endT - startT) * acc / totalChars).toFixed(2), i + 1]);
  }
  keys.push([+endT.toFixed(2), segs.length]);
  lines.push({
    name: 'S' + (li + 1), x: 140, y: ln.y, size: ln.size,
    segments: segs, keys,
  });
});

const lastLine = lines[lines.length - 1];
const circleAt = lastLine.keys[lastLine.keys.length - 1][0];
const plan = {
  title: script.question,
  background: { type: 'image', path: 'question.jpg' },
  lines,
  answer: {
    line: lastLine.name,
    span: script.answer.replace(/[()]/g, ''),
    circle_at: circleAt,
    check_at: +(circleAt + 0.6).toFixed(2),
  },
  thank_you_at: +(circleAt + 1.0).toFixed(2),
  duration: +(words[words.length - 1].end + 1.0).toFixed(2),
};
fs.writeFileSync(JOB + '/plan.json', JSON.stringify(plan, null, 2));

return [{
  json: {
    planFile: JOB + '/plan.json',
    lines: lines.length,
    duration: plan.duration,
    answer: script.answer,
    circle_at: circleAt,
    lineStarts: lines.map((l) => l.keys[0][0]),
  },
}];
