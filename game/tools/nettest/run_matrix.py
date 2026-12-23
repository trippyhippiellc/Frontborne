#!/usr/bin/env python3
"""Runs the Frontborne network test matrix against the real dedicated server.

For each scenario it starts FrontborneServer --offline, starts two UDP impairment
proxies and runs matrix_harness through them. Measures real behaviour (no mocks in
the server path). Writes a JSON report and prints a summary.

Usage:
  python3 tools/nettest/run_matrix.py [--data DIR] [--bin DIR] [--out FILE]
                                      [--scenarios name,name] [--quick]
"""
import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NETTEST = Path(__file__).resolve().parent


def free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def scenario_list(quick):
    rtts = [0, 30, 60, 100, 150, 200] if not quick else [0, 100, 200]
    out = []
    for rtt in rtts:
        out.append({"name": f"latency_{rtt}ms", "mode": "flow", "delay_ms": rtt / 2.0, "jitter_ms": 0,
                    "loss": 0, "dup": 0, "reorder_ms": 0, "label": f"{rtt} ms RTT"})
    if not quick:
        out.append({"name": "jitter_100ms_pm50", "mode": "flow", "delay_ms": 100, "jitter_ms": 50,
                    "loss": 0, "dup": 0, "reorder_ms": 0, "label": "200 ms RTT, one-way 100 +-50 ms jitter"})
        for loss in (0.01, 0.03, 0.05):
            out.append({"name": f"loss_{int(loss * 100)}pct", "mode": "flow", "delay_ms": 0, "jitter_ms": 0,
                        "loss": loss, "dup": 0, "reorder_ms": 0, "label": f"{int(loss * 100)}% loss each way"})
        out.append({"name": "loss_5pct_100ms", "mode": "flow", "delay_ms": 50, "jitter_ms": 0,
                    "loss": 0.05, "dup": 0, "reorder_ms": 0, "label": "5% loss each way, 100 ms RTT"})
        out.append({"name": "duplicate_5pct", "mode": "flow", "delay_ms": 30, "jitter_ms": 0,
                    "loss": 0, "dup": 0.05, "reorder_ms": 0, "label": "5% duplicated packets, 60 ms RTT"})
        out.append({"name": "reorder_60ms", "mode": "flow", "delay_ms": 50, "jitter_ms": 0,
                    "loss": 0, "dup": 0, "reorder_ms": 60, "label": "reordered packets (up to 60 ms extra), 100 ms RTT"})
    out.append({"name": "authority", "mode": "authority", "delay_ms": 0, "jitter_ms": 0, "loss": 0,
                "dup": 0, "reorder_ms": 0, "label": "server authority and validation"})
    if not quick:
        out.append({"name": "reconnect", "mode": "reconnect", "delay_ms": 15, "jitter_ms": 0, "loss": 0,
                    "dup": 0, "reorder_ms": 0, "label": "link cut 14 s, client timeout, rejoin, seat restored"})
    return out


class Server:
    def __init__(self, binary, data, port, workdir):
        self.binary = binary
        self.workdir = Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        link = self.workdir / "data"
        if not link.exists():
            os.symlink(str(data), str(link))
        (self.workdir / "server.cfg").write_text(f"name = Nettest Server\nport = {port}\n")
        self.port = port
        self.proc = None

    def start(self):
        log = open(self.workdir / "server.log", "ab")
        self.proc = subprocess.Popen([str(self.binary), "--dir", str(self.workdir), "--offline"],
                                     stdout=log, stderr=subprocess.STDOUT, cwd=str(self.workdir))
        for _ in range(80):
            time.sleep(0.1)
            if self.proc.poll() is not None:
                raise RuntimeError("server exited early; see " + str(self.workdir / "server.log"))
            if (self.workdir / "server.log").exists():
                try:
                    if b"Running on UDP" in (self.workdir / "server.log").read_bytes()[-4000:]:
                        return
                except OSError:
                    pass
        raise RuntimeError("server did not report Running on UDP")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None


class Proxy:
    def __init__(self, listen, target, args, control=0, seed=1):
        cmd = [sys.executable, str(NETTEST / "proxy.py"), "--listen", str(listen), "--target", str(target),
               "--delay-ms", str(args["delay_ms"]), "--jitter-ms", str(args["jitter_ms"]),
               "--loss", str(args["loss"]), "--dup", str(args["dup"]), "--reorder-ms", str(args["reorder_ms"]),
               "--seed", str(seed), "--quiet"]
        if control:
            cmd += ["--control", str(control)]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def run_scenario(sc, binary, harness, data, workroot, timeout):
    work = Path(tempfile.mkdtemp(prefix=sc["name"] + "-", dir=str(workroot)))
    sport = free_udp_port()
    pa, pb, pc = free_udp_port(), free_udp_port(), free_udp_port()
    server = Server(binary, data, sport, work / "srv")
    proxies = []
    t0 = time.monotonic()
    try:
        server.start()
        proxies.append(Proxy(pa, sport, sc, seed=11))
        proxies.append(Proxy(pb, sport, sc, control=pc if sc["mode"] == "reconnect" else 0, seed=23))
        time.sleep(0.25)
        cmd = [str(harness), sc["mode"], str(pa), str(pb)]
        if sc["mode"] == "reconnect":
            cmd.append(str(pc))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        elapsed = time.monotonic() - t0
        metrics = None
        fails = []
        for line in r.stdout.splitlines():
            if line.startswith("METRICS "):
                try:
                    metrics = json.loads(line[len("METRICS "):])
                except json.JSONDecodeError:
                    pass
            if line.startswith("[FAIL]"):
                fails.append(line[7:])
        server_log = ""
        try:
            server_log = (work / "srv" / "server.log").read_text(errors="replace")[-1500:]
        except OSError:
            pass
        return {"name": sc["name"], "label": sc.get("label", ""), "mode": sc["mode"],
                "exit": r.returncode, "elapsed_s": round(elapsed, 2), "metrics": metrics,
                "failed_checks": fails, "ok": r.returncode == 0,
                "stdout_tail": r.stdout.splitlines()[-4:], "stdout": r.stdout[-8000:], "stderr": r.stderr[-800:],
                "server_log_tail": server_log}
    except subprocess.TimeoutExpired as e:
        return {"name": sc["name"], "mode": sc["mode"], "ok": False, "exit": 124,
                "failed_checks": ["harness timeout"], "metrics": None,
                "stderr": (e.stderr or b"")[-400:].decode("utf-8", "replace") if isinstance(e.stderr, bytes) else ""}
    finally:
        for p in proxies:
            p.stop()
        server.stop()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.environ.get("FB_DATA", str(ROOT / "nettest-data")))
    ap.add_argument("--bin", default="/tmp/frontborne-nettest")
    ap.add_argument("--out", default="/tmp/frontborne-nettest/matrix_report.json")
    ap.add_argument("--scenarios", default="")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--timeout", type=int, default=90)
    args = ap.parse_args()

    data = Path(args.data)
    if not (data / "area" / "area_900.sff").is_file():
        print(f"ERROR: {data} has no area/area_900.sff. Generate synthetic data:\n"
              f"  cd {ROOT} && python3 tools/mapgen.py --all --install {data}", file=sys.stderr)
        return 2
    binary = Path(args.bin) / "FrontborneServer"
    harness = Path(args.bin) / "matrix_harness"
    if not binary.is_file() or not harness.is_file():
        print("Binaries missing; run tools/nettest/build.sh first.", file=sys.stderr)
        return 2

    scenarios = scenario_list(args.quick)
    if args.scenarios:
        want = set(args.scenarios.split(","))
        scenarios = [s for s in scenarios if s["name"] in want or s["mode"] in want]
    workroot = tempfile.mkdtemp(prefix="fb-nettest-")
    results = []
    for sc in scenarios:
        print(f"--- {sc['name']} ({sc.get('label', '')}) ...", flush=True)
        res = run_scenario(sc, binary, harness, data, workroot, args.timeout)
        results.append(res)
        m = res.get("metrics") or {}
        print(f"    {'PASS' if res['ok'] else 'FAIL'}  exit={res['exit']}  time={res.get('elapsed_s', 0)}s  metrics={json.dumps(m)}", flush=True)
        if not res["ok"]:
            print("    failed checks: " + "; ".join(res.get("failed_checks", [])) + " " + res.get("stderr", ""), flush=True)

    # Server restart check: the same server folder restarted after a match; a fresh flow must work.
    if not args.scenarios and not args.quick:
        print("--- server_restart ...", flush=True)
        work = Path(tempfile.mkdtemp(prefix="server_restart-", dir=workroot))
        sport = free_udp_port()
        pa, pb = free_udp_port(), free_udp_port()
        sc = {"name": "server_restart", "mode": "flow", "delay_ms": 0, "jitter_ms": 0, "loss": 0, "dup": 0, "reorder_ms": 0}
        server = Server(binary, data, sport, work / "srv")
        proxies = []
        ok = True
        detail = {}
        try:
            server.start()
            proxies.append(Proxy(pa, sport, sc, seed=3))
            proxies.append(Proxy(pb, sport, sc, seed=5))
            time.sleep(0.25)
            r1 = subprocess.run([str(harness), "flow", str(pa), str(pb)], capture_output=True, text=True, timeout=args.timeout)
            server.stop()
            detail["first_exit"] = r1.returncode
            # Restart on the same port and folder; old room and peers must not block a new session.
            server.start()
            time.sleep(0.25)
            r2 = subprocess.run([str(harness), "flow", str(pa), str(pb)], capture_output=True, text=True, timeout=args.timeout)
            detail["second_exit"] = r2.returncode
            ok = r1.returncode == 0 and r2.returncode == 0
            detail["first_metrics"] = next((json.loads(l[8:]) for l in r1.stdout.splitlines() if l.startswith("METRICS ")), None)
            detail["second_metrics"] = next((json.loads(l[8:]) for l in r2.stdout.splitlines() if l.startswith("METRICS ")), None)
        except Exception as e:  # keep the report even when the scenario throws
            ok = False
            detail["error"] = str(e)
        finally:
            for p in proxies:
                p.stop()
            server.stop()
        results.append({"name": "server_restart", "mode": "restart", "ok": ok, "exit": 0 if ok else 1,
                        "metrics": detail, "failed_checks": [] if ok else ["server restart flow failed"]})
        print(f"    {'PASS' if ok else 'FAIL'}  {json.dumps(detail)[:300]}", flush=True)

    passed = sum(1 for r in results if r["ok"])
    report = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "total": len(results),
              "passed": passed, "failed": len(results) - passed, "results": results}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(f"\nSUMMARY: {passed}/{len(results)} scenarios passed. Report: {out}")
    shutil.rmtree(workroot, ignore_errors=True)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
