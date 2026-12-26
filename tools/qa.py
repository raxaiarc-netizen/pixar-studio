"""Test the finished reel, picture and sound, against the plan and the reference. Writes out/QA.md."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from build import loudness
from common import contact, die, ff_report, get_plan, line_text, load, match_words, norm, probe, project_dir, read_img, rel, save, shots, transcribe


def main():
    P = project_dir()
    plan, tl = get_plan(P), load(os.path.join(P, 'edit', 'build', 'timeline.json'))
    v = os.path.join(P, 'out', 'reel.mp4')
    if not tl or tl.get('draft') or not os.path.exists(v):
        die('build the full reel first:  python3 pixar.py build')
    R = []
    add = lambda ok, name, note='': R.append((ok, name, note))
    st = load(os.path.join(P, 'ref', 'study.json'), {})
    with ThreadPoolExecutor(3) as ex:
        fw = ex.submit(transcribe, v, plan.get('language', 'en'))
        fl = ex.submit(loudness, v)
        fz = ex.submit(ff_report, '-i', v, '-vf', 'freezedetect=n=0.0008:d=0.5,blackdetect=d=0.12:pix_th=0.06', '-an')
        i = probe(v)
        c, n, pics, prev, d = cv2.VideoCapture(v), 0, {}, None, []
        starts = {}
        for g in tl['pieces']:
            k = g.get('shot') or g['src']
            starts.setdefault(k, []).append(g)
        need = {}
        for k, gs in starts.items():
            a, b = gs[0]['start'], gs[-1]['start'] + gs[-1]['dur']
            for j, t in enumerate((a + .05, (a + b) / 2, b - .08)):
                need.setdefault(int(t * 30), []).append((k, j))
        y0, y1 = (420, 1500) if tl['layout'] == 'square' else (0, i['h'])
        while True:
            ok, f = c.read()
            if not ok:
                break
            s = cv2.resize(f[y0:y1], (64, 64), interpolation=cv2.INTER_AREA).astype(np.int16)
            d.append(0 if prev is None else float(np.abs(s - prev).mean()))
            prev = s
            for k in need.get(n, []):
                pics[k] = cv2.resize(f[y0:y1], (300, int((y1 - y0) * 300 / f.shape[1])), interpolation=cv2.INTER_AREA)
            n += 1
        words, (I, pk), rep = fw.result(), fl.result(), fz.result()
    want_size = (1920, 1080) if tl['layout'] == 'landscape' else (1080, 1920)
    add((i['w'], i['h']) == want_size and abs(i['fps'] - 30) < .01, 'size and frame rate', f"{i['w']}x{i['h']}, {i['fps']:.0f} fps")
    add(n == tl['frames'], 'every frame is there', f"{n} of {tl['frames']}, {n / 30:.1f} s")
    add(i['audio'] and -15 <= I <= -13, 'loudness', f'{I:.1f} LUFS (goal -14)')
    add(pk <= -.8, 'no clipping', f'peak {pk:.1f} dB (at most -1)')
    want = [w for s in shots(plan) for w in line_text(s).split() if norm(w)]
    m = match_words(want, words)
    miss = [w for w, k in zip(want, m) if k is None]
    add(len(miss) <= max(1, .12 * len(want)), 'every line is spoken', f'{len(want) - len(miss)} of {len(want)} words heard' + (f'; not heard: {" ".join(miss[:14])}' if miss else ''))
    if want:
        tail = want[-4:]
        add(any(k is not None for k in m[-2:]), 'the last line is complete', '"' + ' '.join(tail) + '"')
    cards = [(g['start'], g['start'] + g['dur']) for g in tl['pieces'] if g['src'] == 'CARD']
    bad = []
    fs = [float(x.split('freeze_start: ')[1].split()[0]) for x in rep.splitlines() if 'freeze_start: ' in x]
    bs = [float(x.split('black_start:')[1].split()[0]) for x in rep.splitlines() if 'black_start:' in x]
    for t in fs + bs:
        if not any(a - .3 <= t <= b + .1 for a, b in cards):
            bad.append(round(t, 1))
    add(not bad, 'no frozen or black moments', f'look at second(s) {sorted(set(bad))}' if bad else '')
    off = []
    ids = [g.get('shot') or g['src'] for g in tl['pieces']]
    for a, b, g in zip(ids, ids[1:], tl['pieces'][1:]):
        k = int(round(g['start'] * 30))
        if a != b and 3 < k < len(d) - 3:
            j = k - 3 + int(np.argmax(d[k - 3:k + 4]))
            if d[j] > 9 and j != k:
                off.append((b, j - k))
    add(len(off) <= 1, 'picture and sound cut together', f'off: {off}' if off else '')
    if plan['music']['mode'] != 'none':
        add(tl['sound']['music'], 'music is in the mix', '' if tl['sound']['music'] else 'set a song: python3 pixar.py music FILE')
    caps = tl['captions']
    n_c = sum(len(x['text']) for x in caps)
    late = [' '.join(x['text']) for x in caps if x['E'] - x['appear'][-1] < .1]
    add(n_c >= .9 * sum(len(l['say'].split()) for s in shots(plan) for l in s.get('lines', [])) * .8 and not late, 'captions', f'{len(caps)} lines, {n_c} words' + (f'; too short on screen: {late}' if late else ''))
    lim = (.02, .98) if tl['layout'] != 'square' else (-.3, 1.3)
    out = [' '.join(x['text']) for x in caps if x.get('y') is not None and not lim[0] <= x['y'] <= lim[1]]
    add(not out, 'captions are inside the frame', f'move these with caption_y: {out}' if out else '')
    if st:
        r = n / 30 / st['duration']
        add(r < 1.3, 'length close to the reference', f"{n / 30:.1f} s against {st['duration']:.1f} s")
    rows = []
    for s in shots(plan):
        r = os.path.join(P, 'ref', 'shots', f"{s.get('ref')}_mid.jpg")
        rows.append((s['id'] + ' ref / ours', [read_img(r)] + [pics.get((s['id'], j)) for j in range(3)]))
    sh = contact(rows, os.path.join(P, 'out', 'compare'), cell=220, per=8)
    good = all(ok for ok, _, _ in R)
    txt = ['# Final check', ''] + [f"- {'PASS' if ok else 'FAIL'}: {a}{': ' + b if b else ''}" for ok, a, b in R]
    txt += ['', 'Look at these pictures (top row = reference, below = first, middle and last moment of our shot):'] + [f'- {rel(f)}' for f in sh]
    open(os.path.join(P, 'out', 'QA.md'), 'w', encoding='utf-8').write('\n'.join(txt) + '\n')
    save(os.path.join(P, 'out', 'qa.json'), dict(ok=good, video=os.path.getmtime(v)))
    print('\n'.join(txt[2:]))
    print('ALL PASSED. Look at the pictures, then run:  python3 pixar.py next' if good else 'Fix every FAIL (guides/09_fixing_problems.md), build and run qa again.')
    sys.exit(0 if good else 1)


if __name__ == '__main__':
    main()
