#!/usr/bin/env python3
"""Transcribe a narration file to word-level timestamps (words.json).

Uses faster-whisper locally — no API, no upload. The word timings are what
the annotation plan is built from: each solution line is keyed to the exact
moment the teacher says it.

Usage:
    python transcribe.py --audio examples/algebra-narration.mp3 \
        --out examples/algebra-words.json [--model base]

Note: faster-whisper's decode_audio breaks on some av builds, so audio is
decoded to raw PCM with ffmpeg first and passed in as a numpy array.
"""
import argparse
import json
import subprocess

import numpy as np
from faster_whisper import WhisperModel


def decode_pcm(path, sr=16000):
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", path,
         "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="base")
    args = ap.parse_args()

    audio = decode_pcm(args.audio)
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio, word_timestamps=True, language="en")
    words = []
    for seg in segments:
        for w in seg.words:
            words.append({"word": w.word.strip(),
                          "start": round(w.start, 2),
                          "end": round(w.end, 2)})
    with open(args.out, "w") as f:
        json.dump({"words": words}, f, indent=1)
    print(f"{len(words)} words -> {args.out}")


if __name__ == "__main__":
    main()
