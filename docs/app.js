/* Auto-Annotator — browser demo.
   Same rendering math as engine/annotate.py: same slide, same Kalam
   handwriting, same reveal timing. The engine renders frame-by-frame to MP4;
   this page renders the same frames live on canvas, in sync with the audio.
*/
const W = 1920, H = 1080;
const INK = "#1b2a4a", RED = "#c1272d", GREEN = "#1e7d4d", QT = "#1a1a1a";
const $ = id => document.getElementById(id);

const canvas = $("stage"), ctx = canvas.getContext("2d");
const audio = $("audio");
const logEl = $("log");

let qImg = null, logoImg = null, wmImg = null;   // HTMLImageElements
let plan = null;          // working plan {lines:[{text,start,end,segs,keys,off,spans,baseline,ascent,descent,size,x,y}], answer, thankYouAt}
let audioReady = false, imgReady = false, playing = false, rafId = null;
let mediaRecorder = null, recChunks = [], exporting = false;

function log(msg) {
  logEl.textContent += "\n" + msg;
  logEl.scrollTop = logEl.scrollHeight;
}
function setStep(name, state, label) {
  const li = document.querySelector(`li[data-step="${name}"]`);
  if (!li) return;
  li.className = state;
  li.querySelector(".st").textContent = label || state;
}

/* ---------- text parsing: ^2 -> superscript, ² -> ^2 ---------- */
function parseItems(str) {
  str = str.replace(/²/g, "^2");
  const items = [];
  const re = /\^(\d+)/g;
  let last = 0, m;
  while ((m = re.exec(str)) !== null) {
    if (m.index > last) items.push({ kind: "t", text: str.slice(last, m.index) });
    items.push({ kind: "sup", text: m[1] });
    last = m.index + m[0].length;
  }
  if (last < str.length) items.push({ kind: "t", text: str.slice(last) });
  return items;
}
/* Split a line into reveal segments, keeping " = " / " + " with the next chunk. */
function splitSegments(str) {
  const out = [];
  const cut = (s, delim) => {
    const parts = s.split(delim);
    const res = [parts[0]];
    for (let i = 1; i < parts.length; i++) res.push(delim + parts[i]);
    return res;
  };
  for (const p1 of cut(str, " = ")) for (const p2 of cut(p1, " + ")) out.push(p2);
  return out.filter(s => s.length > 0);
}

/* ---------- line rendering (mirrors engine/annotate.py) ---------- */
function measureItems(items, size) {
  let w = 0;
  for (const it of items) {
    ctx.font = it.kind === "sup" ? `${Math.round(size * 0.55)}px Kalam` : `${size}px Kalam`;
    w += ctx.measureText(it.text).width;
  }
  return w;
}
function renderLine(line) {
  const size = line.size;
  ctx.font = `${size}px Kalam`;
  const m = ctx.measureText("x");
  const ascent = m.actualBoundingBoxAscent || size * 0.8;
  const descent = m.actualBoundingBoxDescent || size * 0.2;
  const pad = Math.round(size * 0.6);
  const totalW = line.segs.reduce((a, s) => a + measureItems(s.items, size), 0) + pad * 2;
  const imgH = Math.ceil(ascent + descent + size * 0.9);
  const baseline = Math.round(size * 0.62) + ascent;
  const off = document.createElement("canvas");
  off.width = Math.ceil(totalW) + 10; off.height = imgH;
  const octx = off.getContext("2d");
  octx.textBaseline = "alphabetic";
  const spans = { segs: [] };
  let x = pad;
  for (const seg of line.segs) {
    const x0 = x;
    for (const it of seg.items) {
      const fsize = it.kind === "sup" ? Math.round(size * 0.55) : size;
      octx.font = `${fsize}px Kalam`;
      octx.fillStyle = seg.color || INK;
      if (it.kind === "sup") {
        const sm = octx.measureText(it.text);
        const sAsc = sm.actualBoundingBoxAscent || fsize * 0.8;
        octx.fillText(it.text, x, baseline - size * 0.80 + sAsc);
        x += sm.width;
      } else {
        octx.fillText(it.text, x, baseline);
        x += octx.measureText(it.text).width;
      }
    }
    if (seg.name) spans[seg.name] = [x0, x];
    spans.segs.push([x0, x]);
  }
  line.off = off; line.spans = spans; line.baseline = baseline;
  line.ascent = ascent; line.descent = descent; line.width = totalW;
  // find the "(B)" span for the answer circle
  for (const seg of line.segs) {
    const joined = seg.items.map(i => i.text).join("");
    if (joined.includes("(B)") && !line.bSpan) {
      const idx = line.segs.indexOf(seg);
      line.bSpan = spans.segs[idx];
    }
  }
}
function fracAt(line, t) {
  const keys = line.keys;
  const segFrac = n => (n <= 0 ? 0 : line.spans.segs[n - 1][1] / line.off.width);
  if (t <= keys[0][0]) return 0;
  if (t >= keys[keys.length - 1][0]) return 1;
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, n0] = keys[i], [t1, n1] = keys[i + 1];
    if (t0 <= t && t <= t1) {
      if (t1 === t0) return segFrac(n1);
      return segFrac(n0) + (segFrac(n1) - segFrac(n0)) * (t - t0) / (t1 - t0);
    }
  }
  return 1;
}

/* ---------- frame compositor ---------- */
function drawFrame(t) {
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, W, H);
  // watermark + logo (from the real PW assets when the sample is loaded)
  if (wmImg) ctx.drawImage(wmImg, (W - wmImg.width) / 2, (H - wmImg.height) / 2 - 40);
  if (logoImg) ctx.drawImage(logoImg, W - logoImg.width, 0);
  // question + options
  ctx.fillStyle = QT; ctx.textBaseline = "top"; ctx.textAlign = "left";
  ctx.font = '62px "Noto Sans", sans-serif';
  ctx.fillText($("qText").value, 90, 80);
  ctx.font = '54px "Noto Sans", sans-serif';
  $("qOptions").value.split("\n").filter(s => s.trim()).forEach((opt, i) => {
    ctx.fillText(opt, 90, 215 + i * 60);
  });
  // solution lines
  let pen = null;
  for (const line of plan.lines) {
    const fr = fracAt(line, t);
    if (fr <= 0) continue;
    const x = line.x, y = line.y - line.baseline;
    if (fr >= 1) ctx.drawImage(line.off, x, y);
    else {
      const cw = Math.floor(fr * line.off.width);
      if (cw > 0) ctx.drawImage(line.off, 0, 0, cw, line.off.height, x, y, cw, line.off.height);
      pen = [x + cw, line.y + 6];
    }
  }
  // answer circle + check
  const ans = plan.answer;
  if (ans) {
    const aln = plan.lines.find(l => l.name === ans.line);
    if (aln && aln.bSpan && t > ans.circleAt) {
      const [cx0, cx1] = aln.bSpan, pad = 26;
      const box = [aln.x + cx0 - pad, aln.y - aln.ascent - 12,
                   aln.x + cx1 + pad, aln.y + aln.descent + 12];
      const sweep = Math.min(1, Math.max(0, (t - ans.circleAt) / 0.6)) * Math.PI * 2;
      if (sweep > 0) {
        ctx.strokeStyle = RED; ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.ellipse((box[0] + box[2]) / 2, (box[1] + box[3]) / 2,
                    (box[2] - box[0]) / 2, (box[3] - box[1]) / 2, 0, -Math.PI / 2, -Math.PI / 2 + sweep);
        ctx.stroke();
      }
      if (t >= ans.checkAt) {
        const chk = Math.min(1, (t - ans.checkAt) / 0.4);
        const x0 = box[2] + 18, y0 = aln.y - 30;
        const pts = [[x0, y0 + 8], [x0 + 16, y0 + 26], [x0 + 44, y0 - 12]];
        ctx.strokeStyle = GREEN; ctx.lineWidth = 7; ctx.lineJoin = "round"; ctx.lineCap = "round";
        ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]);
        const total = Math.hypot(16, 18) + Math.hypot(28, 38);
        let d = chk * total, cur = pts[0];
        for (let i = 0; i < 2; i++) {
          const L = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]);
          const step = Math.min(L, d);
          const nx = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * step / L;
          const ny = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * step / L;
          ctx.lineTo(nx, ny); cur = [nx, ny]; d -= step;
          if (d <= 0) break;
        }
        ctx.stroke();
      }
    }
  }
  if (plan.thankYouAt && t > plan.thankYouAt) {
    const a = Math.min(1, (t - plan.thankYouAt) / 0.8);
    ctx.save(); ctx.globalAlpha = a;
    ctx.font = "54px Kalam"; ctx.fillStyle = "#5a6b8a"; ctx.textBaseline = "top";
    ctx.fillText("Thank you!", 1420, 950);
    ctx.restore();
  }
  if (pen) {
    ctx.fillStyle = INK;
    ctx.beginPath(); ctx.arc(pen[0], pen[1], 11, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.beginPath(); ctx.arc(pen[0], pen[1], 4, 0, Math.PI * 2); ctx.fill();
  }
}

/* ---------- editor ---------- */
const SAMPLE_LINES = [
  { text: "(x + 1/x)^2 = x^2 + 2 + 1/x^2", start: 15.5, end: 23.8, size: 80, y: 545 },
  { text: "3^2 = x^2 + 2 + 1/x^2", start: 28.5, end: 31.0, size: 80, y: 665 },
  { text: "9 − 2 = x^2 + 1/x^2", start: 39.0, end: 43.1, size: 80, y: 785 },
  { text: "x^2 + 1/x^2 = 7", start: 44.0, end: 48.5, size: 88, y: 905 },
  { text: "Answer:  Option (B)", start: 49.3, end: 53.4, size: 72, y: 1010 },
];
function editorRows() {
  return [...document.querySelectorAll("#linesEditor .line-row")].map(row => ({
    text: row.querySelector(".lt").value,
    start: parseFloat(row.querySelector(".ls").value) || 0,
    end: parseFloat(row.querySelector(".le").value) || 0,
    size: parseInt(row.querySelector(".lz").value) || 80,
    y: parseInt(row.querySelector(".ly").value) || 600,
  }));
}
function addEditorRow(line) {
  const row = document.createElement("div");
  row.className = "line-row";
  row.innerHTML = `<input type="text" class="lt" value="">
    <label>start<input type="number" class="ls" step="0.1" value=""></label>
    <label>end<input type="number" class="le" step="0.1" value=""></label>
    <label>size<input type="number" class="lz" step="2" value="80"></label>
    <label>y<input type="number" class="ly" step="5" value="600"></label>
    <button class="rm" title="Remove line">&times;</button>`;
  row.querySelector(".lt").value = line.text;
  row.querySelector(".ls").value = line.start;
  row.querySelector(".le").value = line.end;
  row.querySelector(".lz").value = line.size;
  row.querySelector(".ly").value = line.y;
  row.querySelector(".rm").onclick = () => row.remove();
  $("linesEditor").appendChild(row);
}
function fillEditor(lines) {
  $("linesEditor").innerHTML = "";
  lines.forEach(addEditorRow);
}
fillEditor(SAMPLE_LINES);
$("addLine").onclick = () => addEditorRow({ text: "x = ", start: 0, end: 2, size: 80, y: 600 });

/* ---------- plan build ---------- */
function buildPlanFromEditor() {
  const rows = editorRows();
  const lines = rows.map((r, i) => {
    const segTexts = splitSegments(r.text);
    const segs = segTexts.map(s => ({ items: parseItems(s) }));
    // last segment red if the line ends with "= 7" (the final answer value)
    if (/=\s*7\s*$/.test(r.text)) segs[segs.length - 1].color = RED;
    const keys = [[r.start, 0]];
    segs.forEach((_, j) => {
      const t = r.start + (r.end - r.start) * (j + 1) / segs.length;
      keys.push([+t.toFixed(2), j + 1]);
    });
    return { name: "S" + (i + 1), text: r.text, x: 140, y: r.y, size: r.size,
             segs, keys };
  });
  const last = lines[lines.length - 1];
  plan = {
    lines,
    answer: last && last.text.includes("(B)")
      ? { line: last.name, circleAt: last.keys[last.keys.length - 1][0],
          checkAt: last.keys[last.keys.length - 1][0] + 0.6 } : null,
    thankYouAt: last ? last.keys[last.keys.length - 1][0] + 1.0 : null,
  };
  lines.forEach(renderLine);
  return plan;
}
$("autoTime").onclick = () => {
  if (!audio.duration || !isFinite(audio.duration)) { log("Load audio first — auto-time needs its length."); return; }
  const rows = [...document.querySelectorAll("#linesEditor .line-row")];
  const D = audio.duration, t0 = D * 0.12, t1 = D * 0.92;
  const total = rows.reduce((a, r) => a + r.querySelector(".lt").value.length, 0) || 1;
  let cur = t0;
  rows.forEach(r => {
    const w = r.querySelector(".lt").value.length / total;
    const span = (t1 - t0) * w;
    r.querySelector(".ls").value = cur.toFixed(1);
    r.querySelector(".le").value = (cur + span).toFixed(1);
    cur += span;
  });
  log(`Auto-timed ${rows.length} lines across ${t0.toFixed(1)}–${t1.toFixed(1)}s of ${D.toFixed(1)}s audio.`);
};
$("buildPlan").onclick = async () => {
  const fontTimeout = new Promise(r => setTimeout(r, 5000));
  await Promise.race([document.fonts.load('80px Kalam'), fontTimeout]);
  await Promise.race([document.fonts.load('62px "Noto Sans"'), fontTimeout]);
  setStep("load", "run", "running"); setStep("audio", "run", "running");
  setStep("timing", "run", "running"); setStep("plan", "run", "running");
  setStep("render", "waiting", "waiting");
  log("— building annotation plan —");
  if (!imgReady) log("No question image loaded — using a plain white board.");
  if (!audioReady) { log("No audio loaded — preview needs audio. Load the sample or your own file."); }
  buildPlanFromEditor();
  const n = plan.lines.length;
  setStep("load", "done", "done");
  setStep("audio", audioReady ? "done" : "fail", audioReady ? (isFinite(audio.duration) ? `done (${audio.duration.toFixed(1)}s)` : "done") : "missing");
  setStep("timing", "done", audioReady ? "Whisper timestamps (engine) · plan timings (demo)" : "plan timings only");
  setStep("plan", "done", `${n} lines, ${plan.lines.reduce((a, l) => a + l.segs.length, 0)} segments`);
  setStep("render", "done", "ready");
  log(`Plan built: ${n} lines. Press ▶ Preview to watch it write itself.`);
  $("previewBtn").disabled = !audioReady;
  $("exportBtn").disabled = !audioReady;
  drawFrame(0);
};

/* ---------- sample loading ---------- */
function loadImage(src) {
  return new Promise((res, rej) => {
    const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = src;
  });
}
$("loadSample").onclick = async () => {
  $("sampleNote").textContent = "loading…";
  try {
    const [q, lg, wm] = await Promise.all([
      loadImage("assets/algebra-question.jpg"),
      loadImage("assets/pw_logo.png"),
      loadImage("assets/pw_watermark.png"),
    ]);
    qImg = q; logoImg = lg; wmImg = wm; imgReady = true;
    audio.src = "assets/algebra-narration.mp3";
    // Don't gate on metadata: the audio element loads it in the background;
    // duration is only needed for auto-time / labels, not for drawing frames.
    audioReady = true;
    audio.addEventListener("loadedmetadata", () => {
      $("durLabel").textContent = audio.duration.toFixed(1) + "s";
      $("seek").max = audio.duration;
      log(`Audio decoded: ${audio.duration.toFixed(1)}s.`);
    });
    fillEditor(SAMPLE_LINES);
    $("sampleNote").textContent = "sample loaded ✓";
    log("Sample loaded: algebra question (x + 1/x = 3), 55.2s narration, PW slide assets.");
    $("buildPlan").click();
  } catch (e) {
    $("sampleNote").textContent = "sample failed to load";
    log("Sample failed to load: " + e);
  }
};

/* ---------- uploads ---------- */
$("imgInput").onchange = e => {
  const f = e.target.files[0]; if (!f) return;
  const url = URL.createObjectURL(f);
  loadImage(url).then(im => { qImg = im; imgReady = true; log(`Image loaded: ${f.name} (${im.width}×${im.height}).`); drawFrame(audio.currentTime || 0); });
};
$("audioInput").onchange = e => {
  const f = e.target.files[0]; if (!f) return;
  audio.src = URL.createObjectURL(f);
  audio.onloadedmetadata = () => {
    audioReady = true;
    log(`Audio loaded: ${f.name}, ${audio.duration.toFixed(1)}s.`);
    $("durLabel").textContent = audio.duration.toFixed(1) + "s";
    $("seek").max = audio.duration;
    drawFrame(0);
  };
};

/* ---------- preview transport ---------- */
function tick() {
  if (!playing) return;
  drawFrame(audio.currentTime);
  $("timeLabel").textContent = `${audio.currentTime.toFixed(1)}s / ${audio.duration.toFixed(1)}s`;
  $("seek").value = audio.currentTime;
  rafId = requestAnimationFrame(tick);
}
$("previewBtn").onclick = () => {
  if (!plan) return;
  if (playing) { audio.pause(); playing = false; $("previewBtn").innerHTML = "&#9654; Preview"; cancelAnimationFrame(rafId); return; }
  audio.play().then(() => {
    playing = true; $("previewBtn").innerHTML = "&#10074;&#10074; Pause"; tick();
  });
};
audio.onended = () => {
  playing = false; $("previewBtn").innerHTML = "&#9654; Preview";
  cancelAnimationFrame(rafId);
  if (exporting) finishExport();
};
$("seek").oninput = e => {
  audio.currentTime = parseFloat(e.target.value);
  drawFrame(audio.currentTime);
  $("timeLabel").textContent = `${audio.currentTime.toFixed(1)}s / ${audio.duration.toFixed(1)}s`;
};

/* ---------- export (canvas + audio -> .webm) ---------- */
let actx = null, audioDest = null;
$("exportBtn").onclick = async () => {
  if (!plan || !audioReady) return;
  exporting = true; recChunks = [];
  $("exportBtn").disabled = true; $("previewBtn").disabled = true;
  log("Export started — recording the preview to video…");
  if (!actx) {
    actx = new (window.AudioContext || window.webkitAudioContext)();
    const src = actx.createMediaElementSource(audio);
    audioDest = actx.createMediaStreamDestination();
    src.connect(audioDest); src.connect(actx.destination);
  }
  await actx.resume();
  const stream = canvas.captureStream(30);
  audioDest.stream.getAudioTracks().forEach(t => stream.addTrack(t));
  mediaRecorder = new MediaRecorder(stream, { mimeType: "video/webm;codecs=vp9,opus" });
  mediaRecorder.ondataavailable = e => { if (e.data.size) recChunks.push(e.data); };
  mediaRecorder.onstop = () => {
    const blob = new Blob(recChunks, { type: "video/webm" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "auto-annotator-demo.webm";
    a.click();
    log(`Export done: ${(blob.size / 1e6).toFixed(2)} MB .webm downloaded.`);
    exporting = false; $("exportBtn").disabled = false; $("previewBtn").disabled = false;
  };
  audio.currentTime = 0;
  mediaRecorder.start(250);
  audio.play().then(() => { playing = true; tick(); });
  log("Recording… plays through once, then downloads automatically.");
};
function finishExport() { if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop(); }

/* ---------- debug hook: ?t=SECONDS renders one frame (for QA) ---------- */
(async () => {
  await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 5000))]);
  const params = new URLSearchParams(location.search);
  if (params.has("t")) {
    $("loadSample").click();
    const target = parseFloat(params.get("t")) || 0;
    const wait = setInterval(() => {
      if (plan) {
        clearInterval(wait);
        try { audio.currentTime = target; } catch (e) {}
        drawFrame(target);
        document.title = "frame@" + target;
      }
    }, 200);
    setTimeout(() => clearInterval(wait), 15000);
  } else {
    drawFrame(0);
  }
})();
