#!/usr/bin/env python3
"""Frontborne sound-pass cues: weapon/step variations, event cues and the ambience bed.

Imported by tools/gen_audio.py, which supplies its DSP helpers (noise, filters, envelopes, the
gunshot builder, ...) through extra_cues(globals()). Standard library only, fixed seed, no
recorded or copyrighted audio: everything is synthesised here.
"""
import math

TAU = math.tau
SR = 22050


# Vibration/frequency/decay picks for the three takes of each shot and step (0 = base tuning).
def _var(v, a, b, c):
    return (a, b, c)[v % 3]


def seamless_loop(sig, loop_s, fade_s=0.4):
    """Fold a held-over tail back into the head so the clip loops without a seam.

    sig holds at least loop_s + fade_s. The first `fade` samples blend from the continuation
    just past the loop point (sig[N+i]) into the original head (sig[i]): the last sample runs
    straight into the first.
    """
    n = n_of(loop_s)
    f = min(n_of(fade_s), n, max(0, len(sig) - n))
    out = list(sig[:n])
    for i in range(f):
        a = i / f
        out[i] = sig[i] * a + sig[n + i] * (1.0 - a)
    return out


# ── Weapon shots: per-class variations and the light machine gun ───────────────

def shot_rifle_v(rng, v):
    fs, ts = _var(v, 1.0, 1.042, 0.966), _var(v, 1.0, 0.90, 1.12)
    s = gunshot(0.55, rng, sweep=(190 * fs, 62 * fs), body_tau=0.06 * ts, crack_hz=2100 * fs, crack_tau=0.035 * ts,
                crack_amp=0.85 * _var(v, 1.0, 0.92, 1.08), sub_hz=52 * fs, sub_tau=0.11 * ts, tail_tau=0.17 * ts,
                tail_amp=0.22 * _var(v, 1.0, 0.85, 1.2), drive=_var(v, 1.9, 2.0, 1.8))
    mix(s, click(rng, 1500.0 * fs, 0.012 * ts, 2200.0 * fs, 0.08), 0.045 * _var(v, 1.0, 0.95, 1.06), 0.22 * _var(v, 1.0, 0.85, 1.15))
    return normalize(fade_edges(s, 0.5, 25.0), 0.96)


def shot_smg_v(rng, v):
    fs, ts = _var(v, 1.0, 1.05, 0.955), _var(v, 1.0, 0.9, 1.1)
    s = gunshot(0.30, rng, sweep=(250 * fs, 95 * fs), body_tau=0.032 * ts, crack_hz=3100 * fs, crack_tau=0.018 * ts,
                crack_amp=0.8 * _var(v, 1.0, 0.9, 1.08), sub_hz=75 * fs, sub_tau=0.05 * ts, tail_tau=0.075 * ts,
                tail_amp=0.14 * _var(v, 1.0, 0.85, 1.15), drive=_var(v, 1.6, 1.7, 1.55))
    mix(s, click(rng, 2400.0 * fs, 0.006 * ts, 3200.0 * fs, 0.05), 0.022, 0.16 * _var(v, 1.0, 0.85, 1.15))
    return normalize(fade_edges(s, 0.5, 18.0), 0.94)


def shot_sniper_v(rng, v):
    fs, ts = _var(v, 1.0, 1.03, 0.972), _var(v, 1.0, 0.92, 1.1)
    s = gunshot(0.95, rng, sweep=(155 * fs, 44 * fs), body_tau=0.085 * ts, crack_hz=1700 * fs, crack_tau=0.055 * ts,
                crack_amp=1.15 * _var(v, 1.0, 0.93, 1.06), sub_hz=41 * fs, sub_tau=0.17 * ts, tail_tau=0.33 * ts,
                tail_amp=0.34 * _var(v, 1.0, 0.88, 1.12), drive=_var(v, 2.2, 2.3, 2.1), transient=1.25)
    echo = lowpass(s, 1400.0 * fs, 2)
    mix(s, echo, 0.095 * _var(v, 1.0, 0.96, 1.05), 0.24 * _var(v, 1.0, 0.85, 1.15))
    mix(s, echo, 0.21 * _var(v, 1.0, 1.04, 0.96), 0.12)
    return normalize(fade_edges(s, 0.5, 45.0), 0.97)


def shot_shotgun_v(rng, v):
    fs, ts = _var(v, 1.0, 1.035, 0.97), _var(v, 1.0, 0.92, 1.1)
    s = gunshot(0.72, rng, sweep=(120 * fs, 40 * fs), body_tau=0.095 * ts, crack_hz=900 * fs, crack_tau=0.06 * ts,
                crack_amp=0.95 * _var(v, 1.0, 0.9, 1.08), sub_hz=38 * fs, sub_tau=0.16 * ts, tail_tau=0.22 * ts,
                tail_amp=0.30 * _var(v, 1.0, 0.86, 1.14), drive=_var(v, 2.0, 2.1, 1.9))
    hiss = svf(noise(n_of(0.25), rng), 2400.0 * fs, 0.7, "bp")
    hiss = [x * e for x, e in zip(hiss, env_exp(0.25, 0.055 * ts))]
    mix(s, hiss, 0.004, 0.45 * _var(v, 1.0, 0.9, 1.1))
    return normalize(fade_edges(s, 0.5, 35.0), 0.96)


def shot_pistol_v(rng, v):
    fs, ts = _var(v, 1.0, 1.045, 0.96), _var(v, 1.0, 0.9, 1.1)
    s = gunshot(0.38, rng, sweep=(220 * fs, 85 * fs), body_tau=0.038 * ts, crack_hz=2700 * fs, crack_tau=0.022 * ts,
                crack_amp=0.75 * _var(v, 1.0, 0.9, 1.08), sub_hz=70 * fs, sub_tau=0.06 * ts, tail_tau=0.10 * ts,
                tail_amp=0.16 * _var(v, 1.0, 0.86, 1.14), drive=_var(v, 1.6, 1.7, 1.55))
    mix(s, click(rng, 1900.0 * fs, 0.009 * ts, 2600.0 * fs, 0.06), 0.05 * _var(v, 1.0, 0.95, 1.06), 0.2 * _var(v, 1.0, 0.85, 1.15))
    return normalize(fade_edges(s, 0.5, 20.0), 0.94)


def shot_lmg(rng, v):
    # Light machine gun: heavier body thump than the rifle, a deeper sub, a longer low tail and a
    # two-part belt/bolt clack riding the report.
    fs, ts = _var(v, 1.0, 1.035, 0.97), _var(v, 1.0, 0.92, 1.1)
    s = gunshot(0.64, rng, sweep=(150 * fs, 50 * fs), body_tau=0.078 * ts, crack_hz=1500 * fs, crack_tau=0.042 * ts,
                crack_amp=0.82 * _var(v, 1.0, 0.92, 1.07), sub_hz=45 * fs, sub_tau=0.145 * ts, tail_tau=0.25 * ts,
                tail_amp=0.30 * _var(v, 1.0, 0.86, 1.15), drive=_var(v, 2.15, 2.25, 2.05), transient=1.1)
    mix(s, click(rng, 1150.0 * fs, 0.016 * ts, 1900.0 * fs, 0.09), 0.055, 0.30 * _var(v, 1.0, 0.88, 1.12))
    mix(s, click(rng, 1900.0 * fs, 0.010 * ts, 2500.0 * fs, 0.07), 0.095 * _var(v, 1.0, 0.96, 1.05), 0.18)
    return normalize(fade_edges(s, 0.5, 32.0), 0.97)


# ── Footsteps: per-surface variations and grass ─────────────────────────────────

def step_concrete_v(rng, v):
    fs, ts = _var(v, 1.0, 1.06, 0.95), _var(v, 1.0, 0.9, 1.1)
    sig = silence(0.17)
    tick = svf(noise(n_of(0.10), rng), 1500.0 * fs, 1.6, "bp")
    tick = [x * e for x, e in zip(tick, env_exp(0.10, 0.011 * ts))]
    mix(sig, tick, 0.004, 0.9 * _var(v, 1.0, 0.88, 1.1))
    thud = tone(0.12, lambda t: (120.0 - 50.0 * t / 0.12) * fs, env_exp(0.12, 0.022 * ts))
    mix(sig, thud, 0.0, 0.65)
    grit = lowpass(noise(n_of(0.09), rng), 4200.0 * fs)
    grit = [x * e for x, e in zip(grit, env_exp(0.09, 0.02))]
    mix(sig, grit, 0.03, 0.3 * _var(v, 1.0, 1.15, 0.85))
    return normalize(fade_edges(sig, 1.0, 15.0), 0.72)


def step_dirt_v(rng, v):
    fs = _var(v, 1.0, 1.07, 0.94)
    sig = silence(0.22)
    scuff = lowpass(noise(n_of(0.2), rng), 850.0 * fs, 2)
    scuff = [x * e for x, e in zip(scuff, env_bump(0.2, _var(v, 0.06, 0.052, 0.07), 1.5))]
    thud = tone(0.14, lambda t: (88.0 - 30.0 * t / 0.14) * fs, env_exp(0.14, 0.035))
    mix(sig, thud, 0.0, 0.6)
    mix(sig, scuff, 0.01, 1.0 * _var(v, 1.0, 0.9, 1.1))
    grain = highpass(noise(n_of(0.16), rng), 1800.0 * fs)
    grain = [x * e for x, e in zip(grain, env_bump(0.16, _var(v, 0.05, 0.062, 0.042), 2.0))]
    mix(sig, grain, 0.02, 0.22 * _var(v, 1.0, 1.15, 0.85))
    return normalize(fade_edges(sig, 2.0, 20.0), 0.64)


def step_metal_v(rng, v):
    fs, ts = _var(v, 1.0, 1.045, 0.958), _var(v, 1.0, 0.9, 1.1)
    sig = silence(0.32)
    ring = partials(0.30, [(740.0 * fs, 0.5, 0.075 * ts), (1120.0 * fs, 0.38, 0.06 * ts), (1630.0 * fs, 0.26, 0.05 * ts),
                           (2210.0 * fs, 0.16, 0.04 * ts), (2920.0 * fs, 0.09, 0.03 * ts)], attack=0.001)
    thud = tone(0.12, lambda t: (125.0 - 45.0 * t / 0.12) * fs, env_exp(0.12, 0.022))
    hit = lowpass(highpass(noise(n_of(0.05), rng), 2000.0 * fs), 6000.0)
    hit = [x * e for x, e in zip(hit, env_exp(0.05, 0.005 * ts))]
    mix(sig, ring, 0.0, 0.85 * _var(v, 1.0, 0.86, 1.12))
    mix(sig, thud, 0.0, 0.6)
    mix(sig, hit, 0.0, 0.5 * _var(v, 1.0, 0.85, 1.15))
    return normalize(fade_edges(sig, 1.0, 25.0), 0.72)


def step_grass_v(rng, v):
    # Grass: a light leafy rustle over a very soft ground thud, brighter and quieter than dirt.
    fs = _var(v, 1.0, 1.08, 0.93)
    sig = silence(0.20)
    rustle = svf(noise(n_of(0.19), rng), 2700.0 * fs, 0.9, "bp")
    rustle = [x * e for x, e in zip(rustle, env_bump(0.19, _var(v, 0.055, 0.046, 0.066), 1.3))]
    mix(sig, rustle, 0.008, 1.0)
    thud = tone(0.11, lambda t: (78.0 - 26.0 * t / 0.11) * fs, env_exp(0.11, 0.03))
    mix(sig, thud, 0.0, 0.45)
    crisp = highpass(noise(n_of(0.14), rng), 4200.0 * fs)
    crisp = [x * e for x, e in zip(crisp, env_bump(0.14, _var(v, 0.04, 0.05, 0.034), 2.2))]
    mix(sig, crisp, 0.015, 0.2 * _var(v, 1.0, 1.15, 0.85))
    return normalize(fade_edges(sig, 2.0, 20.0), 0.56)


# ── Match events, scorestreaks, revive, pickup, radio ──────────────────────────

def purchase_confirm_snd(rng):
    # Bright rising three-note till chime with a coin shimmer: a buy went through.
    sig = silence(0.52)
    for at, f, g in ((0.0, 659.25, 0.45), (0.07, 987.77, 0.4), (0.14, 1318.51, 0.42)):
        n = partials(0.3, [(f, g, 0.11), (f * 2.0, g * 0.28, 0.06), (f * 3.0, g * 0.12, 0.035)], attack=0.003)
        mix(sig, n, at, 1.0)
    shim = partials(0.4, [(2637.0, 0.14, 0.12), (3520.0, 0.1, 0.09), (4186.0, 0.07, 0.07)], attack=0.001)
    mix(sig, shim, 0.15, 1.0)
    thud = tone(0.14, lambda t: 130.0 * math.exp(-t / 0.03) + 60.0, env_exp(0.14, 0.04))
    mix(sig, thud, 0.0, 0.42)
    return normalize(fade_edges(sig, 1.0, 45.0), 0.84)


def kill_confirm_snd(rng):
    # Kill confirmation: a tight low punch under a rising two-tone ping, brighter than the hit tick.
    sig = silence(0.27)
    thump = tone(0.22, lambda t: 95.0 * math.exp(-t / 0.045) + 46.0, env_exp(0.22, 0.055))
    mix(sig, thump, 0.0, 1.0)
    snap = highpass(noise(n_of(0.03), rng), 2400.0)
    snap = [x * e for x, e in zip(snap, env_exp(0.03, 0.003))]
    mix(sig, snap, 0.0, 0.45)
    mix(sig, partials(0.16, [(1320.0, 0.5, 0.035), (1980.0, 0.24, 0.022), (2640.0, 0.1, 0.014)], attack=0.001), 0.005, 1.0)
    mix(sig, partials(0.15, [(1760.0, 0.52, 0.05), (3520.0, 0.16, 0.025)], attack=0.001), 0.06, 1.0)
    return normalize(fade_edges(sig, 0.5, 25.0), 0.9)


def level_up_snd(rng):
    # Promotion fanfare: sub boom, a rising major chord swell, sparkle and a final high chime.
    sig = silence(1.85)
    mix(sig, tone(0.9, lambda t: 78.0 * math.exp(-t / 0.3) + 36.0, env_exp(0.9, 0.38)), 0.0, 0.9)
    for f, det, g in ((110.0, -0.4, 0.26), (164.81, 0.3, 0.2), (220.0, -0.3, 0.2), (277.18, 0.4, 0.18), (329.63, -0.2, 0.16)):
        p = saw(1.5, f, det)
        p = lowpass(p, 2400.0, 2)
        ramp = env_bump(1.5, 0.5, 0.9)
        mix(sig, [x * e * g for x, e in zip(p, ramp)], 0.06, 1.0)
    for at, f, g in ((0.6, 659.25, 0.34), (0.74, 830.61, 0.3), (0.88, 987.77, 0.3), (1.02, 1318.51, 0.34)):
        t = saw(0.7, f, rng.uniform(-0.3, 0.3))
        t = lowpass(t, 3200.0, 2)
        e = env_exp(0.7, 0.24, attack=0.008)
        mix(sig, [x * y * g for x, y in zip(t, e)], at * 0.5 + 0.45, 1.0)
    shim = partials(0.8, [(2637.0, 0.14, 0.22), (3520.0, 0.1, 0.16), (5274.0, 0.06, 0.1)], attack=0.002)
    mix(sig, shim, 0.98, 1.0)
    return normalize(fade_edges(soft_clip(sig, 1.2), 2.0, 60.0), 0.88)


def challenge_complete_snd(rng):
    # Challenge/quest done: a bright four-note bell chime with a soft shimmer tail.
    sig = silence(0.98)
    for at, f, g in ((0.0, 523.25, 0.42), (0.11, 659.25, 0.4), (0.22, 783.99, 0.4), (0.33, 1046.5, 0.46)):
        bell = partials(0.62, [(f, g, 0.16), (f * 2.0, g * 0.34, 0.09), (f * 3.01, g * 0.14, 0.05), (f * 4.2, g * 0.06, 0.03)], attack=0.002)
        mix(sig, bell, at, 1.0)
    tr = highpass(noise(n_of(0.02), rng), 3600.0)
    tr = [x * e for x, e in zip(tr, env_exp(0.02, 0.002))]
    mix(sig, tr, 0.0, 0.3)
    return normalize(fade_edges(sig, 1.0, 50.0), 0.84)


def streak_recon_snd(rng):
    # Recon Drone: a radio squelch and three quick rising telemetry chirps.
    sig = silence(0.72)
    sq = lowpass(highpass(noise(n_of(0.07), rng), 900.0), 3600.0)
    sq = [x * e for x, e in zip(sq, env_exp(0.07, 0.018))]
    mix(sig, sq, 0.0, 0.5)
    for k, f0 in enumerate((980.0, 1240.0, 1560.0)):
        f1 = f0 + 420.0
        ch = tone(0.11, lambda t, f0=f0, f1=f1: f0 + (f1 - f0) * min(1.0, t / 0.09), env_exp(0.11, 0.055, attack=0.004))
        mix(sig, ch, 0.08 + k * 0.14, 0.7)
        mix(sig, partials(0.08, [(f0 * 2.0, 0.12, 0.02)]), 0.08 + k * 0.14, 1.0)
    return normalize(fade_edges(sig, 2.0, 40.0), 0.76)


def streak_supply_snd(rng):
    # Supply Drop: a descending two-note call, soft cargo thud and low rumble.
    sig = silence(0.95)
    for at, f, g in ((0.0, 392.0, 0.42), (0.2, 293.66, 0.44)):
        t = saw(0.55, f, rng.uniform(-0.25, 0.25))
        t = lowpass(t, 1800.0, 2)
        e = env_exp(0.55, 0.2, attack=0.012)
        mix(sig, [x * y * g for x, y in zip(t, e)], at, 1.0)
    mix(sig, tone(0.3, lambda t: 90.0 * math.exp(-t / 0.05) + 42.0, env_exp(0.3, 0.075)), 0.22, 0.6)
    rumble = lowpass(noise(n_of(0.85), rng), 160.0, 3)
    rumble = [x * e for x, e in zip(rumble, env_bump(0.85, 0.35, 0.9))]
    mix(sig, rumble, 0.05, 0.5)
    return normalize(fade_edges(sig, 2.0, 45.0), 0.82)


def streak_airstrike_snd(rng):
    # Air Strike: urgent twin-tone alarm pulses over a falling jet whoosh.
    sig = silence(1.5)
    for k in range(3):
        at = 0.04 + k * 0.34
        for f, g in ((440.0, 0.42), (554.37, 0.34)):
            n = n_of(0.16)
            out = [0.0] * n
            w = TAU * f / SR
            for i in range(n):
                edge = min(1.0, i / n_of(0.012)) * min(1.0, (n - 1 - i) / n_of(0.02))
                out[i] = (0.6 * math.sin(w * i) + 0.28 * math.sin(2.0 * w * i) + 0.12 * math.sin(3.0 * w * i)) * edge
            mix(sig, soft_clip(lowpass(out, 2400.0, 1), 1.4), at, g)
    whoosh = svf_sweep(noise(n_of(1.35), rng), lambda u: 900.0 + 2600.0 * (1.0 - u) ** 1.6, 0.8, "bp")
    whoosh = [x * e for x, e in zip(whoosh, env_bump(1.35, 0.28, 1.1))]
    mix(sig, whoosh, 0.1, 0.6)
    rumble = lowpass(noise(n_of(1.3), rng), 140.0, 3)
    rumble = [x * e for x, e in zip(rumble, env_bump(1.3, 0.4, 0.9))]
    mix(sig, rumble, 0.12, 0.55)
    return normalize(fade_edges(sig, 4.0, 50.0), 0.88)


def streak_sentry_snd(rng):
    # Sentry Turret: a mechanical deploy clunk, servo whir and two ready beeps.
    sig = silence(0.86)
    mix(sig, tone(0.2, lambda t: 92.0 * math.exp(-t / 0.04) + 44.0, env_exp(0.2, 0.05)), 0.0, 0.85)
    mix(sig, click(rng, 1250.0, 0.014, 1800.0, 0.09), 0.0, 0.55)
    whir = svf_sweep(noise(n_of(0.34), rng), lambda u: 700.0 + 900.0 * min(1.0, u * 1.3), 2.2, "bp")
    whir = [x * e for x, e in zip(whir, env_bump(0.34, 0.16, 1.2))]
    mix(sig, whir, 0.08, 0.6)
    for at, f in ((0.48, 1480.0), (0.60, 1976.0)):
        mix(sig, partials(0.12, [(f, 0.36, 0.045), (f * 2.0, 0.12, 0.025)], attack=0.003), at, 1.0)
    return normalize(fade_edges(sig, 2.0, 35.0), 0.8)


def storm_closing_snd(rng):
    # Storm closing: two low pulsing horn blasts (D3 down to A2) over a wind swell -- deeper and
    # more urgent than the storm_warning klaxon.
    seconds = 1.45
    sig = silence(seconds)
    for at, f1, f2, length, g in ((0.04, 146.83, 110.0, 0.5, 0.8), (0.68, 146.83, 98.0, 0.62, 0.85)):
        n = n_of(length)
        out = [0.0] * n
        for i in range(n):
            t = i / SR
            f = f1 if t < length * 0.45 else f2
            w = TAU * f / SR
            v = 0.62 * math.sin(w * i) + 0.28 * math.sin(2.0 * w * i) + 0.14 * math.sin(3.0 * w * i) + 0.06 * math.sin(4.0 * w * i)
            edge = min(1.0, i / n_of(0.03)) * min(1.0, (n - 1 - i) / n_of(0.06))
            out[i] = v * edge
        mix(sig, soft_clip(lowpass(out, 1500.0, 1), 1.5), at, g)
    wind = svf_sweep(noise(n_of(seconds), rng), lambda u: 650.0 + 450.0 * math.sin(math.pi * u), 0.8, "bp")
    wind = [x * e for x, e in zip(wind, env_bump(seconds, seconds * 0.5, 0.8))]
    for i, x in enumerate(wind):
        sig[i] += x * 0.2
    return normalize(fade_edges(sig, 6.0, 60.0), 0.86)


def zone_damage_snd(rng):
    # Zone damage tick: a short electric zap and a low sub thump.
    sig = silence(0.19)
    zap = svf(noise(n_of(0.11), rng), 3300.0, 1.4, "bp")
    zap = [x * e for x, e in zip(zap, env_exp(0.11, 0.016))]
    mix(sig, zap, 0.0, 0.85)
    mix(sig, partials(0.09, [(2860.0, 0.2, 0.012), (4120.0, 0.1, 0.008)]), 0.0, 1.0)
    thump = tone(0.16, lambda t: 76.0 * math.exp(-t / 0.035) + 40.0, env_exp(0.16, 0.05))
    mix(sig, thump, 0.0, 0.85)
    return normalize(fade_edges(sig, 0.5, 25.0), 0.74)


def revive_progress_snd(rng):
    # Revive progress: a small soft rising tick (two partials), repeated while a revive is held.
    sig = silence(0.13)
    mix(sig, partials(0.11, [(660.0, 0.4, 0.03), (880.0, 0.3, 0.024), (1320.0, 0.12, 0.016)], attack=0.003), 0.0, 1.0)
    mix(sig, partials(0.09, [(660.0, 0.22, 0.03)], attack=0.003), 0.03, 1.0)
    tr = highpass(noise(n_of(0.012), rng), 3000.0)
    tr = [x * e for x, e in zip(tr, env_exp(0.012, 0.0015))]
    mix(sig, tr, 0.0, 0.16)
    return normalize(fade_edges(sig, 1.0, 20.0), 0.52)


def revive_done_snd(rng):
    # Revive done: a warm rising two-note chime (E5 to B5) with a soft pad swell.
    sig = silence(0.68)
    for at, f, g in ((0.0, 659.25, 0.4), (0.13, 987.77, 0.44)):
        mix(sig, partials(0.45, [(f, g, 0.13), (f * 2.0, g * 0.24, 0.07), (f * 1.5, g * 0.14, 0.09)], attack=0.004), at, 1.0)
    pad = lowpass(noise(n_of(0.55), rng), 700.0, 2)
    pad = [x * e for x, e in zip(pad, env_bump(0.55, 0.2, 1.1))]
    mix(sig, pad, 0.0, 0.22)
    mix(sig, tone(0.3, lambda t: 110.0 * math.exp(-t / 0.06) + 55.0, env_exp(0.3, 0.08)), 0.0, 0.35)
    return normalize(fade_edges(sig, 2.0, 40.0), 0.82)


def pickup_item_snd(rng):
    # Pickup: cloth rustle, gear click and a short low thunk of the item coming up.
    sig = silence(0.23)
    cloth = svf(noise(n_of(0.16), rng), 900.0, 1.0, "bp")
    cloth = [x * e for x, e in zip(cloth, env_bump(0.16, 0.05, 1.3))]
    mix(sig, cloth, 0.0, 0.7)
    mix(sig, tone(0.14, lambda t: 118.0 * math.exp(-t / 0.03) + 58.0, env_exp(0.14, 0.04)), 0.03, 0.8)
    mix(sig, click(rng, 1650.0, 0.009, 2300.0, 0.06), 0.05, 0.42)
    return normalize(fade_edges(sig, 1.5, 22.0), 0.7)


def radio_beep_snd(rng):
    # Radio intro: a tiny squelch click and a short 1.5 kHz beep before a line.
    sig = silence(0.13)
    sq = lowpass(highpass(noise(n_of(0.045), rng), 1200.0), 4200.0)
    sq = [x * e for x, e in zip(sq, env_exp(0.045, 0.011))]
    mix(sig, sq, 0.0, 0.5)
    beep = partials(0.09, [(1500.0, 0.42, 0.045), (3000.0, 0.1, 0.022)], attack=0.003)
    mix(sig, beep, 0.018, 1.0)
    return normalize(fade_edges(sig, 0.8, 15.0), 0.56)


def ambience_valley_snd(rng):
    # Match ambience bed: 8 s seamless loop of open-valley wind over a distant industrial hum.
    # The extra half second feeds seamless_loop so the head crossfades from the continuation
    # past the loop point: the wind runs on with no click at the seam.
    loop_s, tail_s = 8.0, 0.5
    total = loop_s + tail_s
    n = n_of(total)
    # Wind body: low filtered noise with slow gusting.
    body = lowpass(noise(n, rng), 380.0, 2)
    # Wind whistle: a band-passed layer whose centre drifts slowly.
    whistle = svf_sweep(noise(n, rng), lambda u: 620.0 + 260.0 * math.sin(TAU * u * 1.0) + 120.0 * math.sin(TAU * u * 2.0 + 0.7), 0.9, "bp")
    sig = [0.0] * n
    for i in range(n):
        t = i / SR
        gust = 0.55 + 0.22 * math.sin(TAU * 0.125 * t + 0.4) + 0.13 * math.sin(TAU * 0.25 * t + 1.3) + 0.07 * math.sin(TAU * 0.5 * t)
        sig[i] = body[i] * 1.25 * gust + whistle[i] * 0.55 * (0.5 + 0.5 * gust)
    # Distant industrial hum: low partials with slow beating, far away and dull.
    hum = partials(total, [(55.0, 0.2, 60.0), (82.5, 0.1, 60.0), (110.0, 0.08, 60.0), (164.81, 0.035, 60.0)], attack=0.5)
    beat = [0.5 + 0.5 * math.sin(TAU * 0.375 * i / SR) for i in range(n)]
    for i in range(n):
        sig[i] += hum[i] * (0.55 + 0.45 * beat[i])
    # A very distant metallic groan drifting in and out (kept quiet, low-passed).
    groan = partials(2.4, [(185.0, 0.13, 1.1), (277.0, 0.08, 0.8), (392.0, 0.05, 0.6)], attack=0.7)
    groan = lowpass(groan, 520.0, 1)
    mix(sig, groan, 2.6, 0.5)
    mix(sig, groan, 6.1, 0.35)
    sig = lowpass(sig, 2600.0, 1)
    sig = normalize(sig, 0.55)
    return seamless_loop(sig, loop_s, tail_s)


def frag_explode_snd(rng):
    # Frag grenade blast: a hard low thump and crack over a short rumble tail (no archive needed).
    s = gunshot(0.95, rng, sweep=(105.0, 34.0), body_tau=0.12, crack_hz=780.0, crack_tau=0.07, crack_amp=0.9,
                sub_hz=34.0, sub_tau=0.22, tail_tau=0.32, tail_amp=0.36, drive=2.2, transient=1.2)
    rumble = lowpass(noise(n_of(1.1), rng), 160.0, 2)
    rumble = [x * e for x, e in zip(rumble, env_exp(1.1, 0.32))]
    mix(s, rumble, 0.015, 0.55)
    return normalize(fade_edges(s, 1.0, 45.0), 0.98)


def shot_viper_snd(rng):
    # VIPER V9: tight, dry, fast SMG crack.
    s = gunshot(0.26, rng, sweep=(270.0, 110.0), body_tau=0.028, crack_hz=3400.0, crack_tau=0.015,
                crack_amp=0.82, sub_hz=85.0, sub_tau=0.045, tail_tau=0.06, tail_amp=0.12, drive=1.6)
    mix(s, click(rng, 2500.0, 0.006, 3400.0, 0.05), 0.02, 0.15)
    return normalize(fade_edges(s, 0.5, 16.0), 0.92)


def shot_breacher_snd(rng):
    # BREACHER 12: heavy pump shotgun boom with a short mechanical clack.
    s = gunshot(0.80, rng, sweep=(105.0, 36.0), body_tau=0.11, crack_hz=780.0, crack_tau=0.065,
                crack_amp=1.0, sub_hz=34.0, sub_tau=0.18, tail_tau=0.26, tail_amp=0.34, drive=2.2)
    mix(s, click(rng, 900.0, 0.04, 500.0, 0.07), 0.05, 0.55)
    return normalize(fade_edges(s, 0.5, 30.0), 0.98)


def shot_longshot_snd(rng):
    # LONGSHOT X7: deep bolt sniper report with a long valley tail.
    s = gunshot(1.05, rng, sweep=(135.0, 38.0), body_tau=0.10, crack_hz=1450.0, crack_tau=0.065,
                crack_amp=1.25, sub_hz=36.0, sub_tau=0.21, tail_tau=0.40, tail_amp=0.40, drive=2.35)
    mix(s, click(rng, 1200.0, 0.02, 800.0, 0.08), 0.05, 0.9)
    return normalize(fade_edges(s, 0.5, 40.0), 0.97)


def shot_bulwark_snd(rng):
    # BULWARK MG: hard, punchy box-fed machine gun thump.
    s = gunshot(0.68, rng, sweep=(142.0, 46.0), body_tau=0.085, crack_hz=1350.0, crack_tau=0.048,
                crack_amp=0.88, sub_hz=42.0, sub_tau=0.16, tail_tau=0.28, tail_amp=0.34, drive=2.25)
    mix(s, click(rng, 1100.0, 0.018, 700.0, 0.09), 0.04, 0.8)
    return normalize(fade_edges(s, 0.5, 28.0), 0.98)


def shot_pocket_snd(rng):
    # POCKET-9: bright, snappy pistol crack with a light slide tick.
    s = gunshot(0.32, rng, sweep=(240.0, 95.0), body_tau=0.032, crack_hz=3000.0, crack_tau=0.018,
                crack_amp=0.72, sub_hz=78.0, sub_tau=0.05, tail_tau=0.08, tail_amp=0.12, drive=1.55)
    mix(s, click(rng, 2800.0, 0.008, 3600.0, 0.04), 0.02, 0.14)
    return normalize(fade_edges(s, 0.5, 18.0), 0.90)


def shot_kestrel_snd(rng):
    # KESTREL BP-5: balanced bullpup rifle, mid crack with a short stock thump.
    s = gunshot(0.50, rng, sweep=(205.0, 70.0), body_tau=0.052, crack_hz=2250.0, crack_tau=0.03,
                crack_amp=0.90, sub_hz=58.0, sub_tau=0.09, tail_tau=0.15, tail_amp=0.20, drive=1.85)
    mix(s, click(rng, 1600.0, 0.014, 2300.0, 0.08), 0.04, 0.35)
    return normalize(fade_edges(s, 0.5, 22.0), 0.95)



def smoke_pop_snd(rng):
    # Smoke grenade canister pop: a dull metallic thud and a short burst of gas.
    secs = 0.55
    n = n_of(secs)
    thud = [x * e for x, e in zip(lowpass(noise(n, rng), 320.0, 1), env_exp(secs, 0.05))]
    crack = [x * e for x, e in zip(highpass(noise(n, rng), 900.0, 1), env_exp(secs, 0.035))]
    gas = [x * e for x, e in zip(highpass(noise(n, rng), 2400.0, 1), env_exp(secs, 0.16))]
    s = [0.9 * a + 0.5 * b + 0.35 * c for a, b, c in zip(thud, crack, gas)]
    return normalize(fade_edges(s, 1.5, 30.0), 0.9)


def smoke_hiss_snd(rng):
    # Smoke cloud billowing out: a soft band-passed hiss fading over 2.5 s.
    secs = 2.5
    body = lowpass(highpass(noise(n_of(secs), rng), 700.0, 1), 4200.0, 1)
    env = env_exp(secs, 0.9, attack=0.08)
    s = [x * e * 0.65 for x, e in zip(body, env)]
    return normalize(fade_edges(s, 8.0, 160.0), 0.62)


def flash_bang_snd(rng):
    # Flashbang detonation: a hard bright crack over a short low thump.
    s = gunshot(0.8, rng, sweep=(150.0, 45.0), body_tau=0.07, crack_hz=1600.0, crack_tau=0.05, crack_amp=1.0,
                sub_hz=40.0, sub_tau=0.16, tail_tau=0.22, tail_amp=0.28, drive=2.0, transient=1.4)
    return normalize(fade_edges(s, 0.8, 40.0), 0.95)


def flash_ring_snd(rng):
    # Blinded: a high tinnitus ring that settles over 1.6 s.
    secs = 1.6
    ring = partials(secs, [(3150.0, 1.0, 0.9), (4720.0, 0.35, 0.5), (6300.0, 0.15, 0.35)], attack=0.01)
    hiss = [x * e * 0.25 for x, e in zip(lowpass(noise(n_of(secs), rng), 6000.0, 1), env_exp(secs, 0.5))]
    s = [a * 0.5 + b for a, b in zip(ring, hiss)]
    return normalize(fade_edges(s, 2.0, 220.0), 0.55)


def extra_cues(g):
    """Bind gen_audio.py's DSP helpers and return the sound-pass cue rows."""
    globals().update(g)
    out = []
    for cls, base, vol in (("rifle", shot_rifle_v, 0.95), ("smg", shot_smg_v, 0.9), ("sniper", shot_sniper_v, 1.0),
                           ("shotgun", shot_shotgun_v, 1.0), ("pistol", shot_pistol_v, 0.85)):
        for v in (1, 2):
            out.append((f"shot_{cls}{v + 1}", (lambda r, f=base, k=v: f(r, k)), "sfx", vol, False, f"{cls.capitalize()} shot, variation {v + 1}"))
    for v in (0, 1, 2):
        name = "shot_lmg" + ("" if v == 0 else str(v + 1))
        out.append((name, (lambda r, k=v: shot_lmg(r, k)), "sfx", 0.98, False, "Light machine gun shot" + ("" if v == 0 else f", variation {v + 1}")))
    for cid, base, vol, about in (("shot_viper", shot_viper_snd, 0.9, "VIPER V9 SMG shot"),
                                  ("shot_breacher", shot_breacher_snd, 1.0, "BREACHER 12 shotgun shot"),
                                  ("shot_longshot", shot_longshot_snd, 1.0, "LONGSHOT X7 sniper shot"),
                                  ("shot_bulwark", shot_bulwark_snd, 0.98, "BULWARK MG machine gun shot"),
                                  ("shot_pocket", shot_pocket_snd, 0.85, "POCKET-9 pistol shot"),
                                  ("shot_kestrel", shot_kestrel_snd, 0.95, "KESTREL BP-5 rifle shot")):
        out.append((cid, (lambda r, f=base: f(r)), "sfx", vol, False, about))
    for surf, base, vol in (("concrete", step_concrete_v, 0.5), ("dirt", step_dirt_v, 0.5), ("metal", step_metal_v, 0.55)):
        for v in (1, 2):
            out.append((f"step_{surf}{v + 1}", (lambda r, f=base, k=v: f(r, k)), "sfx", vol, False, f"Footstep on {surf}, variation {v + 1}"))
    for v in (0, 1, 2):
        name = "step_grass" + ("" if v == 0 else str(v + 1))
        out.append((name, (lambda r, k=v: step_grass_v(r, k)), "sfx", 0.46, False, "Footstep on grass" + ("" if v == 0 else f", variation {v + 1}")))
    out += [
        ("storm_closing", storm_closing_snd, "ambience", 0.82, False, "Battle Royale storm closing warning"),
        ("zone_damage", zone_damage_snd, "sfx", 0.72, False, "Storm zone damage tick"),
        ("purchase_confirm", purchase_confirm_snd, "ui", 0.82, False, "Purchase confirmed chime"),
        ("kill_confirm", kill_confirm_snd, "sfx", 0.88, False, "Kill confirmed punch and ping"),
        ("level_up", level_up_snd, "ui", 0.88, False, "Level up fanfare"),
        ("challenge_complete", challenge_complete_snd, "ui", 0.84, False, "Challenge or quest complete chime"),
        ("streak_recon", streak_recon_snd, "ui", 0.78, False, "Recon Drone call-in chirps"),
        ("streak_supply", streak_supply_snd, "ui", 0.82, False, "Supply Drop call-in call"),
        ("streak_airstrike", streak_airstrike_snd, "ambience", 0.88, False, "Air Strike call-in alarm"),
        ("streak_sentry", streak_sentry_snd, "sfx", 0.8, False, "Sentry Turret deploy"),
        ("revive_progress", revive_progress_snd, "sfx", 0.52, False, "Revive in progress tick"),
        ("revive_done", revive_done_snd, "sfx", 0.82, False, "Revive complete chime"),
        ("pickup_item", pickup_item_snd, "sfx", 0.7, False, "Item or weapon picked up"),
        ("radio_beep", radio_beep_snd, "sfx", 0.56, False, "Radio line intro beep"),
        ("frag_explode", frag_explode_snd, "sfx", 1.0, False, "Frag grenade explosion"),
        ("smoke_pop", smoke_pop_snd, "sfx", 0.9, False, "Smoke grenade canister pop"),
        ("smoke_hiss", smoke_hiss_snd, "sfx", 0.62, False, "Smoke cloud hiss"),
        ("flash_bang", flash_bang_snd, "sfx", 0.95, False, "Flashbang detonation"),
        ("flash_ring", flash_ring_snd, "sfx", 0.55, False, "Flashbang blinding ring"),
        ("ambience_valley", ambience_valley_snd, "ambience", 0.32, True, "Wind and distant industrial hum (loops)"),
    ]
    return out
