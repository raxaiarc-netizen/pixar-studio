"""Render the reel from edit/edl.json: picture, look, captions, voices, room tone, sound effects, music, -14 LUFS.
usage: pixar.py build [--draft] [--no-captions] [--no-music]        (finished pieces are cached: a small change builds fast)"""
import hashlib
import json
import os
import subprocess
import sys
import time
import wave
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import cv2
import numpy as np

from common import ASSETS, SR, audio, clip_path, die, ff, ff_report, get_plan, load, probe, project_dir, rel, save

FPS = 30
SIZE = {'square': (1080, 1080), 'vertical': (1080, 1920), 'landscape': (1920, 1080)}
UNDER = dict(boom=7, hit=9, ding=9, sad_blip=10, success=9, beep=11, tap=9, click=11, pop=10, whoosh=13, paper=11, splash=8, riser=12, shutter=11)
TAGS = ['-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']


def video_source(P, i):
    for d, x in (('screens', i + '_hd.mp4'), ('smooth', i + '.mp4')):
        p = os.path.join(P, d, x)
        if os.path.exists(p) and os.path.getmtime(p) >= os.path.getmtime(clip_path(P, i)):
            return p
    return clip_path(P, i)


def card(text, W, H, out):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGB', (W, H), 'black')
    d = ImageDraw.Draw(im)
    font = lambda s: ImageFont.truetype(os.path.join(ASSETS, 'fonts', 'Montserrat-ExtraBold.ttf'), s)
    m = min(W, H)
    s = min(m * .052, 100 * m * .8 / d.textlength(text.upper(), font=font(100)))
    d.text((W / 2, H / 2), text.upper(), font=font(s), fill=(250, 250, 250), anchor='mm')
    im.save(out)


_G = {}
VERSION = 3            # raise this when the picture code changes: old cached pieces are then made again


def piece(job):
    """one piece of the cut: trim, speed, zoom, grade -> a small video with the final size"""
    g, src, W, H, look, out, draft = job
    if os.path.exists(out):
        return 0
    cv2.setNumThreads(1)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                            '-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p', '-c:v', 'libx264',
                            '-crf', '20' if draft else '9', '-preset', 'ultrafast' if draft else 'veryfast', '-threads', '1', *TAGS,
                            '-video_track_timescale', '15360', '-f', 'mp4', out + '.tmp'], stdin=subprocess.PIPE)
    n = 0
    if g['src'] == 'CARD':
        card(g['text'], W, H, out + '.png')
        f = cv2.imdecode(np.fromfile(out + '.png', np.uint8), 1).tobytes()
        for n in range(1, g['frames'] + 1):
            enc.stdin.write(f)
    else:
        from grade import Grader
        z, (cx, cy) = g.get('zoom', 1.0), g.get('zoom_at', (.5, .4))
        zw, zh = round(W * z / 2) * 2, round(H * z / 2) * 2
        m = 'bt709' if probe(src).get('space') == 'bt709' else 'bt601'
        vf = (f"setpts=(PTS-STARTPTS)/{g['speed']},fps={FPS},scale={zw}:{zh}:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd:"
              f"in_color_matrix={m}:in_range=tv,crop={W}:{H}:'max(0,min(iw-{W},iw*{cx}-{W}/2))':'max(0,min(ih-{H},ih*{cy}-{H}/2))',format=bgr24"
              if z > 1.001 else
              f"setpts=(PTS-STARTPTS)/{g['speed']},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd:"
              f"in_color_matrix={m}:in_range=tv,crop={W}:{H},format=bgr24")
        dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f"{g['in']:.4f}", '-t', f"{g['out'] - g['in'] + .15:.4f}", '-i', src, '-an', '-vf', vf,
                                '-frames:v', str(g['frames']), '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
        k = json.dumps([W, H, look['strength'], look['params']], sort_keys=True)
        if k not in _G:                                        # one grader per look and process: its grain takes time to make
            _G[k] = Grader(W, H, look['strength'], look['params']) if look['strength'] > 0 and not draft else None
        G = _G[k]
        if G:
            G.mid_lift = look['lift']
        last = None
        while n < g['frames']:
            b = dec.stdout.read(W * H * 3)
            if len(b) == W * H * 3:
                last = np.frombuffer(b, np.uint8).reshape(H, W, 3)
                if G:
                    last = G.frame(last)
            elif last is None:
                break
            enc.stdin.write(last.tobytes())
            n += 1
        dec.stdout.close()
        dec.wait()
    enc.stdin.close()
    if enc.wait() or n != g['frames']:
        raise RuntimeError(f"piece {g['src']} at {g['in']} s failed ({n} of {g['frames']} frames)")
    os.replace(out + '.tmp', out)
    return 1


# ------------------------------------------------------------------------------------------------------ sound
db = lambda x: 20 * np.log10(np.sqrt((np.asarray(x, np.float64) ** 2).mean()) + 1e-9) if len(x) else -99.0


def place(buf, x, at, gain=0.0, fin=.012, fout=.015):
    x = x.copy()
    a, b = min(len(x), int(fin * SR)), min(len(x), int(fout * SR))
    if a:
        x[:a] *= np.linspace(0, 1, a, dtype=np.float32)[:, None]
    if b:
        x[-b:] *= np.linspace(1, 0, b, dtype=np.float32)[:, None]
    i = int(round(at * SR))
    s = max(0, -i)
    i = max(0, i)
    n = min(len(buf) - i, len(x) - s)
    if n > 0:
        buf[i:i + n] += x[s:s + n] * 10 ** (gain / 20)


def room_tone(paths, seconds, seed):
    """a quiet background made from the silent moments of our own clips of one place"""
    rng, pool = np.random.default_rng(seed), []
    for p in paths:
        m = audio(p, ch=1)
        n = len(m) // 480
        if n < 60:
            continue
        e = np.array([db(m[i * 480:i * 480 + 2400]) for i in range(n)])
        q = e <= min(np.percentile(e, 15) + 3, -38)
        i = 0
        while i < n:
            j = i
            while j < n and q[j]:
                j += 1
            if j - i >= 22:
                g = m[(i + 2) * 480:(j - 2) * 480]
                r = np.sqrt((g ** 2).mean())
                if r > 1e-5:                                   # digital silence is not room tone
                    pool.append((g - g.mean()) / r)
            i = max(j, i + 1)
    if not pool:
        return None

    def chain():
        out, pos = np.zeros(int((seconds + 1) * SR), np.float32), 0
        while pos < seconds * SR:
            g = pool[rng.integers(len(pool))]
            L = min(len(g), int(rng.uniform(.35, .9) * SR))
            o = int(rng.integers(0, len(g) - L + 1))
            g = g[o:o + L].copy()
            xf = min(int(.12 * SR), L // 3)
            r = np.sin(np.linspace(0, np.pi / 2, xf))
            g[:xf] *= r
            g[-xf:] *= r[::-1]
            e = min(len(out), pos + L)
            out[pos:e] += g[:e - pos]
            pos += L - xf
        return out[:int(seconds * SR)]
    return np.stack([chain(), chain()], 1)


def mix(P, plan, tl, total, edl, use_music):
    N = int((total + .3) * SR)
    by = {s['id']: s for s in plan['shots']}
    voice, amb, fx, mus = (np.zeros((N, 2), np.float32) for _ in range(4))
    speech = np.zeros(N, bool)
    ids = [i for i in dict.fromkeys(g['src'] for g in tl) if i != 'CARD']
    qc = {i: load(os.path.join(P, 'clips', 'qc', i + '.json')) for i in ids}
    # every line at the same loudness
    lv = {}
    for i in ids:
        if by[i].get('lines') and qc[i]['words']:
            x = audio(clip_path(P, i))
            lv[i] = db(np.concatenate([x[int(w['start'] * SR):int(w['end'] * SR)].mean(1) for w in qc[i]['words']]))
    mid = float(np.median(list(lv.values()))) if lv else -20.0
    with ThreadPoolExecutor(6) as ex:
        A = list(ex.map(lambda g: audio(clip_path(P, g['src']), g['in'], g['out'], speed=g['speed']) if g['src'] != 'CARD' and qc[g['src']]['audio'] else None, tl))
    for g, x in zip(tl, A):
        if x is None or not len(x):
            continue
        x = x[:int((g['dur'] + .02) * SR)]
        gain = g.get('gain', 0)
        if g['src'] in lv:
            gain += float(np.clip(mid - lv[g['src']], -6, 6))
            for w in qc[g['src']]['words']:
                a, b = max(w['start'], g['in']), min(w['end'], g['out'])
                if b > a:
                    speech[int((g['start'] + (a - g['in']) / g['speed']) * SR):int((g['start'] + (b - g['in']) / g['speed']) * SR)] = True
        else:                                                  # a sound-only shot never shouts over the voices
            gain += min(0.0, mid + 2 - db(x))
        place(voice, x, g['start'], gain)
    v = db(voice[speech].mean(1)) if speech.any() else mid
    # room tone
    sets = {}
    for i in ids:
        if by[i]['type'] != 'montage' and qc[i]['audio']:
            sets.setdefault(by[i].get('set'), []).append(i)
    for k, (name, ii) in enumerate(sorted(sets.items(), key=str)):
        b = room_tone([clip_path(P, i) for i in ii], total + .3, 11 + k) if len(ii) > 1 else None
        if b is None:
            continue
        on = np.zeros(N, np.float32)
        for g in tl:
            if g['src'] in ii:
                on[int(g['start'] * SR):int((g['start'] + g['dur']) * SR)] = 1
        w = int(.3 * SR)
        c = np.cumsum(np.r_[0, np.pad(on, (w // 2, w - w // 2), mode='edge')])
        on = np.sqrt(np.clip((c[w:] - c[:-w])[:N] / w, 0, 1)).astype(np.float32)
        amb += b[:N] * on[:, None] * 10 ** ((v - 22) / 20)
    # sound effects
    log = []
    for c in edl['cues']:
        ps = [g for g in tl if g['src'] == c['shot']]
        if not ps:
            continue
        if c['at'] == 'cut':
            t = ps[0]['start']
        else:
            g = next((g for g in ps if g['in'] <= c['at'] <= g['out']), None)
            if g is None:
                print(f"  note  sound {c['name']} in {c['shot']}: second {c['at']} is not in the cut, so it plays at the nearest moment")
                g = min(ps, key=lambda g: min(abs(g['in'] - c['at']), abs(g['out'] - c['at'])))
            t = g['start'] + (float(np.clip(c['at'], g['in'], g['out'])) - g['in']) / g['speed']
        own = os.path.join(P, 'sfx', c['name'])
        x = audio(own if os.path.exists(own) else os.path.join(ASSETS, 'sfx', c['name'] + '.wav'))
        e = np.array([db(x[j:j + 480].mean(1)) for j in range(0, len(x), 240)])
        t0 = float(np.argmax(e > e.max() - (3 if c['name'] in ('boom', 'hit', 'riser', 'whoosh') else 20))) * 240 / SR
        under = c.get('under') if c.get('under') is not None else UNDER.get(c['name'], 10)
        place(fx, x, t - t0, v + 6 - under - float(e.max()), .002, .05)
        log.append((round(t, 2), c['name']))
    # music: levels are dB against the voice
    M, song = plan['music'], os.path.join(P, 'music', 'song.wav')
    if use_music and M['mode'] != 'none' and os.path.exists(song):
        hop = SR // 50
        n = N // hop + 1
        tt = np.arange(n) / 50
        sp = np.array([speech[i * hop:(i + 1) * hop].any() for i in range(n)])
        sp = np.convolve(sp, np.ones(13), 'same') > 0           # do not pump between words
        last = float(np.flatnonzero(speech)[-1]) / SR if speech.any() else 0
        start = {}
        for g in tl:
            start.setdefault(g.get('shot') if g['src'] == 'CARD' else g['src'], g['start'])
        under, between, alone = float(M.get('under_voice_db', -13)), float(M.get('between_lines_db', -9)), float(M.get('alone_db', -1))
        hit = 0.0
        if M['mode'] == 'bed_then_song':
            hit = start[M['song_at']] if M.get('song_at') else next(g['start'] for g in tl if g['src'] == 'CARD')
            tar = np.where(tt < hit, float(M.get('bed_db', -12)), np.where(sp, float(M.get('song_under_voice_db', -7)), float(M.get('song_db', 5))))
        else:
            tar = np.where(sp, under, between)
            for g in tl:                                       # shots where nobody speaks and the story is told by pictures
                if g['src'] == 'CARD' or by[g['src']]['type'] == 'montage':
                    tar[(tt >= g['start']) & (tt < g['start'] + g['dur'])] = alone
            tar = np.where(~sp & (tt > last + .25), alone, tar)
        for g in tl:                                           # by hand in plan.json: "music_db": -4  or  "music_db": "off"
            m = by.get(g.get('shot') or g['src'], {}).get('music_db')
            if m is not None:
                tar[(tt >= g['start']) & (tt < g['start'] + g['dur'])] = -90 if m == 'off' else float(m)
        env, p = np.empty(n), tar[0]
        for i, x in enumerate(tar):
            p = x if M['mode'] == 'bed_then_song' and abs(tt[i] - hit) < .011 else p + (x - p) * (.35 if x < p else .10)
            env[i] = p
        x = audio(song)
        if M['mode'] == 'bed_then_song':
            bed = os.path.join(P, 'music', 'bed.wav')           # an instrumental version, if there is one
            y = np.zeros((N, 2), np.float32)
            h = int(hit * SR)
            q = audio(bed) if os.path.exists(bed) else x
            q = np.tile(q, (h // max(1, len(q)) + 1, 1))[:h]
            y[:h] = q * 10 ** ((db(x) - db(q)) / 20) if h else q
            r = x[:N - h]
            y[h:h + len(r)] = r
            x = y
        if len(x) < N:
            x = np.pad(x, ((0, N - len(x)), (0, 0)))
        x = x[:N]
        g = np.interp(np.arange(N) / SR, tt, 10 ** ((env + v - db(x[np.abs(x).max(1) > 1e-4].mean(1))) / 20)).astype(np.float32)
        s = np.arange(N) / SR
        g *= np.clip((total - s) / float(M.get('end_fade', .5)), 0, 1) * np.clip(s / .05, 0, 1)
        mus = x * g[:, None]
    out = (voice + amb + fx + mus)[:int(round(total * SR))]
    return out, dict(voice_db=round(float(v), 1), music=bool(np.abs(mus).max() > 1e-4), cues=log)


def write_wav(path, x):
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR)
        i = (np.clip(x, -1, 1) * 8388607).astype('<i4').reshape(-1)
        w.writeframes(i.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())


def loudness(path, af='anull'):
    r = ff_report('-i', path, '-af', af + ',ebur128=peak=true')
    r = r[r.rfind('Summary'):]
    return float(r.split('I:')[1].split('LUFS')[0]), float(r.split('Peak:')[1].split('dBFS')[0])


# ------------------------------------------------------------------------------------------------------ main
def main():
    T0, args = time.time(), sys.argv[2:]
    draft = '--draft' in args
    P = project_dir()
    plan, edl = get_plan(P), load(os.path.join(P, 'edit', 'edl.json'))
    if not edl:
        die('there is no cut list yet. Run: python3 pixar.py cut')
    B, C = os.path.join(P, 'edit', 'build'), os.path.join(P, 'edit', 'build', 'pieces')
    os.makedirs(C, exist_ok=True)
    W, H = SIZE[edl['layout']]
    OW, OH = (1080, 1920) if edl['layout'] == 'square' else (W, H)
    by = {s['id']: s for s in plan['shots']}
    refs = {s['id']: s for s in load(os.path.join(P, 'ref', 'study.json'), {}).get('shots', [])}
    tl, t = [], 0
    for g in edl['segments']:                                  # every piece is a whole number of frames, so sound and picture never drift
        g = dict(g)
        g['frames'] = max(1, int(round((g['out'] - g['in']) / g['speed'] * FPS)))
        g['dur'], g['start'] = g['frames'] / FPS, t / FPS
        g['out'] = g['in'] + g['dur'] * g['speed']
        t += g['frames']
        tl.append(g)
    total = t / FPS
    look, jobs, files = plan.get('look', {}), [], []
    import fitlook
    fitted = fitlook.fit(P, plan)                               # warmth, skin, softness: what this reference needs
    code = [VERSION, hashlib.md5(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'grade.py'), 'rb').read()).hexdigest()[:6]]
    for g in tl:
        src = None if g['src'] == 'CARD' else video_source(P, g['src'])
        text = g['src'] in edl['text_shots']
        L = dict(strength=.5 if text else 1.0, lift=0.0, params=dict(fitted, **look.get('params', {}), **({'bloom_area_floor': .15} if text else {})))
        L['strength'] *= float(look.get('strength', 1.0))
        r = refs.get(by[g['src']].get('ref')) if src else None
        if r and 'lift' not in look:                            # our set came out darker than the reference: lift the middle tones a little
            q = load(os.path.join(P, 'clips', 'qc', g['src'] + '.json'))
            if 'brightness' not in q:
                c = cv2.VideoCapture(clip_path(P, g['src']))
                f = [c.read()[1] for _ in range(12)][-1]
                q['brightness'] = round(float(cv2.cvtColor(f, cv2.COLOR_BGR2Lab)[..., 0].mean() / 2.55), 1)
                save(os.path.join(P, 'clips', 'qc', g['src'] + '.json'), q)
            L['lift'] = round(float(np.clip(r['brightness'] - q['brightness'] - 2, 0, 6)), 1)
        elif 'lift' in look:
            L['lift'] = float(look['lift'])
        key = json.dumps([{k: v for k, v in g.items() if k not in ('start', 'gain')}, src and os.path.getmtime(src), src, W, H, L, draft, code], sort_keys=True)
        out = os.path.join(C, f"{g['src']}_{hashlib.md5(key.encode()).hexdigest()[:14]}.mp4")
        jobs.append((g, src, W, H, L, out, draft))
        files.append(out)
    print(f'{total:.1f} s, {len(tl)} pieces. Rendering ...', flush=True)
    with ProcessPoolExecutor(max(1, min(7, (os.cpu_count() or 2) - 3))) as ex:
        fm = ThreadPoolExecutor(1).submit(mix, P, plan, tl, total, edl, '--no-music' not in args)
        new = sum(ex.map(piece, jobs))
    sound, info = fm.result()
    lst = os.path.join(B, 'list.txt')
    open(lst, 'w', encoding='utf-8').write(''.join("file 'pieces/" + os.path.basename(f) + "'\n" for f in files))
    pic = os.path.join(B, 'picture.mp4')
    ff('-f', 'concat', '-safe', 0, '-i', lst, '-c', 'copy', pic)
    print(f'picture ready ({new} new pieces, {time.time() - T0:.0f} s)', flush=True)
    raw = os.path.join(B, 'mix.wav')
    write_wav(raw, sound * min(1.0, .95 / (np.abs(sound).max() + 1e-9)))
    I, _ = loudness(raw)
    gain = -14 - I
    chain = lambda g: f'volume={g:.2f}dB,aresample=192000,alimiter=limit=0.80:attack=1:release=70:level=false,aresample=48000'
    I2, _ = loudness(raw, chain(gain))                          # the limiter takes a little loudness away: give it back once
    gain += float(np.clip(-14 - I2, 0, 3))
    # captions are drawn straight onto the brightness and colour planes, so the picture is not converted again
    caps, R = [], None
    if '--no-captions' not in args and edl['captions']:
        import captions
        c = plan.get('captions', {})
        R = captions.Renderer(OW, OH, (0, (OH - H) // 2, W, H), float(c.get('y', .5)))
        caps = captions.timeline(edl['captions'], tl)
        if c.get('move_off_faces'):                            # off: the line stays in one fixed place, also over faces
            captions.dodge(pic, caps, R, top=(OH - H) // 2)
    os.makedirs(os.path.join(P, 'out'), exist_ok=True)
    final = os.path.join(P, 'out', 'draft.mp4' if draft else 'reel.mp4')
    if os.path.exists(final) and not draft:
        k = 1
        while os.path.exists(os.path.join(P, 'out', f'reel_old{k}.mp4')):
            k += 1
        os.replace(final, os.path.join(P, 'out', f'reel_old{k}.mp4'))
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', pic, '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'], stdout=subprocess.PIPE)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{OW}x{OH}', '-r', str(FPS), *TAGS, '-i', '-', '-i', raw,
                            '-map', '0:v', '-map', '1:a', '-af', chain(gain), '-c:v', 'libx264', '-crf', '22' if draft else '14', '-preset', 'veryfast' if draft else 'fast',
                            '-profile:v', 'high', '-pix_fmt', 'yuv420p', *TAGS, '-c:a', 'aac', '-b:a', '256k', '-t', f'{total:.4f}', '-map_metadata', '-1',
                            '-movflags', '+faststart', final], stdin=subprocess.PIPE)
    n, ci, fs = 0, 0, W * H * 3 // 2
    blank = np.concatenate([np.full(OW * OH, 16, np.uint8), np.full(OW * OH // 2, 128, np.uint8)])
    while True:
        b = dec.stdout.read(fs)
        if len(b) < fs:
            break
        tm = n / FPS
        while ci < len(caps) and caps[ci]['E'] <= tm:
            ci += 1
        r = R.frame(caps[ci], tm) if ci < len(caps) else None
        if r or OH != H:                                       # the picture on its black frame, then the caption on top
            y = blank.copy()
            o = (OH - H) // 2
            q = np.frombuffer(b, np.uint8)
            y[o * W:(o + H) * W] = q[:W * H]
            for k in range(2):
                c0 = OW * OH + k * (OW * OH // 4) + o // 2 * (W // 2)
                y[c0:c0 + W * H // 4] = q[W * H + k * (W * H // 4):W * H + (k + 1) * (W * H // 4)]
            if r:
                top, a = max(0, r[0]) // 2 * 2, r[1]
                a = a[:min(len(a), OH - top) // 2 * 2]
                Y = y[:OW * OH].reshape(OH, OW)[top:top + len(a)]
                Y[:] = np.clip(Y + a * (235 - Y.astype(np.float32)) + .5, 0, 255)
                a2 = cv2.resize(a, (OW // 2, len(a) // 2), interpolation=cv2.INTER_AREA)
                for k in range(2):
                    c0 = OW * OH + k * (OW * OH // 4)
                    U = y[c0:c0 + OW * OH // 4].reshape(OH // 2, OW // 2)[top // 2:top // 2 + len(a2)]
                    U[:] = np.clip(U + a2 * (128 - U.astype(np.float32)) + .5, 0, 255)
            b = y.tobytes()
        enc.stdin.write(b)
        n += 1
    enc.stdin.close()
    dec.wait()
    if enc.wait() or n != t:
        die(f'the final render is not complete ({n} of {t} frames)')
    save(os.path.join(B, 'timeline.json'), dict(total=total, frames=t, layout=edl['layout'], pieces=tl, captions=caps, sound=info, draft=draft))
    for c in caps:
        if c.get('moved'):
            print(f"  caption \"{' '.join(c['text'])}\" moved: {c['moved']}")
    print(f'{rel(final)}: {total:.1f} s, music {"on" if info["music"] else "OFF"}, {len(info["cues"])} sound effects, {time.time() - T0:.0f} s\nNow run:  python3 pixar.py ' + ('build' if draft else 'qa'))


if __name__ == '__main__':
    main()
