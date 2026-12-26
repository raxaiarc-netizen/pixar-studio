"""Write every image and video prompt from plan.json, each with the pictures to attach."""
import os
import shutil
import sys

import cv2

from common import CONFIG, characters_used, clip_path, frame_path, get_plan, probe, project_dir, read_img, real_shots, rel, sheet_path, shots, spoken, write_img

SHAPE = {'square': ('Square 1:1', '1024x1024', 'SQUARE 1:1'), 'vertical': ('Vertical 9:16', '1080x1920', 'VERTICAL 9:16'),
         'landscape': ('Widescreen 16:9', '1920x1080', 'WIDESCREEN 16:9')}
CAMERA = {
    'locked': 'The camera is LOCKED: it does not move, zoom, pan or shake at all.',
    'slow push-in': 'Camera: one very slow, smooth push-in. No pan, no shake.',
    'push-in': 'Camera: one smooth, clear push-in. No shake.',
    'pull-out': 'Camera: one smooth pull-out that reveals the scene. No shake.',
    'pan left': 'Camera: one smooth pan to the left, then it stops.', 'pan right': 'Camera: one smooth pan to the right, then it stops.',
    'tilt up': 'Camera: one smooth tilt up, then it stops.', 'tilt down': 'Camera: one smooth tilt down, then it stops.'}


def job(folder, text, pics):
    """one folder = one message: prompt.txt plus numbered pictures to attach"""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    names = []
    for i, (label, src) in enumerate(pics, 1):
        im = read_img(src)
        if im is None:
            continue
        name = f'{i}_{label}.jpg'
        write_img(os.path.join(folder, name), im, 93)
        names.append(name)
    open(os.path.join(folder, 'prompt.txt'), 'w', encoding='utf-8').write(text.strip() + '\n')
    return names


def sheet_prompt(key, c, style):
    keep = c.get('keep_reference_face')
    return f"""Create an image. Character sheet of {key}: {c['role']}, an original animated character, not based on any real person.
Style: {style}.
{'Use the attached film frame for the face, hair and rendering style: keep the same character.' if keep else 'Use the attached film frame ONLY for the rendering style and the light. Do NOT copy the face of anyone in it: ' + key + ' is a new, different person.'}
Look: {c['look']}
Outfit: {c['outfit']}
LAYOUT: one 3:2 landscape image (1536x1024) on a flat neutral grey studio background, evenly lit, no environment, no text, no labels.
Top row, three panels: (1) front-facing close-up of head and shoulders, (2) full body front view, neutral standing pose, (3) full body back view, same pose and scale.
Bottom row: four small head-and-shoulder close-ups with these expressions: {', '.join(c['expressions'])}.
The face, proportions and costume are exactly the same in every panel."""


def outfit_note(plan, s):
    o = s.get('outfits') or {}
    return ''.join(f" In this shot {k} wears: {v}." for k, v in o.items())


def frame_prompt(plan, s, last=False):
    sh = SHAPE[plan['layout']]
    who = s.get('characters', [])
    out = f"""Create an image. {sh[0]} ({sh[1]}) still from a film. Style: {plan['style']}.
Picture 1 is a frame of a reference film: copy ONLY its camera angle, framing, composition, distance, set layout and light. Do NOT copy its people. Ignore any caption or logo in it.
"""
    if last:
        out += 'Picture 2 is the FIRST frame of this same shot. This new image is its LAST frame: same set, same light, same camera, same characters and clothes; only the change described below.\n'
    if who:
        out += f"The other attached picture(s) are character sheets for {', '.join(who)}: the people must be exactly these characters (same face, hair, body, outfit).\n"
    out += f"SET: {plan['sets'][s['set']]}\nFRAMING: {s['framing']}\n"
    out += (f"THE LAST MOMENT OF THE SHOT: {s['last_frame']}" if last else f"THE FIRST MOMENT OF THE SHOT: {s['first_frame']}") + outfit_note(plan, s) + '\n'
    if s.get('screen'):
        out += 'The device screen that faces us is completely plain bright white, with no content, fully visible and large.\n'
    if s.get('frame_text'):
        out += f"Printed inside the picture, spelled exactly like this: {s['frame_text']}\nNo other text anywhere.\n"
    else:
        out += 'No text, letters, captions, logos or watermarks anywhere.\n'
    return out + ('This is the last frame of the shot.' if last else 'Any mouth that speaks later is still closed or just opening. This is one single full picture, not a collage.')


def clip_line(plan, s):
    who = {l['who'] for l in s.get('lines', [])}
    secs = clip_seconds(s)
    t = f"SHOT {s['id']} = {s['id']}.jpg, about {secs}s. {CAMERA[s['camera']]} {s['action'].rstrip('.')}."
    for l in s.get('lines', []):
        t += f" {l['who']} says{(' ' + l['how']) if l.get('how') else ''}: \"{spoken(l['say'])}\"."
    t += (f" Only {' and '.join(sorted(who))} speak{'s' if len(who) == 1 else ''}; everybody else keeps the mouth closed." if who else ' No dialogue, nobody speaks.')
    if s.get('ending') and not s.get('last_frame'):
        t += f" At the end: {s['ending'].rstrip('.')}."
    if s.get('last_frame'):
        t += f" The clip ends exactly like {s['id']}_last.jpg: {s['last_frame'].rstrip('.')}."
    if s.get('screen'):
        t += ' IMPORTANT: the device screen stays completely plain bright white the whole time and stays in view.'
    if s.get('frame_text'):
        t += ' Keep the text that is already printed in the picture exactly as it is.'
    return t + f" Sound: {s['sound'].rstrip('.')}."


def clip_seconds(s):
    """ask for more than the edit needs: a clip that is too short cannot be saved"""
    n = len(' '.join(spoken(l['say']) for l in s.get('lines', [])).split())
    return min(10, max(3, int(round(n / 2.6 + 1.6 + .4 * max(0, len(s.get('lines', [])) - 1))))) if n else 3


def rules(plan):
    v = '\n'.join(f"  {k}: {plan['characters'][k]['voice']}" for k in characters_used(plan) if any(l['who'] == k for s in real_shots(plan) for l in s.get('lines', [])))
    return f"""RULES FOR EVERY SHOT
- Animate the picture with that shot's file name as the EXACT first frame: keep its framing, characters, light and set. Do not redraw, restyle or recompose it.
- {SHAPE[plan['layout']][2]}. {plan['style']}, from the first frame to the last. Faces, hair and clothes stay identical through the whole clip. Smooth, natural, expressive acting.
- One continuous shot per clip. No cuts inside a clip. The camera stays locked unless the shot says otherwise.
- The same voice for each character in every shot of this chat:
{v or '  (nobody speaks)'}
- Only the listed character speaks, exactly the listed words, once, starting within the first half second. Every line is finished at least half a second before the clip ends. The mouth matches the words.
- In-scene sound only. NO music, no narration, no on-screen text, no captions, no subtitles.
- One separate video per shot, not merged. Name each video with its shot number."""


def main():
    P = project_dir()
    plan = get_plan(P)
    base = os.path.join(P, 'prompts')
    R = lambda sid, tag='first': os.path.join(P, 'ref', 'shots', f'{sid}_{tag}.jpg')
    todo = []
    for k in characters_used(plan):
        c = plan['characters'][k]
        if not c.get('library'):
            job(os.path.join(base, '1_sheets', k), sheet_prompt(k, c, plan['style']), [('style', R(c.get('ref_shot', 'S01'), 'mid'))])
            if not sheet_path(P, plan, k):
                todo.append(('sheet', k))
    for s in real_shots(plan):
        pics = [('reference', R(s['ref']))] if s.get('ref') else []
        sheets = [('sheet_' + c, sheet_path(P, plan, c)) for c in s.get('characters', [])]
        if s.get('first_frame'):
            job(os.path.join(base, '2_frames', s['id']), frame_prompt(plan, s), pics + sheets)
            if not frame_path(P, s['id']):
                todo.append(('frame', s['id']))
        if s.get('last_frame'):
            job(os.path.join(base, '2_frames', s['id'] + '_last'), frame_prompt(plan, s, True),
                ([('reference', R(s['ref'], 'last'))] if s.get('ref') else []) + [('first_frame', frame_path(P, s['id']))] + sheets)
            if not frame_path(P, s['id'] + '_last'):
                todo.append(('frame', s['id'] + '_last'))
    # clips: one chat. message 0 = sheets, then batches; plus one stand-alone prompt per shot for other generators
    left = [s for s in real_shots(plan) if not clip_path(P, s['id'])]
    clips = os.path.join(base, '3_clips')
    shutil.rmtree(clips, ignore_errors=True)
    used = characters_used(plan)
    if left:
        job(os.path.join(clips, 'message_00_characters'),
            "I'm making an animated short in this chat, one clip per shot. These pictures are the character sheets: " + ', '.join(used) +
            '. Use exactly these faces, hair, bodies and outfits in every shot. Please do NOT generate anything yet. Just keep them and answer "ready".',
            [(k, sheet_path(P, plan, k)) for k in used])
        batch, n, m = [], 0, 1
        groups = []
        for s in left:
            a = 1 + bool(s.get('last_frame'))
            if batch and (len(batch) >= CONFIG['clips_per_message'] or n + a > CONFIG['attachments_per_message']):
                groups.append(batch); batch, n = [], 0
            batch.append(s); n += a
        groups.append(batch)
        for m, g in enumerate(groups, 1):
            text = f"BATCH {m} of {len(groups)}. Same chat, same characters, same voices as before.\n\n{rules(plan)}\n\nPlease generate these {len(g)} clips now:\n" + '\n'.join(clip_line(plan, s) for s in g)
            d = os.path.join(clips, f'message_{m:02d}')
            os.makedirs(d)
            open(os.path.join(d, 'prompt.txt'), 'w', encoding='utf-8').write(text + '\n')
            for s in g:
                for x in (s['id'], s['id'] + '_last'):
                    im = read_img(frame_path(P, x))
                    if im is not None:
                        write_img(os.path.join(d, x + '.jpg'), im, 94)
        for s in left:
            d = os.path.join(clips, 'one_by_one')
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, s['id'] + '.txt'), 'w', encoding='utf-8').write(rules(plan) + '\n\n' + clip_line(plan, s) + '\n')
    n = {k: [x for t, x in todo if t == k] for k in ('sheet', 'frame')}
    print(f"Prompts are in {rel(base)}/")
    print(f"  still to make: {len(n['sheet'])} character sheets {n['sheet']}, {len(n['frame'])} frames, {len(left)} clips")


if __name__ == '__main__':
    main()
