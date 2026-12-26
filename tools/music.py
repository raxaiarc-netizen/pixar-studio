"""Set the song.
usage: pixar.py music FILE [--start S]            a song file (its best part starts at S seconds)
       pixar.py music reference --from A --to B   cut the music out of the reference between A and B seconds (where nobody speaks)"""
import argparse
import os
import subprocess
import sys

from common import TOOLS, die, ff, get_plan, load, probe, project_dir, rel, save

ap = argparse.ArgumentParser(prog='pixar.py music')
ap.add_argument('file')
ap.add_argument('--start', type=float, default=0.0)
ap.add_argument('--from', dest='a', type=float)
ap.add_argument('--to', dest='b', type=float)
a = ap.parse_args(sys.argv[2:])
P = project_dir()
plan = get_plan(P)
need = load(os.path.join(P, 'ref', 'study.json'), {}).get('duration', 60) + 20
src = os.path.expanduser(a.file)
if a.file == 'reference':
    if a.a is None or a.b is None:
        s = load(os.path.join(P, 'ref', 'study.json'))['sound'].get('music_alone_seconds')
        die(f'say which part: --from A --to B. Seconds with music and no voice in the reference: {s or "none found"}')
    src, start, length = os.path.join(P, 'ref', 'reference.mp4'), a.a, a.b - a.a
elif not os.path.exists(src):
    die(f'cannot find {a.file}')
else:
    start = a.start
    length = probe(src)['duration'] - start
if length < 3:
    die('that part is too short: at least 3 seconds are needed')
part, song = os.path.join(P, 'music', 'part.wav'), os.path.join(P, 'music', 'song.wav')
ff('-ss', start, '-t', min(length, need), '-i', src, '-vn', '-ac', 2, '-ar', 48000, part)
if length >= need:
    os.replace(part, song)
else:                                                         # too short for the reel: loop it where the ear does not notice
    guard = 4.5 if length > 12 else max(1.0, length * .35)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, 'music_loop.py'), part, song, '--length', str(need), '--tail-guard', str(guard),
                        '--min-start', str(min(1.0, length * .1))])
    if r.returncode:
        die('the loop failed')
plan['music'].update(source='the reference' if a.file == 'reference' else os.path.basename(src))
save(os.path.join(P, 'plan.json'), plan)
print(f'Song saved: {rel(song)}. A famous song may be used in a normal post, but not in a paid ad.')
