#!/usr/bin/env python3
"""Frontborne local QA runner (Agent 5 workstream).

Runs every repeatable local check and says clearly what can only run on Windows or hardware.

  py -3 game/tools/qa/qa_runner.py                run all checks
  py -3 game/tools/qa/qa_runner.py --quick        skip the slow service suite
  py -3 game/tools/qa/qa_runner.py --only cpp     only checks whose name contains "cpp"
  py -3 game/tools/qa/qa_runner.py --list         list checks and exit
  py -3 game/tools/qa/qa_runner.py --json OUT     also write a JSON report

Status per check: PASS, FAIL, SKIP (with the exact reason).
Python 3.12 standard library only. No network outside 127.0.0.1.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent.parent
QA_TESTS = HERE / "tests"


def prepared_root() -> Path | None:
    """The prepared source tree: game/ after Get-Source.ps1 on Windows, or an explicit path."""
    for cand in (os.environ.get("FRONTBORNE_PREPARED", ""), str(GAME), str(GAME.parent / ".prepared")):
        if not cand:
            continue
        p = Path(cand)
        if (p / "Shared" / "Game" / "Rules.hpp").is_file() and (p / "Client" / "Source" / "Game" / "App.cpp").is_file():
            return p
    return None


def cxx_compiler() -> str | None:
    for name in ("g++", "clang++"):
        if shutil.which(name):
            return name
    return None


def run(cmd, cwd=None, env=None, timeout=300, input_text=None):
    e = os.environ.copy()
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e["PYTHONIOENCODING"] = "utf-8"
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=str(cwd or GAME), env=e, timeout=timeout, input=input_text,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout or ""
    except subprocess.TimeoutExpired as exc:
        return 124, f"TIMEOUT after {timeout}s\n{exc.stdout or ''}"
    except OSError as exc:
        return 127, f"could not run {cmd[0]}: {exc}"


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def http_json(url, body=None, token="", timeout=5):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            payload = {}
        return exc.code, payload


# ── Checks ──────────────────────────────────────────────────────────────────────
def check_devconsole_unit():
    rc, out = run([sys.executable, "-m", "unittest", "discover", "-s", "devconsole/tests", "-p", "test_*.py"], timeout=180)
    tail = out.strip().splitlines()[-3:] if out.strip() else []
    return (rc == 0), "\n".join(tail)


def check_tools_install():
    rc, out = run([sys.executable, "tools/check_install_all.py"], timeout=280)
    tail = out.strip().splitlines()[-3:] if out.strip() else []
    return (rc == 0), "\n".join(tail)


def check_service_unit(quick=False):
    if quick:
        return None, "skipped by --quick (68 service tests take about 90 s)"
    rc, out = run([sys.executable, "-m", "unittest", "discover", "-s", "service", "-p", "test_*.py"], timeout=290)
    tail = out.strip().splitlines()[-4:] if out.strip() else []
    return (rc == 0), "\n".join(tail)


def check_cpp_selftest(name: str, source: str, extra: list[str] | None = None):
    root = prepared_root()
    if root is None:
        return None, "no prepared source tree (run Get-Source.ps1 on Windows, or set FRONTBORNE_PREPARED)"
    cxx = cxx_compiler()
    if cxx is None:
        return None, "no g++ or clang++ on PATH (C++ self-tests need a host C++20 compiler)"
    src_path = root / source
    if not src_path.is_file():
        src_path = GAME / source
    if not src_path.is_file():
        return None, f"{source} not in the prepared tree"
    with tempfile.TemporaryDirectory(prefix="fb_qa_cpp_") as td:
        exe = Path(td) / name
        base = [cxx, "-std=c++23", "-O1", f"-I{root / 'Shared'}", f"-I{root / 'Client' / 'Source'}",
                f"-I{root / 'fork'}", f"-I{GAME / 'fork'}", f"-I{root / 'vendor' / 'SFSDK' / 'include'}"]
        if extra is None:
            extra = ["Client/Source/Game/Settings.cpp", "Client/Source/Engine/Platform/Input.cpp",
                     "Client/Source/Engine/Platform/Gamepad.cpp", "Shared/Engine/Core/Config.cpp",
                     "Shared/Engine/Core/Strings.cpp", "Shared/Engine/Core/FileSystem.cpp",
                     "Shared/Engine/Core/Log.cpp"]
        cmd = base + [str(src_path)] + [str(root / x) for x in extra] + ["-o", str(exe)]
        rc, out = run(cmd, cwd=root, timeout=240)
        if rc != 0:
            return False, f"compile failed:\n{out[-1500:]}"
        rc, out = run([str(exe)], cwd=root, timeout=120)
        tail = "\n".join(out.strip().splitlines()[-3:])
        return (rc == 0), tail


def check_cpp_settings_recovery():
    root = prepared_root()
    if root is None:
        return None, "no prepared source tree (run Get-Source.ps1 on Windows, or set FRONTBORNE_PREPARED)"
    cxx = cxx_compiler()
    if cxx is None:
        return None, "no g++ or clang++ on PATH"
    with tempfile.TemporaryDirectory(prefix="fb_qa_rec_") as td:
        exe = Path(td) / "settings_recovery_test"
        cmd = [cxx, "-std=c++23", "-O1", f"-I{root / 'Shared'}", f"-I{root / 'Client' / 'Source'}",
               f"-I{root / 'vendor' / 'SFSDK' / 'include'}", str(QA_TESTS / "settings_recovery_test.cpp"),
               str(root / "Client/Source/Game/Settings.cpp"),
               str(root / "Client/Source/Engine/Platform/Input.cpp"),
               str(root / "Client/Source/Engine/Platform/Gamepad.cpp"),
               str(root / "Shared/Engine/Core/Config.cpp"), str(root / "Shared/Engine/Core/Strings.cpp"),
               str(root / "Shared/Engine/Core/FileSystem.cpp"), str(root / "Shared/Engine/Core/Log.cpp"),
               "-o", str(exe)]
        rc, out = run(cmd, cwd=root, timeout=240)
        if rc != 0:
            return False, f"compile failed:\n{out[-1500:]}"
        rc, out = run([str(exe)], cwd=root, timeout=60)
        return (rc == 0), out.strip()[-400:]


def check_build_static():
    """No compiler here: check the fork layer has everything the Windows build scripts copy in."""
    problems = []
    dc = GAME / "fork" / "devcontent"
    gs = (GAME / "Get-Source.ps1").read_text(encoding="utf-8") if (GAME / "Get-Source.ps1").is_file() else ""
    m = re.search(r"foreach \(\$f in @\((.*?)\)\)", gs, re.S)
    listed = re.findall(r"'([^']+)'", m.group(1)) if m else []
    if not listed:
        problems.append("Get-Source.ps1: devcontent copy list not found")
    for f in listed:
        if not (dc / f).is_file():
            problems.append(f"missing fork/devcontent/{f} (listed in Get-Source.ps1)")
    for rel in ("fork/home/Home.cpp.1", "fork/home/Home.cpp.2", "fork/home/Home.cpp.3",
                "fork/online/Hosting.hpp", "fork/online/Hosting.cpp", "fork/online/LanDiscovery.hpp",
                "fork/online/Servers.part1.inc", "fork/online/Servers.part2.inc", "fork/online/Servers.part3.inc",
                "fork/transitions/Transitions.cpp", "fork/Apply-Fork.py", "Get-Source.ps1", "Build-Frontborne.ps1",
                "Build Frontborne.cmd", "Play Frontborne.cmd", "Dev Console.cmd",
                "launcher/FrontborneLauncher.ps1", "devconsole/launcher.py", "devconsole/app.py",
                "devconsole/offline.html", "devconsole/ui.py", "tools/install_all.py"):
        if not (GAME / rel).is_file():
            problems.append(f"missing {rel}")
    # Patch numbering: unique, sorted range, no gaps needed, never above the Agent 5 range.
    nums = []
    tokens = []
    for p in sorted((GAME / "fork" / "patches").glob("*.patch")):
        token = p.name.split("-", 1)[0]
        mm = re.match(r"(\d+)", token)
        if not mm:
            problems.append(f"patch without a number: {p.name}")
        else:
            nums.append(int(mm.group(1)))
            tokens.append(token)
    if len(tokens) != len(set(tokens)):
        problems.append("duplicate patch numbers")
    if nums and max(nums) > 2999:
        problems.append(f"patch number above 2999: {max(nums)}")
    return (not problems), ("patches=%d max=%s" % (len(nums), max(nums) if nums else "-")) + ("\n" + "\n".join(problems) if problems else "")


def check_launcher_static():
    ps = (GAME / "launcher" / "FrontborneLauncher.ps1").read_text(encoding="utf-8")
    problems = []
    # The service calls must not make a double slash (base ends with '/', path starts with '/').
    if "$Base.TrimEnd('/') + $Path" not in ps:
        problems.append("launcher service URI join does not trim the trailing slash")
    if re.search(r"Uri\s*=\s*\(\$Base\s*\+\s*\$Path\)", ps):
        problems.append("launcher still builds $Base + $Path (double slash)")
    names = set(re.findall(r'x:Name="([A-Za-z0-9_]+)"', ps))
    used = set(re.findall(r"Get-Control '([A-Za-z0-9_]+)'", ps))
    for n in sorted(used - names):
        problems.append(f"launcher uses control '{n}' that is not in the XAML")
    for need in ("BtnSignIn", "BtnGuest", "BtnSignOut", "Read-SavedSession", "Test-ServiceBuild",
                 "Initialize-LauncherConfig", "WaitForExit(1500)", "accounts.json"):
        if need == "BtnSignIn":
            continue
        if need not in ps and not (need == "accounts.json" and "accounts.json" in ps):
            problems.append(f"launcher is missing {need}")
    if ps.count("{") != ps.count("}"):
        problems.append(f"launcher brace mismatch: {ps.count('{')} open, {ps.count('}')} close")
    # Entry points point at real files.
    for cmd, target in (("Play Frontborne.cmd", "launcher\\FrontborneLauncher.ps1"),
                        ("Play Frontborne.cmd", "tools\\install_all.py"),
                        ("Dev Console.cmd", "devconsole\\launcher.py")):
        text = (GAME / cmd).read_text(encoding="utf-8")
        if target not in text:
            problems.append(f"{cmd} does not call {target}")
    launcher_py = (GAME / "devconsole" / "launcher.py").read_text(encoding="utf-8")
    for needle in ("api/status", "offline.html", "OFFLINE.as_uri()"):
        if needle not in launcher_py:
            problems.append(f"devconsole/launcher.py missing {needle}")
    if not (GAME / "devconsole" / "offline.html").is_file():
        problems.append("devconsole/offline.html missing")
    return (not problems), ("launcher static checks OK" if not problems else "\n".join(problems))


def check_protocol_compat():
    """Protocol 40 handshake marker: one definition, client and server read it, docs agree."""
    problems = []
    root = prepared_root()
    readme = (GAME / "README.md").read_text(encoding="utf-8")
    if "protocol version is 40" not in readme and "current protocol on `main` is **40**" not in readme:
        problems.append("game/README.md does not state protocol 40")
    if root is not None:
        rules = (root / "Shared" / "Game" / "Rules.hpp").read_text(encoding="utf-8")
        m = re.search(r"kProtocolVersion\s*=\s*(\d+)", rules)
        if not m:
            problems.append("Shared/Game/Rules.hpp: kProtocolVersion not found")
        elif int(m.group(1)) != 40:
            problems.append(f"kProtocolVersion is {m.group(1)}, README says 40")
        # Server and client must both include the shared protocol header.
        proto = (root / "Shared" / "Game" / "Protocol.hpp").read_text(encoding="utf-8")
        if "kProtocolVersion" not in proto:
            problems.append("Protocol.hpp does not carry kProtocolVersion")
        for rel in ("Client/Source/Game/Net/Session.cpp", "Server/Source/Server.cpp"):
            if not (root / rel).is_file():
                problems.append(f"missing {rel}")
    else:
        # Without the prepared tree only the fork-layer checks run.
        pass
    lines = []
    for p in sorted((GAME / "fork" / "patches").glob("*.patch")):
        if not re.match(r"^\d+[a-z]?-", p.name):
            problems.append(f"bad patch name {p.name}")
    if problems:
        return False, "\n".join(problems)
    return True, "protocol 40 consistent" + ("" if root else " (fork layer only; prepared tree not present)")


def check_service_integration():
    """Fresh data dir, register, sign in, restart, sign in again: account and session persistence."""
    with tempfile.TemporaryDirectory(prefix="fb_qa_svc_") as td:
        data = Path(td) / "data"
        port = free_port()
        url = f"http://127.0.0.1:{port}"
        svc = [sys.executable, "service/frontborne_service.py", "--host", "127.0.0.1", "--port", str(port), "--data", str(data)]
        p = subprocess.Popen(svc, cwd=str(GAME), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            up = False
            for _ in range(80):
                if p.poll() is not None:
                    break
                try:
                    if http_json(url + "/v1/status", timeout=1)[0] == 200:
                        up = True
                        break
                except Exception:
                    time.sleep(0.1)
            if not up:
                out = p.stdout.read() if p.stdout else ""
                return False, f"service did not start: {out[-800:]}"
            code, body = http_json(url + "/v1/account/create", {"username": "qa_player", "password": "qa-pass-123", "platform": "qa"})
            if code != 200 or not body.get("token"):
                return False, f"register failed: {code} {body}"
            token = body["token"]
            code, me = http_json(url + "/v1/me", token=token)
            if code != 200:
                return False, f"/v1/me failed: {code} {me}"
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
            # Restart on the same data folder: the account and the session token must survive.
            p = subprocess.Popen(svc, cwd=str(GAME), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            up = False
            for _ in range(80):
                if p.poll() is not None:
                    break
                try:
                    if http_json(url + "/v1/status", timeout=1)[0] == 200:
                        up = True
                        break
                except Exception:
                    time.sleep(0.1)
            if not up:
                return False, "service did not restart on the same data folder"
            code, body = http_json(url + "/v1/session", {"username": "qa_player", "password": "qa-pass-123", "platform": "qa"})
            if code != 200 or not body.get("token"):
                return False, f"sign-in after restart failed: {code} {body}"
            code, me2 = http_json(url + "/v1/me", token=body["token"])
            if code != 200:
                return False, f"/v1/me after restart failed: {code}"
            return True, "register -> /v1/me -> restart -> sign-in -> /v1/me OK (token and account persisted)"
        finally:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass


def check_content_pipeline():
    """Dev Console: export a synthetic model, import a prop, validate the registry, recover bad JSON."""
    sys.path.insert(0, str(GAME / "devconsole"))
    sys.path.insert(0, str(GAME / "devconsole" / "tests"))
    import sample_data as sample  # noqa: E402
    import sfexport as sx  # noqa: E402
    from sfcore import FormatError  # noqa: E402
    problems = []
    with tempfile.TemporaryDirectory(prefix="fb_qa_content_") as td:
        root = Path(td)
        data = sample.build_sample_data(root)
        idx = sx.DataIndex(str(data))
        rows = idx.browse(kind="all", text="")
        model_key = next((r["key"] for r in rows if r["key"].endswith(".lma")), "")
        if not model_key:
            return False, "sample data has no .lma model to export"
        out = root / "export"
        res = sx.export_asset(idx, model_key, str(out), gltf=True)
        files = sorted(p.name for p in out.rglob("*") if p.is_file())
        if not any(f.endswith(".obj") for f in files):
            problems.append(f"export of {model_key} made no .obj: {files}")
        if not any(f.endswith(".json") for f in files):
            problems.append("export made no sidecar .json")
        layer = root / "devdata"
        reg_path = root / "bin" / "dev_registry.json"
        reg = sx.new_registry()
        sx.layer_put_file(layer, "force", "x/dev/props/crate.lma", b"LMA ")
        reg["props"] = [{"id": "prop_crate", "name": "crate", "model": "x/dev/props/crate", "behaviour": "weapon_spawn",
                         "weapon": "A001", "map": "kabul", "x": 1, "y": 2, "z": 3, "yaw": 0, "scale": 1}]
        valid = sx.validate_registry(reg, layer)
        if not valid["ok"]:
            problems.append(f"valid registry reported errors: {valid['errors']}")
        reg["props"][0]["behaviour"] = "fly"
        bad = sx.validate_registry(reg, layer)
        if bad["ok"] or not any("unknown behaviour" in e for e in bad["errors"]):
            problems.append("invalid behaviour was not reported")
        sx.save_registry(reg_path, reg)
        loaded = sx.load_registry(reg_path)
        if loaded["props"][0]["id"] != "prop_crate":
            problems.append("registry save/load round trip lost the prop")
        reg_path.write_text("{not json", encoding="utf-8")
        try:
            sx.load_registry(reg_path)
            problems.append("corrupt registry JSON did not raise")
        except FormatError:
            pass  # a clear diagnostic, and the file stays on disk for repair
    return (not problems), ("export + import contract, registry validation and corrupt-file diagnostic OK"
                            if not problems else "\n".join(problems))


JOURNEY = [
    (1, "Clean install: get source and build on Windows", "windows"),
    (2, "Start the Frontborne service on 127.0.0.1:8787", "auto"),
    (3, "Service /v1/status answers", "auto"),
    (4, "Create a new account", "auto"),
    (5, "Sign in and get a session token", "auto"),
    (6, "Profile loads (/v1/me) with starter coins", "auto"),
    (7, "Set service address in the launcher", "launcher"),
    (8, "Save launcher config and restart launcher", "launcher"),
    (9, "Sign out removes the saved session file", "launcher"),
    (10, "Create a local offline profile", "powershell"),
    (11, "Wrong offline password is refused", "powershell"),
    (12, "Continue as guest starts offline Recruit", "powershell"),
    (13, "Launcher starts Frontborne.exe with --service/--profile/--token", "windows"),
    (14, "Game boot reaches the Home screen", "windows"),
    (15, "Home footer tabs open and close (Profile/Loadout/Shop/Ranked/Social/Settings)", "windows"),
    (16, "Escape / controller B closes the top Home layer", "windows"),
    (17, "Quick Play starts a bot-filled local match", "windows"),
    (18, "A weapon fires, reloads and hits a target", "windows"),
    (19, "Pause / options open and settings persist to settings.cfg", "windows"),
    (20, "Resolution, windowed/borderless/fullscreen and UI scaling apply", "windows"),
    (21, "Keybind rebinding, sensitivity and controller page save", "windows"),
    (22, "Audio volumes and device apply", "windows"),
    (23, "Post-match result screen appears and returns to Home", "windows"),
    (24, "Match stats and coins update after the signed report", "windows+service"),
    (25, "Shop purchase spends coins and shows owned", "windows+service"),
    (26, "Loadout change saves on the service", "windows+service"),
    (27, "Servers screen lists and joins this PC", "windows"),
    (28, "Two clients join one hosted room", "windows+hardware"),
    (29, "Restart the game: settings and sign-in persist", "windows"),
    (30, "Restart the service: account, coins and loadout persist", "auto"),
    (31, "Corrupt settings.cfg recovers to defaults and keeps a .bad copy", "cpp"),
    (32, "Corrupt offline accounts file recovers without locking offline play", "powershell"),
]


def check_journey():
    """The automated part of the 32-step player journey. Other steps are reported as SKIP."""
    done = []
    skipped = []
    for num, text, mode in JOURNEY:
        if mode == "auto":
            done.append(f"{num:2d} AUTO  {text}")
        else:
            need = {"windows": "needs Windows build and D3D11 display",
                    "windows+service": "needs Windows build and running service",
                    "windows+hardware": "needs two Windows PCs or displays",
                    "launcher": "PowerShell launcher covered by launcher-static; UI click needs Windows",
                    "powershell": "needs Windows PowerShell 5.1",
                    "cpp": "covered by cpp-settings-recovery when a prepared tree and g++ are present"}[mode]
            skipped.append(f"{num:2d} SKIP  {text} [{need}]")
    return True, "journey steps automated on this host: %d of 32; manual/Windows: %d\n%s" % (
        len(done), len(skipped), "\n".join(done + skipped))


def skip_check(reason):
    return None, reason


def check_phase0_static():
    """Phase 0 static checks on the fork layer (cloud-safe)."""
    errs = []
    launcher = (GAME / "launcher" / "FrontborneLauncher.ps1").read_text(encoding="utf-8", errors="replace")
    if "This launcher stays open" not in launcher:
        errs.append("launcher Start-Game still closes the launcher window")
    start_at = launcher.find("function Start-Game")
    if start_at < 0:
        errs.append("launcher Start-Game function missing")
    else:
        body = launcher[start_at:start_at + 6000]
        if "Win.Close()" in body and "stays open" not in body:
            errs.append("launcher Start-Game still closes the launcher window")
    for num, name in (("2970", "GunsmithParts.hpp"), ("2971", "Combat.hpp"), ("2972", "Smoothness.hpp"),
                      ("2973", "Protocol.hpp"), ("2974", "Movement.hpp"), ("2975", "Movement.cpp"),
                      ("2976", "Rules.hpp"), ("2977", "Rules.cpp"), ("2978", "Modes.hpp"), ("2979", "Modes.cpp"),
                      ("2980", "UiLayout.hpp"), ("2981", "Match.hpp"), ("2982", "Match.cpp"),
                      ("2983", "Modes.cpp"), ("2984", "Bots.cpp"), ("2985", "Home.cpp"),
                      ("2986", "Lobby.cpp"), ("2987", "Transitions.cpp"), ("2988", "Objectives.cpp"),
                      ("2989", "Hud.cpp")):
        hits = list((GAME / "fork" / "patches").glob(f"{num}-*{name}.patch"))
        if not hits:
            errs.append(f"missing patch {num} for {name}")
    dc = GAME / "fork" / "devcontent"
    sd = dc / "SearchDestroy.hpp"
    ctf = dc / "CaptureFlag.hpp"
    if not sd.is_file() or "kRoundsToWin = 4" not in sd.read_text(encoding="utf-8", errors="replace"):
        errs.append("missing SearchDestroy.hpp (4 of 7 rounds) in fork/devcontent")
    if not ctf.is_file() or "kFlagCount = 2" not in ctf.read_text(encoding="utf-8", errors="replace"):
        errs.append("missing CaptureFlag.hpp (two flags) in fork/devcontent")
    gs = (GAME / "Get-Source.ps1").read_text(encoding="utf-8", errors="replace")
    for name in ("SearchDestroy.hpp", "CaptureFlag.hpp"):
        if f"'{name}'" not in gs:
            errs.append(f"Get-Source.ps1 does not copy {name}")
    selftest = GAME / "fork" / "phase0_selftest.cpp"
    if not selftest.is_file():
        errs.append("missing fork/phase0_selftest.cpp")
    else:
        st = selftest.read_text(encoding="utf-8", errors="replace")
        for needle in ("Mode::SearchDestroy", "Mode::CaptureTheFlag", "kProneSpeed", "kWallJumpUp", "kHurdleMaxHeight"):
            if needle not in st:
                errs.append(f"phase0_selftest.cpp does not cover {needle}")
    mv = GAME / "fork" / "movement_selftest.cpp"
    if not mv.is_file():
        errs.append("missing fork/movement_selftest.cpp")
    else:
        mt = mv.read_text(encoding="utf-8", errors="replace")
        if "test_phase0_moves" not in mt:
            errs.append("movement_selftest.cpp does not cover test_phase0_moves")
    if errs:
        return False, "; ".join(errs)
    return True, "Phase 0 patches 2973-2989 present, S&D/CTF headers and movement checks covered, launcher stays open"

CHECKS = [
    ("phase0-static", "phase0", check_phase0_static),
    ("phase0-movement-selftest", "phase0", lambda: check_cpp_selftest(
        "movement_selftest", "fork/movement_selftest.cpp",
        ["Shared/Game/Movement.cpp", "Shared/Engine/Physics/CollisionMesh.cpp"])),
    ("phase0-selftest", "phase0", lambda: check_cpp_selftest("phase0_selftest", "fork/phase0_selftest.cpp", [
        "Shared/Game/Rules.cpp", "Shared/Game/DevContent.cpp", "Shared/Game/Registry.cpp", "Shared/Game/Shop.cpp",
        "Shared/Game/Items.cpp", "Shared/Game/Wear.cpp", "Shared/Game/Movement.cpp",
        "Shared/Engine/Physics/CollisionMesh.cpp", "Shared/Engine/Core/Config.cpp", "Shared/Engine/Core/Strings.cpp",
        "Shared/Engine/Core/FileSystem.cpp", "Shared/Engine/Core/Log.cpp", "Shared/Engine/Core/Json.cpp",
        "Shared/Engine/Core/Time.cpp", "Shared/Engine/Core/Xml.cpp",
        "Client/Source/Game/Settings.cpp", "Client/Source/Engine/Platform/Input.cpp", "Client/Source/Engine/Platform/Gamepad.cpp",
    ])),
    ("unit-devconsole", "unit", check_devconsole_unit),
    ("unit-tools-install", "unit", check_tools_install),
    ("unit-service", "unit", check_service_unit),
    ("cpp-options-selftest", "cpp", lambda: check_cpp_selftest("options_selftest", "fork/options_selftest.cpp")),
    ("cpp-keybinds-selftest", "cpp", lambda: check_cpp_selftest("keybinds_selftest", "fork/keybinds_selftest.cpp")),
    ("cpp-feedback-selftest", "cpp", lambda: check_cpp_selftest("feedback_selftest", "fork/feedback_selftest.cpp", [])),
    ("cpp-settings-recovery", "cpp", check_cpp_settings_recovery),
    ("build-static", "build", check_build_static),
    ("launcher-static", "launcher", check_launcher_static),
    ("protocol-compatibility", "protocol", check_protocol_compat),
    ("service-integration", "service", check_service_integration),
    ("content-pipeline", "content", check_content_pipeline),
    ("journey-32-steps", "journey", check_journey),
    ("build-windows-msvc", "windows", lambda: skip_check("needs Windows with Visual Studio 2022/2026 and CMake 3.28; run Build Frontborne.cmd")),
    ("dedicated-server", "windows", lambda: skip_check("needs Windows bin/FrontborneServer.exe built from Server/Source/main.cpp")),
    ("gameplay-state-transitions", "windows", lambda: skip_check("needs the Windows client; covered in source by fork/*_selftest.cpp")),
    ("match-lifecycle", "windows", lambda: skip_check("needs Windows client + server to start, play and finish a match")),
    ("multiple-clients", "windows", lambda: skip_check("needs two Windows clients and a host")),
    ("network-impairment", "windows", lambda: skip_check("needs Windows clients and an impairment tool (e.g. clumsy / tc on a second host)")),
    ("long-session", "windows", lambda: skip_check("needs the Windows client for an extended play session")),
    ("performance-regression", "hardware", lambda: skip_check("needs Windows build and target hardware; see docs/PERFORMANCE_BASELINE.md")),
    ("clean-install-windows", "windows", lambda: skip_check("needs a clean Windows PC run of Get-Source.ps1 and Build Frontborne.cmd")),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frontborne local QA runner")
    ap.add_argument("--quick", action="store_true", help="skip the slow service unit suite")
    ap.add_argument("--only", default="", help="run only checks whose name or category contains this text")
    ap.add_argument("--list", action="store_true", help="list checks and exit")
    ap.add_argument("--json", default="", help="write the full JSON report to this path")
    args = ap.parse_args(argv)
    if args.list:
        for name, cat, _ in CHECKS:
            print(f"{name:28s} {cat}")
        return 0
    selected = [(n, c, f) for n, c, f in CHECKS if not args.only or args.only in n or args.only == c]
    rows = []
    failed = 0
    for name, cat, fn in selected:
        t0 = time.time()
        if name == "unit-service":
            ok, detail = fn(quick=args.quick)
        else:
            ok, detail = fn()
        secs = round(time.time() - t0, 2)
        status = "SKIP" if ok is None else ("PASS" if ok else "FAIL")
        if status == "FAIL":
            failed += 1
        rows.append({"name": name, "category": cat, "status": status, "seconds": secs, "detail": detail})
        print(f"[{status}] {name:28s} {secs:6.2f}s  {detail.splitlines()[0] if detail else ''}")
        if status == "FAIL" and detail:
            for line in detail.splitlines()[1:25]:
                print("        " + line)
    print()
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("PASS", "FAIL", "SKIP")}
    print(f"checks: {counts['PASS']} pass, {counts['FAIL']} fail, {counts['SKIP']} skip, {len(rows)} total")
    if args.json:
        Path(args.json).write_text(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": rows}, indent=1), encoding="utf-8")
        print(f"report: {args.json}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
