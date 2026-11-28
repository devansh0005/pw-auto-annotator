# Auto-Annotator — Automated Annotation System

> Give it a question image and a teacher's narration. It writes the solution — on its own, in sync.

Built for the **PhysicsWallah AI Intern screening assignment** (2026–27 intake):
*"Build something that automatically produces the annotation layer — pen strokes, highlights,
labels, drawings — synced to the audio, the way a teacher would do it by hand."*

**Live tool:** https://devansh0005.github.io/pw-auto-annotator/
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

**Orchestration:** [`workflows/annotate-pipeline.json`](workflows/annotate-pipeline.json) is the same
pipeline as an n8n workflow (webhook → transcribe → plan → render → respond) — import it into n8n to
run the system as an automation. The Python engine in `engine/` is the reference implementation.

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
│   └── annotate-pipeline.json   # n8n orchestration blueprint
└── README.md
```

## Notes

- The question slide in the algebra example recreates the PhysicsWallah question-image look
  (Noto Sans, PW logo and watermark extracted from the question image supplied for the assignment).
- The teacher's own voice note is used untouched in the distance example (only loudness-normalised);
  a new question needs a matching new voice note — audio cannot be reused for different words.
- Kalam is licensed under the SIL Open Font License 1.1.

Built by **Devansh Mittal** — Nov 2026.
