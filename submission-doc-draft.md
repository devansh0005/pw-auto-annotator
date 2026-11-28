# PW AI Intern — Screening Assignment: Automated Annotation System

**Devansh Mittal**
- Email: devanshmittal735@gmail.com
- GitHub: github.com/devansh0005
- LinkedIn: linkedin.com/in/devansh-mittal-402a62431/

## What I built

**Auto-Annotator** — give it a question image and a teacher's narration, and it writes
the solution on the board by itself, in sync with the voice. Pen strokes, highlights,
labels and the circled answer, timed to the exact words being spoken.

## Links

1. **GitHub repository (with README):**
   https://github.com/devansh0005/pw-auto-annotator

2. **Demo video (85 seconds):**
   https://drive.google.com/file/d/1cCSKASibaPHXsMAefbQSKIdiLOpXhdIz/view?usp=drivesdk

3. **Live tool / project link:**
   https://devansh0005.github.io/pw-auto-annotator/

## How it works

1. **Transcribe** — Whisper (faster-whisper, local) listens to the narration and writes
   down every word with a start and end time (`engine/transcribe.py` → `words.json`).
2. **Plan** — each solution line is split into segments, and each segment gets a
   timestamp — the moment the teacher says it (`plan.json`: lines → segments →
   keys = [time, segment-index]).
3. **Render** — `engine/annotate.py` draws the question slide (same font, logo and
   faded watermark as a real PW question image), then draws each line in handwriting
   (Kalam font), revealing it segment by segment at the key times, with a pen dot
   following the writing. The answer is circled after the working is done.
4. **Mux** — ffmpeg combines the frames and the audio, loudness-normalised to
   −16 LUFS, into a 1920×1080, 30fps MP4.

The live web tool runs the same rendering maths in JavaScript: upload a question
image and an audio narration, build the plan, preview it live in sync, and export
a real video file from the browser. The repository also contains an n8n workflow
blueprint (`workflows/annotate-pipeline.json`) — the same pipeline as an automation:
webhook → transcribe → plan → render → respond with the video.

## Example outputs (in the repository, `examples/`)

- **Algebra** — x + 1/x = 3 → x² + 1/x² = 7, option (B), 55s. Question slide rebuilt
  in Noto Sans with the real PW logo + faded watermark. Narrated in a natural
  Indian English voice.
- **Distance between points** — (1,2) and (4,6) → 5 units, option (C), 71s.
  Narrated in the teacher's own recorded voice, used untouched.
- **Quadratic roots** — x² − 5x + 6 = 0 → x = 2, 3, 57s.

## Why it looks natural

A line appears *while* it is spoken, never before — because the timing comes from
the words themselves, the writing can never drift away from the voice. The pen dot
follows the writing, superscripts sit where a teacher would put them, and the answer
is circled only after the working is complete.
