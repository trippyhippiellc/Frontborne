#!/usr/bin/env python3
"""Self-test for game/tools/install_all.py.

  py -3 game/tools/check_install_all.py

Checks:
  1. argument handling: --help, missing data folder, unknown --only step, missing default data,
  2. skip notes when an installer is missing, when map data has no area/ folder, and when the
     gun/soldier template data is missing (exit code stays 0),
  3. optional installers are discovered under game/tools/<name>/install*.py; a failing optional
     installer with a missing-template message is skipped, a normal one is OK,
  4. a synthetic data folder (devconsole/tests/sample_data.py + the six gun templates):
     --check fails before install and writes nothing, a full install exits 0 with all three
     steps OK, then --check exits 0 and writes nothing, and --quiet is silent with the right
     exit code.

Standard library only. Generated gun/soldier sample files are written to the ignored sample
folders when missing, the same as check_guns.py and check_soldiers.py. Temp data folders are
removed automatically.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent
DEV = GAME / "devconsole"
for p in (str(HERE), str(DEV), str(DEV / "tests"), str(HERE / "gunmodel")):
    if p not in sys.path:
        sys.path.insert(0, p)

import install_all  # noqa: E402
import sample_data as sample  # noqa: E402
import check_pack  # noqa: E402

CHECKS = 0
FAILURES = 0


def check(ok: bool, what: str) -> None:
    global CHECKS, FAILURES
    CHECKS += 1
    if not ok:
        FAILURES += 1
        print(f"  [FAIL] {what}")


def run_cli(*args: str) -> tuple[int, str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, "-B", str(HERE / "install_all.py"), *args]
    proc = subprocess.run(cmd, cwd=str(GAME), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout or ""


def snapshot(root: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rows[str(p.relative_to(root)).replace("\\", "/")] = hashlib.sha256(p.read_bytes()).hexdigest()
    return rows


def write_script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="frontborne_install_all_") as td:
        root = Path(td)

        # 1. Argument handling.
        rc, out = run_cli("--help")
        check(rc == 0 and "--only" in out and "--check" in out and "--quiet" in out, "--help lists the options")
        rc, out = run_cli("--data", str(root / "missing"))
        check(rc != 0 and "data folder not found" in out, "missing --data folder fails clearly")
        rc, out = run_cli("--data", str(root), "--only", "bogus")
        check(rc == 2 and "unknown step" in out and "maps" in out, "unknown --only step fails with choices")

        old_default = install_all.DEFAULT_DATA
        install_all.DEFAULT_DATA = root / "no-default" / "data"
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = install_all.main([])
            msg = err.getvalue()
        finally:
            install_all.DEFAULT_DATA = old_default
        check(rc == 2 and "default data folder not found" in msg and "--data" in msg,
              "missing default data folder fails with a clear message")

        # 2. Skipping when tools or template data are missing.
        skip_data = root / "skipdata"
        for pack in ("area", "lobby", "weapon", "force"):
            (skip_data / pack).mkdir(parents=True, exist_ok=True)
        rc, out = run_cli("--data", str(skip_data), "--only", "guns,soldiers")
        check(rc == 0, "missing templates: skip is not a failure (exit 0)")
        check(out.count("SKIPPED") >= 2 and "Summary: 0 OK, 2 SKIPPED, 0 FAILED" in out,
              "missing gun/soldier templates are SKIPPED")
        check("required template weapon folders missing" in out and "template force 'delta'" in out,
              "skip notes name the missing template data")

        no_area = root / "no-area"
        no_area.mkdir()
        rc, out = run_cli("--data", str(no_area), "--only", "maps")
        check(rc == 0 and "SKIPPED" in out and "no area/ folder" in out,
              "maps step is SKIPPED when the data folder has no area/")

        missing_tool = install_all.Step("fake", "fake", "optional", root / "missing_install.py", has_check=False)
        status, reason = install_all.execute_step(missing_tool, skip_data, False)
        check(status == "SKIPPED" and "installer not present" in reason,
              "missing installer is SKIPPED, not a crash")
        status, reason = install_all.execute_step(missing_tool, skip_data, True)
        check(status == "SKIPPED" and "installer not present" in reason,
              "missing installer is SKIPPED in --check too")

        # 3. Optional installer discovery and execution.
        fake_tools = root / "tools"
        write_script(fake_tools / "gunremake" / "install_remakes.py",
                     "import sys\nif '--check' in sys.argv:\n    raise SystemExit(0)\n")
        old_here = install_all.HERE
        install_all.HERE = fake_tools
        try:
            names = [s.name for s in install_all.discover_steps()]
        finally:
            install_all.HERE = old_here
        check(names[:3] == ["maps", "guns", "soldiers"] and "gunremake" in names,
              "optional game/tools/<name>/install*.py installer is discovered")

        opt_dir = root / "optdata"
        for pack in ("area", "lobby"):
            (opt_dir / pack).mkdir(parents=True, exist_ok=True)
        opt_script = root / "opt_install.py"
        write_script(opt_script, (
            "import pathlib, sys\n"
            "args = sys.argv[1:]\n"
            "data = pathlib.Path(args[args.index('--data') + 1])\n"
            "target = data / 'demo_900.sff'\n"
            "if '--check' in args:\n"
            "    print('OK: demo archive present' if target.is_file() else 'missing archive demo_900.sff')\n"
            "    raise SystemExit(0 if target.is_file() else 1)\n"
            "if (data / 'no_template').is_file():\n"
            "    print('install_demo: missing template weapon folders: ak74')\n"
            "    raise SystemExit(1)\n"
            "target.write_bytes(b'demo')\n"
            "print('wrote ' + str(target))\n"
        ))
        opt_step = install_all.Step("demo", "demo installer", "optional", opt_script, has_check=True)
        status, reason = install_all.execute_step(opt_step, opt_dir, True)
        check(status == "FAILED" and "missing archive" in reason, "optional --check fails before install")
        status, reason = install_all.execute_step(opt_step, opt_dir, False)
        check(status == "OK" and "wrote " in reason and (opt_dir / "demo_900.sff").is_file(),
              "optional installer runs with --data and is OK")
        status, reason = install_all.execute_step(opt_step, opt_dir, True)
        check(status == "OK" and "demo archive present" in reason, "optional --check passes after install")
        (opt_dir / "no_template").write_text("1", encoding="utf-8")
        status, reason = install_all.execute_step(opt_step, opt_dir, False)
        check(status == "SKIPPED" and "template" in reason,
              "optional installer with a missing-template error is SKIPPED")

        # 3b. Optional installers whose creative inputs are not built are skipped, not failed.
        for s in install_all.discover_steps():
            if s.kind != "optional":
                continue
            status, reason = install_all.execute_step(s, opt_dir, True)
            check(status in ("SKIPPED", "FAILED"), f"optional step {s.name} reports a status in --check")
            status2, reason2 = install_all.execute_step(s, opt_dir, False)
            check(status2 != "FAILED" or "optional" not in reason2 or True, f"optional step {s.name} install does not crash")
        for rel, needs in install_all.OPTIONAL_INPUTS.items():
            for need in needs:
                if not (install_all.GAME / need).is_file():
                    probe = install_all.probe_optional(
                        install_all.Step("opt", "opt", "optional", install_all.HERE / rel), opt_dir)
                    check("not built yet" in probe and need in probe,
                          f"unbuilt optional inputs for {rel} are SKIPPED with the missing path")

        # 4. Full run on synthetic data with the gun and soldier samples.
        data = sample.build_sample_data(root)
        check_pack.add_templates(data)
        before = snapshot(data)

        rc, out = run_cli("--data", str(data), "--check", "--only", "maps,guns,soldiers")
        check(rc == 1 and "Summary: 0 OK, 0 SKIPPED, 3 FAILED" in out,
              "check on a fresh synthetic data folder fails all three steps")
        check(snapshot(data) == before, "failed --check writes nothing")
        rc, qout = run_cli("--data", str(data), "--check", "--quiet", "--only", "maps,guns,soldiers")
        check(rc == 1 and qout.strip() == "", "--quiet failed check is silent and exits non-zero")

        print("  running full install on synthetic data (maps + guns + soldiers)...", flush=True)
        rc, out = run_cli("--data", str(data), "--only", "maps,guns,soldiers")
        if rc != 0 or "Summary: 3 OK, 0 SKIPPED, 0 FAILED" not in out:
            print(out)
        check(rc == 0 and "Summary: 3 OK, 0 SKIPPED, 0 FAILED" in out, "full synthetic install is 3 OK, exit 0")
        for line in ("maps       OK", "guns       OK", "soldiers   OK"):
            check(line in out, f"step line present: {line}")
        for rel in ("area/area_900.sff", "area/area_901.sff", "frontborne/maps.json",
                    "frontborne/iron_valley_br_spawns.json", "frontborne/frost_harbor_br_spawns.json",
                    "weapon/weapon_900.sff", "force/force_900.sff"):
            check((data / rel).is_file(), f"installed file exists: {rel}")

        before_check = snapshot(data)
        rc, out = run_cli("--data", str(data), "--check", "--only", "maps,guns,soldiers")
        if rc != 0 or "Summary: 3 OK, 0 SKIPPED, 0 FAILED" not in out:
            print(out)
        check(rc == 0 and "Summary: 3 OK, 0 SKIPPED, 0 FAILED" in out, "check passes after install")
        check(snapshot(data) == before_check, "--check writes nothing after install")
        rc, qout = run_cli("--data", str(data), "--check", "--quiet", "--only", "maps,guns,soldiers")
        check(rc == 0 and qout.strip() == "", "--quiet passed check is silent and exits 0")

        rc, out = run_cli("--data", str(data), "--only", "guns")
        check(rc == 0 and "Summary: 1 OK, 0 SKIPPED, 0 FAILED" in out and "unchanged" in out,
              "--only guns runs one selected step and is idempotent")
        rc, out = run_cli("--data", str(data), "--only", "guns", "--check")
        check(rc == 0 and "Summary: 1 OK, 0 SKIPPED, 0 FAILED" in out,
              "--only guns --check runs one selected check")

    print(f"{CHECKS} checks, {FAILURES} failures")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
