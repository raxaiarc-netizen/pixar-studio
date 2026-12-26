"""The caption style: white glowing ALL CAPS Montserrat, one centred line, every word fades in as it is spoken.
All numbers were measured frame by frame on a reference reel (at a 720 px wide picture) and scale with the picture."""
import os
import re

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import ASSETS

ST = dict(size=20.57, track0=-1.85, track1=3.75, lead_first=.14, lead=.09, fade_pre=.015, fade_in=.21, blur_in=2.0, hold=.30,
          min_show=.12, exit=.22, blur_out=3.0, glow=((1.018, 3.736), (.625, 9.412)))
SS = 3


def display(tok):
    t = tok.replace('’', "'").upper()
    t = re.sub(r"^[^\w$']+", '', t)
    return re.sub(r'[^\w$%]+$', '', t)


def timeline(caps, tl):
    """captions with final times. caps: from edl.json (clip seconds); tl: the placed pieces"""
    out = []
    for c in caps:
        ps = [p for p in tl if p['src'] == c['shot']]
        if not ps:
            continue

        def at(t):
            for p in ps:
                if p['in'] - .02 <= t <= p['out'] + .02:
                    return p['start'] + (t - p['in']) / p['speed']
            p = min(ps, key=lambda p: min(abs(p['in'] - t), abs(p['out'] - t)))
            return p['start'] + (np.clip(t, p['in'], p['out']) - p['in']) / p['speed']
        ws = [dict(w) for w in c['words'] if display(w['shown'])]
        if not ws:
            continue
        known = [k for k, w in enumerate(ws) if w['a'] is not None]
        for k, w in enumerate(ws):
            if w['a'] is not None:
                w['on'], w['off'] = float(at(w['a'])), float(at(w['b']))
        for k, w in enumerate(ws):                             # a word the ear missed: between its neighbours
            if w['a'] is None:
                l, r = [j for j in known if j < k], [j for j in known if j > k]
                if l and r:
                    w['on'] = ws[l[-1]]['off'] + (ws[r[0]]['on'] - ws[l[-1]]['off']) * (k - l[-1]) / (r[0] - l[-1])
                elif l:
                    w['on'] = ws[l[-1]]['off'] + .12 * (k - l[-1])
                elif r:
                    w['on'] = max(ps[0]['start'], ws[r[0]]['on'] - .16 * (r[0] - k))
                else:
                    w['on'] = (out[-1]['E'] if out and out[-1]['shot'] == c['shot'] else ps[0]['start']) + .16 * k
                w['off'] = w['on'] + .12
        ap = [ws[0]['on'] - ST['lead_first']] + [w['on'] - ST['lead'] for w in ws[1:]]
        ap[0] = max(ap[0], ps[0]['start'] + ST['fade_pre'])
        for k in range(1, len(ap)):
            ap[k] = max(ap[k], ap[k - 1] + .04)
        end = ps[-1]['start'] + ps[-1]['dur']
        out.append(dict(shot=c['shot'], text=[display(w['shown']) for w in ws], appear=ap, on=[w['on'] for w in ws], y=c.get('y'),
                        S=ap[0] - ST['fade_pre'], E=min(end, ws[-1]['off'] + ST['hold'])))
    for a, b in zip(out, out[1:]):
        a['E'] = min(a['E'], b['S'])
        if a['E'] < a['appear'][-1] + ST['min_show'] and a['shot'] == b['shot']:   # the last word must be readable for a moment
            a['E'] = a['appear'][-1] + ST['min_show']
            sh = min(a['E'], b['on'][0]) - b['S']
            if sh > 0:
                b['S'] += sh
                b['appear'][0] += sh
                for k in range(1, len(b['appear'])):
                    b['appear'][k] = max(b['appear'][k], b['appear'][k - 1] + .04)
            a['E'] = min(a['E'], b['S'])
    for c in out:
        c['exit'] = max(.06, min(ST['exit'], c['E'] - c['appear'][-1] - .12))
    return out


class Renderer:
    def __init__(self, W, H, box, y=.5):
        self.W, self.H, (self.x0, self.y0, self.pw, self.ph), self.y = W, H, box, y
        self.k = min(self.pw, self.ph) / 720
        self.font = ImageFont.truetype(os.path.join(ASSETS, 'fonts', 'Montserrat-Bold.ttf'), ST['size'] * self.k * SS)
        b = self.font.getbbox('H')
        self.mid = (b[1] + b[3]) / 2
        self.bh = int(min(self.pw, self.ph) * .16) // 4 * 4

    def width(self, text, track=ST['track1']):
        return self.font.getlength(text) / SS + track * self.k * (len(text) - 1)

    def frame(self, c, t):
        """-> top row and alpha (0..1) of the caption band at time t"""
        if not c['S'] <= t < c['E']:
            return None
        k = self.k
        text = ' '.join(c['text'])
        p = (t - c['S']) / max(1e-3, c['E'] - c['S'])
        track = (ST['track0'] + (ST['track1'] - ST['track0']) * p) * k * SS
        states = []
        for a in c['appear']:
            e = min(1, (t - a + ST['fade_pre']) / ST['fade_in'])
            states.append(None if e <= 0 else (1 - (1 - e) ** 3))
        if not any(states):
            return None
        adv = [self.font.getlength(ch) for ch in text]
        full = sum(adv) + track * (len(text) - 1)
        fit = min(1, .94 * self.pw * SS / full)                 # a very long line is squeezed instead of running out
        x, wi, groups = (self.x0 + self.pw / 2) * SS - full / 2, 0, {}
        for ch, w in zip(text, adv):
            if ch == ' ':
                wi += 1
            elif states[wi]:
                groups.setdefault('full' if states[wi] >= .999 else wi, []).append((x, ch))
            x += w + track
        A = np.zeros((self.bh, self.W), np.float32)
        for key, items in groups.items():
            im = Image.new('L', (self.W * SS, self.bh * SS), 0)
            d = ImageDraw.Draw(im)
            for xx, ch in items:
                d.text((xx, self.bh * SS / 2 - self.mid), ch, font=self.font, fill=255)
            lay = np.asarray(im.reduce(SS), np.float32) / 255
            if key != 'full':
                s = states[key]
                if ST['blur_in'] * (1 - s) * k > .25:
                    lay = cv2.GaussianBlur(lay, (0, 0), ST['blur_in'] * (1 - s) * k)
                lay = lay * s
            A = 1 - (1 - A) * (1 - lay)
        o = np.clip((t - (c['E'] - c['exit'])) / c['exit'], 0, 1)
        if o > 0:
            if ST['blur_out'] * o * k > .25:
                A = cv2.GaussianBlur(A, (0, 0), float(ST['blur_out'] * o * k))
            A = A * (1 - o)
        g = sum(a * cv2.GaussianBlur(A, (0, 0), s * k) for a, s in ST['glow'])
        A = 1 - (1 - A) * (1 - np.clip(g, 0, 1))
        if fit < 1:
            M = np.float32([[fit, 0, (1 - fit) * (self.x0 + self.pw / 2)], [0, fit, (1 - fit) * self.bh / 2]])
            A = cv2.warpAffine(A, M, (self.W, self.bh))
        y = c['y'] if c.get('y') is not None else self.y
        return int(round(self.y0 + y * self.ph - self.bh / 2)), A


def dodge(video, caps, R, fps=30, top=0):
    """keep the line in its place unless it covers a speaking mouth or disappears on white; then move it up or down a little"""
    want = {}
    for i, c in enumerate(caps):
        if c.get('y') is None:
            for t in np.linspace(c['S'] + .06, c['E'] - .06, max(2, int((c['E'] - c['S']) / .25))):
                want.setdefault(int(t * fps), []).append(i)
    if not want:
        return
    det = cv2.FaceDetectorYN.create(os.path.join(ASSETS, 'models', 'yunet.onnx'), '', (480, 480), .6)
    s = 480 / R.pw
    size = (480, int(R.ph * s))
    det.setInputSize(size)
    cap, n, look = cv2.VideoCapture(video), 0, {}
    while n <= max(want):
        if not cap.grab():
            break
        if n in want:
            f = cap.retrieve()[1][R.y0 - top:R.y0 - top + R.ph, R.x0:R.x0 + R.pw]
            f = cv2.resize(f, size, interpolation=cv2.INTER_AREA)
            r = det.detect(f)[1]
            look[n] = (cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), [q for q in (r if r is not None else []) if q[2] > 34])
        n += 1
    cap.release()
    ch = ST['size'] * R.k * .7 * s
    for i, c in enumerate(caps):
        fr = [look[k] for k, v in want.items() if i in v and k in look]
        if not fr or c.get('y') is not None:
            continue
        w = R.width(' '.join(c['text'])) * s / 2 + 6
        x0, x1 = 240 - w, 240 + w

        def cost(y):
            a, b = y * size[1] - ch / 2 - 5, y * size[1] + ch / 2 + 5
            white = mouth = face = 0.0
            for g, faces in fr:
                L = g[int(max(0, a)):int(b), int(max(0, x0)):int(x1)]
                white += float(((L > 195).mean(0) > .4).mean()) if L.size else 0
                for q in faces:
                    fx, fy, fw, fh = q[:4]
                    mx, my = (q[10] + q[12]) / 2, (q[11] + q[13]) / 2
                    if fx + fw * .1 < x1 and fx + fw * .9 > x0 and fy < b and fy + fh > a:
                        face += 1
                    if mx - fw * .28 < x1 and mx + fw * .28 > x0 and my - fh * .13 < b and my + fh * .17 > a:
                        mouth += 1
            return white / len(fr), mouth / len(fr), face / len(fr)
        b0, m0, f0 = cost(R.y)
        if b0 < .05 and m0 < .25:
            continue
        best = min(((6 * b + 4 * m + .5 * f + 1.2 * abs(y - R.y), y) for y in np.arange(max(.08, R.y - .36), min(.92, R.y + .42), .02) for b, m, f in [cost(y)]))
        if best[0] < 6 * b0 + 4 * m0 + .5 * f0 - .05:
            c['y'] = round(float(best[1]), 3)
            c['moved'] = 'mouth' if m0 >= .25 else 'white background'
