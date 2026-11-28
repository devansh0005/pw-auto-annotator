# Auto-Annotator — Automated Annotation System

> Give it a question image and a teacher's narration. It writes the solution — on its own, in sync.

Built for the **PhysicsWallah AI Intern screening assignment** (2026–27 intake):
*"Build something that automatically produces the annotation layer — pen strokes, highlights,
labels, drawings — synced to the audio, the way a teacher would do it by hand."*

**The tool — n8n workflow:** [`workflows/annotate-pipeline.json`](workflows/annotate-pipeline.json)
— webhook → transcribe → plan → render → video. Run recording: https://drive.google.com/file/d/1xI7nzT2Ukj-1XuuLZWsAQQL43pl5HPkI/view?usp=drivesdk (86s — the workflow, the successful run, and the video it produced)
**Browser demo:** https://devansh0005.github.io/pw-auto-annotator/ (same rendering math in
JavaScript; handy to try, the n8n pipeline is the real tool)
**Demo video:** https://drive.google.com/file/d/1cCSKASibaPHXsMAefbQSKIdiLOpXhdIz/view?usp=drivesdk
(85s — the tool, the engine, and the finished algebra video it produces)

---

## What it does

| Input | What happens | Output |
|---|---|---|
| A static question image (the board) | The slide is rebuilt or used as-is | 1920×1080 video |
| A narration audio file (the teacher) | Whisper transcribes it word-by-word with timestamps | Handwriting appears exactly when it is spoken |
| An annotation plan (`plan.json`) | Each solution line is keyed to the words that say it | Pen dot, circled answer, "Thank you!" |

Three example videos are in [`examples/`](examples/) — all produced by this repo's engine:

1. **Algebra identity** — `x + 1/x = 3 → x² + 1/x² = 7`, option (B). 55s. The question slide
   recreates the PW question-image style (same sans font, PW logo + faded watermark). Narrated in a
   natural Indian English voice.
2. **Distance between two points** — `(1,2)` and `(4,6)` → 5 units, option (C). 71s. Narrated in the
   teacher's **own recorded voice, used untouched**; the uploaded question image is shown as-is.
3. **Quadratic roots** — `x² − 5x + 6 = 0 → x = 2, 3`. 57s.

## How it works — every piece

```
question image ─┐
                ├─► 1. transcribe.py (Whisper, local) ─► words.json (every word, start/end)
narration audio ─┘
                              │
                              ▼
                    2. plan.json — which lines to write, when, in what order
                       (authored from the transcript; the "thinking" step)
                              │
                              ▼
                    3. annotate.py — renders the slide, draws each line in
                       handwriting (Kalam) stroke-by-stroke, circles the
                       answer, fades in "Thank you!"
                              │
                              ▼
                    4. ffmpeg — frames + audio muxed, loudness-normalised
                       to −16 LUFS → MP4 (1920×1080, 30fps)
```

**Why it looks natural:** lines appear *while* they are spoken, never before; the pen dot follows
the writing; superscripts sit where a teacher would put them; the answer is circled only after the
working is complete. Because the timing comes from the words themselves, the writing can never drift
away from the voice.

**The browser demo** ([`docs/`](docs/), live on GitHub Pages) runs the same rendering math in
JavaScript: it draws the slide on canvas, plays the audio, reveals each line in sync, and can export
a real video file (`canvas.captureStream` + `MediaRecorder`). Its word timing comes from the plan's
line timings; the production engine uses real Whisper timestamps.

## The tool: n8n workflow

[`workflows/annotate-pipeline.json`](workflows/annotate-pipeline.json) is the pipeline as a real,
executable n8n workflow — 9 nodes, tested end to end on the algebra question:

```
webhook (multipart: question.jpg + narration.mp3 + script.json)
  → Save question image · Save narration audio · Save script
  → Transcribe (Execute Command → engine/transcribe.py, Whisper word timings)
  → Build plan (Code node: matches each solution line to the words that say
    it, splits lines into segments, keys the reveal, circles the answer)
  → Render (Execute Command → engine/annotate.py)
  → Load video · Respond with video (the finished MP4, back over HTTP)
```

Run it (self-hosted n8n only — it needs the Execute Command node, which n8n Cloud
does not offer):

```bash
# n8n needs filesystem access for the Build plan node:
NODE_FUNCTION_ALLOW_BUILTIN=fs n8n start
# import workflows/annotate-pipeline.json, activate it, then:
curl -X POST http://localhost:5678/webhook/annotate \
  -F question=@workflows/algebra-question.jpg \
  -F audio=@examples/algebra-narration.mp3 \
  -F script=@workflows/algebra-script.json \
  --output annotated.mp4
```

`script.json` is the teacher's input: the question, the options, the answer letter, and
the solution lines in plain text (`x^2` for superscripts). The workflow derives every
timestamp from the narration itself — no hand-written timings anywhere.

## Run the engine

```bash
pip install -r engine/requirements.txt   # Pillow, faster-whisper, numpy
# ffmpeg must be on PATH

# 1. Transcribe the narration to word timestamps
python engine/transcribe.py --audio examples/algebra-narration.mp3 \
    --out examples/algebra-words.json

# 2. Write the plan from the transcript (see examples/algebra-plan.json
#    for the format: lines, segments, keys = [time, segment-index])

# 3. Render the video
python engine/annotate.py --plan examples/algebra-plan.json \
    --audio examples/algebra-narration.mp3 \
    --out out/algebra-identity-solution.mp4
```

## Run the web demo locally

```bash
cd docs && python3 -m http.server 8321
# open http://localhost:8321 — "Load sample" runs the algebra question end to end
```

## Project structure

```
pw-auto-annotator/
├── docs/            # GitHub Pages web app (index.html, app.js, style.css, assets/)
├── engine/
│   ├── annotate.py      # the renderer: plan + audio -> MP4
│   ├── transcribe.py    # Whisper word-level transcription -> words.json
│   ├── requirements.txt
│   └── assets/          # Kalam (handwriting) + Noto Sans fonts
├── examples/
│   ├── algebra-plan.json / algebra-words.json / algebra-narration.mp3
│   ├── algebra-question.jpg / pw_logo.png / pw_watermark.png
│   └── *-solution.mp4   # the three finished videos
├── workflows/
│   ├── annotate-pipeline.json   # the n8n workflow (executable, tested)
│   ├── build-plan.js            # the Build plan node's code (same file, inlined)
│   ├── algebra-script.json      # example webhook input: question + lines
│   ├── algebra-question.jpg     # example webhook input: the question image
│   └── n8n-run/                 # screenshots + recording of a real execution
└── README.md
```

## Notes

- The question slide in the algebra example recreates the PhysicsWallah question-image look
  (Noto Sans, PW logo and watermark extracted from the question image supplied for the assignment).
- The teacher's own voice note is used untouched in the distance example (only loudness-normalised);
  a new question needs a matching new voice note — audio cannot be reused for different words.
- The engine draws lines on the uploaded question image (fitted, aspect preserved). The distance
  example's square-root steps were rendered by a separate one-off script — the engine's item kinds
  are text / superscript / subscript for now, radicals are a known gap.
- Kalam is licensed under the SIL Open Font License 1.1.

Built by **Devansh Mittal** — Nov 2026.
