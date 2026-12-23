#!/usr/bin/env python3
"""Regression test for fork/Apply-Fork.py (AGENT1, patches 2606-2608 work).

Why this exists: on main at 0e81338 the reconstruction stopped at patch 2701. That patch's
second hunk has context with no blank line between `}` and the next comment, while the file
has one. GNU patch fails on it too. Apply-Fork.py now matches a hunk across blank lines that
the patch context left out, and this test keeps that behaviour, the idempotent re-run and the
"bad patch still fails" rule from regressing silently.

Run from game/:
    python3 tools/reconstruct/apply_fork_selftest.py
No third-party modules. Uses temporary folders only; nothing in the repository is changed.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
APPLY = GAME / "fork" / "Apply-Fork.py"

BASE_F = """int f() {
    return 1;
}

// next
int g() { return 2; }
int i() { return 4; }
int j() { return 5; }
"""

# Context after `}` has no blank line, but BASE_F has one (same shape as patch 2701).
PATCH_LOOSE = """--- a/F.cpp
+++ b/F.cpp
@@ -1,6 +1,8 @@
 int f() {
     return 1;
 }
+int h() { return 3; }
+
 // next
 int g() { return 2; }
 int i() { return 4; }
"""

EXPECT_F = """int f() {
    return 1;
}
int h() { return 3; }

// next
int g() { return 2; }
int i() { return 4; }
int j() { return 5; }
"""

PATCH_EXACT = """--- a/G.cpp
+++ b/G.cpp
@@ -2,3 +2,4 @@
 int a() { return 1; }
 int b() { return 2; }
+int c() { return 3; }
 int d() { return 4; }
"""

BASE_G = "int a() { return 1; }\nint b() { return 2; }\nint d() { return 4; }\n"
EXPECT_G = "int a() { return 1; }\nint b() { return 2; }\nint c() { return 3; }\nint d() { return 4; }\n"

PATCH_BAD = """--- a/F.cpp
+++ b/F.cpp
@@ -1,3 +1,4 @@
 int nowhere() {
     return 0;
 }
+int never() { return 9; }
"""


def run_apply(root: Path):
    return subprocess.run([sys.executable, str(APPLY), str(root)], capture_output=True, text=True)


def make_tree(tmp: Path) -> Path:
    root = tmp / "tree"
    (root / "Shared" / "Game").mkdir(parents=True)
    (root / "Shared" / "Game" / "Protocol.hpp").write_text("// test\n", encoding="utf-8")
    (root / "Client" / "Source" / "Game" / "Screens").mkdir(parents=True)
    (root / "Client" / "Source" / "Game" / "Screens" / "Home.cpp").write_text("// test\n", encoding="utf-8")
    patches = root / "fork" / "patches"
    patches.mkdir(parents=True)
    (patches / "0001-F.cpp.patch").write_text(PATCH_LOOSE, encoding="utf-8")
    (patches / "0002-G.cpp.patch").write_text(PATCH_EXACT, encoding="utf-8")
    (root / "F.cpp").write_text(BASE_F, encoding="utf-8")
    (root / "G.cpp").write_text(BASE_G, encoding="utf-8")
    return root


def main() -> int:
    checks = failures = 0

    def check(ok, what):
        nonlocal checks, failures
        checks += 1
        if not ok:
            failures += 1
        print(f"  [{'ok' if ok else 'FAIL'}] {what}")

    tmp = Path(tempfile.mkdtemp(prefix="apply-fork-selftest-"))
    try:
        root = make_tree(tmp)

        r = run_apply(root)
        print(r.stdout, end="")
        check(r.returncode == 0, "clean apply exits 0 with a patch whose context left out a blank line")
        check((root / "F.cpp").read_text(encoding="utf-8") == EXPECT_F, "loose-blank patch gives the expected F.cpp")
        check((root / "G.cpp").read_text(encoding="utf-8") == EXPECT_G, "exact patch (at an offset) gives the expected G.cpp")
        check("Fork applied (2 files written, 0 already applied)" in r.stdout, "summary says 2 written, 0 already applied")
        check((root / "fork" / ".applied").is_file(), "manifest written")

        r2 = run_apply(root)
        check(r2.returncode == 0, "second run exits 0")
        check("Fork applied (0 files written, 2 already applied)" in r2.stdout, "second run writes 0 files (idempotent)")
        check((root / "F.cpp").read_text(encoding="utf-8") == EXPECT_F, "second run leaves F.cpp unchanged")

        # Get-Source re-copy: the base file comes back while the manifest still lists the patch.
        (root / "F.cpp").write_text(BASE_F, encoding="utf-8")
        r3 = run_apply(root)
        check(r3.returncode == 0 and (root / "F.cpp").read_text(encoding="utf-8") == EXPECT_F,
              "a re-copied base file is patched again (stale hash is re-applied)")

        # A patch that truly does not match must still fail, not be skipped.
        root_bad = make_tree(tmp / "bad")
        (root_bad / "fork" / "patches" / "0003-Bad.patch").write_text(PATCH_BAD, encoding="utf-8")
        r4 = run_apply(root_bad)
        check(r4.returncode == 1 and "does not match the file" in r4.stdout, "a patch with no matching context fails with exit 1")

        print(f"apply_fork_selftest: {checks} checks, {failures} failed")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
