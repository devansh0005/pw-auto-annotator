#!/usr/bin/env python3
"""Auto-Annotator engine — turn a question image + narration audio into an
annotated whiteboard video, the way a teacher would write it by hand.

Pipeline
--------
1. transcribe.py  — Whisper word-level transcription of the narration
                    (audio -> words.json with start/end per word).
2. plan.json       — the annotation plan: which lines to write, in what
                    order, and at which timestamps (authored from the
                    transcript; see examples/algebra-plan.json).
3. annotate.py    — this file. Renders the question slide, draws each
                    solution line in handwriting (Kalam) in sync with the
                    audio, circles the answer, and muxes the audio in at
                    -16 LUFS.

Usage
-----
    python annotate.py --plan examples/algebra-plan.json \
        --audio examples/algebra-narration.mp3 \
        --out out/algebra-identity-solution.mp4

Dependencies: Python 3.10+, Pillow, numpy, ffmpeg on PATH.
Fonts: Kalam Bold (handwriting) + Noto Sans (question text) in assets/.
"""
import argparse
import json
import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
INK = (27, 42, 74, 255)
QTEXT = (26, 26, 26, 255)
RED = (193, 39, 45, 255)
GREEN = (30, 125, 77, 255)
WHITE = (255, 255, 255, 255)

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")


def font(path, size):
    return ImageFont.truetype(path, size)


def find_font(preferred, fallbacks):
    for p in [preferred] + fallbacks:
        if p and os.path.exists(p):
            return p
    raise FileNotFoundError(f"none of {[preferred] + fallbacks} exists")


class Renderer:
    def __init__(self, plan, assets_dir=ASSETS):
        self.plan = plan
        self.kalam = find_font(
            os.path.join(assets_dir, "kalam-700.ttf"),
            ["/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"],
        )
        self.sans = find_font(
            os.path.join(assets_dir, "NotoSans-Regular.ttf"),
            [
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ],
        )
        self.assets_dir = assets_dir
        self.rendered = {}
        for ln in plan["lines"]:
            self.rendered[ln["name"]] = self.render_line(ln)
        self.qslide = self.build_background(plan["background"])
        self.ty_img = self._thank_you_image()

    # ---------- math line renderer (Kalam handwriting) ----------
    def text_w(self, f, s):
        return f.getlength(s)

    def render_items(self, draw, items, x, baseline, size, color):
        f = font(self.kalam, size)
        f_small = font(self.kalam, int(size * 0.55))
        ascent, _ = f.getmetrics()
        for kind, txt in items:
            if kind == "t":
                draw.text((x, baseline - ascent), txt, font=f, fill=color)
                x += self.text_w(f, txt)
            elif kind == "sub":
                draw.text((x, baseline - ascent + int(size * 0.28)), txt,
                          font=f_small, fill=color)
                x += self.text_w(f_small, txt)
            elif kind == "sup":
                draw.text((x, baseline - int(size * 0.80)), txt,
                          font=f_small, fill=color)
                x += self.text_w(f_small, txt)
        return x

    def measure_items(self, items, size):
        f = font(self.kalam, size)
        f_small = font(self.kalam, int(size * 0.55))
        w = 0
        for kind, txt in items:
            if kind == "t":
                w += self.text_w(f, txt)
            else:
                w += self.text_w(f_small, txt)
        return w

    def render_line(self, spec):
        size = spec["size"]
        f = font(self.kalam, size)
        ascent, descent = f.getmetrics()
        pad = int(size * 0.6)
        total_w = sum(
            self.measure_items(s["items"], size) for s in spec["segments"]
        ) + pad * 2
        img_h = ascent + descent + int(size * 0.9)
        baseline = int(size * 0.62) + ascent
        img = Image.new("RGBA", (int(total_w) + 10, img_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        spans = {}
        x = pad
        for s in spec["segments"]:
            x0 = x
            color = tuple(s.get("color", INK))
            x = self.render_items(draw, s["items"], x, baseline, size, color)
            if "name" in s:
                spans[s["name"]] = (x0, x)
            spans.setdefault("segs", []).append((x0, x))
        return img, spans, int(total_w), baseline, ascent, descent

    # ---------- background ----------
    def build_background(self, bg):
        if bg["type"] == "image":
            img = Image.open(bg["path"]).convert("RGB")
            # fit the board into 1920x1080 preserving aspect, centred on white
            s = min(W / img.width, H / img.height)
            img = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
            board = Image.new("RGB", (W, H), WHITE[:3])
            board.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
            return board
        # pw-slide: white board, faded watermark, logo top-right,
        # question + options in a clean sans font.
        slide = Image.new("RGB", (W, H), WHITE[:3])
        if bg.get("watermark"):
            wm = Image.open(bg["watermark"])
            slide.paste(wm, ((W - wm.width) // 2, (H - wm.height) // 2 - 40), wm)
        if bg.get("logo"):
            logo = Image.open(bg["logo"])
            slide.paste(logo, (W - logo.width, 0))
        d = ImageDraw.Draw(slide)
        q_font = font(self.sans, 62)
        opt_font = font(self.sans, 54)
        d.text((90, 80), bg["question"], font=q_font, fill=QTEXT)
        for i, opt in enumerate(bg.get("options", [])):
            d.text((90, 215 + i * 60), opt, font=opt_font, fill=QTEXT)
        return slide

    def _thank_you_image(self):
        f = font(self.kalam, 54)
        img = Image.new("RGBA", (420, 90), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((10, 10), "Thank you!", font=f,
                                 fill=(90, 107, 138, 255))
        return img

    # ---------- reveal timing ----------
    def frac_at(self, ln, t):
        img, spans, _, _, _, _ = self.rendered[ln["name"]]
        keys = ln["keys"]

        def seg_frac(n):
            return 0.0 if n <= 0 else spans["segs"][n - 1][1] / img.width

        if t <= keys[0][0]:
            return 0.0
        if t >= keys[-1][0]:
            return 1.0
        for (t0, n0), (t1, n1) in zip(keys, keys[1:]):
            if t0 <= t <= t1:
                if t1 == t0:
                    return seg_frac(n1)
                f0, f1 = seg_frac(n0), seg_frac(n1)
                return f0 + (f1 - f0) * (t - t0) / (t1 - t0)
        return 1.0

    # ---------- frame compositor ----------
    def compose(self, t):
        frame = self.qslide.copy()
        draw = ImageDraw.Draw(frame, "RGBA")
        pen = None
        for ln in self.plan["lines"]:
            img, spans, _, baseline, _, _ = self.rendered[ln["name"]]
            fr = self.frac_at(ln, t)
            if fr <= 0:
                continue
            x, y = ln["x"], ln["y"] - baseline
            if fr >= 1.0:
                frame.paste(img, (x, y), img)
            else:
                clip_w = int(fr * img.width)
                if clip_w > 0:
                    region = img.crop((0, 0, clip_w, img.height))
                    frame.paste(region, (x, y), region)
                pen = (x + clip_w, ln["y"] + 6, INK)
        ans = self.plan.get("answer")
        if ans:
            aln = next(l for l in self.plan["lines"] if l["name"] == ans["line"])
            img5, spans5, _, _, asc5, desc5 = self.rendered[ans["line"]]
            if ans["span"] in spans5 and t > ans["circle_at"]:
                cx0, cx1 = spans5[ans["span"]]
                pad = 26
                box = [aln["x"] + cx0 - pad, aln["y"] - asc5 - 12,
                       aln["x"] + cx1 + pad, aln["y"] + desc5 + 12]
                sweep = min(1.0, max(0.0, (t - ans["circle_at"]) / 0.6)) * 360
                if sweep > 0:
                    draw.arc(box, start=-90, end=-90 + sweep, fill=RED, width=6)
                if t >= ans["check_at"]:
                    chk = min(1.0, (t - ans["check_at"]) / 0.4)
                    x0 = box[2] + 18
                    y0 = aln["y"] - 30
                    pts = [(x0, y0 + 8), (x0 + 16, y0 + 26), (x0 + 44, y0 - 12)]
                    if chk < 1.0:
                        segs = [math.hypot(b[0] - a[0], b[1] - a[1])
                                for a, b in zip(pts, pts[1:])]
                        d = chk * sum(segs)
                        cur = pts[0]
                        for (a, b), L in zip(zip(pts, pts[1:]), segs):
                            if d <= 0:
                                break
                            step = min(L, d)
                            nx = a[0] + (b[0] - a[0]) * step / L
                            ny = a[1] + (b[1] - a[1]) * step / L
                            draw.line([cur, (nx, ny)], fill=GREEN, width=7)
                            cur = (nx, ny)
                            d -= step
                    else:
                        draw.line(pts, fill=GREEN, width=7, joint="curve")
        ty_at = self.plan.get("thank_you_at")
        if ty_at and t > ty_at:
            a = min(1.0, (t - ty_at) / 0.8)
            ty = self.ty_img.copy()
            alpha = ty.split()[3].point(lambda p: int(p * a))
            ty.putalpha(alpha)
            frame.paste(ty, (1420, 950), ty)
        if pen is not None:
            px, py, col = pen
            r = 11
            draw.ellipse([px - r, py - r, px + r, py + r], fill=col)
            draw.ellipse([px - 4, py - 4, px + 4, py + 4],
                         fill=(255, 255, 255, 255))
        return frame


def main():
    ap = argparse.ArgumentParser(description="Render an annotated video from a plan.")
    ap.add_argument("--plan", required=True, help="plan JSON (see examples/)")
    ap.add_argument("--audio", required=True, help="narration audio file")
    ap.add_argument("--out", required=True, help="output MP4 path")
    ap.add_argument("--assets", default=ASSETS, help="assets dir (fonts)")
    args = ap.parse_args()

    plan_dir = os.path.dirname(os.path.abspath(args.plan))
    with open(args.plan) as f:
        plan = json.load(f)

    # asset paths in the plan are relative to the plan file
    bg = plan["background"]
    for key in ("logo", "watermark", "path"):
        if bg.get(key) and not os.path.isabs(bg[key]):
            bg[key] = os.path.join(plan_dir, bg[key])

    r = Renderer(plan, assets_dir=args.assets)
    dur = plan["duration"]
    n_frames = int(dur * FPS)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "pipe:0",
           "-i", args.audio,
           "-filter:a", "loudnorm=I=-16:TP=-1.5:LRA=11",
           "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", "-shortest", args.out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n_frames):
            frame = r.compose(i / FPS)
            proc.stdin.write(frame.tobytes())
            if i % 300 == 0:
                print(f"frame {i}/{n_frames} t={i / FPS:.1f}s", flush=True)
    finally:
        proc.stdin.close()
        proc.wait()
    print("ffmpeg exit", proc.returncode)
    if proc.returncode != 0:
        sys.exit(1)
    print("done", args.out)


if __name__ == "__main__":
    main()
