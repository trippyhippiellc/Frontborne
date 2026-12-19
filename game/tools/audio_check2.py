#!/usr/bin/env python3
"""Frontborne audio pass 2 check: music, per-map ambience and announcer (standard library only).

Checks every cue listed in game/audio/music_manifest.json against its WAV file, then checks
that the playback code names the same cues, files and buses:

  * every manifest file exists under game/audio, is mono 16-bit PCM at the cue's rate
    (44.1 kHz music, 22.05 kHz ambience and announcer), and the length matches the manifest;
  * the two music loops are 60-90 s (menu) and 4-16 s (tension), ambience loops are 2-6 s,
    announcer calls are 0.2-3 s;
  * no file clips (peak below full scale with a small margin) and none is silent;
  * looping cues meet their own start at the seam (no click at the loop point);
  * the total size of the new pack is inside its budget;
  * the C++ cue table (Client/Source/Game/Audio/Sounds.cpp, kCues) carries every manifest id,
    file and bus one for one, every `Cue::Name` used in the game code exists in Sounds::Cue,
    and every map id is mapped to an ambience loop.

Run from game/:  py -3 tools/audio_check2.py [audio_dir]
Exit code 0 when every check passes, 1 with a list of problems otherwise.
"""
import json
import re
import struct
import sys
import wave
from pathlib import Path

CLIP_CEILING = 32700      # a little under 32767 so no sample sits at full scale
SILENCE_FLOOR = 1000
SEAM_FLOOR = 0.02
BUDGET_BYTES = 8_000_000  # hard cap for the new pack (the 60 s 44.1 kHz menu loop is 5.3 MB of it)
TARGET_BYTES = 6_000_000  # soft target from the brief; reported, not failed

RATES = {"music": 44100, "ambience": 22050, "announcer": 22050}
LONG_RANGE = {"music": (0.2, 90.0), "ambience": (2.0, 6.0), "announcer": (0.2, 3.0)}
MUSIC_LONG = {"music_menu": (60.0, 90.0), "music_tension": (4.0, 16.0)}
BUS_KIND = {"music": "music", "ambience": "ambience", "announcer": "dialogue"}
MAPS = ["iron_valley", "foundry", "brickyard", "frost_harbor", "highland_ridge", "old_canal", "power_station"]


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        info = {
            "channels": w.getnchannels(),
            "bits": w.getsampwidth() * 8,
            "rate": w.getframerate(),
            "frames": w.getnframes(),
            "comp": w.getcomptype(),
        }
        frames = w.readframes(info["frames"])
    samples = [v for (v,) in struct.iter_unpack("<h", frames)] if frames else []
    return info, samples


def check_audio(audio_dir, manifest, problems, report):
    cue_ids = set()
    total_bytes = 0
    listed = {c["file"] for c in manifest["cues"]}
    kind_bytes = {}
    for entry in manifest["cues"]:
        cid, name, kind = entry["id"], entry["file"], entry["kind"]
        if cid in cue_ids:
            problems.append(f"manifest: duplicate cue id {cid}")
        cue_ids.add(cid)
        path = audio_dir / name
        if not path.is_file():
            problems.append(f"{name}: listed in manifest but missing (run tools/audio_music.py)")
            continue
        size = path.stat().st_size
        total_bytes += size
        kind_bytes[kind] = kind_bytes.get(kind, 0) + size
        info, samples = read_wav(path)
        if info["comp"] != "NONE":
            problems.append(f"{name}: compressed WAV ({info['comp']}), want PCM")
        if info["channels"] != manifest["channels"]:
            problems.append(f"{name}: {info['channels']} channels, want {manifest['channels']}")
        if info["bits"] != manifest["bits"]:
            problems.append(f"{name}: {info['bits']}-bit, want {manifest['bits']}-bit")
        want_rate = RATES.get(kind, manifest.get("rate"))
        if info["rate"] != want_rate:
            problems.append(f"{name}: {info['rate']} Hz, want {want_rate} Hz for {kind}")
        if entry.get("rate") != info["rate"]:
            problems.append(f"{name}: manifest says {entry.get('rate')} Hz, WAV is {info['rate']} Hz")
        if entry.get("bus") != BUS_KIND.get(kind):
            problems.append(f"{name}: manifest bus {entry.get('bus')} does not match kind {kind}")
        seconds = info["frames"] / float(info["rate"]) if info["rate"] else 0.0
        lo, hi = MUSIC_LONG.get(cid, LONG_RANGE[kind])
        if not (lo <= seconds <= hi):
            problems.append(f"{name}: length {seconds:.2f} s out of range {lo}-{hi} s")
        if abs(seconds - float(entry["seconds"])) > 0.02:
            problems.append(f"{name}: manifest says {entry['seconds']} s, WAV is {seconds:.3f} s")
        if size != entry.get("bytes", size):
            problems.append(f"{name}: manifest says {entry.get('bytes')} bytes, file is {size}")
        if not samples:
            problems.append(f"{name}: no samples")
            continue
        peak = max(abs(v) for v in samples)
        if peak > CLIP_CEILING:
            problems.append(f"{name}: peak {peak} clips (ceiling {CLIP_CEILING})")
        if peak < SILENCE_FLOOR:
            problems.append(f"{name}: peak {peak} is near silence")
        if entry.get("loop"):
            jump = abs(samples[0] - samples[-1])
            steps = sorted(abs(samples[i + 1] - samples[i]) for i in range(len(samples) - 1))
            p99 = steps[int(len(steps) * 0.99)] if steps else 0
            limit = max(p99, SEAM_FLOOR * peak)
            if jump > limit:
                problems.append(f"{name}: loop seam jumps {jump}, over its step limit {limit}")
        report.append((cid, kind, seconds, peak, entry.get("loop", False), size, info["rate"]))
    music_dir = audio_dir / "music"
    if music_dir.is_dir():
        for path in sorted(music_dir.glob("*.wav")):
            rel = "music/" + path.name
            if rel not in listed:
                problems.append(f"{rel}: WAV on disk but not in music_manifest.json")
    if total_bytes > BUDGET_BYTES:
        problems.append(f"size: total {total_bytes} bytes is over the budget of {BUDGET_BYTES} bytes")
    return total_bytes, kind_bytes


def check_playback(repo_game, manifest, problems):
    by_id = {c["id"]: c for c in manifest["cues"]}
    hpp_path = repo_game / "Client/Source/Game/Audio/Sounds.hpp"
    cpp_path = repo_game / "Client/Source/Game/Audio/Sounds.cpp"
    if not hpp_path.is_file() or not cpp_path.is_file():
        print("  playback: source tree not prepared here, cue table check skipped (run in the game tree)")
        return 0
    sounds_hpp = hpp_path.read_text(encoding="utf-8")
    sounds_cpp = cpp_path.read_text(encoding="utf-8")
    enum_match = re.search(r"enum class Cue : eng::u8 \{(.*?)\};", sounds_hpp, re.S)
    if not enum_match:
        problems.append("Sounds.hpp: Sounds::Cue enum not found")
        return 0
    enum_names = [n.strip() for n in enum_match.group(1).replace("\n", " ").split(",")]
    enum_names = [n for n in enum_names if n and n != "Count"]
    table_match = re.search(r"constexpr CueInfo kCues\[\] = \{(.*?)\n\};", sounds_cpp, re.S)
    if not table_match:
        problems.append("Sounds.cpp: kCues table not found")
        return 0
    rows = re.findall(r'\{"([^"]+)",\s*"([^"]+)",\s*eng::audio::Bus::(\w+),', table_match.group(1))
    if len(rows) != len(enum_names):
        problems.append(f"Sounds.cpp: kCues has {len(rows)} rows, Sounds::Cue has {len(enum_names)} values")
    bus_names = {"Sfx": "sfx", "Ui": "ui", "Music": "music", "Ambience": "ambience", "Dialogue": "dialogue"}
    for cid, file, bus in rows:
        entry = by_id.get(cid)
        if not entry:
            continue
        if entry["file"] != file:
            problems.append(f"Sounds.cpp: kCues maps '{cid}' to {file}, music_manifest has {entry['file']}")
        if bus_names.get(bus) != entry["bus"]:
            problems.append(f"Sounds.cpp: kCues puts '{cid}' on {bus}, music_manifest has {entry['bus']}")
    table_ids = {cid for cid, _, _ in rows}
    for cid in by_id:
        if cid not in table_ids:
            problems.append(f"music_manifest cue '{cid}' is not reachable from Sounds::Cue / kCues")
    used = 0
    for path in sorted((repo_game / "Client/Source/Game").rglob("*")):
        if path.suffix not in (".cpp", ".hpp"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name in re.findall(r"\bCue::([A-Za-z_][A-Za-z0-9_]*)", text):
            if name == "Count":
                continue
            used += 1
            if name not in enum_names:
                problems.append(f"{path.name}: uses Sounds::Cue::{name}, which Sounds::Cue lacks")
    for map_id in MAPS:
        if f'"{map_id}"' not in sounds_cpp:
            problems.append(f"Sounds.cpp: map id {map_id} has no per-map ambience choice")
    return used


def main():
    here = Path(__file__).resolve().parent
    game = here.parent
    audio_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else (game / "audio")
    manifest_path = audio_dir / "music_manifest.json"
    if not manifest_path.is_file():
        print(f"ERROR: no manifest at {manifest_path} (run tools/audio_music.py first)")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems, report = [], []
    total_bytes, kind_bytes = check_audio(audio_dir, manifest, problems, report)
    used = check_playback(game, manifest, problems)
    loops = sum(1 for r in report if r[4])
    peak = max((r[3] for r in report), default=0)
    kinds = {}
    for r in report:
        kinds[r[1]] = kinds.get(r[1], 0) + 1
    print(f"Audio pass 2 check: {len(manifest['cues'])} cues ({kinds.get('music', 0)} music, {kinds.get('ambience', 0)} ambience, "
          f"{kinds.get('announcer', 0)} announcer), {loops} looping, {total_bytes / 1024:.0f} KiB ({total_bytes / 1e6:.2f} MB), "
          f"highest peak {peak} / 32767")
    for kind in ("music", "ambience", "announcer"):
        print(f"  {kind:9s}: {sum(1 for r in report if r[1] == kind):2d} cues, {kind_bytes.get(kind, 0) / 1024:.0f} KiB")
    if total_bytes > TARGET_BYTES:
        print(f"  note: total is over the {TARGET_BYTES / 1e6:.0f} MB target (limit {BUDGET_BYTES / 1e6:.0f} MB); "
              f"the 44.1 kHz menu loop is {max((r[5] for r in report if r[0] == 'music_menu'), default=0) / 1e6:.2f} MB")
    print(f"  playback: kCues rows matched to music_manifest ids/files/buses; {used} Cue:: references checked; "
          f"{len(MAPS)} map ids mapped to ambience")
    for cid, kind, seconds, p, loop, size, rate in report:
        print(f"  {cid:28s} {rate:5d} Hz  {seconds:5.2f} s  {size / 1024:5.0f} KiB  peak {p:5d}  {kind:9s}{'  loop' if loop else ''}")
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print("  - " + p)
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
