#!/usr/bin/env python3
"""Extend a short music excerpt to any length by looping it at its most seamless point.

usage: music_loop.py IN.(wav|mp3|mp4) OUT.wav --length 12 [--start 0.07] [--min-start 1.0] [--tail-guard 1.5]

Used twice in the Pixar dinner reel: the song we could not find online was taken from the reference reel's own audio
(6.6 s from the title card) and extended to 12 s for the montage; its Demucs instrumental (no_vocals) was extended to
75 s as the quiet bed under the dialogue. Method: log-spectrum band features (hop 10 ms); the 0.4 s right before the
excerpt's end is matched against every earlier position; the output plays the excerpt to its end, then jumps back to
the best match again and again with 60 ms equal-power crossfades. Prints the loop points.
"""
import argparse, subprocess, wave
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument('inp'); ap.add_argument('out')
ap.add_argument('--length', type=float, required=True, help='output seconds')
ap.add_argument('--start', type=float, default=0.0, help='skip this much of the input first (e.g. a cut before the hit)')
ap.add_argument('--min-start', type=float, default=1.0, help='the loop may not jump back earlier than this (s)')
ap.add_argument('--tail-guard', type=float, default=1.5, help='the loop start must be this far before the end (s) = the shortest loop; use 4.5 (two bars) for a bed under dialogue')
a = ap.parse_args()
sr = 48000
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.inp, '-vn', '-ac', '2', '-ar', str(sr), '-f', 'f32le', '-'], capture_output=True).stdout
st = np.frombuffer(raw, np.float32).reshape(-1, 2).copy()[int(a.start * sr):]
mono = st.mean(1); hop = 480; n = 2048; w = np.hanning(n)
fr = np.lib.stride_tricks.sliding_window_view(mono, n)[::hop] * w
S = np.log(np.abs(np.fft.rfft(fr, axis=1))[:, 4:700] + 1e-6)
edges = np.unique(np.geomspace(1, S.shape[1], 33).astype(int))
F = np.stack([S[:, x:y].mean(1) for x, y in zip(edges[:-1], edges[1:])], 1)
F = (F - F.mean(0)) / (F.std(0) + 1e-9)
L = len(F); win = 40; end = L - 5
lo, hi = win + int(a.min_start * sr / hop), end - int(a.tail_guard * sr / hop)
if hi <= lo:
    raise SystemExit('excerpt too short for these --min-start / --tail-guard values')
best = min((np.mean((F[c - win:c] - F[end - win:end]) ** 2), c) for c in range(lo, hi))
d, c = best; ts, te = c * hop / sr, end * hop / sr
print(f'loop: jump from {te:.3f}s back to {ts:.3f}s (loop {te - ts:.3f}s, distance {d:.3f}; lower is smoother)')
need = int(a.length * sr); xf = int(0.06 * sr)
out = st[:int(te * sr)].copy(); seg = st[int(ts * sr):int(te * sr)]
while len(out) < need:
    x = out[-xf:]; y = seg[:xf]; r = np.linspace(0, 1, xf)[:, None]
    out = np.concatenate([out[:-xf], x * np.cos(r * np.pi / 2) + y * np.sin(r * np.pi / 2), seg[xf:]])
out = out[:need]
with wave.open(a.out, 'wb') as wf:
    wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
    wf.writeframes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())
print('wrote', a.out, f'{a.length:.2f}s')
