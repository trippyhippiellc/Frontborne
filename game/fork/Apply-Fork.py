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
import hashlib
import sys
from pathlib import Path


def patch_stamp(patch_dir):
    """SHA-256 over every patch name and bytes, in apply order. Used for idempotent re-runs."""
    h = hashlib.sha256()
    for patch_file in sorted(patch_dir.glob("*.patch")):
        h.update(patch_file.name.encode("utf-8"))
        h.update(b"\0")
        h.update(patch_file.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def read_manifest(marker):
    """Return (applied patch names, {relative path: sha256}) from an earlier run."""
    applied, files = set(), {}
    if not marker.is_file():
        return applied, files
    try:
        for line in marker.read_text(encoding="utf-8").splitlines():
            parts = line.split(" ", 2)
            if len(parts) == 2 and parts[0] == "patch":
                applied.add(parts[1])
            elif len(parts) == 3 and parts[0] == "file":
                files[parts[2]] = parts[1]
    except OSError:
        return set(), {}
    return applied, files


def write_manifest(marker, stamp, patch_files, targets):
    lines = [f"stamp={stamp}"]
    lines += [f"patch {p.name}" for p in patch_files]
    for rel in sorted(targets):
        path = targets[rel]
        if path.is_file():
            lines.append(f"file {file_sha(path)} {rel}")
    marker.write_text("\n".join(lines) + "\n", encoding="utf-8")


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


def match_blank_loose(lines, old, start):
    """Find `old` near `start`, skipping blank lines in the file that the patch context
    left out (patch 2701's second hunk has a `}` straight before a comment, but the file
    has a blank line there). Every non-blank old line must match exactly and in order;
    nothing else is skipped. Returns (first, end) line indexes, or None. The end index is
    after the last matched line, so blank lines skipped inside the span are replaced too."""
    if not any(c.strip() for c in old):
        return None
    offsets = [0]
    for off in range(1, 2000):
        offsets.append(-off)
        offsets.append(off)
    for off in offsets:
        cand = start + off
        if cand < 0 or cand >= len(lines):
            continue
        i = cand
        ok = True
        for c in old:
            if c.strip():
                while i < len(lines) and not lines[i].strip():
                    i += 1
            if i >= len(lines) or lines[i] != c:
                ok = False
                break
            i += 1
        if ok:
            return cand, i
    return None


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
    if found is not None:
        return lines[:found] + new + lines[found + len(old):]
    # A patch whose context left out a blank line still fits: match its non-blank lines,
    # replace the whole span, and say so (this is how 2701 applies).
    loose = match_blank_loose(lines, old, start)
    if loose is not None:
        a, b = loose
        print(f"  note: {patch_name}: hunk at line {hunk['old_start']} matched across a blank line the patch context left out")
        return lines[:a] + new + lines[b:]
    # Get-Source.ps1 can run again on an existing tree. Files owned by the fork layer
    # (fork/transitions/Transitions.cpp, launcher/FrontborneLauncher.ps1) are not reset by
    # it, so a hunk that already holds its new text is left as it is instead of failing the
    # whole setup.
    if lines[start:start + len(new)] == new:
        return lines
    for off in range(1, 2000):
        for cand in (start - off, start + off):
            if cand >= 0 and lines[cand:cand + len(new)] == new:
                return lines
    # A hunk whose old text is gone but whose new text is already at that place is a
    # re-run on an existing tree. Other cases fail with the message below.
    raise ValueError(
        f"{patch_name}: hunk at line {hunk['old_start']} does not match the file.\n"
        "The source tree is not the pinned upstream commit or was already patched."
    )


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
    stamp = patch_stamp(patch_dir)
    marker = game_root / "fork" / ".applied"
    patch_files = sorted(patch_dir.glob("*.patch"))
    # Idempotent re-run: a file whose SHA-256 still matches the last successful run and whose
    # patches are listed there is already patched. This holds whether the patch set is the same
    # (plain re-run) or changed (Get-Source.ps1 re-copied the upstream base, while fork-layer
    # files such as launcher/FrontborneLauncher.ps1 and fork/ui_layout_selftest.cpp stay as they
    # were). Any file that was reset or edited has a different hash and is patched normally.
    prev_applied, prev_files = read_manifest(marker)
    changed = 0
    skipped = 0
    targets = {}
    try:
        for patch_file in patch_files:
            text = patch_file.read_text(encoding="utf-8")
            rel, _ = parse_patch(text, patch_file.name)
            target = game_root / rel
            targets[rel] = target
            if patch_file.name in prev_applied and target.is_file() and prev_files.get(rel) == file_sha(target):
                print(f"  (already applied) {rel}")
                skipped += 1
                continue
            if apply_patch(game_root, patch_file):
                changed += 1
            else:
                skipped += 1
    except Exception as exc:  # clear message, non-zero exit for the build script
        print(f"ERROR: {exc}")
        return 1
    if not (game_root / "Client" / "Source" / "Game" / "Screens" / "Home.cpp").is_file():
        print("ERROR: Home.cpp is missing after applying the fork.")
        return 1
    write_manifest(marker, stamp, patch_files, targets)
    print(f"Fork applied ({changed} files written, {skipped} already applied).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
