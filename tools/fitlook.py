"""Fit the look to THIS reference: compare our raw clips with the reference shots and set warmth, skin tone, colour strength, softness and glow.
The base look was fitted by hand on one reel (its clips were 3 points too cold and 1.85x too sharp); here it is scaled to what each new reel needs."""
import os

import cv2
import numpy as np

from common import clip_path, grab, load, probe, read_img, real_shots, save


def facts(im):
    im = cv2.resize(im, (720, int(720 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)
    L, a, b = cv2.split(cv2.cvtColor(im.astype(np.float32) / 255, cv2.COLOR_BGR2Lab))
    C, h = np.hypot(a, b), np.degrees(np.arctan2(b, a))
    skin = (C > 14) & (C < 60) & (h > 15) & (h < 80) & (L > 35) & (L < 88)
    lap = cv2.Laplacian(cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (0, 0), .8), cv2.CV_32F).var()
    ok = skin.mean() > .02
    return [L.mean(), a.mean(), b.mean(), lap, np.median(h[skin]) if ok else np.nan, np.median(C[skin]) if ok else np.nan]


def fit(P, plan):
    ss = [s for s in real_shots(plan) if s.get('ref') and s['type'] in ('dialogue', 'reaction', 'cta') and not s.get('frame_text')]
    key = [[s['id'], s['ref'], os.path.getmtime(clip_path(P, s['id']))] for s in ss] + ['v1']
    f = os.path.join(P, 'edit', 'build', 'look.json')
    old = load(f)
    if old and old['key'] == key:
        return old['params']
    X = []
    for s in ss:
        r, c = read_img(os.path.join(P, 'ref', 'shots', s['ref'] + '_mid.jpg')), clip_path(P, s['id'])
        o = grab(c, probe(c)['duration'] / 2)
        if r is not None and o is not None:
            X.append((facts(r), facts(o)))
    p = {}
    if len(X) >= 3:
        X = np.array(X, np.float64)
        R, d = np.nanmedian(X[:, 0], 0), np.nanmedian(X[:, 0] - X[:, 1], 0)
        w = float(np.clip(d[2] / 3, 0, 1))                      # 1 = needs the full warmth of the base look, 0 = is already warm
        soft = float(np.clip((np.nanmedian(X[:, 1, 3] / X[:, 0, 3]) - 1) / .6, 0, 1))
        p = dict(warm_b=3 * w if d[2] > 0 else float(np.clip(d[2] * .35, -4, 0)), shadow_b=.6 * w, high_b=1.5 * w,
                 warm_a=float(np.clip((d[1] + 1.1) * .25, -2.5, 1)), gf_mix=.5 * soft, blur_mix=.35 * soft,
                 bloom_amount=.28 * float(np.clip(1 - (R[0] - 31) / 45, .45, 1)))
        if np.isfinite(R[4]) and np.isfinite(d[5]):
            p.update(skin_hue_target=float(np.clip(R[4] - 2, 38, 54)), chroma=float(np.clip(.95 * (R[5] / (R[5] - d[5])) / .927, .78, 1)))
        p = {k: round(v, 3) for k, v in p.items()}
    save(f, dict(key=key, shots=len(X), params=p))
    return p


if __name__ == '__main__':
    from common import get_plan, project_dir
    P = project_dir()
    print(fit(P, get_plan(P)))
