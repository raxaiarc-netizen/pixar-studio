"""Rebuild assets/sfx: our own synthesized sound effects, so the project ships no third-party sounds.  python tools/make_sfx.py"""
import os
import wave

import numpy as np

SR = 48000
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'sfx')
rng = np.random.default_rng(4)
T = lambda s: np.arange(int(s * SR)) / SR
dec = lambda t, k: np.exp(-t * k)


def band(n, lo, hi):
    f = np.fft.rfft(rng.standard_normal(n))
    q = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(f * np.exp(-(np.log((q + 1) / np.sqrt(lo * hi)) / np.log(hi / lo) * 1.7) ** 2), n)


def nz(x):
    return x / (np.abs(x).max() + 1e-9)


def tone(f, s, k, h=(1, .3, .1)):
    t = T(s)
    return sum(a * np.sin(2 * np.pi * f * (i + 1) * t) * dec(t, k * (1 + i * .6)) for i, a in enumerate(h))


def at(total, *parts):
    y = np.zeros(int(total * SR))
    for t, x in parts:
        i = int(t * SR)
        y[i:i + len(x)] += x[:len(y) - i]
    return y


def make():
    t = T(1.3)
    S = {}
    S['boom'] = nz(np.sin(2 * np.pi * (38 * t + 5 * (1 - dec(t, 9)))) * dec(t, 3.6) + .12 * nz(band(len(t), 60, 300)) * dec(t, 22))
    t = T(.5)
    S['hit'] = nz(np.sin(2 * np.pi * (55 * t + 4 * (1 - dec(t, 25)))) * dec(t, 9) + .3 * nz(band(len(t), 200, 2500)) * dec(t, 45))
    S['ding'] = nz(at(1.2, (0, tone(1318.5, 1.1, 5)), (.09, tone(1975.5, 1.1, 4.5))))
    S['sad_blip'] = nz(at(.6, (0, tone(520, .25, 14)), (.15, tone(390, .4, 10))))
    S['success'] = nz(at(1.4, *[(i * .085, tone(f, 1.0, 5)) for i, f in enumerate((784, 988, 1175, 1568))]))
    b = T(.19)
    S['beep'] = nz(at(.4, (0, (np.sin(2 * np.pi * 2730 * b) + .2 * np.sin(2 * np.pi * 8190 * b)) * np.minimum(1, b / .004) * np.minimum(1, (b[-1] - b) / .03))))
    S['tap'] = nz(at(.15, (0, nz(band(int(.03 * SR), 900, 5000)) * dec(T(.03), 160)), (0, .7 * tone(210, .09, 60))))
    S['click'] = nz(at(.12, (0, nz(band(int(.012 * SR), 2000, 9000)) * dec(T(.012), 420)), (.045, .5 * nz(band(int(.012 * SR), 2500, 9000)) * dec(T(.012), 420))))
    p = T(.13)
    S['pop'] = nz(np.sin(2 * np.pi * (380 * p + 1500 * p ** 2)) * dec(p, 34) * np.minimum(1, p / .002))
    n = int(.55 * SR)
    u = np.linspace(0, 1, n)
    S['whoosh'] = nz((band(n, 250, 1600) * np.sin(np.pi * u) ** 2 + .6 * band(n, 1200, 6000) * np.sin(np.pi * np.clip(u * 1.25 - .15, 0, 1)) ** 4))
    n = int(.4 * SR)
    f = np.abs(np.interp(np.arange(n), np.linspace(0, n, 40), rng.random(40)))
    S['paper'] = nz(band(n, 1500, 8000) * f ** 2 * np.sin(np.pi * np.linspace(0, 1, n)) ** .6)
    n = int(1.1 * SR)
    w = T(1.1)
    drops = sum(np.roll(np.pad(np.sin(2 * np.pi * (rng.uniform(500, 1500) * T(.05) + 6000 * T(.05) ** 2)) * dec(T(.05), 70), (0, n - int(.05 * SR))), int(rng.uniform(.12, .9) * SR)) * rng.uniform(.03, .14) for _ in range(22))
    S['splash'] = nz(nz(band(n, 350, 5200)) * np.minimum(1, w / .015) * dec(w, 5.2) + drops)
    n = int(1.6 * SR)
    u = np.linspace(0, 1, n)
    S['riser'] = nz(band(n, 400, 5000) * u ** 2.4 + .25 * np.sin(2 * np.pi * np.cumsum(180 + 700 * u ** 2) / SR) * u ** 2) * np.minimum(1, (1 - u) / .02)
    n = int(.22 * SR)
    S['shutter'] = nz(at(.22, (0, nz(band(int(.03 * SR), 1500, 8000)) * dec(T(.03), 150)), (.075, .8 * nz(band(int(.05 * SR), 900, 6000)) * dec(T(.05), 90))))
    os.makedirs(OUT, exist_ok=True)
    for k, y in S.items():
        y = np.asarray(y) * .7
        y[-240:] *= np.linspace(1, 0, 240)
        with wave.open(os.path.join(OUT, k + '.wav'), 'wb') as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR)
            f.writeframes((y * 32767).astype(np.int16).tobytes())
    print(len(S), 'sounds:', ', '.join(sorted(S)))


if __name__ == '__main__':
    make()
