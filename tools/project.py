"""new, use, approve"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

from common import PROJECTS, ROOT, die, get_plan, load, probe, project_dir, rel, save


def env_token(name):
    if os.environ.get(name):
        return os.environ[name].strip()
    p = os.path.join(ROOT, '.env')
    for l in open(p, encoding='utf-8') if os.path.exists(p) else []:
        if l.strip().startswith(name + '='):
            return l.split('=', 1)[1].strip().strip('"\'')
    return ''


def fetch(url, out):
    if 'instagram.com' in url:
        tok = env_token('APIFY_TOKEN')
        if not tok:
            die('Instagram links need an Apify key. Either put  APIFY_TOKEN=...  in the file .env, or ask the user for the video file itself.')
        code = re.search(r'/(?:p|reels?|tv)/([\w-]+)', url)
        if not code:
            die('this does not look like a reel link')
        body = json.dumps(dict(directUrls=[f'https://www.instagram.com/p/{code.group(1)}/'], resultsType='posts', resultsLimit=1)).encode()
        req = urllib.request.Request('https://api.apify.com/v2/acts/apify~instagram-scraper/run-sync-get-dataset-items', data=body,
                                     method='POST', headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + tok})
        try:
            items = json.load(urllib.request.urlopen(req, timeout=240))
            link = items[0]['videoUrl']
            with urllib.request.urlopen(urllib.request.Request(link, headers={'User-Agent': 'Mozilla/5.0'}), timeout=240) as r, open(out, 'wb') as f:
                shutil.copyfileobj(r, f)
        except Exception as e:
            die(f'the download did not work ({type(e).__name__}). Ask the user for the video file. Do not try other ways.')
        return
    y = shutil.which('yt-dlp')
    if not y:
        die('links from this site need yt-dlp. Ask the user for the video file, or install yt-dlp.')
    if subprocess.run([y, '-q', '-f', 'bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b', '--merge-output-format', 'mp4', '-o', out, url]).returncode:
        die('the download did not work. Ask the user for the video file.')


def new(argv):
    ap = argparse.ArgumentParser(prog='pixar.py new')
    ap.add_argument('name')
    ap.add_argument('--ref', required=True, help='the reference video: a file or a link')
    a = ap.parse_args(argv)
    name = re.sub(r'[^\w-]+', '-', a.name).strip('-').lower()
    P = os.path.join(PROJECTS, name)
    if os.path.exists(P):
        die(f'the project {name} already exists. Open it with:  python3 pixar.py use {name}')
    link = re.match(r'https?://', a.ref)
    if not link and not os.path.exists(os.path.expanduser(a.ref)):
        die(f'cannot find the file {a.ref}')
    os.makedirs(os.path.join(P, 'ref'))
    dst = os.path.join(P, 'ref', 'reference.mp4')
    try:
        if link:
            fetch(a.ref, dst)
        else:
            shutil.copy(os.path.expanduser(a.ref), dst)
        info = probe(dst)
        if not info or 'w' not in info:
            die('that file is not a video')
    except SystemExit:
        shutil.rmtree(P)                                     # only the empty project made a moment ago
        raise
    for d in ('sheets', 'frames', 'clips', 'music', 'screens', 'sfx', 'out'):
        os.makedirs(os.path.join(P, d))
    open(os.path.join(ROOT, 'current_project'), 'w', encoding='utf-8').write(name)
    print(f'Project {name} is ready: {info["duration"]:.1f} s reference, {info["w"]}x{info["h"]}.\nNow run:  python3 pixar.py study')


def use(argv):
    if not argv or not os.path.isdir(os.path.join(PROJECTS, argv[0])):
        die('projects: ' + ', '.join(sorted(d for d in os.listdir(PROJECTS) if os.path.isdir(os.path.join(PROJECTS, d)))))
    open(os.path.join(ROOT, 'current_project'), 'w', encoding='utf-8').write(argv[0])
    print('Open project: ' + argv[0])


def approve(argv):
    ap = argparse.ArgumentParser(prog='pixar.py approve')
    ap.add_argument('step', choices=['plan', 'frames', 'look'])
    ap.add_argument('--by', required=True, help="for plan and frames: the user's own words. For look: what you saw")
    a = ap.parse_args(argv)
    P = project_dir()
    import state
    path = os.path.join(P, 'approvals.json')
    ok = load(path, {})
    if a.step in ('plan', 'frames'):
        import check
        for step in ('plan', 'sheets') if a.step == 'plan' else ('frames',):
            if not check.run(P, step, quiet=True):
                die(f'this cannot be approved yet. Run:  python3 pixar.py check {step}')
    ok[a.step] = dict(by=a.by, when=datetime.datetime.now().isoformat(timespec='minutes'), mark=state.mark(P, get_plan(P), a.step))
    save(path, ok)
    print(f'Saved: {a.step} approved. Now run:  python3 pixar.py next')


if __name__ == '__main__':
    {'new': new, 'use': use, 'approve': approve}[sys.argv[1]](sys.argv[2:])
