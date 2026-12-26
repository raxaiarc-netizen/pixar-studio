"""Shared helpers: paths, ffmpeg, project files, speech recognition, contact sheets."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading

os.environ.setdefault('CT2_VERBOSE', '-1')
os.environ.setdefault('OPENCV_LOG_LEVEL', 'ERROR')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
PROJECTS = os.path.join(ROOT, 'projects')
ASSETS = os.path.join(ROOT, 'assets')
INBOX = os.path.join(ROOT, 'inbox')
SR = 48000
for _s in (sys.stdout, sys.stderr):                       # Windows consoles
    if hasattr(_s, 'reconfigure'):
        _s.reconfigure(encoding='utf-8', errors='replace')
if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
    except ImportError:
        pass
CONFIG = dict(
    images_per_message=4,      # Muse draws at most 4 images per message
    clips_per_message=6,       # Muse makes at most 6 videos per message
    attachments_per_message=8,
    whisper_model='small',     # small.en is used for English
)
if os.path.exists(os.path.join(ROOT, 'config.json')):
    CONFIG.update(json.load(open(os.path.join(ROOT, 'config.json'), encoding='utf-8')))


def die(msg):
    print('STOP: ' + msg, file=sys.__stdout__, flush=True)          # also visible while a check runs silently
    sys.exit(1)


def ff(*args, **kw):
    """run ffmpeg quietly; show its own error if it fails"""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-v', 'error', '-y', *map(str, args)], capture_output=True, **kw)
    if r.returncode:
        die('ffmpeg failed:\n' + r.stderr.decode('utf-8', 'replace')[-1500:])
    return r.stdout


def ff_report(*args):
    """run an ffmpeg measuring filter and return what it printed"""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', *map(str, args), '-f', 'null', '-'], capture_output=True)
    return r.stderr.decode('utf-8', 'replace')


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'stream=codec_type,width,height,r_frame_rate,nb_frames,color_space,duration:format=duration', '-of', 'json', path],
                       capture_output=True, text=True)
    if r.returncode:
        return None
    j = json.loads(r.stdout)
    v = next((s for s in j['streams'] if s['codec_type'] == 'video'), None)
    out = dict(duration=float(j.get('format', {}).get('duration') or 0), audio=any(s['codec_type'] == 'audio' for s in j['streams']))
    if v:
        n, d = map(int, v['r_frame_rate'].split('/'))
        out.update(w=v['width'], h=v['height'], fps=n / d if d else 0, space=v.get('color_space'))
    return out


def audio(path, a=None, b=None, sr=SR, ch=2, speed=1.0):
    import numpy as np
    cmd = []
    if a is not None:
        cmd += ['-ss', f'{max(0, a):.4f}']
    if b is not None:
        cmd += ['-t', f'{b - max(0, a or 0):.4f}']
    cmd += ['-i', path, '-vn']
    if abs(speed - 1) > 1e-3:
        f, s = [], speed                                   # atempo is clean up to 2x: chain it above that
        while s > 2:
            f.append('atempo=2'); s /= 2
        cmd += ['-af', ','.join(f + [f'atempo={s:.5f}'])]
    raw = ff(*cmd, '-ac', ch, '-ar', sr, '-f', 'f32le', '-')
    x = np.frombuffer(raw, np.float32).copy()
    return x.reshape(-1, ch) if ch > 1 else x


# ---------------------------------------------------------------------------------------------- project files
def project_dir(required=True):
    name = os.environ.get('PIXAR_PROJECT', '')
    ptr = os.path.join(ROOT, 'current_project')
    if not name and os.path.exists(ptr):
        name = open(ptr, encoding='utf-8').read().strip()
    p = os.path.join(PROJECTS, name) if name else ''
    if not name or not os.path.isdir(p):
        if required:
            die('no project is open. Start one:  python3 pixar.py new my-reel --ref reference.mp4')
        return None
    return p


def load(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        return json.load(open(path, encoding='utf-8'))
    except json.JSONDecodeError as e:
        die(f'{path} is not valid JSON: line {e.lineno}, column {e.colno}: {e.msg}. Fix that line and run the command again.')


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
    os.replace(path + '.tmp', path)


def get_plan(P):
    plan = load(os.path.join(P, 'plan.json'))
    if plan is None:
        die('plan.json does not exist yet. Run: python3 pixar.py study')
    return plan


def shots(plan):
    return [s for s in plan['shots'] if not s.get('skip')]


def real_shots(plan):
    return [s for s in shots(plan) if s['type'] != 'card']


def spoken(text):
    """the words a character says: {$40|forty dollars} -> forty dollars"""
    return re.sub(r'\{[^|}]*\|([^}]*)\}', r'\1', text)


def line_text(shot):
    return ' '.join(spoken(l['say']) for l in shot.get('lines', []))


def norm(w):
    return re.sub(r"[^\w$%]", '', w.lower().replace('’', "'"))


def find_media(folder, stem, exts):
    for e in exts:
        p = os.path.join(folder, stem + e)
        if os.path.exists(p):
            return p
    return None


IMG = ('.png', '.jpg', '.jpeg', '.webp')
VID = ('.mp4', '.mov', '.webm', '.m4v', '.mkv')


def sheet_path(P, plan, key):
    c = plan['characters'][key]
    if c.get('library'):
        return find_media(os.path.join(ROOT, 'characters', c['library']), 'sheet', IMG)
    return find_media(os.path.join(P, 'sheets'), key, IMG)


def frame_path(P, sid):
    return find_media(os.path.join(P, 'frames'), sid, IMG)


def clip_path(P, sid):
    return find_media(os.path.join(P, 'clips'), sid, VID)


# ---------------------------------------------------------------------------------------------- speech
_model, _lock = None, threading.Lock()


def transcribe(src, lang='en'):
    """-> [{'w','start','end'}] : words with times"""
    global _model
    import types
    sys.modules.setdefault('av', types.ModuleType('av'))      # we decode with ffmpeg; its second copy of FFmpeg only prints warnings
    from faster_whisper import WhisperModel
    x = audio(src, sr=16000, ch=1)
    if len(x) < 1600 or abs(x).max() < 1e-4:
        return []
    with _lock:                                                # one loader; a failure must not lock out the others
      if _model is None:
        name = CONFIG['whisper_model'] + ('.en' if lang == 'en' and '.' not in CONFIG['whisper_model'] and not CONFIG['whisper_model'].startswith('large') else '')
        _model = WhisperModel(name, device='cpu', compute_type='int8', cpu_threads=max(1, (os.cpu_count() or 4) // 4), num_workers=3)
    segs, _ = _model.transcribe(x, language=lang, word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    out = []
    for s in segs:
        if s.no_speech_prob > 0.8 and s.avg_logprob < -1.0:
            continue
        out += [dict(w=w.word.strip(), start=round(float(w.start), 3), end=round(float(w.end), 3)) for w in s.words]
    return snap_onsets(x, out)


def snap_onsets(x, words, sr=16000):
    """Whisper starts the first word after a pause too early: move it to where the voice really begins."""
    import numpy as np
    hop = sr // 100
    n = len(x) // hop
    if n < 5 or not words:
        return words
    e = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-7)
    thr = max(np.percentile(e, 95) - 26, np.percentile(e, 10) + 6)
    prev = 0.0
    for w in words:
        if w['start'] - prev > 0.12 or prev == 0.0:
            a, b = int(w['start'] * 100), min(n, int(max(w['end'] - 0.05, w['start'] + 0.02) * 100))
            on = np.flatnonzero(e[a:b] > thr)
            if len(on) and on[0] > 1:
                w['start'] = round((a + int(on[0])) / 100, 3)
        prev = w['end']
    return words


def match_words(want, heard):
    """align the expected words with the heard ones -> for each expected word the index of the heard word or None"""
    import difflib
    a, b = [norm(w) for w in want], [norm(w['w']) for w in heard]
    out = [None] * len(a)
    for op, i0, i1, j0, j1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == 'equal' or (op == 'replace' and i1 - i0 == j1 - j0):
            for k in range(i1 - i0):
                if op == 'equal' or difflib.SequenceMatcher(None, a[i0 + k], b[j0 + k]).ratio() >= 0.5:
                    out[i0 + k] = j0 + k
    return out


# ---------------------------------------------------------------------------------------------- pictures
def grab(path, t, width=None):
    """one frame of a video as a BGR image"""
    import cv2
    c = cv2.VideoCapture(path)
    fps = c.get(cv2.CAP_PROP_FPS) or 24
    n = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
    c.set(cv2.CAP_PROP_POS_FRAMES, max(0, min(n - 1, int(round(t * fps)))))
    ok, f = c.read()
    c.release()
    if not ok:
        return None
    return cv2.resize(f, (width, int(f.shape[0] * width / f.shape[1])), interpolation=cv2.INTER_AREA) if width else f


def contact(rows, out, cell=230, per=6, gap=6):
    """rows: list of (label, [images]); writes OUT_1.jpg, OUT_2.jpg ... with `per` groups side by side"""
    import cv2
    import numpy as np
    files = []
    if not rows:
        return files
    k = max(len(r[1]) for r in rows)
    ims = [i for r in rows for i in r[1] if i is not None]
    if not ims:
        return files
    h = max(int(i.shape[0] * cell / i.shape[1]) for i in ims)
    h = min(h, int(cell * 1.8))
    page = per * (3 if h < cell * 1.3 else 2)
    for p in range(0, len(rows), page):
        part = rows[p:p + page]
        lines = []
        for q in range(0, len(part), per):
            g = part[q:q + per]
            canvas = np.full((26 + k * (h + gap), per * (cell + gap), 3), 24, np.uint8)
            for i, (label, pics) in enumerate(g):
                x = i * (cell + gap)
                cv2.putText(canvas, label[:30], (x + 4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (0, 255, 255), 1, cv2.LINE_AA)
                for j, im in enumerate(pics):
                    y = 26 + j * (h + gap)
                    if im is None:
                        cv2.putText(canvas, 'no picture', (x + 40, y + h // 2), 0, 0.7, (90, 90, 255), 2)
                        continue
                    s = min(cell / im.shape[1], h / im.shape[0])
                    im = cv2.resize(im, (max(1, int(im.shape[1] * s)), max(1, int(im.shape[0] * s))), interpolation=cv2.INTER_AREA)
                    canvas[y:y + im.shape[0], x:x + im.shape[1]] = im
            lines.append(canvas)
        f = f'{out}_{len(files) + 1}.jpg'
        write_img(f, np.vstack(lines))
        files.append(f)
    return files


def read_img(path):
    import cv2
    import numpy as np
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR) if path and os.path.exists(path) else None


def write_img(path, im, q=90):
    import cv2
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cv2.imencode(os.path.splitext(path)[1], im, [cv2.IMWRITE_JPEG_QUALITY, q] if path.endswith('.jpg') else [])[1].tofile(path)


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def characters_used(plan):
    used = []
    for s in real_shots(plan):
        for c in list(s.get('characters', [])) + [l['who'] for l in s.get('lines', [])]:
            if c in plan['characters'] and c not in used:
                used.append(c)
    return used


def approved(P, plan, step):
    import state
    a = load(os.path.join(P, 'approvals.json'), {}).get(step)
    return bool(a) and a['mark'] == state.mark(P, plan, step)
