#!/usr/bin/env python3
"""Frontborne original sound generator (Python 3.12 standard library only).

Writes 16-bit mono PCM WAV files and manifest.json into game/audio/.
Every sound is made from scratch here (layered noise, swept tones, filters and
mechanical clicks); no recorded or copyrighted audio is used.

Run:  py -3 tools/gen_audio.py [output_dir]
Default output_dir is ../audio from this script's folder (game/audio).

The C++ side (Client/Source/Game/Audio/Sounds.cpp) reads manifest.json and
loads each WAV with eng::audio::decode_wav. The generator checks every file
back with the wave module before it exits.
"""
import array
import json
import math
import random
import struct
import sys
import wave
from pathlib import Path

SR = 22050          # Hz, mono 16-bit: small files, the mixer resamples to 48 kHz
TAU = math.tau

# ── Small DSP toolkit ──────────────────────────────────────────────────────────


def n_of(seconds):
    return int(round(seconds * SR))


def silence(seconds):
    return [0.0] * n_of(seconds)


def noise(n, rng):
    return [rng.uniform(-1.0, 1.0) for _ in range(n)]


def mix(dst, src, at=0.0, gain=1.0):
    """Add src into dst starting at `at` seconds."""
    off = n_of(at)
    end = min(len(dst), off + len(src))
    for i in range(max(0, off), end):
        dst[i] += src[i - off] * gain


def env_exp(seconds, tau, attack=0.0):
    """Exponential decay envelope; optional linear attack in seconds."""
    n = n_of(seconds)
    out = [0.0] * n
    an = max(1, n_of(attack)) if attack > 0 else 0
    for i in range(n):
        t = i / SR
        a = min(1.0, i / an) if an else 1.0
        out[i] = a * math.exp(-t / tau)
    return out


def env_bump(seconds, peak_at, sharp=2.0):
    """Smooth rise-and-fall envelope, peaking at `peak_at` seconds."""
    n = n_of(seconds)
    out = [0.0] * n
    for i in range(n):
        t = i / SR
        x = t / peak_at if t < peak_at else (seconds - t) / max(1e-6, seconds - peak_at)
        out[i] = max(0.0, x) ** sharp
    return out


def lowpass(sig, cutoff, passes=1):
    """One-pole low-pass (cutoff Hz, constant)."""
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
    """State-variable filter with constant cutoff (Chamberlin)."""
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
    """State-variable filter whose cutoff follows cutoff_fn(t01) in Hz."""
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
    """Sine whose frequency follows freq_fn(t) (Hz); optional envelope list."""
    n = n_of(seconds)
    out = [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SR
        f = freq_fn(t)
        ph += TAU * f / SR
        out[i] = math.sin(ph)
    if env_fn is not None:
        out = [x * e for x, e in zip(out, env_fn)]
    return out


def partials(seconds, parts, attack=0.002):
    """Sum of decaying sine partials: parts = [(freq, amp, tau), ...]."""
    n = n_of(seconds)
    an = max(1, n_of(attack))
    out = [0.0] * n
    for freq, amp, tau in parts:
        w = TAU * freq / SR
        for i in range(n):
            t = i / SR
            a = min(1.0, i / an)
            out[i] += amp * a * math.exp(-t / tau) * math.sin(w * t)
    return out


def saw(seconds, freq, detune=0.0):
    """Naive band-limited-enough saw for low pads (rolled off by a lowpass later)."""
    n = n_of(seconds)
    out = [0.0] * n
    w = TAU * (freq + detune) / SR
    for i in range(n):
        t = i / SR
        acc = 0.0
        for h in range(1, 7):
            acc += math.sin(w * h * i) / h
        out[i] = acc * 0.6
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


def trim(sig, seconds):
    n = min(len(sig), n_of(seconds))
    return sig[:n]


def click(rng, ring_freq=2200.0, tau=0.006, hp_cut=2800.0, seconds=0.06):
    """A short mechanical click: noise transient plus one damped ring."""
    n = n_of(seconds)
    tr = lowpass(highpass(noise(n, rng), hp_cut), 7000.0)
    tr = [x * e for x, e in zip(tr, env_exp(seconds, tau * 0.45))]
    ring = partials(seconds, [(ring_freq, 0.5, tau), (ring_freq * 1.53, 0.22, tau * 0.7)])
    return normalize([a + b for a, b in zip(tr, ring)], 0.9)


# ── Weapon shots: per class, layered ───────────────────────────────────────────


def gunshot(seconds, rng, *, sweep, body_tau, crack_hz, crack_tau, crack_amp, sub_hz, sub_tau, tail_tau, tail_amp, drive, transient=1.0):
    body = tone(seconds, lambda t: sweep[1] + (sweep[0] - sweep[1]) * math.exp(-t / (body_tau * 0.6)), env_exp(seconds, body_tau))
    sub = tone(seconds, lambda t: sub_hz * (0.9 + 0.1 * math.exp(-t / 0.04)), env_exp(seconds, sub_tau))
    crack_src = svf(noise(n_of(seconds), rng), crack_hz, 1.1, "bp")
    crack = [x * e for x, e in zip(crack_src, env_exp(seconds, crack_tau))]
    tr = highpass(noise(n_of(seconds), rng), 1600.0)
    tr = [x * e for x, e in zip(tr, env_exp(seconds, 0.0045))]
    tail_src = lowpass(noise(n_of(seconds), rng), 900.0, 2)
    tail = [x * e for x, e in zip(tail_src, env_exp(seconds, tail_tau))] if tail_amp > 0 else [0.0] * n_of(seconds)
    sig = [body[i] * 1.0 + sub[i] * 0.85 + crack[i] * crack_amp + tr[i] * transient + tail[i] * tail_amp for i in range(n_of(seconds))]
    sig = soft_clip(sig, drive)
    return normalize(fade_edges(sig, 0.5, 25.0), 0.96)


def shot_rifle(rng):
    s = gunshot(0.55, rng, sweep=(190, 62), body_tau=0.06, crack_hz=2100, crack_tau=0.035, crack_amp=0.85,
                sub_hz=52, sub_tau=0.11, tail_tau=0.17, tail_amp=0.22, drive=1.9)
    # A short mechanical "clack" of the bolt riding the report.
    mix(s, click(rng, 1500.0, 0.012, 2200.0, 0.08), 0.045, 0.22)
    return normalize(fade_edges(s, 0.5, 25.0), 0.96)


def shot_smg(rng):
    s = gunshot(0.30, rng, sweep=(250, 95), body_tau=0.032, crack_hz=3100, crack_tau=0.018, crack_amp=0.8,
                sub_hz=75, sub_tau=0.05, tail_tau=0.075, tail_amp=0.14, drive=1.6)
    mix(s, click(rng, 2400.0, 0.006, 3200.0, 0.05), 0.022, 0.16)
    return normalize(fade_edges(s, 0.5, 18.0), 0.94)


def shot_sniper(rng):
    s = gunshot(0.95, rng, sweep=(155, 44), body_tau=0.085, crack_hz=1700, crack_tau=0.055, crack_amp=1.15,
                sub_hz=41, sub_tau=0.17, tail_tau=0.33, tail_amp=0.34, drive=2.2, transient=1.25)
    # Two slap-back echoes off the far terrain.
    echo = lowpass(s, 1400.0, 2)
    mix(s, echo, 0.095, 0.24)
    mix(s, echo, 0.21, 0.12)
    return normalize(fade_edges(s, 0.5, 45.0), 0.97)


def shot_shotgun(rng):
    s = gunshot(0.72, rng, sweep=(120, 40), body_tau=0.095, crack_hz=900, crack_tau=0.06, crack_amp=0.95,
                sub_hz=38, sub_tau=0.16, tail_tau=0.22, tail_amp=0.30, drive=2.0)
    # The wide scatter hiss on top of the boom.
    hiss = svf(noise(n_of(0.25), rng), 2400.0, 0.7, "bp")
    hiss = [x * e for x, e in zip(hiss, env_exp(0.25, 0.055))]
    mix(s, hiss, 0.004, 0.45)
    return normalize(fade_edges(s, 0.5, 35.0), 0.96)


def shot_pistol(rng):
    s = gunshot(0.38, rng, sweep=(220, 85), body_tau=0.038, crack_hz=2700, crack_tau=0.022, crack_amp=0.75,
                sub_hz=70, sub_tau=0.06, tail_tau=0.10, tail_amp=0.16, drive=1.6)
    # Slide cycling after the shot.
    mix(s, click(rng, 1900.0, 0.009, 2600.0, 0.06), 0.05, 0.2)
    return normalize(fade_edges(s, 0.5, 20.0), 0.94)


# ── Weapon handling ────────────────────────────────────────────────────────────


def reload_snd(rng):
    sig = silence(0.98)
    # Magazine release and pull-out.
    mix(sig, click(rng, 2100.0, 0.008, 2800.0, 0.07), 0.04, 0.6)
    slide = svf(noise(n_of(0.16), rng), 1300.0, 2.2, "bp")
    slide = [x * e for x, e in zip(slide, env_bump(0.16, 0.06, 1.6))]
    mix(sig, slide, 0.10, 0.55)
    # Fresh magazine seated: dull thunk + latch.
    thunk = tone(0.10, lambda t: 150.0 - 60.0 * t / 0.10, env_exp(0.10, 0.018))
    mix(sig, thunk, 0.40, 0.8)
    mix(sig, click(rng, 1400.0, 0.012, 1800.0, 0.08), 0.40, 0.55)
    # Bolt back and home.
    slide2 = svf(noise(n_of(0.14), rng), 1900.0, 2.4, "bp")
    slide2 = [x * e for x, e in zip(slide2, env_bump(0.14, 0.05, 1.5))]
    mix(sig, slide2, 0.62, 0.6)
    mix(sig, click(rng, 2600.0, 0.009, 3200.0, 0.07), 0.76, 0.65)
    mix(sig, click(rng, 1700.0, 0.012, 2200.0, 0.07), 0.83, 0.55)
    # A little cloth and gear movement underneath.
    cloth = lowpass(noise(n_of(0.9), rng), 550.0, 2)
    cloth = [x * 0.14 * (0.5 + 0.5 * math.sin(TAU * 1.7 * i / SR) ** 2) for i, x in enumerate(cloth)]
    for i in range(len(cloth)):
        sig[i] += cloth[i]
    return normalize(fade_edges(sig, 2.0, 30.0), 0.9)


def bolt_snd(rng):
    sig = silence(0.5)
    # Bolt handle lifted, drawn back, pushed home.
    mix(sig, click(rng, 2300.0, 0.008, 3000.0, 0.06), 0.02, 0.7)
    slide = svf(noise(n_of(0.15), rng), 1600.0, 2.4, "bp")
    slide = [x * e for x, e in zip(slide, env_bump(0.15, 0.055, 1.4))]
    mix(sig, slide, 0.06, 0.6)
    mix(sig, click(rng, 1500.0, 0.014, 1900.0, 0.09), 0.20, 0.85)
    mix(sig, click(rng, 2900.0, 0.007, 3600.0, 0.06), 0.28, 0.55)
    return normalize(fade_edges(sig, 1.5, 25.0), 0.88)


def empty_click_snd(rng):
    sig = silence(0.13)
    mix(sig, click(rng, 1850.0, 0.005, 3400.0, 0.05), 0.005, 0.9)
    mix(sig, click(rng, 1200.0, 0.008, 2400.0, 0.06), 0.045, 0.45)
    return normalize(fade_edges(sig, 1.0, 12.0), 0.82)


def knife_swing_snd(rng):
    seconds = 0.36
    src = noise(n_of(seconds), rng)
    sig = svf_sweep(src, lambda u: 550.0 + 3600.0 * math.sin(math.pi * min(1.0, u * 1.15)) ** 1.4, 1.3, "bp")
    env = env_bump(seconds, 0.13, 1.7)
    sig = [x * e for x, e in zip(sig, env)]
    # Air pressure rises toward the middle of the arc.
    air = lowpass(noise(n_of(seconds), rng), 380.0, 2)
    air = [x * e * 0.5 for x, e in zip(air, env)]
    # A thin blade ring just past the peak.
    ring = partials(0.22, [(5200.0, 0.10, 0.05), (6900.0, 0.05, 0.035)])
    mix(sig, air, 0.0, 0.5)
    mix(sig, ring, 0.115, 1.0)
    return normalize(fade_edges(sig, 3.0, 30.0), 0.85)


# ── Movement ───────────────────────────────────────────────────────────────────


def step_concrete_snd(rng):
    sig = silence(0.17)
    tick = svf(noise(n_of(0.10), rng), 1500.0, 1.6, "bp")
    tick = [x * e for x, e in zip(tick, env_exp(0.10, 0.011))]
    mix(sig, tick, 0.004, 0.9)
    thud = tone(0.12, lambda t: 120.0 - 50.0 * t / 0.12, env_exp(0.12, 0.022))
    mix(sig, thud, 0.0, 0.65)
    grit = lowpass(noise(n_of(0.09), rng), 4200.0)
    grit = [x * e for x, e in zip(grit, env_exp(0.09, 0.02))]
    mix(sig, grit, 0.03, 0.3)
    return normalize(fade_edges(sig, 1.0, 15.0), 0.72)


def step_dirt_snd(rng):
    sig = silence(0.22)
    scuff = lowpass(noise(n_of(0.2), rng), 850.0, 2)
    scuff = [x * e for x, e in zip(scuff, env_bump(0.2, 0.06, 1.5))]
    thud = tone(0.14, lambda t: 88.0 - 30.0 * t / 0.14, env_exp(0.14, 0.035))
    mix(sig, thud, 0.0, 0.6)
    mix(sig, scuff, 0.01, 1.0)
    # Soft clods and grain.
    grain = highpass(noise(n_of(0.16), rng), 1800.0)
    grain = [x * e for x, e in zip(grain, env_bump(0.16, 0.05, 2.0))]
    mix(sig, grain, 0.02, 0.22)
    return normalize(fade_edges(sig, 2.0, 20.0), 0.64)


def step_metal_snd(rng):
    sig = silence(0.32)
    ring = partials(0.30, [(740.0, 0.5, 0.075), (1120.0, 0.38, 0.06), (1630.0, 0.26, 0.05),
                           (2210.0, 0.16, 0.04), (2920.0, 0.09, 0.03)], attack=0.001)
    thud = tone(0.12, lambda t: 125.0 - 45.0 * t / 0.12, env_exp(0.12, 0.022))
    hit = lowpass(highpass(noise(n_of(0.05), rng), 2000.0), 6000.0)
    hit = [x * e for x, e in zip(hit, env_exp(0.05, 0.005))]
    mix(sig, ring, 0.0, 0.85)
    mix(sig, thud, 0.0, 0.6)
    mix(sig, hit, 0.0, 0.5)
    return normalize(fade_edges(sig, 1.0, 25.0), 0.72)


def jump_snd(rng):
    sig = silence(0.24)
    cloth = svf(noise(n_of(0.22), rng), 720.0, 0.9, "bp")
    cloth = [x * e for x, e in zip(cloth, env_bump(0.22, 0.07, 1.4))]
    push = tone(0.16, lambda t: 150.0 - 60.0 * t / 0.16, env_bump(0.16, 0.045, 1.2))
    mix(sig, push, 0.0, 0.6)
    mix(sig, cloth, 0.02, 0.9)
    return normalize(fade_edges(sig, 3.0, 25.0), 0.6)


def land_snd(rng):
    sig = silence(0.34)
    thud = tone(0.22, lambda t: 110.0 * math.exp(-t / 0.05) + 42.0, env_exp(0.22, 0.06))
    scuff = lowpass(noise(n_of(0.16), rng), 650.0, 2)
    scuff = [x * e for x, e in zip(scuff, env_exp(0.16, 0.035))]
    mix(sig, thud, 0.0, 1.0)
    mix(sig, scuff, 0.008, 0.6)
    # Gear settling.
    mix(sig, click(rng, 1300.0, 0.010, 2000.0, 0.06), 0.07, 0.22)
    mix(sig, click(rng, 1700.0, 0.008, 2300.0, 0.05), 0.13, 0.15)
    return normalize(fade_edges(sig, 1.0, 30.0), 0.82)


# ── Hits, hurt and death ───────────────────────────────────────────────────────


def hitmarker_snd(rng):
    sig = silence(0.09)
    tick = highpass(noise(n_of(0.03), rng), 3000.0)
    tick = [x * e for x, e in zip(tick, env_exp(0.03, 0.0018))]
    mix(sig, tick, 0.0, 0.8)
    mix(sig, partials(0.08, [(1900.0, 0.55, 0.011), (2850.0, 0.22, 0.007)]), 0.0, 1.0)
    mix(sig, partials(0.07, [(1050.0, 0.35, 0.016)]), 0.0, 1.0)
    return normalize(fade_edges(sig, 0.4, 12.0), 0.8)


def headshot_snd(rng):
    sig = silence(0.36)
    ping = partials(0.34, [(2637.0, 0.6, 0.10), (3951.0, 0.32, 0.065), (5274.0, 0.18, 0.045),
                           (1318.5, 0.22, 0.14)], attack=0.001)
    # A tiny bright transient so it reads as a hit, not a beep.
    tr = highpass(noise(n_of(0.02), rng), 4000.0)
    tr = [x * e for x, e in zip(tr, env_exp(0.02, 0.002))]
    for i in range(min(len(sig), len(ping))):
        t = i / SR
        sig[i] += ping[i] * (0.9 + 0.1 * math.sin(TAU * 11.0 * t))
    mix(sig, tr, 0.0, 0.45)
    return normalize(fade_edges(sig, 0.5, 35.0), 0.82)


def hurt_snd(rng):
    sig = silence(0.36)
    thud = tone(0.26, lambda t: 105.0 * math.exp(-t / 0.06) + 48.0, env_exp(0.26, 0.065))
    mix(sig, thud, 0.0, 1.0)
    body = svf(noise(n_of(0.18), rng), 360.0, 1.1, "bp")
    body = [x * e for x, e in zip(body, env_exp(0.18, 0.04))]
    mix(sig, body, 0.0, 0.9)
    # A short strained breath (formant-filtered noise), not a voice sample.
    breath = svf(noise(n_of(0.22), rng), 620.0, 3.0, "bp")
    breath = [x * e for x, e in zip(breath, env_bump(0.22, 0.05, 1.3))]
    mix(sig, breath, 0.05, 0.4)
    return normalize(fade_edges(sig, 1.5, 30.0), 0.86)


def death_snd(rng):
    sig = silence(0.9)
    thud = tone(0.34, lambda t: 125.0 * math.exp(-t / 0.07) + 36.0, env_exp(0.34, 0.09))
    mix(sig, thud, 0.0, 1.0)
    # Slumping fall: a descending, slightly wobbling tone under a fall of breathy air.
    fall = tone(0.62, lambda t: 300.0 * math.exp(-t / 0.22) + 78.0, env_exp(0.62, 0.24))
    fall_env = env_exp(0.62, 0.22, attack=0.02)
    fall = [x * e for x, e in zip(fall, fall_env)]
    mix(sig, fall, 0.02, 0.45)
    air = lowpass(noise(n_of(0.55), rng), 520.0, 2)
    air = [x * e for x, e in zip(air, env_exp(0.55, 0.16, attack=0.03))]
    mix(sig, air, 0.02, 0.65)
    # The body meeting the floor.
    land = tone(0.24, lambda t: 95.0 * math.exp(-t / 0.05) + 40.0, env_exp(0.24, 0.055))
    mix(sig, land, 0.38, 0.9)
    mix(sig, lowpass(noise(n_of(0.16), rng), 480.0, 2), 0.38, 0.25)
    return normalize(fade_edges(sig, 2.0, 50.0), 0.88)


# ── Interface ──────────────────────────────────────────────────────────────────


def ui_click_snd(rng):
    sig = silence(0.08)
    mix(sig, partials(0.07, [(1240.0, 0.6, 0.006), (620.0, 0.25, 0.012)]), 0.0, 1.0)
    tr = highpass(noise(n_of(0.02), rng), 2600.0)
    tr = [x * e for x, e in zip(tr, env_exp(0.02, 0.0018))]
    mix(sig, tr, 0.0, 0.6)
    return normalize(fade_edges(sig, 0.4, 10.0), 0.7)


def ui_hover_snd(rng):
    sig = silence(0.06)
    mix(sig, partials(0.06, [(1760.0, 0.42, 0.007), (880.0, 0.22, 0.011)]), 0.0, 1.0)
    tr = highpass(noise(n_of(0.015), rng), 3200.0)
    tr = [x * e for x, e in zip(tr, env_exp(0.015, 0.0015))]
    mix(sig, tr, 0.0, 0.25)
    return normalize(fade_edges(sig, 0.5, 10.0), 0.42)


def ui_back_snd(rng):
    sig = silence(0.16)
    mix(sig, partials(0.10, [(880.0, 0.5, 0.022), (1320.0, 0.15, 0.010)]), 0.0, 1.0)
    mix(sig, partials(0.11, [(587.3, 0.55, 0.028), (880.9, 0.14, 0.012)]), 0.05, 1.0)
    tr = highpass(noise(n_of(0.02), rng), 2400.0)
    tr = [x * e for x, e in zip(tr, env_exp(0.02, 0.002))]
    mix(sig, tr, 0.0, 0.4)
    return normalize(fade_edges(sig, 0.5, 18.0), 0.62)


# ── Match and storm stings ─────────────────────────────────────────────────────


def match_start_snd(rng):
    sig = silence(2.2)
    # Low impact.
    boom = tone(0.9, lambda t: 72.0 * math.exp(-t / 0.35) + 34.0, env_exp(0.9, 0.42))
    mix(sig, boom, 0.0, 1.0)
    # Rising braam: detuned low saws swelling in.
    for f, det, g in ((55.0, -0.6, 0.4), (55.0, 0.7, 0.4), (82.5, 0.3, 0.28), (110.0, -0.4, 0.2)):
        b = saw(1.6, f, det)
        b = lowpass(b, 700.0, 2)
        ramp = env_bump(1.6, 0.55, 1.2)
        mix(sig, [x * e * g for x, e in zip(b, ramp)], 0.02, 1.0)
    # Two percussion hits leading into a chord stab.
    for at, g in ((0.0, 0.8), (0.42, 0.55)):
        hit = tone(0.2, lambda t: 150.0 * math.exp(-t / 0.03) + 55.0, env_exp(0.2, 0.045))
        mix(sig, hit, at, g)
        mix(sig, lowpass(noise(n_of(0.12), rng), 1200.0, 2), at, 0.3)
    # A minor chord stab with filtered saws and a shimmer.
    for f, g in ((220.0, 0.32), (261.63, 0.26), (329.63, 0.26), (440.0, 0.2), (659.25, 0.12)):
        c = saw(0.9, f, rng.uniform(-0.8, 0.8))
        c = lowpass(c, 2400.0, 2)
        c = [x * e for x, e in zip(c, env_exp(0.9, 0.35, attack=0.015))]
        mix(sig, c, 0.78, g)
    shim = partials(0.8, [(1760.0, 0.12, 0.25), (2637.0, 0.08, 0.18)])
    mix(sig, shim, 0.8, 1.0)
    # A final low thump under the chord.
    mix(sig, tone(0.5, lambda t: 60.0 + 25.0 * math.exp(-t / 0.2), env_exp(0.5, 0.25)), 0.78, 0.7)
    return normalize(fade_edges(soft_clip(sig, 1.25), 2.0, 80.0), 0.9)


def round_start_snd(rng):
    sig = silence(1.0)
    for at, f, g in ((0.0, 150.0, 0.85), (0.2, 120.0, 0.75)):
        tom = tone(0.28, lambda t: f * math.exp(-t / 0.045) + f * 0.35, env_exp(0.28, 0.07))
        mix(sig, tom, at, g)
        mix(sig, lowpass(noise(n_of(0.12), rng), 1100.0, 2), at, 0.25)
    # Rising two-note signal (A4 to E5) with a soft filter.
    for at, f, g in ((0.2, 440.0, 0.3), (0.2, 659.25, 0.22), (0.2, 880.0, 0.12)):
        t = saw(0.7, f, rng.uniform(-0.4, 0.4))
        t = lowpass(t, 2000.0, 2)
        t = [x * e for x, e in zip(t, env_exp(0.7, 0.24, attack=0.01))]
        mix(sig, t, at, g)
    return normalize(fade_edges(soft_clip(sig, 1.15), 2.0, 50.0), 0.86)


def round_end_snd(rng):
    sig = silence(1.25)
    # Descending three-note call (G4, Eb4, C4) with a soft brass edge.
    for at, f, g in ((0.0, 392.0, 0.4), (0.22, 311.13, 0.38), (0.44, 261.63, 0.42)):
        t = saw(0.8, f, rng.uniform(-0.3, 0.3))
        t = lowpass(t, 1600.0, 2)
        e = env_exp(0.8, 0.26, attack=0.012)
        mix(sig, [x * y * g for x, y in zip(t, e)], at, 1.0)
    mix(sig, tone(0.45, lambda t: 78.0 * math.exp(-t / 0.15) + 40.0, env_exp(0.45, 0.2)), 0.44, 0.7)
    mix(sig, lowpass(noise(n_of(0.2), rng), 700.0, 2), 0.44, 0.2)
    return normalize(fade_edges(soft_clip(sig, 1.2), 2.0, 50.0), 0.85)


def storm_warning_snd(rng):
    seconds = 2.4
    sig = silence(seconds)
    # Klaxon: three two-tone pulses (A5 down to B4), slightly detuned and overdriven.
    def horn(seconds_p, f1, f2, at, gain):
        n = n_of(seconds_p)
        out = [0.0] * n
        for i in range(n):
            t = i / SR
            f = f1 if t < seconds_p * 0.5 else f2
            w = TAU * f / SR
            v = 0.6 * math.sin(w * i) + 0.25 * math.sin(2.0 * w * i) + 0.15 * math.sin(3.0 * w * i) + 0.08 * math.sin(4.0 * w * i)
            edge = min(1.0, i / n_of(0.02)) * min(1.0, (n - 1 - i) / n_of(0.03))
            out[i] = v * edge
        mix(sig, soft_clip(lowpass(out, 2600.0, 1), 1.6), at, gain)

    for k in range(3):
        at = 0.06 + k * 0.76
        horn(0.32, 880.0, 587.33, at, 0.65)
    # Low storm rumble under the horn, like wind against the ears.
    rumble = lowpass(noise(n_of(seconds), rng), 130.0, 3)
    for i in range(len(rumble)):
        rumble[i] *= 0.55 + 0.15 * math.sin(TAU * 0.7 * i / SR)
    for i in range(len(rumble)):
        sig[i] += rumble[i] * 1.4
    # High wind hiss that swells.
    wind = svf_sweep(noise(n_of(seconds), rng), lambda u: 900.0 + 500.0 * math.sin(math.pi * u), 0.7, "bp")
    wind_env = env_bump(seconds, seconds * 0.5, 0.8)
    for i in range(len(wind)):
        sig[i] += wind[i] * 0.12 * wind_env[i]
    return normalize(fade_edges(sig, 8.0, 60.0), 0.88)


def menu_theme_snd(rng):
    # 12 s loop at 80 BPM: 16 beats of 0.75 s. Chord pads (Am, F, C, G), bass pulse,
    # an eighth-note arpeggio and soft kick/hat. The tail is wrapped into the head so
    # the file loops without a seam.
    loop_s = 12.0
    beat = 0.75
    total = loop_s + 1.0
    mixbuf = silence(total)
    chords = [
        (0.0, 3.0, 55.00, [220.00, 261.63, 329.63]),     # Am
        (3.0, 3.0, 43.65, [174.61, 220.00, 261.63]),     # F
        (6.0, 3.0, 65.41, [196.00, 261.63, 329.63]),     # C
        (9.0, 3.0, 49.00, [196.00, 246.94, 293.66]),     # G
    ]
    for start, dur, root, notes in chords:
        # Pad: detuned saws, slow swell, low-passed.
        for f in notes:
            for det, g in ((-0.7, 0.14), (0.8, 0.14)):
                p = saw(dur + 0.5, f, det)
                p = lowpass(p, 1100.0, 2)
                env = env_bump(dur + 0.5, (dur + 0.5) * 0.45, 0.8)
                mix(mixbuf, [x * e * g for x, e in zip(p, env)], start, 1.0)
        # Bass: one pulse per beat with a soft attack.
        for b in range(4):
            n = n_of(beat)
            pulse = [0.0] * n
            w = TAU * root / SR
            for i in range(n):
                t = i / SR
                e = min(1.0, t / 0.02) * math.exp(-t / 0.28)
                pulse[i] = (0.8 * math.sin(w * i) + 0.3 * math.sin(2 * w * i)) * e
            mix(mixbuf, pulse, start + b * beat, 0.42)
    # Arpeggio: eighth-note pluck following the chord tones, one octave up.
    arp_notes = [
        0, 2, 1, 2, 0, 2, 1, 2,       # Am
        0, 2, 1, 0, 0, 2, 1, 2,       # F
        0, 1, 2, 1, 0, 1, 2, 1,       # C
        0, 1, 2, 1, 0, 2, 1, 0,       # G
    ]
    for k, idx in enumerate(arp_notes):
        t = k * beat * 0.5
        ci = int(t // 3.0)
        if ci > 3:
            break
        f = chords[ci][3][idx % 3] * 2.0
        pluck = partials(0.5, [(f, 0.5, 0.09), (f * 2.0, 0.18, 0.05), (f * 3.0, 0.07, 0.03)], attack=0.004)
        mix(mixbuf, pluck, t, 0.22 if (k % 2 == 0) else 0.15)
    # Drums: soft kick on beats 1 and 3, quiet hats on the off-beats.
    for bar in range(4):
        base = bar * 3.0
        for b in (0.0, 1.5):
            kick = tone(0.22, lambda t: 95.0 * math.exp(-t / 0.03) + 42.0, env_exp(0.22, 0.07))
            mix(mixbuf, kick, base + b, 0.5)
        for k in range(6):
            hat = highpass(noise(n_of(0.05), rng), 6500.0)
            hat = [x * e for x, e in zip(hat, env_exp(0.05, 0.012))]
            mix(mixbuf, hat, base + k * 0.5 + 0.25, 0.12 if k % 2 else 0.07)
    # Soft global low-pass and drive for warmth.
    mixbuf = lowpass(mixbuf, 6500.0, 1)
    # Wrap the 1 s tail into the head: seamless loop of exactly loop_s seconds.
    n_loop = n_of(loop_s)
    out = mixbuf[:n_loop]
    tail = mixbuf[n_loop:n_loop + n_of(1.0)]
    for i, x in enumerate(tail):
        out[i] += x
    return normalize(fade_edges(out, 3.0, 3.0), 0.68)


# ── Manifest and writing ───────────────────────────────────────────────────────

# id, builder, bus, base volume, loop, description
CUES = [
    ("shot_rifle", shot_rifle, "sfx", 0.95, False, "Rifle and machine gun shot"),
    ("shot_smg", shot_smg, "sfx", 0.9, False, "Submachine gun shot"),
    ("shot_sniper", shot_sniper, "sfx", 1.0, False, "Sniper rifle shot with echo"),
    ("shot_shotgun", shot_shotgun, "sfx", 1.0, False, "Shotgun blast"),
    ("shot_pistol", shot_pistol, "sfx", 0.85, False, "Pistol shot"),
    ("reload", reload_snd, "sfx", 0.8, False, "Magazine out, in, bolt home"),
    ("bolt", bolt_snd, "sfx", 0.7, False, "Bolt and weapon draw click"),
    ("empty_click", empty_click_snd, "sfx", 0.75, False, "Dry trigger click"),
    ("knife_swing", knife_swing_snd, "sfx", 0.8, False, "Blade swing whoosh"),
    ("hitmarker", hitmarker_snd, "sfx", 0.75, False, "Hit confirmation tick"),
    ("headshot", headshot_snd, "sfx", 0.8, False, "Headshot ping"),
    ("step_concrete", step_concrete_snd, "sfx", 0.5, False, "Footstep on concrete or rock"),
    ("step_dirt", step_dirt_snd, "sfx", 0.5, False, "Footstep on soil, grass or sand"),
    ("step_metal", step_metal_snd, "sfx", 0.55, False, "Footstep or ladder rung on metal"),
    ("jump", jump_snd, "sfx", 0.45, False, "Jump push-off"),
    ("land", land_snd, "sfx", 0.75, False, "Landing thud"),
    ("hurt", hurt_snd, "sfx", 0.8, False, "Taking a hit (body thud)"),
    ("death", death_snd, "sfx", 0.85, False, "Death slump"),
    ("ui_click", ui_click_snd, "ui", 0.7, False, "Menu click"),
    ("ui_hover", ui_hover_snd, "ui", 0.45, False, "Menu hover tick"),
    ("ui_back", ui_back_snd, "ui", 0.65, False, "Menu back"),
    ("match_start", match_start_snd, "ui", 0.85, False, "Match start sting"),
    ("round_start", round_start_snd, "ui", 0.8, False, "Round start sting"),
    ("round_end", round_end_snd, "ui", 0.8, False, "Round end call"),
    ("storm_warning", storm_warning_snd, "ambience", 0.85, False, "Battle Royale storm klaxon"),
    ("menu_theme", menu_theme_snd, "music", 0.8, True, "Short lobby theme (loops)"),
]

# Sound pass cues (weapon and step variations, the LMG, grass, event cues, the ambience bed) live
# in tools/audio_extra.py so the 26 cues above stay byte-for-byte the same. It borrows the DSP
# helpers above through extra_cues(globals()).
import audio_extra  # noqa: E402
CUES += audio_extra.extra_cues(globals())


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


def verify_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getnchannels() == 1, path
        assert w.getsampwidth() == 2, path
        assert w.getframerate() == SR, path
        frames = w.readframes(w.getnframes())
        assert len(frames) == w.getnframes() * 2 and 0 < w.getnframes() <= SR * 14, path
        peak = 0
        for (v,) in struct.iter_unpack("<h", frames):
            peak = max(peak, abs(v))
        assert peak > 2000, (path, peak)   # not silence
        return w.getnframes() / SR, peak


def main():
    here = Path(__file__).resolve().parent
    out_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else (here.parent / "audio")
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(0x0F20B0AE)   # fixed seed: the same WAVs every run
    manifest = {"format": 1, "rate": SR, "channels": 1, "bits": 16, "generator": "tools/gen_audio.py", "cues": []}
    total_bytes = 0
    for cue_id, builder, bus, volume, loop, about in CUES:
        samples = builder(rng)
        name = cue_id + ".wav"
        path = out_dir / name
        write_wav(path, samples)
        seconds, peak = verify_wav(path)
        total_bytes += path.stat().st_size
        manifest["cues"].append({
            "id": cue_id, "file": name, "bus": bus, "volume": volume, "loop": loop,
            "seconds": round(seconds, 3), "about": about,
        })
        print(f"  {name:22s} {seconds:5.2f} s  {path.stat().st_size // 1024:4d} KiB  peak {peak}")
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(CUES)} cues, {total_bytes / 1024:.0f} KiB total, manifest {out_dir / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
