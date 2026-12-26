"""Put real app pictures on the plain white phone or laptop screen of a clip.
In plan.json, on the shot:  "screen": [[0.0, "screens/home.png"], [1.8, "screens/upload.png"]]     ([second in the clip, picture])
The clip must show a plain bright white screen. Writes screens/S16_hd.mp4 (2x size); the build uses it by itself."""
import os
import subprocess
import sys

import cv2
import numpy as np

from common import clip_path, contact, get_plan, probe, project_dir, read_img, real_shots, rel


def white(f):
    h = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
    m = ((h[..., 2] > 198) & (h[..., 1] < 48)).astype(np.uint8) * 255
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))


def order(p):
    p = np.asarray(p, np.float32)
    s, d = p.sum(1), np.diff(p, axis=1).ravel()
    return np.array([p[s.argmin()], p[d.argmin()], p[s.argmax()], p[d.argmax()]], np.float32)


def corners(comp):
    """fit the four sides of the screen, ignoring round corners and fingers"""
    c = max(cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
    box = order(cv2.boxPoints(cv2.minAreaRect(cv2.convexHull(c))))
    pts, lines = c.reshape(-1, 2).astype(np.float32), []
    for k in range(4):
        a, b = box[k], box[(k + 1) % 4]
        u = (b - a) / (np.linalg.norm(b - a) + 1e-6)
        t, off = (pts - a) @ u, np.abs((pts - a) @ np.array([-u[1], u[0]]))
        L = np.linalg.norm(b - a)
        q = pts[(t > .16 * L) & (t < .84 * L) & (off < .06 * L + 3)]
        if len(q) < 12:
            return box
        vx, vy, x, y = cv2.fitLine(q, cv2.DIST_HUBER, 0, .01, .01).ravel()
        lines.append((np.array([x, y]), np.array([vx, vy])))
    out = []
    for k in range(4):
        (p, u), (q, v) = lines[k - 1], lines[k]
        den = u[0] * v[1] - u[1] * v[0]
        if abs(den) < .15:
            return box
        out.append(p + u * ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / den)
    out = np.array(out, np.float32)
    return out if np.abs(out - box).max() < .16 * np.linalg.norm(box[0] - box[2]) else box


def main():
    P = project_dir()
    plan, rows = get_plan(P), []
    todo = [s for s in real_shots(plan) if s.get('screen')]
    if not todo:
        print('No shot has "screen" in plan.json: nothing to do.')
        return
    for s in todo:
        src = clip_path(P, s['id'])
        if not src:
            print(f"{s['id']}: the clip is missing"); continue
        ui = []
        for t, p in s['screen']:
            im = read_img(os.path.join(P, p))
            if im is None:
                print(f"STOP: {s['id']}: cannot open {p}"); sys.exit(1)
            ui.append((float(t), im))
        cap, F = cv2.VideoCapture(src), []
        while True:
            ok, f = cap.read()
            if not ok:
                break
            F.append(f)
        H, W = F[0].shape[:2]
        fps, Q, prev, lost = cap.get(5), [], None, 0
        ar0 = ui[0][1].shape[0] / ui[0][1].shape[1]
        for f in F:
            m = white(f)
            n, lab, stat, cen = cv2.connectedComponentsWithStats(m, 8)
            best = None
            for i in range(1, n):
                x, y, w, h, a = stat[i]
                if not .004 * W * H < a < .7 * W * H or a / (w * h) < .5:
                    continue
                sc = (0 if prev is None else np.linalg.norm(cen[i] - prev) / W * 6) + abs(np.log(h / w / ar0)) - 1.5 * a / (W * H)
                if best is None or sc < best[0]:
                    best = (sc, i)
            if best is None:
                Q.append(None); lost += 1; continue
            prev = cen[best[1]]
            Q.append(corners((lab == best[1]).astype(np.uint8) * 255))
        if lost > .1 * len(F):
            print(f"STOP: {s['id']}: the white screen was not found in {lost} of {len(F)} frames. Make the clip again: the screen must be plain bright white and stay in view.")
            sys.exit(1)
        ok = [i for i, q in enumerate(Q) if q is not None]
        Q = np.stack([Q[min(ok, key=lambda k: abs(k - i))] for i in range(len(Q))])
        pad = np.pad(Q, ((2, 2), (0, 0), (0, 0)), mode='edge')
        Q = np.median(np.stack([pad[i:len(pad) - 4 + i] for i in range(5)]), 0)      # throw out jumps, then smooth
        pad = np.pad(Q, ((1, 1), (0, 0), (0, 0)), mode='edge')
        Q = (pad[:-2] + 2 * pad[1:-1] + pad[2:]) / 4
        z = 2 if W <= 1100 else 1
        out = os.path.join(P, 'screens', s['id'] + '_hd.mp4')
        m709 = 'bt709' if probe(src).get('space') == 'bt709' else 'bt601'
        enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W * z}x{H * z}', '-r', f'{fps}', '-i', '-', '-i', src,
                                '-map', '0:v', '-map', '1:a?', '-vf', f'scale=out_color_matrix={m709}:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-crf', '13', '-preset', 'medium',
                                *(['-colorspace', 'bt709'] if m709 == 'bt709' else []), '-c:a', 'copy', out], stdin=subprocess.PIPE)
        pics = []
        for i, f in enumerate(F):
            t = i / fps
            im = [u for a, u in ui if a <= t + 1e-6 or a == ui[0][0]][-1]
            q = Q[i].astype(np.float32) * z
            tw = max(np.linalg.norm(q[0] - q[1]), 8)
            if im.shape[1] > tw * 1.4:                          # shrink first, so small text does not flicker
                im = cv2.resize(im, (int(tw * 1.25), int(im.shape[0] * tw * 1.25 / im.shape[1])), interpolation=cv2.INTER_AREA)
            h, w = im.shape[:2]
            big = cv2.resize(f, (W * z, H * z), interpolation=cv2.INTER_LANCZOS4) if z > 1 else f
            r = int(min(w, h) * (.10 if h > w else .02))
            a = np.zeros((h, w), np.uint8)
            cv2.rectangle(a, (r, 0), (w - r, h), 255, -1)
            cv2.rectangle(a, (0, r), (w, h - r), 255, -1)
            for x, y in ((r, r), (w - r - 1, r), (r, h - r - 1), (w - r - 1, h - r - 1)):
                cv2.circle(a, (x, y), r, 255, -1)
            M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), q)
            wu = cv2.warpPerspective(im, M, (W * z, H * z), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
            wa = cv2.warpPerspective(a, M, (W * z, H * z), flags=cv2.INTER_LINEAR).astype(np.float32) / 255
            wm = cv2.GaussianBlur(cv2.resize(cv2.dilate(white(f), np.ones((3, 3), np.uint8)), (W * z, H * z)), (0, 0), 1.2 * z).astype(np.float32) / 255   # fingers stay in front
            k = (wa * np.clip(wm * 1.25 - .12, 0, 1))[..., None]
            o = big * (1 - k) + (wu * .965 + 5) * k
            o = np.clip(o + .5, 0, 255).astype(np.uint8)
            enc.stdin.write(o.tobytes())
            if i in (0, len(F) // 3, 2 * len(F) // 3, len(F) - 1):
                pics.append(o)
        enc.stdin.close(); enc.wait()
        rows.append((s['id'], pics))
        print(f"{s['id']}: screen placed on {len(F)} frames -> {rel(out)}")
    for f in contact(rows, os.path.join(P, 'screens', 'check'), cell=520, per=3):
        print('LOOK at ' + rel(f) + ': does the app sit straight on the screen, with the fingers in front?')


if __name__ == '__main__':
    main()
