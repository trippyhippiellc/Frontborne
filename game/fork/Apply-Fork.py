#!/usr/bin/env python3
"""Apply the Frontborne fork to a clean OpenSF source tree.

Usage:  py -3 fork/Apply-Fork.py <game-root>

Reads every patch in <game-root>/fork/patches (sorted) and applies it to the
matching file under <game-root>. New files such as
Client/Source/Game/Screens/Home.cpp are already stored in the repo at their
real paths. The tree must be the pinned upstream commit recorded in
fork/UPSTREAM.txt (Get-Source.ps1 fetches it).

No third-party modules. It checks each patch against the current file and
stops with a clear message if the file is not the expected base or was already
changed.
"""
import sys
from pathlib import Path


def parse_patch(text, patch_name):
    """Return (relative target path, list of hunks)."""
    lines = text.splitlines(keepends=True)
    i = 0
    target = None
    while i < len(lines):
        line = lines[i]
        if line.startswith("+++ "):
            raw = line[4:].strip().split("\t")[0]
            if raw.startswith("b/"):
                raw = raw[2:]
            target = raw
            i += 1
            break
        i += 1
    if not target:
        raise ValueError(f"{patch_name}: no +++ target line")
    hunks = []
    while i < len(lines):
        line = lines[i]
        if not line.startswith("@@ "):
            i += 1
            continue
        # @@ -start,count +start,count @@
        head = line[3:].split("@@")[0].strip()
        old_part, new_part = head.split(" ")
        if not old_part.startswith("-") or not new_part.startswith("+"):
            raise ValueError(f"{patch_name}: bad hunk header: {line.rstrip()}")
        old_start = int(old_part[1:].split(",")[0])
        old_count = int(old_part[1:].split(",")[1]) if "," in old_part else 1
        new_count = int(new_part[1:].split(",")[1]) if "," in new_part else 1
        i += 1
        body = []
        seen_old = 0
        seen_new = 0
        while i < len(lines) and (seen_old < old_count or seen_new < new_count):
            h = lines[i]
            if h.startswith("\\ No newline at end of file"):
                body.append(("\\", ""))
                i += 1
                continue
            tag, content = h[:1], h[1:]
            if tag == " ":
                body.append((" ", content))
                seen_old += 1
                seen_new += 1
            elif tag == "-":
                body.append(("-", content))
                seen_old += 1
            elif tag == "+":
                body.append(("+", content))
                seen_new += 1
            elif tag == "\n" or tag == "\r":
                body.append((" ", h))
                seen_old += 1
                seen_new += 1
            else:
                raise ValueError(f"{patch_name}: unexpected line in hunk: {h!r}")
            i += 1
        while i < len(lines) and lines[i].startswith("\\ No newline at end of file"):
            body.append(("\\", ""))
            i += 1
        hunks.append({"old_start": old_start, "old_count": old_count, "body": body})
    return target, hunks


def apply_hunk(lines, hunk, patch_name):
    body = hunk["body"]
    old = [c for t, c in body if t in (" ", "-")]
    new = [c for t, c in body if t in (" ", "+")]
    no_nl = any(t == "\\" for t, _ in body)
    want = hunk["old_start"] - 1 if hunk["old_count"] else hunk["old_start"]
    # Context lines at the end of a file with no newline: drop the last line's newline
    # only when the hunk has the marker after it.
    if no_nl:
        if new and new[-1].endswith("\n"):
            new[-1] = new[-1][:-1]
    start = max(0, want)
    found = None
    if lines[start:start + len(old)] == old:
        found = start
    else:
        # A small search keeps the patch useful if a blank line shifted; still exact.
        for off in range(1, 2000):
            for cand in (start - off, start + off):
                if cand >= 0 and lines[cand:cand + len(old)] == old:
                    found = cand
                    break
            if found is not None:
                break
    if found is None:
        # Get-Source.ps1 can run again on an existing tree. Files owned by the fork layer
        # (launcher/FrontborneLauncher.ps1) are not reset by it, so a hunk that already holds
        # its new text is left as it is instead of failing the whole setup.
        if lines[start:start + len(new)] == new:
            return lines
        for off in range(1, 2000):
            for cand in (start - off, start + off):
                if cand >= 0 and lines[cand:cand + len(new)] == new:
                    return lines
        raise ValueError(
            f"{patch_name}: hunk at line {hunk['old_start']} does not match the file.\n"
            "The source tree is not the pinned upstream commit or was already patched."
        )
    return lines[:found] + new + lines[found + len(old):]


def apply_patch(game_root, patch_file):
    text = patch_file.read_text(encoding="utf-8")
    rel, hunks = parse_patch(text, patch_file.name)
    target = game_root / rel
    if not target.is_file():
        raise FileNotFoundError(f"{patch_file.name}: missing target file {rel}")
    data = target.read_text(encoding="utf-8")
    lines = data.splitlines(keepends=True)
    for hunk in hunks:
        lines = apply_hunk(lines, hunk, patch_file.name)
    result = "".join(lines)
    if result == data:
        print(f"  (already applied) {rel}")
        return False
    target.write_text(result, encoding="utf-8", newline="")
    print(f"  patched {rel}")
    return True


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    game_root = Path(sys.argv[1]).resolve()
    patch_dir = game_root / "fork" / "patches"
    if not (game_root / "Shared" / "Game" / "Protocol.hpp").is_file() or not patch_dir.is_dir():
        print(f"ERROR: {game_root} is not a prepared Frontborne game tree (run Get-Source.ps1 first).")
        return 2
    print(f"Applying Frontborne fork to {game_root}")
    changed = 0
    try:
        for patch_file in sorted(patch_dir.glob("*.patch")):
            if apply_patch(game_root, patch_file):
                changed += 1
    except Exception as exc:  # clear message, non-zero exit for the build script
        print(f"ERROR: {exc}")
        return 1
    if not (game_root / "Client" / "Source" / "Game" / "Screens" / "Home.cpp").is_file():
        print("ERROR: Home.cpp is missing after applying the fork.")
        return 1
    print(f"Fork applied ({changed} files written).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
