#!/usr/bin/env python3
"""Frontborne audio pass 2 generator: music, per-map ambience and announcer (stdlib only).

Writes 16-bit mono PCM WAV files into game/audio/music/ and their list into
game/audio/music_manifest.json. Music is 44.1 kHz; ambience and announcer cues are 22.05 kHz,
the rate of the sound-pass pack (tools/gen_audio.py). Everything is synthesised here from
oscillators, filtered noise and envelopes; no recorded or copyrighted audio is used.

  music      menu theme loop (60 s), match tension loop, warm-up countdown, victory, defeat
  ambience   six biome loops: foundry, city (Brickyard), snow (Frost Harbor), canal (Old Canal),
             power station and highland ridge (Iron Valley keeps ambience_valley)
  announcer  match start, 10 s countdown, double kill, triple kill, revenge, headshot streak,
             objective captured, objective lost, bomb planted, bomb defused, storm warning,
             victory, defeat

Run from game/:  py -3 tools/audio_music.py [audio_dir]
The C++ side (Client/Source/Game/Audio/Sounds.cpp) loads these by the ids in the manifest.
"""
import array
import json
import math
import random
import struct
import sys
import wave
from pathlib import Path

SR = 22050
TAU = math.tau
MUSIC_SR = 44100
PACK_SR = 22050


def set_rate(sr):
    global SR
    SR = sr


# ── DSP toolkit ────────────────────────────────────────────────────────────────

def n_of(seconds):
    return int(round(seconds * SR))


def silence(seconds):
    return [0.0] * n_of(seconds)


def noise(n, rng):
    return [rng.uniform(-1.0, 1.0) for _ in range(n)]


def add(dst, src, at=0.0, gain=1.0):
    off = n_of(at)
    end = min(len(dst), off + len(src))
    for i in range(max(0, off), end):
        dst[i] += src[i - off] * gain


def mix(dst, src, at=0.0, gain=1.0):
    add(dst, src, at, gain)


def env_exp(seconds, tau, attack=0.0):
    n = n_of(seconds)
    an = max(1, n_of(attack)) if attack > 0 else 0
    return [(min(1.0, i / an) if an else 1.0) * math.exp(-(i / SR) / tau) for i in range(n)]


def env_bump(seconds, peak_at, sharp=2.0):
    n = n_of(seconds)
    out = []
    for i in range(n):
        t = i / SR
        x = t / peak_at if t < peak_at else (seconds - t) / max(1e-6, seconds - peak_at)
        out.append(max(0.0, x) ** sharp)
    return out


def lowpass(sig, cutoff, passes=1):
    out = list(sig)
    a = 1.0 - math.exp(-TAU * cutoff / SR)
    for _ in range(passes):
        y = 0.0
        res = [0.0] * len(out)
        for i, x in enumerate(out):
            y += a * (x - y)
            res[i] = y
        out = res
    return out


def highpass(sig, cutoff, passes=1):
    lo = lowpass(sig, cutoff, passes)
    return [x - l for x, l in zip(sig, lo)]


def svf(sig, cutoff, q=1.0, mode="bp"):
    out = [0.0] * len(sig)
    low = band = 0.0
    f = 2.0 * math.sin(math.pi * min(cutoff, SR * 0.24) / SR)
    damp = 1.0 / max(0.3, q)
    for i, x in enumerate(sig):
        low += f * band
        high = x - low - damp * band
        band += f * high
        out[i] = band if mode == "bp" else low if mode == "lp" else high
    return out


def svf_sweep(sig, cutoff_fn, q=1.0, mode="bp"):
    out = [0.0] * len(sig)
    low = band = 0.0
    n = max(1, len(sig) - 1)
    damp = 1.0 / max(0.3, q)
    for i, x in enumerate(sig):
        f = 2.0 * math.sin(math.pi * min(max(40.0, cutoff_fn(i / n)), SR * 0.24) / SR)
        low += f * band
        high = x - low - damp * band
        band += f * high
        out[i] = band if mode == "bp" else low if mode == "lp" else high
    return out


def tone(seconds, freq_fn, env_fn=None):
    n = n_of(seconds)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        ph += TAU * freq_fn(i / SR) / SR
        out[i] = math.sin(ph)
    if env_fn is not None:
        out = [x * e for x, e in zip(out, env_fn)]
    return out


def partials(seconds, parts, attack=0.002):
    n = n_of(seconds)
    an = max(1, n_of(attack))
    out = [0.0] * n
    for freq, amp, tau in parts:
        if freq >= SR * 0.48:
            continue
        w = TAU * freq / SR
        for i in range(n):
            out[i] += amp * min(1.0, i / an) * math.exp(-(i / SR) / tau) * math.sin(w * i)
    return out


def saw(seconds, freq, cutoff=None, harmonics=7, attack=0.006, release=0.06, detune=0.0):
    """Band-limited saw with a short attack/release and an optional low-pass."""
    n = n_of(seconds)
    top = min(harmonics, max(1, int(SR * 0.42 / max(1.0, abs(freq) + abs(detune)))))
    w = TAU * (freq + detune) / SR
    out = [0.0] * n
    for h in range(1, top + 1):
        wh = w * h
        a = 1.0 / h
        for i in range(n):
            out[i] += a * math.sin(wh * i)
    out = [x * 0.6 for x in out]
    if cutoff:
        out = lowpass(out, cutoff, 1)
    an = max(1, n_of(attack))
    rn = max(1, n_of(release))
    for i in range(min(an, n)):
        out[i] *= i / an
    for i in range(min(rn, n)):
        out[n - 1 - i] *= i / rn
    return out


def soft_clip(sig, drive=1.0):
    return [math.tanh(x * drive) for x in sig]


def normalize(sig, peak=0.95):
    m = max((abs(x) for x in sig), default=0.0)
    if m < 1e-9:
        return sig
    k = peak / m
    return [x * k for x in sig]


def fade_edges(sig, in_ms=2.0, out_ms=8.0):
    n = len(sig)
    a = min(n, n_of(in_ms / 1000.0))
    b = min(n, n_of(out_ms / 1000.0))
    out = list(sig)
    for i in range(a):
        out[i] *= i / max(1, a)
    for i in range(b):
        out[n - 1 - i] *= i / max(1, b)
    return out


def seamless_loop(sig, loop_s, fade_s):
    """Fold the held-over tail back into the head so the clip loops without a seam."""
    n = n_of(loop_s)
    f = min(n_of(fade_s), n, max(0, len(sig) - n))
    out = list(sig[:n])
    for i in range(f):
        a = i / f
        out[i] = sig[i] * a + sig[n + i] * (1.0 - a)
    return out


def tail_gain(sig, loop_s, fade_s, peak=0.92):
    """Normalise a finished loop and fold its tail: the last sample runs straight into the first."""
    return seamless_loop(normalize(sig, peak), loop_s, fade_s)


# ── Percussion one-shots (shared by the music builders) ─────────────────────────

def make_kick(seconds=0.34, f_hi=118.0, f_lo=44.0, tau=0.11, click=0.35, rng=None):
    n = n_of(seconds)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SR
        f = f_lo + (f_hi - f_lo) * math.exp(-t / 0.035)
        ph += TAU * f / SR
        out[i] = math.sin(ph) * min(1.0, i / 40.0) * math.exp(-t / tau)
    if click and rng is not None:
        c = highpass(noise(n_of(0.012), rng), 2200.0)
        c = [x * e for x, e in zip(c, env_exp(0.012, 0.0025))]
        add(out, c, 0.0, click)
    return out


def make_snare(rng, seconds=0.2, tau=0.075):
    sig = silence(seconds)
    body = tone(seconds, lambda t: 175.0 + 60.0 * math.exp(-t / 0.02), env_exp(seconds, 0.045))
    add(sig, body, 0.0, 0.5)
    nz = svf(noise(n_of(seconds), rng), 1900.0, 0.9, "bp")
    nz = [x * e for x, e in zip(nz, env_exp(seconds, tau))]
    add(sig, highpass(nz, 900.0), 0.0, 1.1)
    return normalize(sig, 0.9)


def make_hat(rng, seconds=0.045, tau=0.012):
    nz = highpass(noise(n_of(seconds), rng), 6500.0)
    nz = [x * e for x, e in zip(nz, env_exp(seconds, tau))]
    return normalize(nz, 0.8)


def make_tick(rng, seconds=0.03, tau=0.006, cut=3200.0):
    nz = svf(noise(n_of(seconds), rng), cut, 1.3, "bp")
    nz = [x * e for x, e in zip(nz, env_exp(seconds, tau))]
    ring = partials(seconds, [(cut * 0.82, 0.35, tau), (cut * 1.36, 0.18, tau * 0.7)], attack=0.0005)
    return normalize([a + b for a, b in zip(nz, ring)], 0.85)


# ── Music ─────────────────────────────────────────────────────────────────────

# D minor progression used by the menu loop: root bass, then three chord tones.
PROG = [
    (73.42, (146.83, 174.61, 220.00)),   # Dm
    (58.27, (116.54, 146.83, 174.61)),   # Bb
    (98.00, (98.00, 116.54, 146.83)),    # Gm
    (55.00, (110.00, 138.59, 164.81)),   # A
]


def menu_theme(rng):
    """60 s dark tactical menu loop at 96 BPM (24 bars of 2.5 s, 4-bar Dm-Bb-Gm-A cycle)."""
    set_rate(MUSIC_SR)
    loop_s, tail_s = 60.0, 1.25
    total = loop_s + tail_s
    buf = [0.0] * n_of(total)
    beat, bar, bars = 0.625, 2.5, 24
    kick = make_kick(0.36, 112.0, 42.0, 0.12, 0.3, rng)
    snare = make_snare(rng)
    hat = make_hat(rng)
    tick = make_tick(rng)
    # Pad per bar: three detuned saws, slow filter by section (built once per chord per section).
    pad_cache = {}

    def pad(chord_i, bright):
        key = (chord_i, bright)
        if key not in pad_cache:
            notes = PROG[chord_i][1]
            sig = silence(bar + 0.35)
            for f in notes:
                add(sig, saw(bar + 0.35, f, cutoff=760.0 if bright == 0 else 1250.0, harmonics=5, attack=0.35, release=0.5, detune=-0.6), 0.0, 0.42)
                add(sig, saw(bar + 0.35, f, cutoff=760.0 if bright == 0 else 1250.0, harmonics=5, attack=0.35, release=0.5, detune=0.7), 0.0, 0.42)
            pad_cache[key] = sig
        return pad_cache[key]

    # Bass per 8th note: root with occasional octave push.
    bass_pat = [250, 0, 250, 500, 0, 250, 500, 0]   # cents-ish: 250 = +? kept simple below
    bass_pat = [0, 0, 12, 0, 0, 0, 12, 7]           # semitones above the root (12 = octave)

    for b in range(bars + 1):
        t0 = b * bar
        bi = b % bars
        if t0 > total:
            break
        # Section intensity: 0 intro, 1 groove, 2 full, 3 outro (returns to the intro feel).
        sec = 0 if bi < 4 else 1 if bi < 12 else 2 if bi < 20 else 3
        chord_i = (bi // 4) % 4 if bi < 20 else ((bi // 2) % 4)
        root, tones = PROG[chord_i]
        # Drone floor every bar.
        add(buf, saw(bar + 0.2, root * 0.5, cutoff=220.0, harmonics=4, attack=0.5, release=0.4), t0, 0.5)
        # Pad.
        if sec != 0 or bi >= 2:
            add(buf, pad(chord_i, 1 if sec == 2 else 0), t0, 0.5 if sec != 2 else 0.62)
        # Kick: beats 1 and 3, plus a pickup on the last 8th of every second bar.
        kicks = [0.0, 2.0] + ([3.5] if (bi % 2 == 1 and sec >= 1) else [])
        if sec == 0:
            kicks = [0.0]
        for kb in kicks:
            add(buf, kick, t0 + kb * beat, 0.62 if sec != 2 else 0.7)
        # Snare on 2 and 4 once the groove starts.
        if sec in (1, 2):
            for sb in (1.0, 3.0):
                add(buf, snare, t0 + sb * beat, 0.34 if sec == 1 else 0.42)
        # Hats: 8ths, or 16ths in the full section; every other one accented.
        if sec >= 1 or bi >= 2:
            step = beat * 0.25 if sec == 2 else beat * 0.5
            cnt = int(round(bar / step))
            for h in range(cnt):
                if sec == 1 and h % 2 == 1:
                    continue
                g = 0.10 + 0.09 * (h % 2 == 0) + (0.04 if sec == 2 else 0.0)
                add(buf, hat, t0 + h * step, g)
        # Bass: 8ths.
        if sec != 0:
            for e in range(8):
                semis = bass_pat[e]
                if sec == 1 and e in (3, 6):
                    continue
                f = root * (2.0 ** (semis / 12.0))
                note = saw(beat * 0.48, f, cutoff=340.0 if sec == 1 else 460.0, harmonics=4, attack=0.006, release=0.08)
                add(buf, note, t0 + e * beat * 0.5, 0.52 if sec == 1 else 0.62)
        # Lead motif in the full section: a sparse D-minor phrase with a dotted echo.
        if sec == 2:
            c2, c1, c3 = tones[2] * 2.0, tones[1] * 2.0, tones[0] * 2.0
            motif = [(0.0, c2, 1.0), (1.0, c1, 0.6), (1.5, c3, 0.8), (2.5, c2 * 1.5, 1.0), (3.5, c2, 0.7)]
            if bi % 2 == 1:
                motif = [(0.0, c2 * 1.5, 1.0), (0.75, c2, 0.7), (1.5, c1, 0.8), (2.5, c3, 0.9), (3.25, c1, 0.7)]
            for mb, f, g in motif:
                lead = saw(0.42, f, cutoff=2400.0, harmonics=6, attack=0.004, release=0.14)
                lead = [x * e for x, e in zip(lead, env_exp(0.42, 0.16, 0.004))]
                at = t0 + mb * beat
                add(buf, lead, at, 0.20 * g)
                add(buf, lead, at + beat * 0.75, 0.075 * g)
                add(buf, lead, at + beat * 1.5, 0.03 * g)
        # Soft ticks on bar 2 of the intro and the outro.
        if sec in (0, 3) and bi % 2 == 0:
            for k in range(4):
                add(buf, tick, t0 + k * beat, 0.14)
        # Riser into the full section: a noise swell across the bar before it.
        if bi in (11, 19):
            sw = svf_sweep(noise(n_of(bar), rng), lambda u: 500.0 + 3200.0 * u * u, 1.1, "bp")
            sw = [x * e for x, e in zip(sw, env_bump(bar, bar * 0.96, 2.2))]
            add(buf, sw, t0, 0.22)

    buf = lowpass(buf, 7000.0, 1)
    buf = soft_clip(normalize(buf, 0.86), 1.15)
    return tail_gain(buf, loop_s, tail_s, 0.74)


def tension_loop(rng):
    """8 s match tension loop: a low, steady pulse that sits under the footsteps."""
    set_rate(MUSIC_SR)
    loop_s, tail_s = 8.0, 0.6
    buf = [0.0] * n_of(loop_s + tail_s)
    beat, bar, bars = 0.5, 2.0, 4            # 120 BPM, 4 bars
    kick = make_kick(0.3, 86.0, 38.0, 0.10, 0.12, rng)
    hat = make_hat(rng, 0.035, 0.009)
    tick = make_tick(rng, 0.025, 0.005, 2600.0)
    for b in range(bars + 1):
        t0 = b * bar
        bi = b % bars
        # Low drone root D1/D2 with slow tremolo.
        add(buf, saw(bar + 0.15, 36.71, cutoff=170.0, harmonics=4, attack=0.25, release=0.3), t0, 0.6)
        add(buf, saw(bar + 0.15, 73.42, cutoff=210.0, harmonics=4, attack=0.25, release=0.3), t0, 0.36)
        # Heartbeat pulse on every beat, softer off-beats.
        for k in range(4):
            add(buf, kick, t0 + k * beat, 0.55 if k in (0, 2) else 0.38)
        # Quiet 16th ticking and a light 8th hat.
        for h in range(8):
            add(buf, hat, t0 + h * beat * 0.5, 0.075 if h % 2 == 0 else 0.045)
        for k in range(8):
            add(buf, tick, t0 + k * beat * 0.5 + beat * 0.25, 0.06)
        # Two-note ostinato: D4 and A4, very soft, only on bars 2-3 and 4-1.
        if bi in (1, 3):
            for nb, f in ((0.0, 293.66), (0.75, 440.0), (1.25, 349.23)):
                n = saw(0.3, f, cutoff=1200.0, harmonics=5, attack=0.01, release=0.12)
                n = [x * e for x, e in zip(n, env_exp(0.3, 0.11, 0.01))]
                add(buf, n, t0 + nb * beat, 0.12)
        # A narrow noise band breathing in on the last bar.
        if bi == 3:
            br = svf(noise(n_of(bar), rng), 900.0, 1.4, "bp")
            br = [x * e for x, e in zip(br, env_bump(bar, bar * 0.9, 2.0))]
            add(buf, br, t0, 0.1)
    buf = lowpass(buf, 3600.0, 1)
    return tail_gain(buf, loop_s, tail_s, 0.5)


def countdown_sting(rng):
    """Warm-up countdown: three quick ticks and a rising two-note 'get ready' sweep."""
    set_rate(MUSIC_SR)
    sig = silence(0.95)
    tick = make_tick(rng, 0.035, 0.007, 3000.0)
    for at, g in ((0.0, 0.55), (0.16, 0.65), (0.28, 0.8)):
        add(sig, tick, at, g)
    sw = svf_sweep(noise(n_of(0.55), rng), lambda u: 400.0 + 2800.0 * u * u, 1.0, "bp")
    sw = [x * e for x, e in zip(sw, env_bump(0.55, 0.42, 1.8))]
    add(sig, sw, 0.22, 0.45)
    for at, f, g in ((0.34, 440.0, 0.42), (0.5, 659.25, 0.5)):
        n = saw(0.36, f, cutoff=2600.0, harmonics=6, attack=0.008, release=0.12)
        n = [x * e for x, e in zip(n, env_exp(0.36, 0.14, 0.008))]
        add(sig, n, at, g)
    add(sig, partials(0.4, [(880.0, 0.28, 0.14), (1320.0, 0.16, 0.09), (1760.0, 0.08, 0.06)], attack=0.003), 0.5, 1.0)
    add(sig, make_kick(0.26, 100.0, 46.0, 0.08, 0.15, rng), 0.5, 0.5)
    return normalize(fade_edges(sig, 2.0, 40.0), 0.88)


def victory_sting(rng):
    """Victory: a bright rising brass fanfare over a D major chord and a low drum hit."""
    set_rate(MUSIC_SR)
    sig = silence(2.1)
    add(sig, make_kick(0.5, 96.0, 38.0, 0.18, 0.2, rng), 0.0, 0.75)
    for at, f, dur, g in ((0.0, 293.66, 0.36, 0.42), (0.16, 369.99, 0.36, 0.42), (0.32, 440.0, 0.42, 0.46), (0.5, 587.33, 1.4, 0.5)):
        for det, w in ((-0.8, 0.5), (0.9, 0.5)):
            n = saw(dur, f, cutoff=3000.0, harmonics=7, attack=0.012, release=0.2, detune=det)
            add(sig, n, at, g * w)
    # D major chord pad under the last note.
    for f in (146.83, 220.0, 293.66, 369.99):
        add(sig, saw(1.4, f, cutoff=1900.0, harmonics=5, attack=0.08, release=0.5), 0.5, 0.24)
    add(sig, partials(1.1, [(1174.66, 0.18, 0.35), (1760.0, 0.11, 0.25), (2349.3, 0.07, 0.16)], attack=0.004), 0.62, 1.0)
    add(sig, make_kick(0.4, 90.0, 40.0, 0.14, 0.1, rng), 0.5, 0.55)
    return normalize(fade_edges(soft_clip(sig, 1.15), 2.0, 60.0), 0.88)


def defeat_sting(rng):
    """Defeat: dark descending D minor brass over a low boom and a fading drone."""
    set_rate(MUSIC_SR)
    sig = silence(2.2)
    add(sig, make_kick(0.6, 74.0, 32.0, 0.22, 0.08, rng), 0.0, 0.8)
    for at, f, dur, g in ((0.0, 293.66, 0.55, 0.44), (0.3, 220.0, 0.55, 0.44), (0.62, 174.61, 0.68, 0.46), (1.0, 146.83, 1.05, 0.48)):
        for det, w in ((-1.0, 0.5), (1.1, 0.5)):
            n = saw(dur, f, cutoff=1100.0, harmonics=6, attack=0.02, release=0.35, detune=det)
            add(sig, n, at, g * w)
    add(sig, saw(2.1, 36.71, cutoff=160.0, harmonics=4, attack=0.1, release=1.0), 0.0, 0.45)
    add(sig, saw(2.0, 73.42, cutoff=220.0, harmonics=4, attack=0.3, release=1.0), 0.1, 0.3)
    rum = lowpass(noise(n_of(2.0), rng), 180.0, 2)
    rum = [x * e for x, e in zip(rum, env_bump(2.0, 0.5, 1.3))]
    add(sig, rum, 0.05, 0.22)
    return normalize(fade_edges(soft_clip(sig, 1.1), 3.0, 90.0), 0.84)


# ── Per-map ambience loops (22.05 kHz, short, quiet, seamless) ───────────────────

def _loop_total(loop_s, tail_s):
    return loop_s + tail_s


def ambience_foundry(rng):
    """Industrial foundry: low furnace hum, ventilation air, distant metal creaks and clanks."""
    set_rate(PACK_SR)
    loop_s, tail_s = 3.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    sig = [0.0] * n
    hum = partials(total, [(50.0, 0.30, 99.0), (100.0, 0.18, 99.0), (150.0, 0.09, 99.0), (200.0, 0.05, 99.0)], attack=0.4)
    beat = [0.6 + 0.4 * math.sin(TAU * 0.3333 * i / SR) for i in range(n)]
    for i in range(n):
        sig[i] += hum[i] * beat[i]
    air = svf(noise(n, rng), 520.0, 0.7, "bp")
    for i in range(n):
        sig[i] += air[i] * (0.42 + 0.2 * math.sin(TAU * 0.6667 * i / SR + 0.5))
    # Two metal creaks: a slow upward-running partial cluster with a wobble.
    for at, f0, length in ((0.35, 210.0, 0.9), (1.8, 165.0, 0.8)):
        cr = svf_sweep(noise(n_of(length), rng), lambda u, f0=f0: f0 + 110.0 * u + 18.0 * math.sin(TAU * 7.0 * u), 5.0, "bp")
        cr = [x * e for x, e in zip(cr, env_bump(length, length * 0.45, 1.2))]
        add(sig, cr, at, 0.34)
        sq = partials(length, [(f0 * 2.0, 0.04, 0.3), (f0 * 3.07, 0.03, 0.25)], attack=0.1)
        add(sig, sq, at, 1.0)
    # A far clank (damped partials) and a soft steam hiss.
    add(sig, partials(0.7, [(620.0, 0.12, 0.16), (990.0, 0.08, 0.1), (1480.0, 0.04, 0.06)], attack=0.001), 2.25, 0.8)
    hs = highpass(noise(n_of(0.7), rng), 3000.0)
    hs = [x * e for x, e in zip(hs, env_bump(0.7, 0.2, 1.4))]
    add(sig, hs, 1.15, 0.05)
    sig = lowpass(sig, 2600.0, 1)
    return tail_gain(sig, loop_s, tail_s, 0.4)


def ambience_city(rng):
    """Urban Brickyard: distant traffic rumble with passing cars and a far horn."""
    set_rate(PACK_SR)
    loop_s, tail_s = 3.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    sig = lowpass(noise(n, rng), 240.0, 2)
    for i in range(n):
        sig[i] *= 1.6 * (0.62 + 0.22 * math.sin(TAU * 0.3333 * i / SR) + 0.12 * math.sin(TAU * 0.6667 * i / SR + 1.1))
    # A passing car: band-pass noise whose centre rises then falls.
    car = svf_sweep(noise(n_of(1.4), rng), lambda u: 380.0 + 520.0 * math.sin(math.pi * u) ** 1.4, 1.1, "bp")
    car = [x * e for x, e in zip(car, env_bump(1.4, 0.62, 1.5))]
    add(sig, car, 0.4, 0.55)
    # A second, farther car and a small engine purr.
    car2 = svf_sweep(noise(n_of(1.0), rng), lambda u: 300.0 + 260.0 * math.sin(math.pi * u), 1.0, "bp")
    car2 = [x * e for x, e in zip(car2, env_bump(1.0, 0.5, 1.6))]
    add(sig, car2, 1.9, 0.32)
    # Distant horn: two soft tones, heavily low-passed.
    for f in (349.23, 440.0):
        h = saw(0.42, f, cutoff=900.0, harmonics=4, attack=0.04, release=0.12)
        add(sig, h, 2.35, 0.16)
    # Very light city air hiss.
    hiss = svf(noise(n, rng), 1400.0, 0.5, "bp")
    for i in range(n):
        sig[i] += hiss[i] * 0.09
    sig = lowpass(sig, 2400.0, 1)
    return tail_gain(sig, loop_s, tail_s, 0.4)


def ambience_snow(rng):
    """Frost Harbor: cold wind, higher and thinner than the valley, with long gusts."""
    set_rate(PACK_SR)
    loop_s, tail_s = 3.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    body = lowpass(noise(n, rng), 320.0, 2)
    w1 = svf_sweep(noise(n, rng), lambda u: 700.0 + 300.0 * math.sin(TAU * u * 1.0) + 140.0 * math.sin(TAU * u * 2.0 + 0.4), 1.1, "bp")
    w2 = svf_sweep(noise(n, rng), lambda u: 1900.0 + 600.0 * math.sin(TAU * u * 1.0 + 1.0), 2.2, "bp")
    sig = [0.0] * n
    for i in range(n):
        t = i / SR
        gust = 0.5 + 0.26 * math.sin(TAU * 0.6667 * t + 0.3) + 0.14 * math.sin(TAU * 1.3333 * t + 1.2)
        sig[i] = body[i] * 1.1 * gust + w1[i] * 0.62 * (0.45 + 0.55 * gust) + w2[i] * 0.18 * gust * gust
    # Soft snow crunching: band-limited noise grains drifting by.
    gr = svf(noise(n_of(0.5), rng), 3200.0, 0.8, "bp")
    gr = [x * e for x, e in zip(gr, env_bump(0.5, 0.2, 1.6))]
    add(sig, gr, 1.4, 0.1)
    sig = lowpass(sig, 4800.0, 1)
    return tail_gain(sig, loop_s, tail_s, 0.42)


def ambience_canal(rng):
    """Old Canal: lapping water, a slow gurgle and two distant gulls."""
    set_rate(PACK_SR)
    loop_s, tail_s = 3.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    sig = [0.0] * n
    # Water lapping: band-passed noise swelling three times per loop.
    water = svf_sweep(noise(n, rng), lambda u: 900.0 + 350.0 * math.sin(TAU * u * 2.0), 0.9, "bp")
    for i in range(n):
        t = i / SR
        lap = 0.42 + 0.34 * math.sin(TAU * 1.0 * t) ** 2 + 0.16 * math.sin(TAU * 2.0 * t + 0.8) ** 2
        sig[i] += water[i] * lap * 1.5
    # Low gurgle under the surface.
    gur = lowpass(noise(n, rng), 300.0, 2)
    for i in range(n):
        t = i / SR
        sig[i] += gur[i] * (0.7 + 0.3 * math.sin(TAU * 1.0 * t + 0.6)) * 0.6
    # Two gull cries: a pitch-gliding 'kee-ow' with vibrato, far away.
    def gull(f_hi, f_lo, length):
        env = env_bump(length, length * 0.28, 1.2)
        return tone(length, lambda t: f_hi + (f_lo - f_hi) * (t / length) ** 0.7 + 22.0 * math.sin(TAU * 26.0 * t), env)

    g1 = gull(1750.0, 1080.0, 0.34)
    g2 = gull(1900.0, 1180.0, 0.26)
    for g in (g1, g2):
        g = svf(g, 1800.0, 2.2, "bp")
        add(sig, g, 0.55, 0.55)
        add(sig, g, 0.86, 0.22)
    g3 = gull(1620.0, 1020.0, 0.3)
    add(sig, svf(g3, 1750.0, 2.2, "bp"), 2.2, 0.42)
    # Light air.
    air = lowpass(noise(n, rng), 500.0, 1)
    for i in range(n):
        sig[i] += air[i] * 0.06
    sig = lowpass(sig, 4200.0, 1)
    return tail_gain(sig, loop_s, tail_s, 0.4)


def ambience_power(rng):
    """Power Station: transformer hum, a 60 Hz electrical buzz and sparse arcs and crackle."""
    set_rate(PACK_SR)
    loop_s, tail_s = 3.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    sig = [0.0] * n
    # 60 Hz buzz with harmonics: the buzz is the odd/even stack with a slow throb.
    buzz = [0.0] * n
    for h, a in ((2, 0.30), (3, 0.16), (4, 0.12), (6, 0.08), (8, 0.06), (10, 0.04), (12, 0.03)):
        w = TAU * 60.0 * h / SR
        for i in range(n):
            buzz[i] += a * math.sin(w * i)
    for i in range(n):
        throb = 0.6 + 0.4 * math.sin(TAU * 0.3333 * i / SR)
        sig[i] += buzz[i] * throb * 0.8
    # Transformer hum body.
    hum = partials(total, [(50.0, 0.18, 99.0), (100.0, 0.12, 99.0)], attack=0.3)
    for i in range(n):
        sig[i] += hum[i]
    # Buzzing corona: gated band noise at a buzzy rate.
    cor = highpass(noise(n, rng), 2400.0)
    for i in range(n):
        t = i / SR
        gate = 0.5 + 0.5 * math.sin(TAU * 120.0 * t)
        sig[i] += cor[i] * gate * gate * 0.14
    # Two arc zaps: short bright crackle bursts.
    for at, g in ((1.05, 0.5), (2.35, 0.34)):
        z = svf(noise(n_of(0.14), rng), 3600.0, 1.2, "bp")
        z = [x * e for x, e in zip(z, env_exp(0.14, 0.03))]
        for i in range(0, len(z), 220):
            if rng.random() < 0.4:
                for k in range(i, min(len(z), i + 30)):
                    z[k] *= 0.25
        add(sig, z, at, g)
    sig = lowpass(sig, 4600.0, 1)
    return tail_gain(sig, loop_s, tail_s, 0.4)


def ambience_highland(rng):
    """Highland Ridge: open hill wind over airy grass, with one very faint bird."""
    set_rate(PACK_SR)
    loop_s, tail_s = 3.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    body = lowpass(noise(n, rng), 300.0, 2)
    mid = svf_sweep(noise(n, rng), lambda u: 520.0 + 180.0 * math.sin(TAU * u * 1.0 + 0.3), 0.8, "bp")
    high = svf_sweep(noise(n, rng), lambda u: 1500.0 + 420.0 * math.sin(TAU * u * 1.0 + 1.4), 1.6, "bp")
    sig = [0.0] * n
    for i in range(n):
        t = i / SR
        gust = 0.52 + 0.24 * math.sin(TAU * 0.3333 * t + 0.2) + 0.14 * math.sin(TAU * 0.6667 * t + 1.0)
        sig[i] = body[i] * 1.15 * gust + mid[i] * 0.55 * (0.5 + 0.5 * gust) + high[i] * 0.2 * gust * gust
    # Grass rustle: fine high noise grains.
    for at in (0.6, 1.9):
        rs = highpass(noise(n_of(0.55), rng), 2600.0)
        rs = [x * e for x, e in zip(rs, env_bump(0.55, 0.22, 1.6))]
        add(sig, rs, at, 0.09)
    # One distant bird: two quick chirps.
    for at, f in ((2.55, 2400.0), (2.68, 2900.0)):
        ch = tone(0.09, lambda t, f=f: f + 500.0 * t / 0.09, env_bump(0.09, 0.035, 1.3))
        add(sig, ch, at, 0.16)
    sig = lowpass(sig, 4600.0, 1)
    return tail_gain(sig, loop_s, tail_s, 0.4)


# ── Announcer cues: short radio-voice / tonal calls with a clear character ──────

def _squelch(rng, at, dst, gain=0.35, length=0.055):
    sq = lowpass(highpass(noise(n_of(length), rng), 1100.0), 3600.0)
    sq = [x * e for x, e in zip(sq, env_exp(length, 0.014))]
    add(dst, sq, at, gain)


def _voice(f0, seconds, vowel=("a", "a"), bend=0.0, vib=0.0):
    """A short formant 'voice': a saw at f0 through two band-pass filters (male announcer pitch)."""
    formants = {
        "a": (730.0, 1150.0), "e": (530.0, 1850.0), "i": (300.0, 2250.0),
        "o": (570.0, 860.0), "u": (320.0, 900.0),
    }
    n = n_of(seconds)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SR
        u = t / seconds
        f = f0 * (1.0 + bend * u + vib * math.sin(TAU * 5.5 * t))
        ph += TAU * f / SR
        acc = 0.0
        for h in range(1, 11):
            acc += (1.0 / h) * math.sin(ph * h)
        out[i] = acc
    f1a, f2a = formants[vowel[0]]
    f1b, f2b = formants[vowel[1]]
    a1 = svf(out, f1a, 4.0, "bp")
    a2 = svf(out, f2a, 7.0, "bp")
    b1 = svf(out, f1b, 4.0, "bp")
    b2 = svf(out, f2b, 7.0, "bp")
    res = [0.0] * n
    for i in range(n):
        u = i / n
        s1 = a1[i] * 0.6 + a2[i] * 0.45
        s2 = b1[i] * 0.6 + b2[i] * 0.45
        res[i] = s1 * (1.0 - u) + s2 * u
    env = env_bump(seconds, seconds * 0.35, 0.8)
    return normalize([x * e for x, e in zip(res, env)], 0.9)


def _call(rng, parts, total, peak=0.8):
    """Assemble an announcer cue: a squelch, then (at, signal, gain) layers."""
    sig = silence(total)
    _squelch(rng, 0.0, sig, 0.3)
    for at, s, g in parts:
        add(sig, s, at, g)
    sig = lowpass(sig, 7000.0, 1)
    return normalize(fade_edges(sig, 2.0, 35.0), peak)


def _horn(freq, seconds, cutoff=2200.0, attack=0.015, release=0.12, detune=0.0):
    n = saw(seconds, freq, cutoff=cutoff, harmonics=7, attack=attack, release=release, detune=detune)
    return n


def announce_match_start(rng):
    """Match start: radio squelch, a low horn swell and a rising D-A-D call."""
    set_rate(PACK_SR)
    parts = []
    for at, f, d, g in ((0.06, 146.83, 0.5, 0.5), (0.12, 293.66, 0.34, 0.44), (0.3, 440.0, 0.34, 0.46), (0.48, 587.33, 0.72, 0.52)):
        for det in (-0.8, 0.9):
            parts.append((at, _horn(f, d, 2600.0, detune=det), g * 0.55))
    parts.append((0.06, make_kick(0.5, 96.0, 40.0, 0.16, 0.15, rng), 0.6))
    parts.append((0.6, partials(0.7, [(1174.66, 0.3, 0.2), (1760.0, 0.18, 0.14)], attack=0.004), 0.8))
    return _call(rng, parts, 1.35, 0.82)


def announce_countdown_10(rng):
    """Ten seconds left: two urgent high pips and a lower resolve beep."""
    set_rate(PACK_SR)
    parts = []
    for at in (0.05, 0.24):
        p = partials(0.16, [(1320.0, 0.6, 0.05), (2640.0, 0.2, 0.03)], attack=0.002)
        parts.append((at, p, 0.95))
    lo = partials(0.42, [(660.0, 0.6, 0.14), (1320.0, 0.24, 0.09), (1980.0, 0.08, 0.05)], attack=0.004)
    parts.append((0.44, lo, 0.9))
    parts.append((0.44, make_kick(0.2, 90.0, 44.0, 0.07, 0.1, rng), 0.35))
    return _call(rng, parts, 0.95, 0.8)


def announce_double_kill(rng):
    """Double kill: two rising voice syllables (E4 to A4) over a bright double ping."""
    set_rate(PACK_SR)
    parts = [
        (0.05, _voice(164.81, 0.2, ("e", "e"), vib=0.01), 0.85),
        (0.24, _voice(220.0, 0.36, ("e", "a"), bend=0.06, vib=0.015), 0.95),
        (0.05, partials(0.22, [(1318.5, 0.4, 0.07), (1975.5, 0.2, 0.05)], attack=0.001), 0.55),
        (0.24, partials(0.34, [(1760.0, 0.42, 0.1), (2637.0, 0.2, 0.07)], attack=0.001), 0.6),
        (0.24, make_kick(0.22, 100.0, 46.0, 0.08, 0.12, rng), 0.35),
    ]
    return _call(rng, parts, 0.7, 0.82)


def announce_triple_kill(rng):
    """Triple kill: three quicker ascending syllables (E4-A4-C#5) and a chime stack."""
    set_rate(PACK_SR)
    parts = []
    for k, (f, d, v) in enumerate(((164.81, 0.15, ("e", "e")), (220.0, 0.15, ("e", "e")), (277.18, 0.36, ("e", "a")))):
        parts.append((0.05 + 0.15 * k, _voice(f, d, v, bend=0.05, vib=0.015), 0.85 + 0.05 * k))
        parts.append((0.05 + 0.15 * k, partials(0.24, [(f * 8.0, 0.3, 0.07), (f * 12.0, 0.14, 0.05)], attack=0.001), 0.5))
    parts.append((0.36, make_kick(0.26, 104.0, 46.0, 0.09, 0.15, rng), 0.45))
    parts.append((0.36, partials(0.4, [(2217.5, 0.24, 0.12), (3322.5, 0.12, 0.08)], attack=0.002), 0.5))
    return _call(rng, parts, 0.86, 0.84)


def announce_revenge(rng):
    """Revenge: a dark falling tritone with a low slam."""
    set_rate(PACK_SR)
    parts = []
    for at, f, d, g in ((0.05, 440.0, 0.2, 0.5), (0.22, 311.13, 0.24, 0.52), (0.42, 220.0, 0.55, 0.55)):
        for det in (-1.2, 1.2):
            parts.append((at, _horn(f, d, 1400.0, attack=0.008, release=0.16, detune=det), g * 0.6))
    parts.append((0.42, make_kick(0.4, 82.0, 36.0, 0.14, 0.12, rng), 0.75))
    parts.append((0.05, svf(noise(n_of(0.7), rng), 700.0, 1.6, "bp"), 0.16))
    return _call(rng, parts, 1.05, 0.82)


def announce_headshot_streak(rng):
    """Headshot streak: a bright glassy two-note ping (E6 up to B6) with shimmer."""
    set_rate(PACK_SR)
    parts = [
        (0.05, partials(0.34, [(1318.5, 0.5, 0.1), (2637.0, 0.28, 0.06), (3955.5, 0.14, 0.04), (5274.0, 0.08, 0.025)], attack=0.001), 0.9),
        (0.17, partials(0.5, [(1975.5, 0.55, 0.14), (3951.0, 0.3, 0.08), (5926.5, 0.14, 0.05)], attack=0.001), 0.95),
        (0.2, partials(0.45, [(5274.0, 0.12, 0.12), (6592.5, 0.08, 0.09)], attack=0.002), 0.6),
        (0.05, make_kick(0.16, 150.0, 70.0, 0.05, 0.2, rng), 0.25),
    ]
    return _call(rng, parts, 0.8, 0.82)


def announce_objective_captured(rng):
    """Objective captured: rising C major arpeggio with a pad swell and a soft drum."""
    set_rate(PACK_SR)
    parts = []
    for at, f, g in ((0.05, 523.25, 0.42), (0.16, 659.25, 0.42), (0.27, 783.99, 0.46), (0.4, 1046.5, 0.52)):
        parts.append((at, _horn(f, 0.42, 3200.0, attack=0.006, release=0.18), g))
    for f in (261.63, 329.63, 392.0):
        parts.append((0.12, saw(0.75, f, cutoff=1500.0, harmonics=5, attack=0.08, release=0.3), 0.22))
    parts.append((0.4, partials(0.5, [(2093.0, 0.2, 0.16), (3136.0, 0.1, 0.1)], attack=0.004), 0.8))
    parts.append((0.05, make_kick(0.3, 95.0, 42.0, 0.1, 0.12, rng), 0.45))
    return _call(rng, parts, 1.15, 0.82)


def announce_objective_lost(rng):
    """Objective lost: falling A minor triad over a low thud and a sour buzz."""
    set_rate(PACK_SR)
    parts = []
    for at, f, g in ((0.05, 440.0, 0.44), (0.18, 349.23, 0.44), (0.32, 293.66, 0.5)):
        parts.append((at, _horn(f, 0.95, 1300.0, attack=0.012, release=0.3, detune=-1.4), g * 0.6))
        parts.append((at, _horn(f, 0.95, 1300.0, attack=0.012, release=0.3, detune=1.5), g * 0.6))
    parts.append((0.32, saw(0.8, 55.0, cutoff=300.0, harmonics=5, attack=0.05, release=0.3), 0.5))
    parts.append((0.05, make_kick(0.45, 80.0, 34.0, 0.16, 0.08, rng), 0.7))
    parts.append((0.3, make_kick(0.45, 70.0, 32.0, 0.16, 0.06, rng), 0.5))
    return _call(rng, parts, 1.15, 0.8)


def announce_bomb_planted(rng):
    """Bomb planted: three urgent rising pips over a low pulsing drone."""
    set_rate(PACK_SR)
    parts = [(0.0, saw(0.95, 73.42, cutoff=240.0, harmonics=4, attack=0.05, release=0.2), 0.35)]
    for k, (at, f) in enumerate(((0.06, 880.0), (0.2, 880.0), (0.34, 1108.73))):
        parts.append((at, partials(0.2, [(f, 0.55, 0.06), (f * 2.0, 0.22, 0.035)], attack=0.002), 0.9))
    parts.append((0.34, partials(0.45, [(554.37, 0.4, 0.16), (1108.73, 0.18, 0.09)], attack=0.003), 0.65))
    parts.append((0.06, make_kick(0.2, 100.0, 48.0, 0.06, 0.1, rng), 0.4))
    return _call(rng, parts, 1.0, 0.82)


def announce_bomb_defused(rng):
    """Bomb defused: calm falling two-note resolve (E5 to C5) with a soft pad and click."""
    set_rate(PACK_SR)
    parts = [
        (0.06, partials(0.34, [(659.25, 0.5, 0.12), (1318.5, 0.22, 0.07), (1977.75, 0.1, 0.045)], attack=0.004), 0.75),
        (0.24, partials(0.68, [(523.25, 0.55, 0.22), (1046.5, 0.25, 0.13), (1569.75, 0.1, 0.08)], attack=0.004), 0.85),
        (0.08, saw(0.7, 130.81, cutoff=900.0, harmonics=4, attack=0.12, release=0.35), 0.2),
        (0.26, saw(0.7, 196.0, cutoff=1100.0, harmonics=4, attack=0.1, release=0.35), 0.18),
        (0.24, make_kick(0.22, 88.0, 44.0, 0.07, 0.08, rng), 0.3),
    ]
    return _call(rng, parts, 0.98, 0.78)


def announce_storm_warning(rng):
    """Storm warning: a low two-pulse siren horn with a rising wind sweep."""
    set_rate(PACK_SR)
    parts = []
    for at, length in ((0.05, 0.34), (0.46, 0.46)):
        n = n_of(length)
        sig = [0.0] * n
        ph = 0.0
        for i in range(n):
            t = i / SR
            f = 146.83 + (110.0 - 146.83) * (t / length) ** 0.7
            ph += TAU * f / SR
            sig[i] = math.sin(ph) + 0.42 * math.sin(2 * ph) + 0.18 * math.sin(3 * ph)
        env = env_bump(length, length * 0.2, 0.9)
        parts.append((at, [x * e for x, e in zip(sig, env)], 0.55))
    wind = svf_sweep(noise(n_of(1.0), rng), lambda u: 520.0 + 900.0 * u, 0.9, "bp")
    wind = [x * e for x, e in zip(wind, env_bump(1.0, 0.55, 1.4))]
    parts.append((0.08, wind, 0.42))
    parts.append((0.46, make_kick(0.4, 80.0, 36.0, 0.14, 0.08, rng), 0.35))
    return _call(rng, parts, 1.3, 0.82)


def announce_victory(rng):
    """Victory: a short brass fanfare, D-F#-A-D, over a drum hit and shimmer."""
    set_rate(PACK_SR)
    parts = []
    for at, f, d, g in ((0.05, 293.66, 0.22, 0.44), (0.17, 369.99, 0.22, 0.44), (0.29, 440.0, 0.26, 0.46), (0.42, 587.33, 0.72, 0.5)):
        for det in (-0.8, 0.9):
            parts.append((at, _horn(f, d, 3000.0, attack=0.01, release=0.18, detune=det), g * 0.55))
    for f in (146.83, 220.0, 293.66, 369.99):
        parts.append((0.42, saw(0.72, f, cutoff=1800.0, harmonics=5, attack=0.06, release=0.3), 0.2))
    parts.append((0.42, partials(0.65, [(1174.66, 0.24, 0.22), (1760.0, 0.14, 0.16), (2349.3, 0.08, 0.1)], attack=0.004), 0.8))
    parts.append((0.05, make_kick(0.4, 92.0, 38.0, 0.14, 0.12, rng), 0.55))
    parts.append((0.42, make_kick(0.36, 90.0, 40.0, 0.12, 0.1, rng), 0.45))
    return _call(rng, parts, 1.28, 0.84)


def announce_defeat(rng):
    """Defeat: falling D minor brass (D-A-F-D) with a low boom."""
    set_rate(PACK_SR)
    parts = []
    for at, f, d, g in ((0.05, 293.66, 0.26, 0.44), (0.27, 220.0, 0.26, 0.44), (0.5, 174.61, 0.3, 0.46), (0.74, 146.83, 0.55, 0.48)):
        for det in (-1.0, 1.1):
            parts.append((at, _horn(f, d, 1100.0, attack=0.015, release=0.24, detune=det), g * 0.58))
    parts.append((0.05, make_kick(0.5, 74.0, 32.0, 0.18, 0.08, rng), 0.7))
    parts.append((0.05, saw(1.25, 36.71, cutoff=170.0, harmonics=4, attack=0.08, release=0.5), 0.42))
    return _call(rng, parts, 1.4, 0.8)


# ── Cue table ──────────────────────────────────────────────────────────────────

# (id, builder, kind, volume, loop, about); bus is Music for music, Ambience for loops,
# Dialogue for the announcer. The C++ kCues table carries the same ids, files and buses.
CUES = [
    ("music_menu", menu_theme, "music", 0.62, True, "Menu theme loop: dark tactical synth and percussion (96 BPM)"),
    ("music_tension", tension_loop, "music", 0.40, True, "Match tension loop: low pulse, quiet under footsteps"),
    ("music_countdown", countdown_sting, "music", 0.72, False, "Warm-up countdown sting"),
    ("music_victory", victory_sting, "music", 0.78, False, "Match victory sting"),
    ("music_defeat", defeat_sting, "music", 0.72, False, "Match defeat sting"),
    ("ambience_foundry", ambience_foundry, "ambience", 0.34, True, "Foundry: furnace hum, metal creaks (loops)"),
    ("ambience_city", ambience_city, "ambience", 0.32, True, "Urban Brickyard: distant traffic (loops)"),
    ("ambience_snow", ambience_snow, "ambience", 0.32, True, "Frost Harbor: cold wind (loops)"),
    ("ambience_canal", ambience_canal, "ambience", 0.34, True, "Old Canal: lapping water and gulls (loops)"),
    ("ambience_power", ambience_power, "ambience", 0.32, True, "Power Station: electric buzz and arcs (loops)"),
    ("ambience_highland", ambience_highland, "ambience", 0.32, True, "Highland Ridge: open hill wind (loops)"),
    ("announce_match_start", announce_match_start, "announcer", 0.82, False, "Announcer: match start"),
    ("announce_countdown_10", announce_countdown_10, "announcer", 0.8, False, "Announcer: 10 seconds left"),
    ("announce_double_kill", announce_double_kill, "announcer", 0.84, False, "Announcer: double kill"),
    ("announce_triple_kill", announce_triple_kill, "announcer", 0.86, False, "Announcer: triple kill"),
    ("announce_revenge", announce_revenge, "announcer", 0.84, False, "Announcer: revenge kill"),
    ("announce_headshot_streak", announce_headshot_streak, "announcer", 0.84, False, "Announcer: headshot streak"),
    ("announce_objective_captured", announce_objective_captured, "announcer", 0.82, False, "Announcer: objective captured"),
    ("announce_objective_lost", announce_objective_lost, "announcer", 0.82, False, "Announcer: objective lost"),
    ("announce_bomb_planted", announce_bomb_planted, "announcer", 0.86, False, "Announcer: bomb planted"),
    ("announce_bomb_defused", announce_bomb_defused, "announcer", 0.82, False, "Announcer: bomb defused"),
    ("announce_storm_warning", announce_storm_warning, "announcer", 0.84, False, "Announcer: storm warning"),
    ("announce_victory", announce_victory, "announcer", 0.86, False, "Announcer: victory"),
    ("announce_defeat", announce_defeat, "announcer", 0.84, False, "Announcer: defeat"),
]

BUS = {"music": "music", "ambience": "ambience", "announcer": "dialogue"}


def write_wav(path, samples):
    pcm = array.array("h")
    for x in samples:
        v = int(round(max(-1.0, min(1.0, x)) * 32767.0))
        pcm.append(max(-32768, min(32767, v)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def verify_wav(path, rate, max_seconds):
    with wave.open(str(path), "rb") as w:
        assert w.getnchannels() == 1, path
        assert w.getsampwidth() == 2, path
        assert w.getframerate() == rate, path
        frames = w.readframes(w.getnframes())
        assert len(frames) == w.getnframes() * 2, path
        seconds = w.getnframes() / float(rate)
        assert 0 < seconds <= max_seconds, (path, seconds)
        peak = 0
        for (v,) in struct.iter_unpack("<h", frames):
            peak = max(peak, abs(v))
        assert 2000 < peak <= 32700, (path, peak)
        return seconds, peak


def main():
    here = Path(__file__).resolve().parent
    out_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else (here.parent / "audio")
    music_dir = out_dir / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(0x0F20B0AE2)
    manifest = {
        "format": 1, "generator": "tools/audio_music.py", "channels": 1, "bits": 16,
        "rates": {"music": MUSIC_SR, "ambience": PACK_SR, "announcer": PACK_SR},
        "cues": [],
    }
    total_bytes = 0
    kind_seconds = {"music": 0.0, "ambience": 0.0, "announcer": 0.0}
    kind_bytes = {"music": 0, "ambience": 0, "announcer": 0}
    for cue_id, builder, kind, volume, loop, about in CUES:
        samples = builder(rng)
        rate = SR
        name = "music/" + cue_id + ".wav"
        path = out_dir / name
        write_wav(path, samples)
        seconds, peak = verify_wav(path, rate, 90.0 if kind == "music" else 12.0)
        size = path.stat().st_size
        total_bytes += size
        kind_seconds[kind] += seconds
        kind_bytes[kind] += size
        manifest["cues"].append({
            "id": cue_id, "file": name, "kind": kind, "bus": BUS[kind], "volume": volume, "loop": loop,
            "rate": rate, "seconds": round(seconds, 3), "bytes": size, "about": about,
        })
        print(f"  {name:34s} {rate:5d} Hz  {seconds:5.2f} s  {size // 1024:5d} KiB  peak {peak}")
    (out_dir / "music_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for kind in ("music", "ambience", "announcer"):
        print(f"  {kind:9s}: {kind_seconds[kind]:6.2f} s, {kind_bytes[kind] / 1024:.0f} KiB")
    print(f"Wrote {len(CUES)} cues, {total_bytes / 1024:.0f} KiB ({total_bytes / 1e6:.2f} MB) total, manifest {out_dir / 'music_manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
