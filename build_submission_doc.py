#!/usr/bin/env python3
"""Build the PW AI Intern submission doc as .docx (source for the Google Doc).
Re-run after the repo is published to swap placeholders for the real links.
"""
import docx
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Pt, RGBColor

OUT = "/home/hatch/workspace/pw-annotation-assignment/submission-doc.docx"

# Set these once the repo is live; until then the doc shows the placeholder lines.
REPO_URL = "https://github.com/devansh0005/pw-auto-annotator"
TOOL_URL = "https://drive.google.com/file/d/1xI7nzT2Ukj-1XuuLZWsAQQL43pl5HPkI/view?usp=drivesdk"
DEMO_URL = "https://drive.google.com/file/d/1cCSKASibaPHXsMAefbQSKIdiLOpXhdIz/view?usp=drivesdk"

doc = docx.Document()
doc.core_properties.title = "PW AI Intern — Screening Assignment: Automated Annotation System"

style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(11)

INK = RGBColor(0x1B, 0x2A, 0x4A)


def add_link(paragraph, url, text):
    part = paragraph.part
    r_id = part.relate_to(url, docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "1A4A8A")
    rPr.append(color)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)
    run.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def h(text, level=1):
    p = doc.add_heading(text, level=level)
    for r in p.runs:
        r.font.color.rgb = INK
    return p


def body(text):
    return doc.add_paragraph(text)


def bullet(text, bold_prefix=None):
    p = doc.add_paragraph(style="List Bullet")
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
    p.add_run(text)
    return p


def numbered(text, bold_prefix=None):
    p = doc.add_paragraph(style="List Number")
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
    p.add_run(text)
    return p


h("PW AI Intern — Screening Assignment: Automated Annotation System", level=0)
body("Devansh Mittal")
body("Email: devanshmittal735@gmail.com  •  GitHub: github.com/devansh0005  •  "
     "LinkedIn: linkedin.com/in/devansh-mittal-402a62431/")

h("What I built", level=1)
body("Auto-Annotator — give it a question image and a teacher's narration, and it writes "
     "the solution on the board by itself, in sync with the voice. Pen strokes, highlights, "
     "labels and the circled answer, timed to the exact words being spoken.")

h("Links", level=1)
if REPO_URL:
    p = doc.add_paragraph(style="List Number")
    r = p.add_run("GitHub repository (with README): ")
    r.bold = True
    add_link(p, REPO_URL, REPO_URL)
else:
    numbered("GitHub repository (with README): [link added once the repo is published]")
p = doc.add_paragraph(style="List Number")
r = p.add_run("Demo video (85 seconds): ")
r.bold = True
add_link(p, DEMO_URL, DEMO_URL)
if TOOL_URL:
    p = doc.add_paragraph(style="List Number")
    r = p.add_run("The tool — n8n workflow, recorded running (86 seconds): ")
    r.bold = True
    add_link(p, TOOL_URL, TOOL_URL)
else:
    numbered("Live tool / project link: [link added once the site is published]")

h("How it works", level=1)
body("The tool is a real n8n workflow (workflows/annotate-pipeline.json in the "
     "repository) — nine nodes, tested end to end. One webhook call takes the "
     "question image, the narration audio and the solution script; n8n saves the "
     "inputs, transcribes, builds the plan, renders, and returns the finished MP4. "
     "The recording above shows the workflow, the successful run (every node green, "
     "56 seconds), and the video it produced.")
bullet("Whisper (faster-whisper, local) listens to the narration and writes "
         "down every word with a start and end time (engine/transcribe.py → words.json).",
         bold_prefix="Transcribe — ")
bullet("Each solution line is split into segments, and each segment gets a "
         "timestamp — the moment the teacher says it (plan.json: lines → segments → "
         "keys = [time, segment-index]). The plan builder (workflows/build-plan.js) "
         "figures the timings out by itself: it first matches the question's own words "
         "to find where the question ends, so the writing never starts while the "
         "question is still being read; then it finds each line's densest window in "
         "the transcript and caps it at the next line, so lines that share the same "
         "words (x² + 1/x² appears in three lines) can't swallow each other.",
         bold_prefix="Plan — ")
bullet("engine/annotate.py draws the question image as the board (fitted, aspect "
         "preserved), then draws each line in handwriting (Kalam font), revealing it "
         "segment by segment at the key times, with a pen dot following the writing. "
         "The answer is circled after the working is done.",
         bold_prefix="Render — ")
bullet("ffmpeg combines the frames and the audio, loudness-normalised to −16 LUFS, "
         "into a 1920×1080, 30fps MP4.", bold_prefix="Mux — ")
body("A browser demo of the same rendering maths is also in the repository "
     "(docs/, live at devansh0005.github.io/pw-auto-annotator): upload a question "
     "image and an audio narration, build the plan, preview it live in sync, and "
     "export a real video file from the browser. The n8n workflow is the tool; the "
     "browser demo is the quick way to try it.")

h("Example outputs (in the repository, examples/)", level=1)
bullet("x + 1/x = 3 → x² + 1/x² = 7, option (B), 55s. Question slide rebuilt in "
       "Noto Sans with the real PW logo + faded watermark. Narrated in a natural Indian "
       "English voice.", bold_prefix="Algebra: ")
bullet("Between points (1,2) and (4,6) → 5 units, option (C), 71s. Narrated in "
       "the teacher's own recorded voice, used untouched.", bold_prefix="Distance: ")
bullet("x² − 5x + 6 = 0 → x = 2, 3, 57s.", bold_prefix="Quadratic roots: ")

h("Why it looks natural", level=1)
body("A line appears while it is spoken, never before — because the timing comes from the "
     "words themselves, the writing can never drift away from the voice. The pen dot "
     "follows the writing, superscripts sit where a teacher would put them, and the answer "
     "is circled only after the working is complete.")

doc.save(OUT)
print("saved", OUT)
