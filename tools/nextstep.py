"""Look at the project and say the ONE thing to do now."""
import contextlib
import io
import os
import sys

import check
from common import approved, characters_used, clip_path, frame_path, get_plan, load, project_dir, real_shots, rel, sheet_path

STEPS = ['project', 'study', 'plan', 'sheets', 'plan approval', 'frames', 'frame approval', 'clips', 'screens', 'music', 'cut', 'build', 'qa', 'look', 'done']


def newer(a, *b):
    return os.path.exists(a) and all(not os.path.exists(x) or os.path.getmtime(a) >= os.path.getmtime(x) for x in b)


def where(P):
    if not P:
        return 'project'
    j = lambda *a: os.path.join(P, *a)
    if not os.path.exists(j('ref', 'study.json')) or not os.path.exists(j('plan.json')):
        return 'study'
    with contextlib.redirect_stdout(io.StringIO()):
        ok = check.run(P, 'plan')
    if not ok:
        return 'plan'
    plan = get_plan(P)
    if any(not sheet_path(P, plan, k) for k in characters_used(plan)):
        return 'sheets'
    if not approved(P, plan, 'plan'):
        return 'plan approval'
    if any(not frame_path(P, s['id']) and not s.get('no_frame') or s.get('last_frame') and not frame_path(P, s['id'] + '_last') for s in real_shots(plan)):
        return 'frames'
    if not approved(P, plan, 'frames'):
        return 'frame approval'
    if any(not clip_path(P, s['id']) for s in real_shots(plan)):
        return 'clips'
    with contextlib.redirect_stdout(io.StringIO()):
        ok = check.run(P, 'clips')
    if not ok:
        return 'clips'
    if any(s.get('screen') and not newer(j('screens', s['id'] + '_hd.mp4'), clip_path(P, s['id'])) for s in real_shots(plan)):
        return 'screens'
    if plan['music']['mode'] != 'none' and not os.path.exists(j('music', 'song.wav')):
        return 'music'
    if not newer(j('edit', 'edl.json'), j('plan.json'), *[clip_path(P, s['id']) for s in real_shots(plan)]):
        return 'cut'
    if not newer(j('out', 'reel.mp4'), j('edit', 'edl.json'), j('music', 'song.wav')) or load(j('edit', 'build', 'timeline.json'), {}).get('draft'):
        return 'build'
    q = load(j('out', 'qa.json'), {})
    if not q.get('ok') or q['video'] != os.path.getmtime(j('out', 'reel.mp4')):
        return 'qa'
    return 'done' if approved(P, plan, 'look') else 'look'


def current_check(P):
    w = where(P)
    return {'sheets': 'sheets', 'plan approval': 'sheets', 'frames': 'frames', 'frame approval': 'frames'}.get(w, 'plan' if w in ('study', 'plan') else 'clips')


def tell(P, w):
    r = rel(P) if P else ''
    run = 'python3 pixar.py '
    T = {
        'project': (None, ['Ask the user for the reference video (a file or a link).', f'Run: {run}new SHORT-NAME --ref PATH_OR_LINK']),
        'study': (None, [f'Run: {run}study      (add --lang es, hi, ... if the video is not in English)']),
        'plan': ('guides/02_plan.md', [f'LOOK at the pictures {r}/ref/sheet_1.jpg (and _2, _3 ...) and read {r}/ref/STUDY.md.',
                                       f'Open {r}/plan.json and replace every TODO. Describe each shot from its three pictures in {r}/ref/shots/ (S01_first.jpg, S01_mid.jpg, S01_last.jpg).',
                                       'A finished example: examples/pixar_dinner/plan.json', f'Run: {run}check plan      and fix what it says, until it says OK.']),
        'sheets': ('guides/03_images.md', [f'Run: {run}prompts', f'For each folder in {r}/prompts/1_sheets/: send prompt.txt with its pictures to the image tool (ChatGPT or Muse).',
                                           'Save each full-size picture into inbox/ with the character name, like MIA.png', f'Run: {run}collect', f'Run: {run}check sheets']),
        'plan approval': ('guides/01_rules.md', [f'Run: {run}check sheets      and look at the board it makes.', f'SHOW THE USER the shot list (from {r}/plan.json) and {r}/sheets/board_1.jpg. Ask: "Is this right? Can I make the pictures?"',
                                                 'STOP AND WAIT for the answer. Change what they ask for.', f'Only after a clear yes: {run}approve plan --by "THE USER\'S OWN WORDS"']),
        'frames': ('guides/03_images.md', [f'Run: {run}prompts', f'For each folder in {r}/prompts/2_frames/ that has no picture yet: send prompt.txt with its pictures to the image tool.',
                                           'Save each full-size picture into inbox/ with the shot id, like S04.png or S04_last.png', f'Run: {run}collect', f'Run: {run}check frames']),
        'frame approval': ('guides/01_rules.md', [f'Run: {run}check frames', f'LOOK at {r}/frames/compare_1.jpg (and _2 ...): same framing as the reference? same faces as the sheets? correct hands and printed text? Redo the wrong ones.',
                                                  'SHOW THE USER the same pictures. Say that making the clips uses video credits. STOP AND WAIT for the answer.',
                                                  f'Only after a clear yes: {run}approve frames --by "THE USER\'S OWN WORDS"']),
        'clips': ('guides/04_clips.md', [f'If clips are still missing, run: {run}prompts', f'Open ONE new chat in the video tool (Muse). Send {r}/prompts/3_clips/message_00_characters, then message_01, message_02 ... in order, all in this same chat.',
                                         'Save each video into inbox/ with its shot id, like S04.mp4', f'Run: {run}collect', f'Run: {run}check clips      and make the wrong ones again in the same chat.']),
        'screens': ('guides/06_edit.md', [f'Run: {run}screens      and look at the picture it makes.']),
        'music': ('guides/07_sound.md', ['Ask the user for the song file, or take the music from the reference.', f'Run: {run}music FILE --start SECONDS      or: {run}music reference --from A --to B']),
        'cut': ('guides/06_edit.md', [f'Run: {run}cut']),
        'build': ('guides/06_edit.md', [f'Run: {run}build']),
        'qa': ('guides/08_final_check.md', [f'Run: {run}qa      and fix every FAIL.']),
        'look': ('guides/08_final_check.md', [f'LOOK at every {r}/out/compare_*.jpg and go through the list in the guide. Fix what is wrong, then cut, build and qa again.',
                                              f'When it is right: {run}approve look --by "WHAT YOU CHECKED"']),
        'done': (None, [f'The reel is finished: {r}/out/reel.mp4', 'Give it to the user. Tell them the length, what you changed from the reference, and anything that is not perfect.',
                        'If the user wants a change: edit plan.json, then run next again.'])}
    g, steps = T[w]
    print(f'STEP {STEPS.index(w) + 1} of {len(STEPS)}: {w.upper()}' + (f'      project: {os.path.basename(P)}' if P else ''))
    if g:
        print(f'First read: {g}')
    for i, s in enumerate(steps, 1):
        print(f'  {i}. {s}')
    if w != 'done':
        print(f'Then run:  {run}next')


if __name__ == '__main__':
    P = project_dir(required=False)
    w = where(P)
    if sys.argv[1] == 'status':
        print('project: ' + (os.path.basename(P) if P else 'none'))
        for s in STEPS[:-1]:
            print(('  [x] ' if STEPS.index(s) < STEPS.index(w) else '  [ ] ') + s + ('   <- now' if s == w else ''))
    else:
        tell(P, w)
        if P and w in ('plan', 'clips') and (w == 'plan' or all(clip_path(P, s['id']) for s in real_shots(get_plan(P)))):
            print('\nWhat is still wrong:')
            check.run(P, w)
