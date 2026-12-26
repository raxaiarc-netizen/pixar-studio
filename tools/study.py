"""Measure the reference: picture layout, shots, camera, words, sound, light. Writes ref/ and a first plan.json."""
import os
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import cv2
import numpy as np

from common import audio, contact, ff, probe, project_dir, rel, save, transcribe, write_img


def read_small(path, width=240):
    c = cv2.VideoCapture(path)
    fps = c.get(cv2.CAP_PROP_FPS)
    out = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        out.append(cv2.resize(f, (width, int(round(f.shape[0] * width / f.shape[1]))), interpolation=cv2.INTER_AREA))
    c.release()
    return np.stack(out), fps


def picture_box(A):
    """the part that holds the picture, without black or plain borders, as fractions y0 y1 x0 x1"""
    m = A[::max(1, len(A) // 60)].astype(np.float32)
    on = (m.std(0).mean(2) > 6) & (m.max(0).mean(2) > 24)      # borders do not change over time
    r, c = np.flatnonzero(on.mean(1) > 0.25), np.flatnonzero(on.mean(0) > 0.25)
    H, W = on.shape
    if len(r) < H * 0.2 or len(c) < W * 0.2:
        return 0.0, 1.0, 0.0, 1.0
    y0, y1, x0, x1 = r[0] / H, (r[-1] + 1) / H, c[0] / W, (c[-1] + 1) / W
    if y1 - y0 > 0.94:
        y0, y1 = 0.0, 1.0
    if x1 - x0 > 0.94:
        x0, x1 = 0.0, 1.0
    return y0, y1, x0, x1


def find_cuts(A, fps):
    d = np.abs(np.diff(A.astype(np.int16), axis=0)).mean((1, 2, 3))
    h = np.stack([np.concatenate([np.histogram(f[..., k], 24, (0, 256))[0] for k in range(3)]) for f in A]).astype(np.float32)
    h /= h.sum(1, keepdims=True)
    hd = np.abs(np.diff(h, axis=0)).sum(1)
    cuts, gap = [0], max(4, int(0.2 * fps))
    for k in range(len(d)):
        near = np.r_[d[max(0, k - 6):k], d[k + 1:k + 7]]
        m = np.median(near) if len(near) else 0
        if d[k] > max(9, 3.2 * m) and (hd[k] > 0.18 or d[k] > 28) and k + 1 - cuts[-1] >= gap:
            cuts.append(k + 1)
    if len(A) - cuts[-1] < gap and len(cuts) > 1:
        cuts.pop()
    return cuts + [len(A)]


def alike(a, b):
    """how much two small frames show the same picture (1 = the same)"""
    x, y = (cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32).ravel() for f in (a, b))
    return float(np.corrcoef(x, y)[0, 1]) if x.std() > 1 and y.std() > 1 else 0.0


def join_splinters(A, cuts, fps):
    """a piece under half a second that shows the same picture as its neighbour is a jump inside one shot, not a shot of its own"""
    cuts, i = list(cuts), 1
    while i < len(cuts) - 1:
        a, c, b = cuts[i - 1], cuts[i], cuts[i + 1]
        if min(c - a, b - c) < .5 * fps and alike(A[c - 1], A[c]) > .8:
            cuts.pop(i)
        else:
            i += 1
    return cuts


def share_words(words, spans):
    """every sentence goes completely to the shot that holds most of it: a sentence may never be broken over two clips"""
    out, sent = [[] for _ in spans], []

    def give():
        if sent:
            m = [sum(a <= (w['start'] + w['end']) / 2 < b for w in sent) for a, b in spans]
            out[int(np.argmax(m)) if max(m) else -1].extend(sent)
            sent.clear()
    for w in words:
        if sent and w['start'] - sent[-1]['end'] > .9:
            give()
        sent.append(w)
        if w['w'][-1:] in '.?!':
            give()
    give()
    return [' '.join(w['w'] for w in o) for o in out]


def camera(gray, fps):
    """follow the background: how did the camera move from the first to the last frame of the shot"""
    cv2.setNumThreads(1)
    M, st, jit, fail = np.eye(3), max(1, round(fps / 8)), [], 0
    H, W = gray[0].shape
    for i in range(0, len(gray) - st, st):
        q = cv2.goodFeaturesToTrack(gray[i], 300, .01, 6)
        if q is None or len(q) < 12:
            continue
        r, s, _ = cv2.calcOpticalFlowPyrLK(gray[i], gray[i + st], q, None)
        s = s.ravel() == 1
        if s.sum() < 12:
            fail += 1
            continue
        T, inl = cv2.estimateAffinePartial2D(q[s], r[s], method=cv2.RANSAC, ransacReprojThreshold=.7)
        if T is None or inl.mean() < .35:
            fail += 1
            continue
        M = np.vstack([T, [0, 0, 1]]) @ M
        jit.append(np.hypot(T[0, 2], T[1, 2]) / W)
    z = float(np.hypot(M[0, 0], M[1, 0]))
    c = M @ [W / 2, H / 2, 1]
    dx, dy = float((c[0] - W / 2) / W), float((c[1] - H / 2) / H)
    a, b = (cv2.resize(gray[i], (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32).ravel() for i in (0, -1))
    if fail >= 2 and np.corrcoef(a, b)[0, 1] < .35:             # the picture is a different one at the end, and the way there was a blur
        lab = 'fast move'
    elif abs(z - 1) < .03 and max(abs(dx), abs(dy)) < .03:
        lab = 'handheld' if len(jit) > 3 and np.median(jit) > .006 else 'locked'
    elif z >= 1.03:
        lab = 'slow push-in' if z < 1.2 else 'push-in'
    elif z <= .97:
        lab = 'pull-out'
    elif abs(dx) >= abs(dy):
        lab = 'pan right' if dx < 0 else 'pan left'
    else:
        lab = 'tilt down' if dy < 0 else 'tilt up'
    return dict(move=lab, zoom=round(z, 3), dx=round(dx, 3), dy=round(dy, 3))


def _cam(job):
    return camera(*job)


def level(x):
    return float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)) if len(x) else -99.0


def sound(path, words, dur):
    x = audio(path, sr=16000, ch=1)
    talk = np.zeros(len(x), bool)
    for w in words:
        talk[int(max(0, w['start'] - .08) * 16000):int((w['end'] + .15) * 16000)] = True
    gap, v = x[~talk], level(x[talk])
    per = [round(level(x[int(t * 16000):int((t + 1) * 16000)]), 1) for t in range(int(dur))]
    g = [level(gap[i:i + 1600]) for i in range(0, max(0, len(gap) - 1600), 1600)]
    quiet = float(np.percentile(g, 25)) if g else -99.0
    song = [t for t in range(int(dur)) if per[t] > v - 8 and not any(w['start'] < t + 1 and w['end'] > t for w in words)]
    return dict(voice_db=round(v, 1), background_db=round(quiet, 1), background_under_voice_db=round(v - quiet, 1),
                loudness_per_second=per, music_alone_seconds=song)


def first_plan(st):
    T = 'TODO'
    out = []
    for s in st['shots']:
        if s['brightness'] < 6 and not s['words']:
            out.append(dict(id=s['id'], ref=s['id'], type='card', text=T))
            continue
        out.append(dict(id=s['id'], ref=s['id'], type='dialogue' if s['words'] else T, set=T, characters=[], framing=T, first_frame=T, action=T,
                        lines=[dict(who=T, say=s['words'])] if s['words'] else [],
                        camera=s['camera']['move'] if s['camera']['move'] not in ('handheld', 'fast move') else 'locked',
                        last_frame='', sound=T, frame_text='', sfx=[]))
    return dict(title=T, story=T, changes=T, language=st['language'], layout=st['layout'],
                style='3D Pixar-style animated film, stylized proportions, big expressive eyes, smooth skin, glossy cinematic render, '
                      'warm filmic light, shallow depth of field, never photoreal',
                sets={T: T}, characters={T: dict(role=T, look=T, outfit=T, voice=T, expressions=[T, T, T, T], ref_shot='S01')},
                shots=out, music=dict(mode=T), captions=dict(y=0.5))


def main():
    P = project_dir()
    src = os.path.join(P, 'ref', 'reference.mp4')
    info = probe(src)
    dur = info['duration']
    lang = next((sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == '--lang'), 'en')
    print(f'Studying {dur:.1f} s of video ...', flush=True)
    with ThreadPoolExecutor(2) as ex:
        fw = ex.submit(transcribe, src, lang) if info['audio'] else None
        A, fps = read_small(src)
        words = fw.result() if fw else []
    y0, y1, x0, x1 = picture_box(A)
    H, W = A.shape[1:3]
    B = A[:, int(round(y0 * H)):int(round(y1 * H)), int(round(x0 * W)):int(round(x1 * W))]
    asp = (x1 - x0) * info['w'] / ((y1 - y0) * info['h'])
    layout = 'square' if 0.85 < asp < 1.18 else 'vertical' if asp <= 0.85 else 'landscape'
    cuts = join_splinters(B, find_cuts(B, fps), fps)
    pairs = list(zip(cuts, cuts[1:]))
    with ProcessPoolExecutor(min(6, os.cpu_count() or 2)) as ex:
        cams = list(ex.map(_cam, [([cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in B[a:b]], fps) for a, b in pairs]))
    d = os.path.join(P, 'ref', 'shots')
    os.makedirs(d, exist_ok=True)
    box = [int(round(v)) for v in (x0 * info['w'], y0 * info['h'], x1 * info['w'], y1 * info['h'])]
    want, S = {}, []
    said = share_words(words, [(a / fps, b / fps) for a, b in pairs])
    for i, (a, b) in enumerate(pairs):
        sid, e = f'S{i + 1:02d}', 1 if b - a > 6 else 0         # stay clear of blended frames at the cut
        for tag, k in (('first', a + e), ('mid', (a + b) // 2), ('last', b - 1 - e)):
            want.setdefault(k, []).append((sid, tag))
        lab = cv2.cvtColor(B[a:b:max(1, (b - a) // 6)].reshape(-1, B.shape[2], 3), cv2.COLOR_BGR2Lab)
        S.append(dict(id=sid, start=round(a / fps, 3), end=round(b / fps, 3), length=round((b - a) / fps, 2), camera=cams[i],
                      words=said[i], likeness=round(alike(B[a + e], B[b - 1 - e]), 2), brightness=round(float(lab[..., 0].mean()) / 2.55, 1)))
    cap, n, pics = cv2.VideoCapture(src), 0, {}
    while True:
        ok, f = cap.read()
        if not ok:
            break
        for sid, tag in want.get(n, []):
            c = f[box[1]:box[3], box[0]:box[2]]
            write_img(os.path.join(d, f'{sid}_{tag}.jpg'), c, 95)
            pics[(sid, tag)] = cv2.resize(c, (300, int(c.shape[0] * 300 / c.shape[1])), interpolation=cv2.INTER_AREA)
        n += 1

    def clip(s):
        ff('-ss', s['start'], '-t', s['length'], '-i', src, '-vf',
           f'crop={(box[2] - box[0]) // 2 * 2}:{(box[3] - box[1]) // 2 * 2}:{box[0]}:{box[1]}',
           '-c:v', 'libx264', '-crf', 18, '-preset', 'fast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', os.path.join(d, s['id'] + '.mp4'))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(clip, S))
    sheets = contact([(f"{s['id']} {s['start']:.1f}s {s['camera']['move']}", [pics.get((s['id'], t)) for t in ('first', 'mid', 'last')]) for s in S],
                     os.path.join(P, 'ref', 'sheet'))
    snd = sound(src, words, dur) if info['audio'] else {}
    locked = sum(s['camera']['move'] == 'locked' for s in S)
    st = dict(duration=round(dur, 2), size=[info['w'], info['h']], fps=round(fps, 3), layout=layout, picture_box=box, language=lang,
              shots=S, words=words, sound=snd, locked_share=round(locked / len(S), 2),
              median_shot=round(float(np.median([s['length'] for s in S])), 2), contact_sheets=[rel(f) for f in sheets])
    save(os.path.join(P, 'ref', 'study.json'), st)
    md = ['# What the reference is', '', f'- {dur:.1f} s, {len(S)} shots, median shot {st["median_shot"]} s, picture layout: **{layout}**',
          f'- Camera: {locked} of {len(S)} shots are locked',
          f'- Background sound: {snd.get("background_under_voice_db", "-")} dB under the voice. Music alone (nobody speaks) at seconds: {snd.get("music_alone_seconds") or "none"}',
          '', '| shot | time | length | camera | from first to last picture | words heard (may contain mistakes) |', '|---|---|---|---|---|---|']
    md += [f"| {s['id']} | {s['start']:.1f}-{s['end']:.1f} | {s['length']} | {s['camera']['move']} | {'**ends in a different picture: look**' if s['likeness'] < .6 else 'small change'} | {s['words']} |" for s in S]
    open(os.path.join(P, 'ref', 'STUDY.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    pf = os.path.join(P, 'plan.json')
    if os.path.exists(pf):
        print('plan.json already exists: it was not changed.')
    else:
        save(pf, first_plan(st))
    print(f'{len(S)} shots, {locked} locked, layout {layout}. Now run:  python3 pixar.py next')


if __name__ == '__main__':
    main()
