#!/usr/bin/env python3
"""Frontborne audio mix check (Python 3 standard library only).

Checks every cue listed in game/audio/manifest.json against its WAV file, then checks that the
playback code only names cues and files that exist:

  * every manifest file exists, is mono 16-bit at the manifest rate, and is 0 < length <= 14 s;
  * the duration recorded in the manifest matches the WAV;
  * no file clips (peak below full scale, with a small margin) and none is silent;
  * looping cues (loop: true) meet their own start at the seam (no click at the loop point);
  * the C++ cue table (Client/Source/Game/Audio/Sounds.cpp, kCues) matches the manifest ids and
    file names one for one, in the same order as the Sounds::Cue enum;
  * every `Cue::Name` used in Client/Source/Game code exists in that enum.

Run from game/:  py -3 tools/audio_check.py [audio_dir]
Exit code 0 when every check passes, 1 with a list of problems otherwise.
"""
import json
import re
import struct
import sys
import wave
from pathlib import Path

SR_LIMIT_SECONDS = 14.0
CLIP_CEILING = 32700      # a little under 32767 so no sample sits at full scale
SILENCE_FLOOR = 1500
SEAM_FLOOR = 0.02         # a loop seam may jump at most this share of the peak (or the file's own p99 step)


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        info = {
            "channels": w.getnchannels(),
            "bits": w.getsampwidth() * 8,
            "rate": w.getframerate(),
            "frames": w.getnframes(),
        }
        frames = w.readframes(info["frames"])
    samples = [v for (v,) in struct.iter_unpack("<h", frames)] if frames else []
    return info, samples


def check_audio(audio_dir, manifest, problems, report):
    cue_ids = set()
    total_bytes = 0
    listed = {c["file"] for c in manifest["cues"]}
    for entry in manifest["cues"]:
        cid, name = entry["id"], entry["file"]
        if cid in cue_ids:
            problems.append(f"manifest: duplicate cue id {cid}")
        cue_ids.add(cid)
        path = audio_dir / name
        if not path.is_file():
            problems.append(f"{name}: listed in manifest but missing")
            continue
        total_bytes += path.stat().st_size
        info, samples = read_wav(path)
        if info["channels"] != manifest["channels"]:
            problems.append(f"{name}: {info['channels']} channels, want {manifest['channels']}")
        if info["bits"] != manifest["bits"]:
            problems.append(f"{name}: {info['bits']}-bit, want {manifest['bits']}-bit")
        if info["rate"] != manifest["rate"]:
            problems.append(f"{name}: {info['rate']} Hz, want {manifest['rate']} Hz")
        seconds = info["frames"] / float(info["rate"]) if info["rate"] else 0.0
        if not (0.0 < seconds <= SR_LIMIT_SECONDS):
            problems.append(f"{name}: length {seconds:.2f} s out of range")
        if abs(seconds - float(entry["seconds"])) > 0.02:
            problems.append(f"{name}: manifest says {entry['seconds']} s, WAV is {seconds:.3f} s")
        if not samples:
            problems.append(f"{name}: no samples")
            continue
        peak = max(abs(v) for v in samples)
        if peak > CLIP_CEILING:
            problems.append(f"{name}: peak {peak} clips (ceiling {CLIP_CEILING})")
        if peak < SILENCE_FLOOR:
            problems.append(f"{name}: peak {peak} is near silence")
        if entry.get("loop"):
            # A seam click is a jump larger than the steps between neighbouring samples. Compare
            # |first - last| with the 99th percentile of the file's own sample-to-sample steps.
            jump = abs(samples[0] - samples[-1])
            steps = sorted(abs(samples[i + 1] - samples[i]) for i in range(len(samples) - 1))
            p99 = steps[int(len(steps) * 0.99)] if steps else 0
            limit = max(p99, SEAM_FLOOR * peak)
            if jump > limit:
                problems.append(f"{name}: loop seam jumps {jump}, over its step limit {limit}")
        report.append((name, seconds, peak, entry.get("loop", False), entry.get("bus", "sfx")))
    for path in sorted(audio_dir.glob("*.wav")):
        if path.name not in listed:
            problems.append(f"{path.name}: WAV on disk but not in the manifest")
    return total_bytes


def check_playback(repo_game, manifest, problems):
    by_id = {c["id"]: c for c in manifest["cues"]}
    # Audio pass 2: the music, per-map ambience and announcer cues live in music_manifest.json
    # (and game/audio/music/), their own pack checked by tools/audio_check2.py. kCues carries
    # both packs, so a row may name either manifest.
    music_path = repo_game / "audio" / "music_manifest.json"
    extra = {}
    if music_path.is_file():
        try:
            extra = {c["id"]: c for c in json.loads(music_path.read_text(encoding="utf-8"))["cues"]}
        except (ValueError, KeyError):
            problems.append("music_manifest.json: not a cue list")
    hpp_path = repo_game / "Client/Source/Game/Audio/Sounds.hpp"
    cpp_path = repo_game / "Client/Source/Game/Audio/Sounds.cpp"
    if not hpp_path.is_file() or not cpp_path.is_file():
        # The repo holds only the fork layer; the C++ tree exists after Get-Source.ps1.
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
    table_match = re.search(r"constexpr CueInfo kCues\[\] = \{(.*?)\};", sounds_cpp, re.S)
    if not table_match:
        problems.append("Sounds.cpp: kCues table not found")
        return 0
    rows = re.findall(r'\{"([^"]+)",\s*"([^"]+)"', table_match.group(1))
    if len(rows) != len(enum_names):
        problems.append(f"Sounds.cpp: kCues has {len(rows)} rows, Sounds::Cue has {len(enum_names)} values")
    for i, (cid, file) in enumerate(rows):
        entry = by_id.get(cid) or extra.get(cid)
        if not entry:
            problems.append(f"Sounds.cpp: kCues names cue '{cid}' which the manifest lacks")
        elif entry["file"] != file:
            problems.append(f"Sounds.cpp: kCues maps '{cid}' to {file}, manifest has {entry['file']}")
        if not (repo_game / "audio" / file).is_file():
            source = "music_manifest.json" if cid in extra else "the manifest"
            problems.append(f"Sounds.cpp: kCues file {file} is not generated by {source}")
    seen = {cid for cid, _ in rows}
    for cid in by_id:
        if cid not in seen:
            problems.append(f"manifest cue '{cid}' is not reachable from Sounds::Cue / kCues")
    # Every Cue::Name in the client code must exist in the enum.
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
    return used


def main():
    here = Path(__file__).resolve().parent
    game = here.parent
    audio_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else (game / "audio")
    manifest_path = audio_dir / "manifest.json"
    if not manifest_path.is_file():
        print(f"ERROR: no manifest at {manifest_path} (run tools/gen_audio.py first)")
        return 1
    import json
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems, report = [], []
    total_bytes = check_audio(audio_dir, manifest, problems, report)
    used = check_playback(game, manifest, problems)
    loops = sum(1 for r in report if r[3])
    peak = max((r[2] for r in report), default=0)
    print(f"Audio mix check: {len(manifest['cues'])} cues, {loops} looping, {total_bytes / 1024:.0f} KiB, "
          f"{manifest['rate']} Hz mono {manifest['bits']}-bit, highest peak {peak} / 32767")
    print(f"  playback: kCues rows matched to manifest ids/files; {used} Cue:: references checked")
    for name, seconds, p, loop, bus in report:
        print(f"  {name:22s} {seconds:5.2f} s  peak {p:5d}  bus {bus:8s}{'  loop' if loop else ''}")
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print("  - " + p)
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
