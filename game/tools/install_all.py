#!/usr/bin/env python3
"""Install or check every optional Frontborne content pack in one step.

  py -3 game/tools/install_all.py [--data DIR] [--check] [--only maps,guns,soldiers] [--quiet]

Steps (in this order):
  maps      game/tools/mapgen.py --all --install <data>
            writes <data>/area/area_900.sff, <data>/area/area_901.sff and <data>/frontborne/*
  guns      game/tools/gunmodel/install_guns.py --data <data>
            writes <data>/weapon/weapon_900.sff
  soldiers  game/tools/soldiermodel/install_soldiers.py --data <data>
            writes <data>/force/force_900.sff

Optional future installers under game/tools/<name>/install*.py are picked up automatically.
They must accept --data <data> (and should accept --check).

The installer never deletes or edits shipped game files. It only runs the installers above,
which write their own higher-numbered archives. --check changes nothing. Each step prints one
line with OK, SKIPPED or FAILED and the reason, then a short summary. Exit code is 0 only when
no step failed. --quiet prints nothing (the exit code and the caller's warning carry the result).

Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent          # game/tools
GAME = HERE.parent                              # game
DEFAULT_DATA = GAME / "bin" / "data"
MAPS_DIR = GAME / "maps"
DEV_DIR = GAME / "devconsole"
SOLDIER_SAMPLE = DEV_DIR / "sample_soldier_v3"

# Template weapon folders the pack guns borrow rigs/hands/clips from (gen_pack.PACK templates).
GUN_TEMPLATES = ("mp5", "m870", "awp", "m249", "glock23", "aug")
SOLDIER_TEMPLATE = "delta"

STATUS_WIDTH = 7


@dataclass
class Step:
    name: str
    title: str
    kind: str               # maps, guns, soldiers, optional
    script: Path
    has_check: bool = True
    source: str = ""


def _normalise(text: str, limit: int = 320) -> str:
    line = re.sub(r"\s+", " ", str(text)).strip()
    if len(line) > limit:
        line = line[: limit - 3].rstrip() + "..."
    return line


def _output_lines(output: str) -> list[str]:
    return [_normalise(line, 1000) for line in output.splitlines() if line.strip()]


def _failure_reason(output: str, returncode: int) -> str:
    lines = _output_lines(output)
    if not lines:
        return f"exit code {returncode}"
    return _normalise(" ".join(lines[-3:]))


def _success_reason(output: str, kind: str) -> str:
    lines = _output_lines(output)
    for line in lines:
        if line.upper().startswith("OK:"):
            return _normalise(line[3:].strip() or "check passed")
    for line in lines:
        if line.startswith("wrote ") or line.startswith("unchanged "):
            return line
    if kind == "maps":
        for line in lines:
            if line.startswith("installed into "):
                return line
    if lines:
        return lines[-1]
    return "done"


def _script_supports_check(script: Path) -> bool:
    try:
        return "--check" in script.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def _known_steps() -> list[Step]:
    return [
        Step("maps", "generated maps", "maps", HERE / "mapgen.py", has_check=True),
        Step("guns", "pack guns", "guns", HERE / "gunmodel" / "install_guns.py",
             has_check=_script_supports_check(HERE / "gunmodel" / "install_guns.py")),
        Step("soldiers", "soldier looks", "soldiers", HERE / "soldiermodel" / "install_soldiers.py",
             has_check=_script_supports_check(HERE / "soldiermodel" / "install_soldiers.py")),
    ]


def discover_steps() -> list[Step]:
    """Known steps plus optional game/tools/<name>/install*.py installers that exist."""
    steps = _known_steps()
    known = {step.script.resolve() for step in steps}
    used = {step.name for step in steps}
    for folder in sorted(p for p in HERE.iterdir() if p.is_dir()):
        for script in sorted(folder.glob("install*.py")):
            if script.name == "install_all.py" or script.resolve() in known:
                continue
            name = folder.name
            if name in used:
                name = f"{folder.name}-{script.stem}"
            used.add(name)
            steps.append(Step(
                name=name,
                title=f"{folder.name} installer ({script.stem})",
                kind="optional",
                script=script,
                has_check=_script_supports_check(script),
                source=f"game/tools/{folder.name}/{script.name}",
            ))
    return steps


def _run(cmd: list[str], cwd: Path) -> tuple[int, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"        # --check must not write .pyc files
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return proc.returncode, proc.stdout or ""
    except OSError as exc:
        return 1, str(exc)


def _python_cmd() -> list[str]:
    return [sys.executable, "-B"]


# -- template data probes used before an install (skip, do not crash) ---------

def _data_index(data: Path):
    dev = str(DEV_DIR)
    if dev not in sys.path:
        sys.path.insert(0, dev)
    import sfregistry as sr
    return sr, sr.DataIndex(data)


def probe_maps(data: Path) -> str:
    if not list(MAPS_DIR.glob("*.json")):
        return f"no map sources in {MAPS_DIR}"
    if not (data / "area").is_dir():
        return f"required template data not present: {data} has no area/ folder"
    return ""


def probe_guns(data: Path) -> str:
    try:
        sr, index = _data_index(data)
        have = {s["id"] for s in sr.weapon_sets(index) if s.get("gun")}
    except Exception as exc:  # noqa: BLE001 - a missing data folder must be a skip, not a crash
        return f"required template data not present: {_normalise(exc)}"
    missing = [t for t in GUN_TEMPLATES if t not in have]
    if missing:
        return "required template weapon folders missing: " + ", ".join(missing)
    return ""


def probe_soldiers(data: Path) -> str:
    if not (SOLDIER_SAMPLE / "delta_skeleton.json").is_file() or \
            not (SOLDIER_SAMPLE / "build_v3.py").is_file():
        return f"required soldier sample data not present: {SOLDIER_SAMPLE}"
    try:
        sr, index = _data_index(data)
        sets = {s["id"]: s for s in sr.force_sets(index)}
    except Exception as exc:  # noqa: BLE001
        return f"required template data not present: {_normalise(exc)}"
    tmpl = sets.get(SOLDIER_TEMPLATE)
    if tmpl is None or not tmpl.get("bone"):
        return f"required template force {SOLDIER_TEMPLATE!r} missing from {data / 'force'}"
    return ""


# -- check mode for the map step (mapgen has no --check flag) -----------------

def _expected_maps() -> tuple[list[tuple[str, bool]], list[str]]:
    maps: list[tuple[str, bool]] = []
    problems: list[str] = []
    sources = sorted(MAPS_DIR.glob("*.json"))
    if not sources:
        return [], [f"no map sources in {MAPS_DIR}"]
    for src in sources:
        try:
            doc = json.loads(src.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append(f"{src.name}: cannot read map source ({exc})")
            continue
        mid = doc.get("id")
        if not isinstance(mid, str) or not mid:
            problems.append(f"{src.name}: map source has no id")
            continue
        modes = [str(m).lower() for m in doc.get("modes", [])]
        maps.append((mid, "battleroyale" in modes))
    return maps, problems


def check_maps(data: Path) -> tuple[bool, list[str]]:
    """Read-only check of the installed map archive, maps.json, BR spawn files and texture pack."""
    problems: list[str] = []
    expected, source_problems = _expected_maps()
    problems += source_problems

    archive = data / "area" / "area_900.sff"
    keys: set[str] | None = None
    if not archive.is_file():
        problems.append(f"missing archive {archive}")
    else:
        try:
            tools = str(HERE)
            if tools not in sys.path:
                sys.path.insert(0, tools)
            from mapgen_lib.formats import read_sff
            entries = read_sff(archive.read_bytes())
            keys = {name.replace("\\", "/").lower() for name, _blob in entries}
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{archive}: cannot read archive ({_normalise(exc)})")
    if keys is not None:
        for mid, _br in expected:
            folder = f"ground/sf_m_{mid}"
            needed = (
                f"{folder}/sf_m_{mid}.map",
                f"{folder}/sf_m_{mid}.msf",
                f"{folder}/sf_m_{mid}_c.cft",
                f"{folder}/sf_m_{mid}.xml",
                f"world/sf_m_{mid}.wld",
            )
            for key in needed:
                if key not in keys:
                    problems.append(f"{mid}: missing archive entry {key}")

    maps_json = data / "frontborne" / "maps.json"
    if not maps_json.is_file():
        problems.append(f"missing {maps_json}")
    else:
        try:
            doc = json.loads(maps_json.read_text(encoding="utf-8"))
            if doc.get("format") != "frontborne.maps.v1":
                problems.append(f"{maps_json}: unexpected format {doc.get('format')!r}")
            installed = {m.get("id") for m in doc.get("maps", []) if isinstance(m, dict)}
            for mid, _br in expected:
                if mid not in installed:
                    problems.append(f"{mid}: missing from frontborne/maps.json")
        except (OSError, ValueError) as exc:
            problems.append(f"{maps_json}: cannot read ({_normalise(exc)})")

    for mid, is_br in expected:
        if not is_br:
            continue
        spawns = data / "frontborne" / f"{mid}_br_spawns.json"
        if not spawns.is_file():
            problems.append(f"{mid}: missing {spawns}")
            continue
        try:
            doc = json.loads(spawns.read_text(encoding="utf-8"))
            if doc.get("map") != mid:
                problems.append(f"{spawns}: map is {doc.get('map')!r}, expected {mid!r}")
        except (OSError, ValueError) as exc:
            problems.append(f"{spawns}: cannot read ({_normalise(exc)})")

    texture_pack = data / "area" / "area_901.sff"
    if not texture_pack.is_file() or texture_pack.stat().st_size == 0:
        problems.append(f"missing texture pack {texture_pack}")

    return not problems, problems


# -- running one step ---------------------------------------------------------

def _install_command(step: Step, data: Path) -> list[str]:
    if step.kind == "maps":
        return _python_cmd() + [str(step.script), "--all", "--install", str(data)]
    return _python_cmd() + [str(step.script), "--data", str(data)]


def _check_command(step: Step, data: Path) -> list[str]:
    return _python_cmd() + [str(step.script), "--data", str(data), "--check"]


# Optional installers whose inputs are creative builds made by separate tools (Blender
# pipeline / authoring scripts), not stored in the repo. Until those inputs exist the step is
# SKIPPED with the exact missing path, instead of failing the whole check.
OPTIONAL_INPUTS = {
    "m4a1/install_m4a1.py": ("assets/m4a1/export/sf_a_g_m4a1.lma",),
    "m4a1_anim/install.py": ("tools/m4a1_anim/out/clips/sf_a_m_m4a1_draw.LMA",),
}


def probe_optional(step: Step, data: Path) -> str:
    if step.kind != "optional":
        return ""
    try:
        rel = step.script.resolve().relative_to(HERE.resolve()).as_posix()
    except ValueError:
        rel = step.script.name
    needs = OPTIONAL_INPUTS.get(rel)
    if needs:
        missing = [p for p in needs if not (GAME / p).is_file()]
        if missing:
            return ("optional content inputs are not built yet (missing " + ", ".join(missing) +
                    "); run that tool's own build script first. Skipped.")
    if step.script.name == "install_remakes.py":
        # The gun-remake install overrides the shipped m4a1 folder, so that folder must exist.
        try:
            sr, index = _data_index(data)
            if not any(s["id"] == "m4a1" for s in sr.weapon_sets(index)):
                return "required template data not present: data has no shipped m4a1 weapon folder"
        except Exception as exc:  # noqa: BLE001 - missing data is a skip, not a crash
            return f"required template data not present: {exc}"
    return ""


def execute_step(step: Step, data: Path, check: bool) -> tuple[str, str]:
    """Returns (status, reason); status is OK, SKIPPED or FAILED."""
    if not step.script.is_file():
        return "SKIPPED", f"installer not present: {step.script}"

    probe = probe_optional(step, data)
    if probe:
        return "SKIPPED", probe

    if check:
        if step.kind == "maps":
            ok, problems = check_maps(data)
            if ok:
                expected, _ = _expected_maps()
                return "OK", f"all {len(expected)} maps, BR spawn files and texture pack installed"
            return "FAILED", _normalise("; ".join(problems))
        if not step.has_check:
            return "SKIPPED", f"{step.source or step.script.name} has no --check mode"
        rc, out = _run(_check_command(step, data), GAME)
        if rc == 0:
            return "OK", _success_reason(out, step.kind)
        return "FAILED", _failure_reason(out, rc)

    probe = ""
    if step.kind == "maps":
        probe = probe_maps(data)
    elif step.kind == "guns":
        probe = probe_guns(data)
    elif step.kind == "soldiers":
        probe = probe_soldiers(data)
    if probe:
        return "SKIPPED", probe

    rc, out = _run(_install_command(step, data), GAME)
    if rc != 0:
        reason = _failure_reason(out, rc)
        # An unknown optional installer may report missing template data itself.
        if step.kind == "optional":
            low = out.lower()
            if "template" in low and any(word in low for word in ("missing", "not found", "not present")):
                return "SKIPPED", reason
        return "FAILED", reason

    # The map command can return 0 when mapgen installed the maps but texgen failed.
    # Check its outputs so the step line is trustworthy.
    if step.kind == "maps":
        ok, problems = check_maps(data)
        if not ok:
            return "FAILED", "maps command finished but output check failed: " + _normalise("; ".join(problems))
    return "OK", _success_reason(out, step.kind)


def _parse_only(text: str, steps: list[Step]) -> tuple[list[Step] | None, str]:
    names = [part.strip().lower() for part in text.split(",") if part.strip()]
    if not names:
        return None, "--only needs at least one step name"
    by_name = {step.name.lower(): step for step in steps}
    unknown = [name for name in names if name not in by_name]
    if unknown:
        return None, "unknown step(s) in --only: " + ", ".join(unknown) + \
            "; available: " + ", ".join(step.name for step in steps)
    selected: list[Step] = []
    seen: set[str] = set()
    for name in names:
        if name not in seen:
            seen.add(name)
            selected.append(by_name[name])
    return selected, ""


def _resolve_data(raw: str) -> tuple[Path | None, str]:
    if raw:
        data = Path(raw).expanduser()
        if not data.is_absolute():
            data = (Path.cwd() / data).resolve()
        if not data.is_dir():
            return None, f"data folder not found: {data}"
        return data, ""
    if not DEFAULT_DATA.is_dir():
        return None, (
            f"default data folder not found: {DEFAULT_DATA}\n"
            "Pass --data <game data folder>, for example "
            "--data C:\\path\\to\\play-soldier-front\\data"
        )
    return DEFAULT_DATA.resolve(), ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Install or check every optional Frontborne content pack in one step.")
    ap.add_argument("--data", default="",
                    help="game data folder (default: game\\bin\\data)")
    ap.add_argument("--check", action="store_true",
                    help="verify only, change nothing")
    ap.add_argument("--only", default="",
                    help="comma-separated steps to run, e.g. maps,guns,soldiers")
    ap.add_argument("--quiet", action="store_true",
                    help="print nothing; use the exit code")
    args = ap.parse_args(argv)

    data, error = _resolve_data(args.data)
    if data is None:
        print("install_all: " + error, file=sys.stderr)
        return 2

    steps = discover_steps()
    if args.only:
        selected, error = _parse_only(args.only, steps)
        if selected is None:
            print("install_all: " + error, file=sys.stderr)
            return 2
    else:
        selected = steps

    results: list[tuple[Step, str, str]] = []
    for step in selected:
        status, reason = execute_step(step, data, args.check)
        results.append((step, status, reason))

    failed = sum(1 for _s, status, _r in results if status == "FAILED")
    skipped = sum(1 for _s, status, _r in results if status == "SKIPPED")
    ok = sum(1 for _s, status, _r in results if status == "OK")

    if not args.quiet:
        mode = "check" if args.check else "install"
        print(f"Frontborne optional content {mode} - data: {data}")
        for step, status, reason in results:
            print(f"{step.name:<10} {status:<{STATUS_WIDTH}} {_normalise(reason)}")
        print(f"Summary: {ok} OK, {skipped} SKIPPED, {failed} FAILED")
        if failed:
            print("Run the same command without --check to install the missing content.")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
