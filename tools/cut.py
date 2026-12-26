"""Make the cut list from the clips: silences out, pace up, reference timing, captions and sound cues. Writes edit/edl.json."""
import os
import sys

import numpy as np

import check
from common import clip_path, get_plan, line_text, load, match_words, norm, project_dir, rel, save, shots, spoken

LEAD, TAIL = 0.12, 0.15          # keep this much before the first and after the last word
PAUSE, PAUSE_SPEED = 0.34, 2.6   # a pause longer than this inside a line is played fast, not cut
TALK, TALK_MAX = 1.08, 1.22      # speaking speed: at least / at most


def chunks(shot, words, match):
    """split the lines of a shot into short captions: 2-5 words, at most 26 letters, break at pauses and punctuation"""
    import re
    out, k = [], 0
    for l in shot.get('lines', []):
        toks = [(m.group(1) or m.group(3), (m.group(2) or m.group(3)).split()) for m in re.finditer(r'\{([^|}]*)\|([^}]*)\}[^\s\w]*|(\S+)', l['say'])]
        cur = []

        def flush():
            if cur:
                out.append(dict(words=list(cur)))
                cur.clear()
        for t, (shown, sp) in enumerate(toks):
            sp = [x for x in sp if norm(x)]
            if not sp:
                continue
            idx = [match[k + j] for j in range(len(sp)) if k + j < len(match) and match[k + j] is not None]
            k += len(sp)
            length = sum(len(c['shown']) + 1 for c in cur) + len(shown)
            if cur and (len(cur) >= 5 or length > 26):
                flush()
            cur.append(dict(shown=shown, idx=idx))
            nxt = match[k] if k < len(match) else None
            gap = words[nxt]['start'] - words[idx[-1]]['end'] if idx and nxt is not None else 0
            if re.search(r'[.?!]["\']?$', shown) or (gap > .3 and len(cur) >= 1) or (re.search(r'[,;:]$', shown) and len(cur) >= 3):
                flush()
        flush()
    # never leave one short word alone if it fits on the line before
    i = 1
    while i < len(out):
        a, b = out[i - 1]['words'], out[i]['words']
        if len(b) == 1 and len(a) < 5 and sum(len(w['shown']) + 1 for w in a + b) <= 26 and not re.search(r'[.?!]$', a[-1]['shown']):
            a += b
            out.pop(i)
        else:
            i += 1
    return out


def busiest(act, fps, need, lo, hi):
    """the start of the window with the most movement"""
    n, a, b = int(need * fps), int(lo * fps), int(hi * fps)
    if b - a <= n:
        return lo
    c = np.cumsum(np.r_[0, act])
    s = [c[min(len(act), i + n)] - c[i] for i in range(a, b - n + 1)]
    return (a + int(np.argmax(s))) / fps


def main():
    P = project_dir()
    plan = get_plan(P)
    if not check.run(P, 'clips', quiet=True):
        sys.exit(1)
    ref = {s['id']: s for s in load(os.path.join(P, 'ref', 'study.json'), {}).get('shots', [])}
    seg, caps, cues = [], [], []
    for s in shots(plan):
        i, want = s['id'], ref.get(s.get('ref'), {}).get('length')
        if s['type'] == 'card':
            seg.append(dict(src='CARD', shot=i, text=s['text'], speed=1.0, **{'in': 0.0, 'out': float(s.get('seconds') or min(1.4, max(.9, want or 1.0)))}))
            continue
        q = load(os.path.join(P, 'clips', 'qc', i + '.json'))
        dur, lo = q['duration'], (q['start_hold'] + 1) / q['fps'] if q['start_hold'] else 0.0
        extra = {k: s[k] for k in ('zoom', 'zoom_at', 'gain') if k in s}
        if s.get('trim'):                                     # set by hand in plan.json: "trim": [in, out], "speed": 1.1
            seg.append(dict(src=i, speed=s.get('speed', 1.08), **{'in': s['trim'][0], 'out': min(s['trim'][1], dur - .03)}, **extra))
        elif s.get('lines'):
            W = q['words']
            m = match_words([w for w in line_text(s).split() if norm(w)], W)
            idx = [k for k in m if k is not None]
            if not idx:
                print(f'STOP: {i}: no spoken words found. Set "trim": [in, out] for this shot in plan.json.')
                sys.exit(1)
            a, b = max(lo, W[idx[0]]['start'] - LEAD), min(dur - .03, W[idx[-1]]['end'] + (.38 if s['type'] == 'cta' else TAIL))
            runs, st = [], a                                  # talking parts and pauses
            for k in range(idx[0], idx[-1]):
                gap = W[k + 1]['start'] - W[k]['end']
                if gap > PAUSE and not s.get('keep_pauses'):
                    runs += [(st, W[k]['end'] + .10, 0), (W[k]['end'] + .10, W[k + 1]['start'] - .08, 1)]
                    st = W[k + 1]['start'] - .08
            runs.append((st, b, 0))
            talk = sum(y - x for x, y, p in runs if not p)
            fast = float(np.clip(talk / want if want else TALK, TALK, TALK_MAX)) if s['type'] != 'cta' else 1.04
            sp = s.get('speed', round(fast, 3))
            for x, y, p in runs:
                if y - x > .03:
                    seg.append(dict(src=i, speed=PAUSE_SPEED if p else sp, **{'in': round(x, 3), 'out': round(y, 3)}, **extra))
            # a silent moment the reference holds after the line (a look, a reaction)
            for c in chunks(s, W, m):
                ws = [dict(shown=w['shown'], a=W[w['idx'][0]]['start'], b=W[w['idx'][-1]]['end']) if w['idx'] else dict(shown=w['shown'], a=None, b=None) for w in c['words']]
                caps.append(dict(shot=i, words=ws, y=s.get('caption_y')))
        else:
            sp = s.get('speed', 1.10 if s['type'] == 'montage' else 1.12)
            sec = s.get('seconds') or (min(1.05, max(.7, want or .9)) if s['type'] == 'montage' else min(1.9, max(1.2 if s.get('frame_text') else .8, want or 1.2)))
            need = min(sec * sp, dur - lo - .05)                # silent shots: long enough to read, never longer than 1.9 s
            a = max(lo, s['action_at'] - .25) if 'action_at' in s else busiest(q['activity'], q['fps'], need, lo, dur - .04)
            a = min(a, dur - .04 - need)
            seg.append(dict(src=i, speed=sp, **{'in': round(a, 3), 'out': round(a + need, 3)}, **dict(dict(gain=-10) if s['type'] == 'montage' else {}, **extra)))
        for x in s.get('sfx', []):
            cues.append(dict(shot=i, name=x['name'], at=x.get('at', 'cut'), under=x.get('under')))
    edl = dict(fps=30, layout=plan['layout'], segments=seg, captions=caps, cues=cues, text_shots=[s['id'] for s in shots(plan) if s.get('frame_text') or s.get('screen')])
    total = sum((g['out'] - g['in']) / g['speed'] for g in seg)
    save(os.path.join(P, 'edit', 'edl.json'), edl)
    r = load(os.path.join(P, 'ref', 'study.json'), {}).get('duration')
    print(f'Cut list: {len(seg)} pieces, {total:.1f} s' + (f' (reference {r:.1f} s)' if r else '') + f', {len(caps)} captions, {len(cues)} sound cues -> {rel(os.path.join(P, "edit", "edl.json"))}')
    if r and total > r * 1.25:
        print('  note  this is much longer than the reference. Shorten lines, or raise "speed" on slow shots (up to 1.22 for speech).')
    print('Now run:  python3 pixar.py build')


if __name__ == '__main__':
    main()
