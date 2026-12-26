"""File finished pictures and videos into the project by the shot number or character name in their file name.
usage: pixar.py collect [FOLDER]      looks in inbox/ (or FOLDER) for names like S04.png, S04_last.png, MIA.png, shot4_x.mp4
       pixar.py collect --set S04=path/to/file.mp4 [S05=...]      when the names say nothing"""
import os
import re
import shutil
import subprocess
import sys

from common import IMG, INBOX, VID, characters_used, ff, get_plan, project_dir, real_shots, rel


def target(name, ids, chars):
    """file name -> sheet / frame / clip key"""
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext not in IMG + VID:
        return None
    for c in sorted(chars, key=len, reverse=True):
        if ext in IMG and re.search(rf'(?<![a-z0-9]){re.escape(c.lower())}(?![a-z0-9])', stem.lower()):
            return 'sheets', c
    m = re.search(r'(?<![a-z0-9])(?:shot[ _-]*|s)0*(\d{1,3})([a-z]?)(?![a-z0-9])(?:.*?(last))?', stem.lower())
    if not m:
        return None
    sid = next((i for i in ids if re.match(r'S0*(\d+)([A-Z]?)$', i).groups() == (m.group(1), m.group(2).upper())), None)
    if not sid:
        return None
    return ('frames', sid + ('_last' if m.group(3) else '')) if ext in IMG else ('clips', sid)


def put(P, src, kind, key):
    ext = os.path.splitext(src)[1].lower()
    d = os.path.join(P, kind)
    old = [os.path.join(d, key + e) for e in IMG + VID if os.path.exists(os.path.join(d, key + e))]
    if old:                                                    # never overwrite: keep the earlier version
        k = 1
        while os.path.exists(os.path.join(d, 'old', f'{key}_v{k}{os.path.splitext(old[0])[1]}')):
            k += 1
        os.makedirs(os.path.join(d, 'old'), exist_ok=True)
        shutil.move(old[0], os.path.join(d, 'old', f'{key}_v{k}{os.path.splitext(old[0])[1]}'))
    shutil.copy(src, os.path.join(d, key + ext))
    print(f'  {os.path.basename(src)}  ->  {rel(os.path.join(d, key + ext))}' + ('   (the old one is in old/)' if old else ''))


def main():
    P = project_dir()
    plan = get_plan(P)
    ids, chars = [s['id'] for s in real_shots(plan)], characters_used(plan)
    args = sys.argv[2:]
    if args and args[0] == '--set':
        for a in args[1:]:
            k, src = a.split('=', 1)
            src = os.path.expanduser(src)
            isimg = os.path.splitext(src)[1].lower() in IMG
            if not os.path.exists(src) or not (k in chars or k.replace('_last', '') in ids):
                print(f'  cannot use {a}: check the shot id and the path')
                continue
            put(P, src, 'sheets' if k in chars else 'frames' if isimg else 'clips', k)
        return
    folder = os.path.expanduser(args[0]) if args else INBOX
    if not os.path.isdir(folder):
        print(f'STOP: there is no folder {folder}')
        sys.exit(1)
    found, unknown = {}, []
    for f in sorted(os.listdir(folder), key=lambda f: os.path.getmtime(os.path.join(folder, f))):
        if f.startswith('.') or not os.path.isfile(os.path.join(folder, f)):
            continue
        t = target(f, ids, chars)
        if t:
            found[t] = f                                      # the newest file wins
        else:
            unknown.append(f)
    for (kind, key), f in sorted(found.items()):
        put(P, os.path.join(folder, f), kind, key)
        if folder == INBOX:                                    # the copy is in the project: clear the inbox
            os.makedirs(os.path.join(INBOX, 'done'), exist_ok=True)
            shutil.move(os.path.join(INBOX, f), os.path.join(INBOX, 'done', f))
    print(f'{len(found)} files filed.')
    if unknown and folder == INBOX:
        print('I do not know which shot these are. Rename them (like S04.mp4) or use --set S04=FILE:\n  ' + '\n  '.join(unknown[:30]))


if __name__ == '__main__':
    main()
