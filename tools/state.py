"""A fingerprint of the work an approval was given for: change the work and the approval no longer counts."""
import hashlib
import json
import os

from common import characters_used, frame_path, real_shots, sheet_path


def mark(P, plan, step):
    h = hashlib.sha1()
    if step == 'plan':
        keep = {k: plan.get(k) for k in ('story', 'changes', 'layout', 'sets', 'characters')}
        keep['shots'] = [{k: s.get(k) for k in ('id', 'type', 'set', 'characters', 'framing', 'action', 'ending', 'lines', 'camera', 'skip')} for s in plan['shots']]
        h.update(json.dumps(keep, sort_keys=True).encode())
        return h.hexdigest()
    files = [frame_path(P, s['id']) for s in real_shots(plan)] + [sheet_path(P, plan, c) for c in characters_used(plan)] if step == 'frames' else \
            [os.path.join(P, 'out', 'reel.mp4')]
    for f in files:
        if f and os.path.exists(f):
            h.update(open(f, 'rb').read())
    return h.hexdigest()
