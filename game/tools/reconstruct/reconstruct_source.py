#!/usr/bin/env python3
"""Linux equivalent of the copy/join/apply steps in game/Get-Source.ps1.

Usage:
  python3 tools/reconstruct/reconstruct_source.py --archive <OpenSF zip> --out <dir>
  python3 tools/reconstruct/reconstruct_source.py --upstream <extracted dir> --out <dir>

The script starts from a copy of the tracked Frontborne fork layer (the game/
folder of this repository), overlays the pinned upstream OpenSF-Client tree with
the same KeepTop/SkipDirs rules as Get-Source.ps1, joins the split source files,
and runs fork/Apply-Fork.py.

Audio generation (tools/gen_audio.py, tools/audio_music.py) is NOT run: this is a
source reconstruction check, and the repository already stores the audio manifests.
Use --audio to run those two steps as Get-Source.ps1 does.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

KEEP_TOP = {
    "README.md", ".gitignore", ".gitattributes",
    "Build Frontborne.cmd", "Play Frontborne.cmd", "Build-Frontborne.ps1",
    "Get-Source.ps1", "fork", "launcher", "service", "devconsole", "Dev Console.cmd",
    "data",
}
SKIP_DIRS = ("vendor", "Client/Content")

DEVCONTENT = [
    "DevContent.hpp", "DevContent.cpp", "SoldierHit.hpp", "SoldierHit.cpp",
    "Smoothness.hpp", "ThirdPersonCamera.hpp", "HudLayout.hpp", "UiLayout.hpp",
    "Attachments.hpp", "GunsmithParts.hpp", "V3Kits.hpp", "Cosmetics.hpp",
    "WeaponMotion.hpp", "MatchRules.hpp", "DeathCam.hpp", "Combat.hpp",
    "HudFeedback.hpp", "Minimap.hpp", "BotModes.hpp", "BotNav.hpp",
    "OptionsModel.hpp", "Transitions.hpp", "Frag.hpp", "Throwables.hpp",
    "Domination.hpp", "KillConfirmed.hpp", "GunGame.hpp",
]
ONLINE_FILES = [
    ("LanDiscovery.hpp", "Shared/Game/LanDiscovery.hpp"),
    ("Hosting.hpp", "Client/Source/Game/Net/Hosting.hpp"),
    ("Hosting.cpp", "Client/Source/Game/Net/Hosting.cpp"),
]


def copy_tree_overlay(src: Path, dst: Path) -> int:
    copied = 0
    src_full = src.resolve()
    for f in src_full.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(src_full).as_posix()
        top = rel.split("/")[0]
        if top in KEEP_TOP:
            continue
        if any(rel == d or rel.startswith(d + "/") for d in SKIP_DIRS):
            continue
        dest = dst / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dest)
        copied += 1
    return copied


def join_parts(root: Path, parts, dest_rel: str) -> None:
    text = []
    for part in parts:
        p = root / part
        if not p.is_file():
            raise SystemExit(f"ERROR: part missing: {part}")
        text.append(p.read_text(encoding="utf-8"))
    dest = root / dest_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("".join(text), encoding="utf-8", newline="")
    print(f"  wrote {dest_rel} from {len(parts)} parts")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", help="OpenSF-Client pinned zip archive")
    ap.add_argument("--upstream", help="already extracted OpenSF-Client-<commit> folder")
    ap.add_argument("--out", required=True, help="output tree (must not exist or be empty)")
    ap.add_argument("--audio", action="store_true", help="also run the audio generators")
    ap.add_argument("--check", action="store_true",
                    help="verify every fork patch applied (count matches fork/patches) and that a second "
                         "Apply-Fork run changes nothing; exit 1 otherwise")
    args = ap.parse_args()

    repo_game = Path(__file__).resolve().parents[2]  # game/
    out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"ERROR: output folder is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)

    # 1. Start from the fork layer of this checkout: tracked files plus new files that are not
    # ignored by .gitignore (so a patch or script being tested is included before it is committed).
    tracked = subprocess.run(
        ["git", "-C", str(repo_game), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "."],
        check=True, capture_output=True,
    ).stdout.decode("utf-8").split("\0")
    count = 0
    for rel in tracked:
        if not rel:
            continue
        src = repo_game / rel
        if not src.is_file():
            continue
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        count += 1
    print(f"Copied {count} tracked fork-layer files from {repo_game}")

    # 2. Upstream tree.
    tmp = None
    try:
        if args.upstream:
            upstream = Path(args.upstream).resolve()
        else:
            if not args.archive:
                raise SystemExit("ERROR: give --archive or --upstream")
            tmp = Path(tempfile.mkdtemp(prefix="opensf-up-"))
            with zipfile.ZipFile(args.archive) as z:
                z.extractall(tmp)
            dirs = [d for d in tmp.iterdir() if d.is_dir()]
            if len(dirs) != 1:
                raise SystemExit("ERROR: archive did not contain one top folder")
            upstream = dirs[0]
        n = copy_tree_overlay(upstream, out)
        print(f"Copied {n} upstream files")
        for sub, target in (("vendor", "vendor"), ("Client/Content", "Client/Content")):
            s = upstream / sub
            t = out / target
            if s.is_dir() and not t.exists():
                shutil.copytree(s, t)
                print(f"Installed {target}/ from upstream")
        # 3. Joined and copied fork-layer sources (same list and order as Get-Source.ps1).
        join_parts(out, ["fork/home/Home.cpp.1", "fork/home/Home.cpp.2", "fork/home/Home.cpp.3"],
                   "Client/Source/Game/Screens/Home.cpp")
        shared_game = out / "Shared/Game"
        for name in DEVCONTENT:
            src = out / "fork/devcontent" / name
            if src.is_file():
                shared_game.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, shared_game / name)
                print(f"  wrote Shared/Game/{name} from fork/devcontent")
        for src_name, dest_rel in ONLINE_FILES:
            src = out / "fork/online" / src_name
            if not src.is_file():
                raise SystemExit(f"ERROR: fork/online/{src_name} is missing")
            dest = out / dest_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            print(f"  wrote {dest_rel} from fork/online")
        join_parts(out, ["fork/online/Servers.part1.inc", "fork/online/Servers.part2.inc",
                         "fork/online/Servers.part3.inc"],
                   "Client/Source/Game/Screens/Servers.cpp")
        tc = out / "fork/transitions/Transitions.cpp"
        if not tc.is_file():
            raise SystemExit("ERROR: fork/transitions/Transitions.cpp is missing")
        shutil.copyfile(tc, out / "Client/Source/Game/Screens/Transitions.cpp")
        print("  wrote Client/Source/Game/Screens/Transitions.cpp from fork/transitions")

        # 4. Apply fork patches.
        first = subprocess.run([sys.executable, str(out / "fork/Apply-Fork.py"), str(out)],
                               capture_output=True, text=True)
        print(first.stdout, end="")
        if first.stderr:
            print(first.stderr, end="", file=sys.stderr)
        first_output = first.stdout
        rc = first.returncode
        if rc != 0:
            print(f"ERROR: Apply-Fork.py failed with exit code {rc}")
            return rc

        if args.check:
            # Regression guard (AGENT1): every patch must be accounted for (written or already
            # applied) and a second run on the same tree must write nothing.
            n_patch = len(list((out / "fork" / "patches").glob("*.patch")))
            second = subprocess.run([sys.executable, str(out / "fork/Apply-Fork.py"), str(out)],
                                    capture_output=True, text=True)
            m1 = re.search(r"Fork applied \((\d+) files written, (\d+) already applied\)", second.stdout)
            m0 = re.search(r"Fork applied \((\d+) files written, (\d+) already applied\)", first_output)
            if not m0:
                print("CHECK FAILED: first Apply-Fork run did not report a summary")
                return 1
            written, skipped = int(m0.group(1)), int(m0.group(2))
            if written + skipped != n_patch:
                print(f"CHECK FAILED: {n_patch} patches in fork/patches but Apply-Fork accounted for {written + skipped}")
                return 1
            if second.returncode != 0 or not m1 or int(m1.group(1)) != 0 or int(m1.group(2)) != n_patch:
                print("CHECK FAILED: second Apply-Fork run was not a no-op")
                print(second.stdout[-2000:])
                return 1
            print(f"CHECK OK: {n_patch} patches applied ({written} written, {skipped} already applied); "
                  "second run wrote 0 files")

        if args.audio:
            for script in ("tools/gen_audio.py", "tools/audio_music.py"):
                rc = subprocess.run([sys.executable, str(out / script)], cwd=str(out)).returncode
                if rc != 0:
                    print(f"ERROR: {script} failed with exit code {rc}")
                    return rc
        print("Reconstruction finished.")
        return 0
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
