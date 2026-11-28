#!/usr/bin/env python3
"""Demo video for the Auto-Annotator submission.
Slideshow (narration voiceover) + the finished algebra video + end card.
Scenes are timed to the narration sentences (see words.json).
"""
import json
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

DEMO = "/home/hatch/workspace/pw-annotation-assignment/demo"
PROJ = "/home/hatch/workspace/pw-annotation-assignment"
W, H, FPS = 1920, 1080, 30
INK = (27, 42, 74)
DARK = (15, 27, 51)
WHITE = (255, 255, 255)
MUTED = (91, 107, 138)
RED = (193, 39, 45)

NOTO = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
NOTO_B = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
KALAM = "/home/hatch/workspace/pw-annotation-assignment/engine/assets/kalam-700.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def fit(img, max_w, max_h):
    w, h = img.size
    s = min(max_w / w, max_h / h)
    return img.resize((int(w * s), int(h * s)), Image.LANCZOS)


def center(base, img):
    base.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
    return base


def title_card():
    img = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=RED)
    d.text((140, 330), "Auto-Annotator", font=font(NOTO_B, 150), fill=WHITE)
    d.text((140, 520), "The question image + the teacher's voice.",
           font=font(NOTO, 54), fill=(201, 214, 238))
    d.text((140, 600), "The system writes the solution — on its own, in sync.",
           font=font(NOTO, 54), fill=(201, 214, 238))
    d.text((140, 920), "PhysicsWallah  •  AI Intern — Screening Assignment",
           font=font(NOTO, 34), fill=MUTED)
    return img


def algebra_slide():
    """The algebra question slide, rendered the same way the engine does it:
    white board, faded PW watermark, logo top-right, question + options."""
    img = Image.new("RGB", (W, H), WHITE)
    wm = Image.open(f"{PROJ}/examples/pw_watermark.png")
    img.paste(wm, ((W - wm.width) // 2, (H - wm.height) // 2 - 40), wm)
    logo = Image.open(f"{PROJ}/examples/pw_logo.png")
    img.paste(logo, (W - logo.width, 0))
    d = ImageDraw.Draw(img)
    d.text((90, 80), "If x + 1/x = 3, find the value of x² + 1/x².",
           font=font(NOTO, 62), fill=(26, 26, 26))
    for i, opt in enumerate(["(A) 5", "(B) 7", "(C) 9", "(D) 11"]):
        d.text((90, 215 + i * 60), opt, font=font(NOTO, 54), fill=(26, 26, 26))
    return img


def question_card():
    img = algebra_slide()
    d = ImageDraw.Draw(img)
    d.text((140, 980), "Every teacher does this live. Doing it by hand, for every video, takes hours.",
           font=font(NOTO, 40), fill=INK)
    return img


def inputs_card():
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    d.text((140, 110), "Two inputs. That's all it needs.",
           font=font(NOTO_B, 64), fill=INK)
    # box 1: question image (the algebra slide, scaled down)
    q = fit(algebra_slide(), 700, 380)
    d.rounded_rectangle([140, 260, 900, 880], radius=24, outline=(227, 232, 240), width=3)
    img.paste(q, (170, 300))
    d.text((170, 720), "1 · Question image", font=font(NOTO_B, 40), fill=INK)
    d.text((170, 780), "the board", font=font(NOTO, 34), fill=MUTED)
    # box 2: audio
    d.rounded_rectangle([1020, 260, 1780, 880], radius=24, outline=(227, 232, 240), width=3)
    import math as _m
    for i in range(48):
        h = 40 + abs(_m.sin(i * 0.9)) * 180 + (i % 5) * 12
        x = 1080 + i * 14
        d.rectangle([x, 540 - h // 2, x + 8, 540 + h // 2], fill=INK)
    d.text((1080, 720), "2 · Narration audio", font=font(NOTO_B, 40), fill=INK)
    d.text((1080, 780), "the teacher  •  55.2 s", font=font(NOTO, 34), fill=MUTED)
    return img


def code_card(title, lines, accent=RED):
    img = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([110, 130, 1810, 950], radius=20, fill=(13, 22, 44))
    d.rectangle([110, 130, 1810, 200], fill=(13, 22, 44))
    d.text((150, 148), title, font=font(MONO_B, 34), fill=(201, 214, 238))
    d.rectangle([110, 200, 1810, 204], fill=(38, 52, 84))
    y = 240
    for line in lines:
        d.text((150, y), line, font=font(MONO, 30), fill=(220, 228, 245))
        y += 48
    return img


def whisper_card():
    words = json.load(open(f"{PROJ}/examples/algebra-words.json"))["words"][:13]
    lines = ["$ python engine/transcribe.py --audio narration.mp3",
             ""] + [
        f"  {w['w'].strip():<14} {w['s']:>5.2f}s – {w['e']:>5.2f}s" for w in words
    ] + ["  … 126 words, every one timed"]
    return code_card("words.json — Whisper hears every word, to the hundredth of a second", lines)


def plan_card():
    lines = [
        '{ "lines": [',
        '  { "name": "S1", "y": 545, "size": 80,',
        '    "segments": ["(x + 1/x)²", " = x² + 2 + ", "1/x²"],',
        '    "keys": [[15.50, 0], [19.30, 1], [22.00, 2], [23.80, 3]] },',
        '  { "name": "S2", "y": 665, "size": 80,',
        '    "segments": ["3² = x² + 2 + 1/x²"],',
        '    "keys": [[28.50, 0], [31.00, 1]] },',
        '  … 5 lines, 16 segments — each keyed to the words that say it',
        ']}',
    ]
    return code_card("plan.json — which line goes on the board, and at which moment", lines)


def render_card():
    # a real frame from the finished video — what the tool produces
    img = Image.open(f"{DEMO}/algebra-frame52.jpg").convert("RGB")
    return img


def terminal_card():
    lines = [
        "$ python engine/annotate.py --plan examples/algebra-plan.json \\",
        "      --audio examples/algebra-narration.mp3 --out out/video.mp4",
        "",
        "  frame 0/1686   t=0.0s",
        "  frame 300/1686 t=10.0s",
        "  frame 900/1686 t=30.0s",
        "  frame 1500/1686 t=50.0s",
        "  ffmpeg exit 0",
        "  done out/video.mp4  —  1920×1080, 30fps, 55.2s",
    ]
    return code_card("One command. Question + voice note in, finished video out.", lines)


def transition_card():
    img = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(img)
    d.text((140, 470), "Here is what it produces.", font=font(NOTO_B, 96), fill=WHITE)
    return img


def end_card():
    img = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=RED)
    d.text((140, 300), "Auto-Annotator", font=font(NOTO_B, 110), fill=WHITE)
    d.text((140, 470), "Tool (live):  devansh0005.github.io/pw-auto-annotator",
           font=font(NOTO, 44), fill=(201, 214, 238))
    d.text((140, 550), "Code:  github.com/devansh0005/pw-auto-annotator",
           font=font(NOTO, 44), fill=(201, 214, 238))
    d.text((140, 920), "Built by Devansh Mittal  •  PhysicsWallah AI Intern — Screening Assignment",
           font=font(NOTO, 34), fill=MUTED)
    return img


SCENES = [
    (title_card(), 0.00, 6.66),
    (question_card(), 6.66, 13.89),
    (inputs_card(), 13.89, 18.60),
    (whisper_card(), 18.60, 25.77),
    (plan_card(), 25.77, 31.46),
    (render_card(), 31.46, 38.14),
    (Image.open("/tmp/app-wide-crop.png").convert("RGB"), 38.14, 46.20),
    (terminal_card(), 46.20, 53.20),
    (transition_card(), 53.20, 55.20),
]
FADE = 0.5
DUR = 55.2


def compose(t):
    cur = SCENES[0][0]
    for i, (img, s, e) in enumerate(SCENES):
        if s <= t < e:
            cur = img
            if i + 1 < len(SCENES) and t > SCENES[i + 1][1] - FADE:
                nxt = SCENES[i + 1][0]
                a = (t - (SCENES[i + 1][1] - FADE)) / FADE
                return Image.blend(cur, nxt, max(0.0, min(1.0, a)))
            return cur
    return SCENES[-1][0]


def main():
    n_frames = int(DUR * FPS)
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "pipe:0",
           "-i", f"{DEMO}/narration.mp3",
           "-filter:a", "loudnorm=I=-16:TP=-1.5:LRA=11",
           "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", "-shortest",
           f"{DEMO}/demo-slideshow.mp4"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n_frames):
            proc.stdin.write(compose(i / FPS).tobytes())
            if i % 300 == 0:
                print(f"frame {i}/{n_frames}", flush=True)
    finally:
        proc.stdin.close()
        proc.wait()
    print("ffmpeg exit", proc.returncode)


if __name__ == "__main__":
    main()
