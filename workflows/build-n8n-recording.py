#!/usr/bin/env python3
"""Build the n8n run recording: narrated slides (canvas, executions,
execution detail) + the video the workflow produced + end card.
Narration: same Indian TTS voice as the demo video.
Output: workflows/n8n-run/n8n-run-recording.mp4 (1920x1080, 30fps, -16 LUFS)
"""
import json, os, subprocess, sys
sys.path.insert(0, '/home/hatch/workspace/pw-annotation-assignment/engine')
from PIL import Image, ImageDraw, ImageFont

ROOT = '/home/hatch/workspace/pw-annotation-assignment'
RUN = os.path.join(ROOT, 'workflows', 'n8n-run')
VENV = '/home/hatch/workspace/video-production/venv/bin/python'
VOICE = 'avocado_v2:vd2_r8_rep1k_0369_v068_28k_g5k'
W, H = 1920, 1080

SENTENCES = [
    ("This is Auto-Annotator. Not a webpage, a real automation workflow in n8n.", 'canvas'),
    ("One webhook takes the question image, the teacher's narration, and the solution script.", 'canvas'),
    ("n8n saves the three inputs, then Whisper transcribes the narration, word by word.", 'executions'),
    ("The plan builder matches each solution line to the exact words that say it. The question is read first, so the writing never starts early.", 'detail'),
    ("The render engine draws each line in handwriting, in sync with the voice, circles the answer, and sends the finished video back.", 'detail'),
    ("Here is the run. Every node green, fifty-six seconds, two megabytes out.", 'detail'),
    ("And this is the video it produced. Watch the writing follow the voice.", 'clip'),
]

def sh(cmd, **kw):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(cmd, '\n', r.stdout, r.stderr); raise SystemExit(1)
    return r.stdout.strip()

# --- 1. narration TTS ---
text = '\n'.join(s for s, _ in SENTENCES)
open(os.path.join(RUN, 'narration.txt'), 'w').write(text)
sh(f"/opt/hatch/bin/tts speak --text-stdin --voice {VOICE} --output {RUN}/narration.mp3 < {RUN}/narration.txt")
print('narration done')

# --- 2. Whisper sentence times (same workaround as transcribe.py) ---
sh(f"{VENV} - <<'EOF'\n"
   f"import json, subprocess, numpy as np\n"
   f"from faster_whisper import WhisperModel\n"
   f"raw = subprocess.run(['ffmpeg','-v','error','-i','{RUN}/narration.mp3','-f','f32le','-ac','1','-ar','16000','-'], capture_output=True).stdout\n"
   f"pcm = np.frombuffer(raw, dtype=np.float32)\n"
   f"model = WhisperModel('base')\n"
   f"segs, _ = model.transcribe(pcm, language='en', word_timestamps=False)\n"
   f"out = [dict(text=s.text.strip(), start=s.start, end=s.end) for s in segs]\n"
   f"json.dump(out, open('{RUN}/narration-segments.json','w'), indent=1)\n"
   f"print('segments:', len(out))\n"
   f"EOF")
segs = json.load(open(os.path.join(RUN, 'narration-segments.json')))
for s in segs:
    print(f"  {s['start']:.1f}-{s['end']:.1f}  {s['text']}")

# --- 3. slides ---
def crop_shot(name, y0=60):
    im = Image.open(os.path.join(RUN, name)).convert('RGB')
    return im.crop((0, y0, W, y0 + H))

crop_shot('01-canvas.png').save(os.path.join(RUN, 'slide-canvas.jpg'), quality=90)
crop_shot('02-executions.png').save(os.path.join(RUN, 'slide-executions.jpg'), quality=90)
crop_shot('03-execution-detail.png').save(os.path.join(RUN, 'slide-detail.jpg'), quality=90)

# end card
card = Image.new('RGB', (W, H), (20, 27, 61))
d = ImageDraw.Draw(card)
try:
    f_big = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 84)
    f_med = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 44)
except Exception:
    f_big = f_med = ImageFont.load_default()
d.text((140, 380), 'Auto-Annotator', fill=(200, 155, 60), font=f_big)
d.text((140, 500), 'n8n workflow + code', fill=(255, 255, 255), font=f_med)
d.text((140, 580), 'github.com/devansh0005/pw-auto-annotator', fill=(180, 190, 220), font=f_med)
card.save(os.path.join(RUN, 'slide-end.jpg'), quality=90)
print('slides done')

# sentence -> slide timing: Whisper merged/split a couple of sentences, so the
# slide boundaries are fixed from the measured segment times (see the log):
#   0-8.5 canvas, 8.5-15 canvas, 15-22 executions, 22-28 detail, 28-33 detail,
#   33-52 detail (last slide runs through "And this is the video it produced").
# The final narration line ("Watch the writing follow the voice") is dropped —
# the clip's own audio starts clean at 52s.
CLIP_SRC = '/tmp/annotate-job/webhook-output.mp4'
CLIP_START, CLIP_LEN = 14.0, 31.0
SLIDE_DURS = [8.5, 6.5, 7.0, 6.0, 5.0, 19.0]
SLIDE_IMGS = ['slide-canvas.jpg', 'slide-canvas.jpg', 'slide-executions.jpg',
              'slide-detail.jpg', 'slide-detail.jpg', 'slide-detail.jpg']
NARR_TRIM = 52.0
for img, dur in zip(SLIDE_IMGS, SLIDE_DURS):
    print(f'  slide {img} {dur:.1f}s')

# video: loop each image for its duration, then the clip, then the end card (3s)
inputs = []
filters = []
for j, (img, dur) in enumerate(zip(SLIDE_IMGS, SLIDE_DURS)):
    inputs += ['-loop', '1', '-t', f'{dur:.2f}', '-i', os.path.join(RUN, img)]
clip_idx = len(SLIDE_IMGS)
inputs += ['-ss', str(CLIP_START), '-t', str(CLIP_LEN), '-i', CLIP_SRC]
inputs += ['-loop', '1', '-t', '3', '-i', os.path.join(RUN, 'slide-end.jpg')]
n_in = len(SLIDE_IMGS) + 2
# scale everything to 1920x1080, 30fps
for j in range(n_in):
    filters.append(f'[{j}:v]scale=1920:1080,fps=30,format=yuv420p[v{j}]')
concat = ''.join(f'[v{j}]' for j in range(n_in)) + f'concat=n={n_in}:v=1:a=0[vout]'
# audio: narration for the slides part, then clip audio, then silence
# input order: slides 0-5, clip 6, end card 7, narration 8
slides_dur = sum(SLIDE_DURS)
narr_idx = n_in
filters.append(f'[{narr_idx}:a]atrim=0:{NARR_TRIM:.2f},asetpts=PTS-STARTPTS[anarr]')
filters.append(f'[{clip_idx}:a]atrim=0:{CLIP_LEN},asetpts=PTS-STARTPTS[aclip]')
filters.append(f'anullsrc=r=48000:cl=stereo,atrim=0:3,asetpts=PTS-STARTPTS[asil]')
filters.append('[anarr][aclip][asil]concat=n=3:v=0:a=1[aout]')
filters.append('[aout]loudnorm=I=-16:TP=-1.5:LRA=11[aout2]')
fc = ';'.join(filters + [concat])
sh(f"ffmpeg -y -v error {' '.join(inputs)} -i {RUN}/narration.mp3 "
   f"-filter_complex \"{fc}\" -map '[vout]' -map '[aout2]' "
   f"-c:v libx264 -preset medium -crf 20 -c:a aac -b:a 160k "
   f"{RUN}/n8n-run-recording.mp4")
print('recording built')
print(sh(f"ffprobe -v error -show_entries format=duration,size -of default=nw=1 {RUN}/n8n-run-recording.mp4"))
