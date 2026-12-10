"""জমজমাট ব্যাকগ্রাউন্ড মিউজিক — কপিরাইট-মুক্ত, নিজে তৈরি।
assets/music ফোল্ডারে আপনার নিজের MP3 রাখলে সেটাই ব্যবহার হবে।"""
import random
import wave

import numpy as np

from . import config

SR = 44100


def pick_user_track():
    d = config.ASSETS / "music"
    if d.exists():
        tracks = [p for p in d.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a")]
        if tracks:
            return random.choice(tracks)
    return None


def make(duration, scene_starts, path, seed=None, calm=False):
    rng = np.random.default_rng(seed)
    N = int(SR * duration)
    out = np.zeros((N, 2))
    bpm = rng.choice([118, 122, 124, 128]) if not calm else 96
    beat = 60 / bpm

    def add(sig, start, pan=0.5, gain=1.0):
        i = int(start * SR)
        if i >= N or i < 0:
            return
        e = min(N, i + len(sig))
        s = sig[:e - i] * gain
        out[i:e, 0] += s * (1.2 - pan)
        out[i:e, 1] += s * (0.2 + pan)

    def kick():
        t = np.arange(int(.35 * SR)) / SR
        f = 48 + 130 * np.exp(-30 * t)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-8 * t)

    def snare():
        t = np.arange(int(.22 * SR)) / SR
        return (rng.standard_normal(len(t)) * .7 + np.sin(2 * np.pi * 190 * t) * .5) * np.exp(-18 * t)

    def hat(o=False):
        t = np.arange(int((.12 if o else .045) * SR)) / SR
        n = np.diff(rng.standard_normal(len(t)), prepend=0)
        return n * np.exp(-(22 if o else 80) * t)

    def saw(f, d, dec=4, h=8):
        t = np.arange(int(d * SR)) / SR
        return sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, h)) * np.exp(-dec * t)

    note = lambda n: 440 * 2 ** ((n - 69) / 12)
    key = int(rng.integers(-3, 3))
    progs = [[[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]],
             [[57, 60, 64], [53, 57, 60], [60, 64, 67], [55, 59, 62]]]
    basses = [[36, 31, 33, 29], [33, 29, 36, 31]]
    starts = sorted(set([0.0] + [float(s) for s in scene_starts]))

    def section(tm):
        return max(i for i, s in enumerate(starts) if tm >= s)

    for b in range(int(duration / beat) + 1):
        st = b * beat
        sec = section(st)
        part = (sec // 3) % 2
        prog, bass = progs[part], basses[part]
        ch = (b // 4) % 4
        brk = any(0 <= s - st < beat * 2 for s in starts[1:]) and (sec % 3 == 2)
        if st > 0.8 and not brk and not calm:
            add(kick(), st, gain=.9)
            if b % 2 == 1:
                add(snare(), st, gain=.32)
        add(hat(), st, .75, .14)
        add(hat(True), st + beat / 2, .75, .12)
        if not brk:
            for h in range(2):
                add(saw(note(bass[ch] + key), beat / 2 * .95, 6) * .33, st + h * beat / 2, gain=.5)
        add(sum(saw(note(n + 12 + key), beat * .4, 9) for n in prog[ch]) * .10, st + beat / 2, .3)
    pats = [[0, 1, 2, 3, 2, 1, 3, 2], [0, 2, 1, 3, 0, 3, 1, 2], [3, 2, 1, 0, 1, 2, 3, 0]]
    for i in range(int(duration / (beat / 4))):
        st = i * beat / 4
        sec = section(st)
        prog = progs[(sec // 3) % 2]
        ch = (int(st / beat) // 4) % 4
        seq = prog[ch] + [prog[ch][0] + 12]
        add(saw(note(seq[pats[sec % 3][i % 8]] + 24 + key), beat / 4, 14, 6) * .07, st, .7)
    # দৃশ্য বদলের "হুশ-ধুম"
    for tc in starts[1:]:
        L = int(.6 * SR)
        r = rng.standard_normal(L) * np.linspace(0, 1, L) ** 2 * .22
        add(np.convolve(r, np.ones(8) / 8, "same"), tc - .6, gain=.5)
        t2 = np.arange(int(.7 * SR)) / SR
        add(np.sin(2 * np.pi * (38 + 70 * np.exp(-8 * t2)) * t2) * np.exp(-5 * t2), tc, gain=.6)
    env = np.ones(N)
    f = int(min(2.0, duration / 4) * SR)
    env[-f:] = np.linspace(1, 0, f)
    out *= env[:, None]
    out = np.tanh(out * 1.3)
    out /= max(1e-6, np.abs(out).max())
    out *= .85
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
    return path
