"""Test the work of a step. Prints exactly what is wrong and how to fix it."""
import difflib
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from common import (CONFIG, IMG, audio, characters_used, clip_path, contact, frame_path, get_plan, grab, line_text, load, match_words, norm, probe, project_dir,
                    read_img, real_shots, rel, save, sheet_path, shots, spoken, transcribe)

TYPES = ('dialogue', 'reaction', 'insert', 'montage', 'card', 'cta')
CAMERAS = ('locked', 'slow push-in', 'push-in', 'pull-out', 'pan left', 'pan right', 'tilt up', 'tilt down')
ASPECT = {'square': 1.0, 'vertical': 9 / 16, 'landscape': 16 / 9}
SFX = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'sfx')) if f.endswith('.wav')}


def todos(x, path=''):
    if isinstance(x, dict):
        for k, v in x.items():
            if k == 'TODO':
                yield f'{path} has an entry still named TODO'
            yield from todos(v, f'{path}.{k}' if path else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from todos(v, f"{path}[{v.get('id', i) if isinstance(v, dict) else i}]")
    elif isinstance(x, str) and 'TODO' in x:
        yield f'{path} is still TODO'


def check_plan(P):
    plan, bad, warn = get_plan(P), [], []
    if [s for s in plan.get('shots', []) if s.get('skip')]:
        plan = dict(plan, shots=shots(plan))
    for s in plan.get('shots', []):                            # one line per shot, so the list stays short
        f = [x.split('.', 1)[-1].replace(' is still TODO', '') for x in todos(s, '.')]
        if f:
            bad.append(f"{s.get('id', '?')}: still TODO: {', '.join(x.strip('.') for x in f)}")
    bad = list(todos({k: v for k, v in plan.items() if k != 'shots'})) + bad
    if bad:
        return bad, warn
    sets, chars, ids = plan['sets'], plan['characters'], set()
    ref = {s['id']: s for s in load(os.path.join(P, 'ref', 'study.json'), {}).get('shots', [])}
    for k, c in chars.items():
        if not re.match(r'^[A-Z][A-Z0-9_]*$', k):
            bad.append(f'character "{k}": use a name in capital letters without spaces, like MIA')
        need = ('voice',) if c.get('library') else ('role', 'look', 'outfit', 'voice', 'expressions')
        for f in need:
            if not c.get(f):
                bad.append(f'character {k}: "{f}" is missing')
        if c.get('library') and not sheet_path(P, plan, k):
            bad.append(f'character {k}: there is no characters/{c["library"]}/sheet.jpg')
        if len(c.get('voice', '').split()) < 6 and c.get('voice'):
            bad.append(f'character {k}: describe the voice in more words (age, tone, mood, accent). This text keeps the voice the same in every clip')
        if not c.get('library') and len(c.get('look', '').split()) < 15:
            bad.append(f'character {k}: describe the look in at least 15 words (hair, eyes, face, skin, build, one special mark)')
    for k, v in sets.items():
        if len(v.split()) < 12:
            bad.append(f'set "{k}": describe it in at least 12 words. The same text goes into every frame of this place')
    for s in plan['shots']:
        i = s.get('id', '?')
        if i in ids:
            bad.append(f'{i}: this id is used twice')
        ids.add(i)
        if not re.match(r'^S\d\d+[A-Z]?$', i):
            bad.append(f'{i}: ids look like S01 or S14B')
        if s.get('type') not in TYPES:
            bad.append(f'{i}: type must be one of {", ".join(TYPES)}')
            continue
        if s['type'] == 'card':
            if not s.get('text'):
                bad.append(f'{i}: a card needs "text", like 1 YEAR LATER')
            continue
        for f in ('set', 'framing', 'first_frame', 'action', 'camera', 'sound'):
            if not s.get(f):
                bad.append(f'{i}: "{f}" is missing')
        if s.get('set') not in sets:
            bad.append(f'{i}: set "{s.get("set")}" is not in "sets" ({", ".join(sets)})')
        if s.get('camera') not in CAMERAS:
            bad.append(f'{i}: camera must be one of {", ".join(CAMERAS)}')
        r = ref.get(s.get('ref'))
        if r and r['camera']['move'] in ('locked', 'handheld') and s.get('camera') != 'locked' and not s.get('camera_reason'):
            bad.append(f'{i}: the reference camera is locked here, but the plan says "{s.get("camera")}". Use "locked", or add "camera_reason"')
        if r and r['camera']['move'] == 'fast move' and s.get('ref') == i and not s.get('camera_reason') and s['id'] + 'B' not in [x.get('id') for x in plan['shots']]:
            warn.append(f'{i}: the reference camera whips to another picture inside this shot. Best: make two shots, {i} and {i}B, one for each picture')
        for c in s.get('characters', []):
            if c not in chars:
                bad.append(f'{i}: character {c} is not in "characters"')
        for l in s.get('lines', []):
            if l.get('who') not in chars:
                bad.append(f'{i}: the speaker {l.get("who")} is not in "characters"')
            elif l['who'] not in s.get('characters', []) and not l.get('offscreen'):
                bad.append(f'{i}: {l["who"]} speaks but is not in the picture. Show the speaker\'s face (add to "characters"), or set "offscreen": true on the line')
            if re.search(r'\d|\b\w+\.(com|app|io|ai|net|org)\b|\$', spoken(l.get('say', ''))):
                bad.append(f'{i}: write numbers and web addresses as they are SPOKEN and mark what is shown, like {{$40|forty dollars}} or {{MYSITE.COM|my site dot com}}')
            if l.get('say', '').rstrip('"\' ')[-1:] not in ('.', '?', '!', ',', '-', '…'):
                bad.append(f'{i}: the line "{l.get("say")}" is broken off (no . ? or ! at the end). A sentence must be complete inside one clip')
        if r and r.get('likeness', 1) < .6 and r['camera']['move'] != 'fast move' and not s.get('ending') and not s.get('last_frame') and s['type'] != 'card' and s.get('ref') == i:
            bad.append(f'{i}: the reference shot ends in a very different picture. Open ref/shots/{i}_last.jpg and write in "ending" how the shot ends (also say it in "action")')
        if r and r['length'] < .5 and not s.get('lines') and s.get('ref') == i:
            warn.append(f'{i}: only {r["length"]} s in the reference. If it shows the same picture as the shot before, delete it here and add "also_ref": ["{i}"] to that shot. That saves a clip')
        if s['type'] in ('dialogue', 'cta') and not s.get('lines'):
            bad.append(f'{i}: a {s["type"]} shot needs "lines"')
        if s['type'] in ('insert', 'montage', 'reaction') and s.get('lines'):
            warn.append(f'{i}: has a spoken line, so its type should be "dialogue"')
        n = len(line_text(s).split())
        if n > 24:
            bad.append(f'{i}: {n} words do not fit in one 10 s clip. Split it into two shots, like {i}A and {i}B')
        for x in s.get('sfx', []):
            if x.get('name') not in SFX and not os.path.exists(os.path.join(P, 'sfx', str(x.get('name')))):
                bad.append(f'{i}: sound "{x.get("name")}" does not exist. Use one of {", ".join(sorted(SFX))}, or put your own file in the project folder sfx/')
        if s.get('last_frame') and s.get('camera') == 'locked' and len(s['last_frame'].split()) < 6:
            bad.append(f'{i}: describe last_frame better, or leave it empty (most shots do not need one)')
    if plan.get('music', {}).get('mode') not in ('under_all', 'bed_then_song', 'none'):
        bad.append('music.mode must be under_all, bed_then_song or none (see guides/07_sound.md)')
    if plan['music'].get('mode') == 'bed_then_song' and not any(s['type'] == 'card' for s in plan['shots']) and not plan['music'].get('song_at'):
        bad.append('music.mode bed_then_song needs a card shot, or "song_at": the id of the shot where the song starts')
    if plan.get('layout') not in ASPECT:
        bad.append('layout must be square, vertical or landscape')
    used = {s.get('ref') for s in plan['shots']} | {r for s in plan['shots'] for r in s.get('also_ref', [])}
    lost = [r for r in ref if r not in used]
    if lost and not plan.get('dropped_shots_reason'):
        bad.append(f'reference shots {", ".join(lost)} are not in the plan. Add them, or explain in "dropped_shots_reason"')
    if len(real_shots(plan)) > len(ref) + 6 and ref:
        bad.append(f'{len(real_shots(plan))} clips for a reference with {len(ref)} shots is too many. Stay close to the reference')
    same = []
    for s in real_shots(plan):
        a, b = [norm(w) for w in line_text(s).split() if norm(w)], [norm(w) for w in ref.get(s.get('ref'), {}).get('words', '').split()]
        if len(a) >= 4 and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() > .8:
            same.append(s['id'])
    if len(same) > 1 and not plan.get('same_words_ok'):
        bad.append(f'the lines in {", ".join(same)} are copied word for word from the reference. Say the same thing in new words with the same length. '
                   'Only if the user owns the video or has permission: "same_words_ok": "what the user said"')
    lock = [s for s in real_shots(plan) if s['camera'] == 'locked']
    if len(lock) < 0.6 * len(real_shots(plan)):
        warn.append(f'only {len(lock)} of {len(real_shots(plan))} shots are locked. Good Pixar reels lock about 9 of 10')
    return bad, warn


def check_sheets(P):
    plan, bad = get_plan(P), []
    rows = []
    for k in characters_used(plan):
        p = sheet_path(P, plan, k)
        im = read_img(p)
        if im is None:
            bad.append(f'{k}: the character sheet is missing. Prompt: {rel(os.path.join(P, "prompts", "1_sheets", k))}/')
            continue
        if min(im.shape[:2]) < 700:
            bad.append(f'{k}: the sheet is only {im.shape[1]}x{im.shape[0]}. Save the full-size picture, not a preview')
        rows.append((k, [im]))
    out = contact(rows, os.path.join(P, 'sheets', 'board'), cell=620, per=2)
    return bad, [f'LOOK at {rel(f)}: same face, body and clothes in all panels of each character?' for f in out]


def check_frames(P):
    plan, bad, warn, rows = get_plan(P), [], [], []
    for s in real_shots(plan):
        names = [(s['id'], 'first')] + ([(s['id'] + '_last', 'last')] if s.get('last_frame') else [])
        for n, tag in names:
            im = read_img(frame_path(P, n))
            if im is None:
                if not (tag == 'first' and s.get('no_frame')):
                    bad.append(f'{n}: the frame is missing. Prompt: {rel(os.path.join(P, "prompts", "2_frames", n))}/')
                continue
            a = im.shape[1] / im.shape[0]
            if abs(a / ASPECT[plan['layout']] - 1) > 0.06:
                bad.append(f'{n}: wrong shape {im.shape[1]}x{im.shape[0]}, it must be {plan["layout"]}. Make it again')
            if min(im.shape[:2]) < 700:
                bad.append(f'{n}: only {im.shape[1]}x{im.shape[0]}. Save the full-size picture')
            r = read_img(os.path.join(P, 'ref', 'shots', f'{s.get("ref")}_{tag}.jpg'))
            if r is not None:
                L = [cv2.cvtColor(x, cv2.COLOR_BGR2Lab)[..., 0].mean() / 2.55 for x in (r, im)]
                if L[0] - L[1] > 13:
                    warn.append(f'{n}: much darker than the reference ({L[1]:.0f} against {L[0]:.0f}). Ask for brighter light, or it will look muddy')
            rows.append((n + ': reference / ours', [r, im]))
    out = contact(rows, os.path.join(P, 'frames', 'compare'), cell=300, per=6)
    return bad, warn + [f'LOOK at {rel(f)} (top = reference, bottom = ours) and compare with guides/03_images.md' for f in out]


def pitch(x, sr=16000):
    """median voice pitch in Hz of a mono signal (autocorrelation)"""
    n, hop, out = 1024, 320, []
    e = np.array([np.sqrt((x[i:i + n] ** 2).mean()) for i in range(0, len(x) - n, hop)]) if len(x) > n else np.array([])
    if not len(e):
        return 0
    for i in np.flatnonzero(e > e.max() * .25):
        s = x[i * hop:i * hop + n] * np.hanning(n)
        r = np.fft.irfft(np.abs(np.fft.rfft(s, 2 * n)) ** 2)[:n]
        lo, hi = sr // 420, sr // 70
        k = lo + int(np.argmax(r[lo:hi]))
        if r[k] > .45 * r[0]:
            out.append(sr / k)
    return float(np.median(out)) if len(out) > 6 else 0


def clip_facts(P, plan, s):
    """measure one clip once; the result is cached until the clip or its line changes"""
    p = clip_path(P, s['id'])
    f = os.path.join(P, 'clips', 'qc', s['id'] + '.json')
    key = [os.path.getmtime(p), os.path.getsize(p), line_text(s), 2]
    old = load(f)
    if old and old['key'] == key:
        return old
    from study import camera, find_cuts, read_small
    A, fps = read_small(p)
    d = np.abs(np.diff(A.astype(np.int16), axis=0)).mean((1, 2, 3))
    hold = 0
    while hold < min(6, len(d)) and d[hold] < 0.18 and np.median(d) > 0.5:
        hold += 1
    info = probe(p)
    words = transcribe(p, plan.get('language', 'en')) if s.get('lines') and info['audio'] else []
    r = dict(key=key, duration=round(len(A) / fps, 3), fps=round(fps, 3), size=[info['w'], info['h']], audio=info['audio'], start_hold=hold,
             cuts=[round(c / fps, 2) for c in find_cuts(A, fps)[1:-1]], camera=camera([cv2.cvtColor(q, cv2.COLOR_BGR2GRAY) for q in A], fps), words=words,
             activity=[round(float(v), 2) for v in d])
    if words:
        x = audio(p, sr=16000, ch=1)
        r['pitch'] = round(pitch(np.concatenate([x[int(w['start'] * 16000):int(w['end'] * 16000)] for w in words])))
    save(f, r)
    return r


def check_clips(P):
    plan, bad, warn, rows, voice = get_plan(P), [], [], [], {}
    accepted = load(os.path.join(P, 'accepted.json'), {})
    ready = [s for s in real_shots(plan) if clip_path(P, s['id']) and (probe(clip_path(P, s['id'])) or {}).get('duration', 0) >= .5]
    with ThreadPoolExecutor(4) as ex:                          # measure several clips at once; finished ones are cached
        list(ex.map(lambda s: clip_facts(P, plan, s), ready))
    for s in real_shots(plan):
        i, p = s['id'], clip_path(P, s['id'])
        if not p:
            bad.append(f'{i}: the clip is missing')
            continue
        info = probe(p)
        if not info or 'w' not in info or info['duration'] < 0.5:
            bad.append(f'{i}: the file is broken. Download it again')
            continue
        q = clip_facts(P, plan, s)
        note = accepted.get(i, '')
        a = q['size'][0] / q['size'][1]
        if abs(a / ASPECT[plan['layout']] - 1) > 0.08:
            bad.append(f'{i}: wrong shape {q["size"][0]}x{q["size"][1]}, it must be {plan["layout"]}')
        if s.get('lines'):
            want = [w for w in line_text(s).split() if norm(w)]
            m = match_words(want, q['words'])
            miss = [w for w, k in zip(want, m) if k is None]
            heard = ' '.join(w['w'] for w in q['words'])
            if len(miss) > max(0, round(.2 * len(want))) and 'words' not in note:
                bad.append(f'{i}: wrong words. Wanted "{" ".join(want)}", heard "{heard}". Make this clip again (or accept it, see below)')
            elif miss:
                warn.append(f'{i}: check by ear: wanted "{" ".join(want)}", heard "{heard}"')
            idx = [k for k in m if k is not None]
            if idx and q['words'][idx[-1]]['end'] > q['duration'] - 0.06 and 'cut' not in note:
                bad.append(f'{i}: the last word is cut off at the end of the clip. Make it again with 2 more seconds')
            who = {l['who'] for l in s['lines']}
            if q.get('pitch') and len(who) == 1:
                voice.setdefault(who.pop(), []).append((i, q['pitch']))
        if q['cuts'] and 'cuts' not in note:
            bad.append(f'{i}: the clip has a cut inside at {q["cuts"]} s. Make it again: "one continuous shot, no cuts"')
        c = q['camera']
        if s['camera'] == 'locked' and (abs(c['zoom'] - 1) > .10 or max(abs(c['dx']), abs(c['dy'])) > .10) and 'camera' not in note:
            warn.append(f'{i}: the camera should be locked but moves ({c["move"]}, zoom {c["zoom"]}). Look at it; make it again if you see it')
        r = [read_img(os.path.join(P, 'ref', 'shots', f'{s.get("ref")}_{t}.jpg')) for t in ('first', 'last')]
        dur = q['duration']
        fr = read_img(frame_path(P, i))
        g0 = grab(p, 0.04, 300)
        if fr is not None and g0 is not None:
            x, y = (cv2.resize(cv2.cvtColor(z, cv2.COLOR_BGR2GRAY), (48, 48), interpolation=cv2.INTER_AREA).astype(np.float32).ravel() for z in (fr, g0))
            cc = float(np.corrcoef(x, y)[0, 1])
            if cc < .55 and 'frame' not in note:
                bad.append(f'{i}: this clip does not start from its own frame (likeness {cc:.2f}). Is it another shot? Check the file name')
        rows.append((f'{i} ref first,last / clip', [r[0], r[1], g0, grab(p, dur / 2, 300), grab(p, dur - .15, 300)]))
    for k, v in voice.items():
        med = float(np.median([x for _, x in v]))
        for i, x in v:
            if len(v) > 2 and abs(np.log2(x / med)) > .42 and 'voice' not in accepted.get(i, ''):
                warn.append(f'{i}: the voice of {k} sounds different ({x} Hz, usually {med:.0f} Hz). Listen; make it again in the same chat if it is another voice')
    out = contact(rows, os.path.join(P, 'clips', 'compare'), cell=230, per=7)
    return bad, warn + [f'LOOK at {rel(f)}: right shot, same faces, hands with five fingers, nothing melting?' for f in out]


CHECKS = dict(plan=check_plan, sheets=check_sheets, frames=check_frames, clips=check_clips)


def run(P, step, quiet=False):
    bad, warn = CHECKS[step](P)
    ok = not bad
    if not (quiet and ok):
        print(f'{step.upper()}: ' + ('OK' if ok else f'{len(bad)} problem(s)'))
        for b in bad[:40]:
            print('  FIX   ' + b)
        if len(bad) > 40:
            print(f'  ... and {len(bad) - 40} more')
        for w in warn:
            print('  ' + ('' if w.startswith('LOOK') else 'note  ') + w)
        if step == 'clips' and bad:
            print('  If you watched a clip and it is fine anyway, accept it by hand in accepted.json, like {"S04": "words, camera"}\n'
                  '  (allowed: words, cut, cuts, camera, voice, frame). Never accept a clip that you did not look at.')
    return ok


if __name__ == '__main__':
    step = sys.argv[2] if len(sys.argv) > 2 else None
    P = project_dir()
    if step is None:
        import nextstep
        step = nextstep.current_check(P)
    if step not in CHECKS:
        print('check what?  plan, sheets, frames or clips')
        sys.exit(2)
    sys.exit(0 if run(P, step) else 1)
