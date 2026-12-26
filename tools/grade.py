#!/usr/bin/env python3
"""
grade.py - "reference look" finishing pass for a pixar-reel edit (fitted on the @shaxx.ai Pixar dinner reel).

    python grade.py IN.mp4 OUT.mp4 [--strength 1.0] [--params grade.json] [--timeline edit/build/timeline.json]

Streams a square video of any size through ffmpeg pipes, grades every frame
with OpenCV/numpy and writes H.264 crf 14 yuv420p at the same fps and frame
count, copying the audio. Spatial parameters are defined at 720 px (the
reference's size) and scale with the frame width.

Pipeline (each step is fitted to ref/slide_01.mp4, see look/analysis/):
  1. detail  - edge-aware texture smoothing (self-guided filter on luma) plus
               a light gaussian blend: removes the crisp "AI render" micro
               detail down to the reference's level (Laplacian var ~2x -> ~1x).
  2. glow    - highlight bloom in linear light (soft-knee threshold, three
               radii, slightly warm) plus a faint diffusion veil (Pro-Mist).
  3. tone    - fitted L* curve: lifted toe, brighter upper mids, soft
               highlight shoulder (whites top out ~238 like the reference).
  4. colour  - Lab: skin/orange hues pulled from pink-red toward golden peach,
               warmer overall (+b, slightly -a), shadow purple -> maroon,
               small chroma trim.
  5. finish  - optional vignette (off: the reference has none) and a faint
               luma grain used as dither against banding.
--strength scales every step (0 = untouched, 1 = fitted look).
"""
import argparse, json, os, subprocess, sys, time
import numpy as np
import cv2

# ----------------------------------------------------------------------------
# Fitted defaults (720-px basis). See look/analysis/fit_*.py and the report.
# ----------------------------------------------------------------------------
DEFAULTS = {
    # 1. detail
    "gf_radius": 2.0,      # guided-filter radius (px @720)
    "gf_eps": 0.0015,      # guided-filter eps (luma 0..1 squared) ~ 10 levels
    "gf_mix": 0.50,        # how much of the edge-aware smoothing to apply
    "blur_sigma": 0.85,    # gaussian softening sigma (px @720)
    "blur_mix": 0.35,      # gaussian blend amount
    # 2. glow (linear light)
    "bloom_thresh": 0.30,  # soft-knee start (linear luminance)
    "bloom_knee": 0.45,    # knee width
    "bloom_amount": 0.28,  # added bloom energy
    "bloom_sigmas": [5.0, 16.0, 45.0],   # px @720
    "bloom_weights": [0.45, 0.35, 0.20],
    "bloom_tint": [1.0, 0.96, 0.90],     # R, G, B multipliers (warm)
    "bloom_area_k": 1.0,   # suppress bloom from large bright areas (0 = off)
    "bloom_area_sigma": 10.0,  # px @720 neighbourhood used to judge "large"
    "bloom_area_floor": 0.4,   # min bloom kept inside large bright areas
    "veil_amount": 0.06,   # diffusion veil: mix toward a wide blur (lifts shadows next to lights)
    "veil_sigma": 24.0,    # px @720
    # 3. tone curve on L* (0..100): control points (in -> out), monotone cubic
    "tone_x": [0, 3, 6, 10, 16, 24, 34, 45, 56, 66, 76, 85, 91, 96, 100],
    "tone_y": [0, 1.8, 5.8, 10.7, 15.5, 23.0, 34.3, 48.9, 62.0, 70.5, 79.1, 85.4, 88.7, 92.4, 95.4],
    # 4. colour (Lab)
    "skin_hue_target": 50.0,   # deg (Lab hue angle); ref skin ~46-48, ours ~37-41
    "skin_hue_width": 45.0,    # deg half window
    "skin_hue_pull": 0.55,     # fraction of the distance to the target (red side)
    "skin_hue_pull_yellow": 0.25,  # same, on the yellow side of the target
    "warm_b": 3.0,             # + b* (yellow)
    "warm_a": 0.0,             # + a* (negative = less magenta)
    "shadow_b": 0.6,           # extra + b* in shadows (purple -> maroon)
    "high_b": 1.5,             # extra + b* in highlights (creamy whites)
    "chroma": 0.95,            # global chroma scale
    "chroma_lowmid": 1.0,      # extra scale around L* 30
    "chroma_shadow": 0.90,     # extra scale toward L* 0 (ramp 15 -> 0)
    "chroma_high": 0.88,       # extra scale for L* > 62 (ramp to 80)
    # 5. finish
    "vignette": 0.0,           # 0 = off (fit: reference corners = ours)
    "grain": 0.40,             # luma grain std in 8-bit levels (dither)
    "grain_sigma": 0.6,        # grain softness (px @720)
}

# Optional per-group tweaks keyed by clip name (only used with --timeline). None by default: a project
# defines its groups in its --params json, e.g. a darker set that needs its mids lifted ~3 L*:
#   {"group_tweaks": {"restroom": {"clips": ["V09", "V12", "V13", "V14A", "V14B"], "mid_lift": 3}}}
# (Pixar dinner: the black-marble restroom was darker than the reference's beige one: set design, so only
# a small mid lift there, never a stronger global look.)
GROUP_TWEAKS = {}


def monotone_lut(xs, ys, n=4096, lo=0.0, hi=100.0):
    """Fritsch-Carlson monotone cubic through (xs, ys) sampled on n points."""
    xs = np.asarray(xs, np.float64); ys = np.asarray(ys, np.float64)
    h = np.diff(xs); d = np.diff(ys) / h
    m = np.zeros_like(xs)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1 = 2 * h[i] + h[i - 1]; w2 = h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    t = np.linspace(lo, hi, n)
    k = np.clip(np.searchsorted(xs, t) - 1, 0, len(xs) - 2)
    dx = h[k]; s = (t - xs[k]) / dx
    h00 = 2 * s**3 - 3 * s**2 + 1; h10 = s**3 - 2 * s**2 + s
    h01 = -2 * s**3 + 3 * s**2; h11 = s**3 - s**2
    y = h00 * ys[k] + h10 * dx * m[k] + h01 * ys[k + 1] + h11 * dx * m[k + 1]
    return t.astype(np.float32), y.astype(np.float32)


class Grader:
    def __init__(self, width, height, strength=1.0, params=None, seed=7):
        self.W, self.H = width, height
        self.s = float(strength)
        P = dict(DEFAULTS)
        if params:
            P.update(params)
        self.P = P
        self.px = width / 720.0
        s = self.s
        # tone LUT (blend curve toward identity by strength)
        tx, ty = monotone_lut(P["tone_x"], P["tone_y"])
        self.tone_lut = (tx + (ty - tx) * s).astype(np.float32)
        self.tone_scale = (len(tx) - 1) / 100.0
        # grain bank
        rng = np.random.default_rng(seed)
        self.grain_bank = []
        if P["grain"] > 0 and s > 0:
            for _ in range(6):
                g = rng.standard_normal((height, width)).astype(np.float32)
                gs = P["grain_sigma"] * self.px
                if gs > 0.2:
                    g = cv2.GaussianBlur(g, (0, 0), gs)
                g /= max(1e-6, g.std())
                self.grain_bank.append(g)
        self.rng = rng
        # vignette mask
        self.vig = None
        if P["vignette"] > 0 and s > 0:
            yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
            r = np.sqrt(((xx - width / 2) / (width / 2)) ** 2 + ((yy - height / 2) / (height / 2)) ** 2) / np.sqrt(2)
            self.vig = (1.0 - P["vignette"] * s * np.clip((r - 0.35) / 0.65, 0, 1) ** 2).astype(np.float32)
        self.mid_lift = 0.0

    # -- 1. detail ------------------------------------------------------------
    def _detail(self, x):
        P, s = self.P, self.s
        Y = cv2.cvtColor(x, cv2.COLOR_BGR2GRAY)
        Ys = Y
        if P["gf_mix"] > 0:
            r = max(1, int(round(P["gf_radius"] * self.px)))
            k = (2 * r + 1, 2 * r + 1)
            mI = cv2.boxFilter(Y, -1, k, borderType=cv2.BORDER_REFLECT)
            mII = cv2.boxFilter(Y * Y, -1, k, borderType=cv2.BORDER_REFLECT)
            var = mII - mI * mI
            a = var / (var + P["gf_eps"])
            b = mI - a * mI
            q = cv2.boxFilter(a, -1, k, borderType=cv2.BORDER_REFLECT) * Y + cv2.boxFilter(b, -1, k, borderType=cv2.BORDER_REFLECT)
            Ys = Y + (q - Y) * (P["gf_mix"] * s)
        if P["blur_mix"] > 0:
            g = cv2.GaussianBlur(Ys, (0, 0), P["blur_sigma"] * self.px)
            Ys = Ys + (g - Ys) * (P["blur_mix"] * s)
        d = Ys - Y
        return x + d[..., None]

    # -- 2. glow --------------------------------------------------------------
    def _glow(self, x):
        P, s = self.P, self.s
        if P["bloom_amount"] <= 0 and P["veil_amount"] <= 0:
            return x
        lin = cv2.pow(np.clip(x, 0, 1), 2.2)
        f = 4 if self.W >= 640 else 2
        sw, sh = max(8, self.W // f), max(8, self.H // f)
        small = cv2.resize(lin, (sw, sh), interpolation=cv2.INTER_AREA)
        add = np.zeros_like(small)
        if P["bloom_amount"] > 0:
            lum = small[..., 0] * 0.0722 + small[..., 1] * 0.7152 + small[..., 2] * 0.2126
            w = np.clip((lum - P["bloom_thresh"]) / P["bloom_knee"], 0, 1)
            w = w * w * (3 - 2 * w)
            if P["bloom_area_k"] > 0:
                # point lights glow, big bright surfaces (phone screens, tablecloths) much less
                m = cv2.GaussianBlur(w, (0, 0), P["bloom_area_sigma"] * self.px / f)
                w = w * np.clip(1 - P["bloom_area_k"] * np.clip((m - 0.3) / 0.6, 0, 1), P["bloom_area_floor"], 1)
            bright = small * w[..., None]
            for sg, wt in zip(P["bloom_sigmas"], P["bloom_weights"]):
                add += cv2.GaussianBlur(bright, (0, 0), sg * self.px / f) * wt
            tint = np.array(P["bloom_tint"][::-1], np.float32)  # BGR order
            add *= tint * (P["bloom_amount"] * s)
        if P["veil_amount"] > 0:
            veil = cv2.GaussianBlur(small, (0, 0), P["veil_sigma"] * self.px / f)
            # mix toward the wide blur only where it is brighter (light spills, never darkens)
            add += np.maximum(veil - small, 0) * (P["veil_amount"] * s)
        add = cv2.resize(add, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        lin = lin + add
        # soft-clip so bloom never hard-clips (compress only above 0.9)
        over = lin > 0.9
        if over.any():
            lin = np.where(over, 0.9 + 0.1 * np.tanh((lin - 0.9) / 0.1), lin)
        return cv2.pow(lin, 1 / 2.2)

    # -- 3 + 4. tone + colour (Lab) --------------------------------------------
    def _tone_color(self, x):
        P, s = self.P, self.s
        lab = cv2.cvtColor(np.clip(x, 0, 1), cv2.COLOR_BGR2Lab)
        L, a, b = cv2.split(lab)
        # tone curve on L*
        idx = np.clip(L * self.tone_scale, 0, len(self.tone_lut) - 1).astype(np.int32)
        L2 = self.tone_lut[idx]
        if self.mid_lift:
            L2 = L2 + self.mid_lift * s * np.sin(np.clip(L2 / 100.0, 0, 1) * np.pi) ** 1.5
        # polar
        C, h = cv2.cartToPolar(a, b, angleInDegrees=True)
        # skin / warm-hue pull toward a golden peach
        if P["skin_hue_pull"] > 0:
            t0, W = P["skin_hue_target"], P["skin_hue_width"]
            dh = ((h - t0 + 180.0) % 360.0) - 180.0      # signed distance to target
            w = np.cos(np.clip(np.abs(dh) / W, 0, 1) * (np.pi / 2)) ** 2
            pull = np.where(dh < 0, P["skin_hue_pull"], P["skin_hue_pull_yellow"]).astype(np.float32)
            cw = np.clip((C - 4.0) / 10.0, 0, 1)        # leave near-neutrals alone
            h = h - dh * w * pull * cw * s
        # chroma trim (extra in low mids)
        lm = np.clip(1 - np.abs(L2 - 30.0) / 18.0, 0, 1)
        shw = np.clip(1 - L2 / 15.0, 0, 1)
        hiw = np.clip((L2 - 62.0) / 18.0, 0, 1)
        cs = P["chroma"] * (1 + (P["chroma_lowmid"] - 1) * lm) * (1 + (P["chroma_shadow"] - 1) * shw) * (1 + (P["chroma_high"] - 1) * hiw)
        C = C * (1 + (cs - 1) * s)
        a2, b2 = cv2.polarToCart(C, h, angleInDegrees=True)
        # warmth: + b, - a ; shadows get an extra push (purple -> maroon)
        ramp = np.clip(L2 / 8.0, 0, 1)                 # keep true black neutral
        sh = np.clip(1 - L2 / 30.0, 0, 1) * ramp
        hi = np.clip((L2 - 96.0) / 4.0, 0, 1)          # keep pure white neutral
        hw = np.clip((L2 - 60.0) / 20.0, 0, 1) * (1 - hi)
        b2 = b2 + (P["warm_b"] * ramp * (1 - hi) + P["shadow_b"] * sh + P["high_b"] * hw) * s
        a2 = a2 + (P["warm_a"] * ramp * (1 - hi)) * s
        out = cv2.cvtColor(cv2.merge([L2, a2, b2]), cv2.COLOR_Lab2BGR)
        return out

    # -- 5. finish ------------------------------------------------------------
    def _finish(self, x):
        if self.vig is not None:
            x = x * self.vig[..., None]
        if self.grain_bank:
            g = self.grain_bank[self.rng.integers(len(self.grain_bank))]
            if self.rng.random() < 0.5:
                g = g[::-1]
            if self.rng.random() < 0.5:
                g = g[:, ::-1]
            # luma-only, a bit weaker in deep shadows and highlights
            x = x + (g * (self.P["grain"] * self.s / 255.0))[..., None]
        return x

    def frame(self, bgr8):
        if self.s <= 0:
            return bgr8
        x = bgr8.astype(np.float32) * (1.0 / 255.0)
        x = self._detail(x)
        x = self._glow(x)
        x = self._tone_color(x)
        x = self._finish(x)
        return np.clip(x * 255.0 + 0.5, 0, 255).astype(np.uint8)


# ----------------------------------------------------------------------------
# video I/O
# ----------------------------------------------------------------------------
def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,color_space,color_primaries,color_transfer,color_range",
                          "-of", "json", path], capture_output=True, text=True, check=True)
    st = json.loads(out.stdout)["streams"][0]
    has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip() != ""
    return st, has_audio


def load_timeline(path, fps):
    """Returns per-frame list of clip names from an edit timeline json (src/start/dur)."""
    with open(path) as f:
        tl = json.load(f)
    return [(seg["start"], seg["start"] + seg["dur"], seg["src"]) for seg in tl]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--params", help="json file overriding DEFAULTS")
    ap.add_argument("--timeline", help="edit timeline json (src/start/dur) to enable per-group tweaks")
    ap.add_argument("--timeline-offset", type=float, default=0.0, help="input t=0 corresponds to this timeline time")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--preset", default="medium")
    args = ap.parse_args()

    cv2.setNumThreads(args.threads)
    st, has_audio = probe(args.inp)
    W, H = int(st["width"]), int(st["height"])
    fps = st.get("r_frame_rate") or st.get("avg_frame_rate")
    params = json.load(open(args.params)) if args.params else None
    if params and "group_tweaks" in params:
        for k, v in params.pop("group_tweaks").items():
            GROUP_TWEAKS.setdefault(k, {"clips": []}).update(v)
    G = Grader(W, H, args.strength, params)

    cs = (st.get("color_space") or "").lower()
    matrix = "bt709" if cs == "bt709" else "bt601"
    tags = []
    for k, flag in [("color_primaries", "-color_primaries"), ("color_transfer", "-color_trc"), ("color_space", "-colorspace")]:
        v = st.get(k)
        if v and v != "unknown":
            tags += [flag, v]
    tags += ["-color_range", "tv"]

    timeline = load_timeline(args.timeline, fps) if args.timeline else None
    num, den = (fps.split("/") + ["1"])[:2]
    fps_f = float(num) / float(den)

    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", args.inp, "-map", "0:v:0", "-fps_mode", "passthrough",
                            "-vf", f"scale=in_color_matrix={matrix}:in_range=tv,format=bgr24",
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    enc_cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", fps, "-i", "-"]
    if has_audio:
        enc_cmd += ["-i", args.inp, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "copy"]
    else:
        enc_cmd += ["-map", "0:v:0"]
    enc_cmd += ["-vf", f"scale=out_color_matrix={matrix}:out_range=tv,format=yuv420p",
                "-c:v", "libx264", "-crf", str(args.crf), "-preset", args.preset, "-pix_fmt", "yuv420p",
                "-threads", str(args.threads), *tags, "-movflags", "+faststart", args.out]
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)

    fsize = W * H * 3
    n = 0; t0 = time.time()
    while True:
        buf = dec.stdout.read(fsize)
        if len(buf) < fsize:
            break
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        if timeline is not None:
            t = args.timeline_offset + n / fps_f
            src = next((s for a, b, s in timeline if a <= t < b), None)
            lift = 0.0
            for g in GROUP_TWEAKS.values():
                if src in g["clips"]:
                    lift = g.get("mid_lift", 0.0)
            G.mid_lift = lift
        enc.stdin.write(G.frame(img).tobytes())
        n += 1
    enc.stdin.close(); enc.wait(); dec.wait()
    dt = time.time() - t0
    print(f"graded {n} frames {W}x{H} @ {fps} in {dt:.1f}s ({dt / max(1, n) * 1000:.0f} ms/frame, "
          f"{dt / max(1e-6, n / fps_f):.2f} s per 1 s of video)")


if __name__ == "__main__":
    main()
