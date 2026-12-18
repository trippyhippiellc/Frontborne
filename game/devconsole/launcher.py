#!/usr/bin/env python3
"""Starts the Dev Console server, waits until the port answers, then opens the browser.

If the server stops, the browser is sent to a plain "console not running" page
(offline.html beside this file). Python 3.12 standard library only.

  py -3 devconsole\\launcher.py [app.py options]
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE / "app.py"
OFFLINE = HERE / "offline.html"


def open_url(url: str):
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main() -> int:
    cmd = [sys.executable, "-u", str(APP), "--no-browser", *sys.argv[1:]]
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    print("Frontborne Dev Console: starting the local server...", flush=True)
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", env=env)
    except Exception as exc:
        print(f"Could not start the server: {exc}", flush=True)
        open_url(OFFLINE.as_uri())
        return 1

    url = None
    done = threading.Event()

    def pump():
        nonlocal url
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            if line.startswith("  open      :"):
                url = line.split(":", 1)[1].strip()
        done.set()

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()

    # Wait for the URL line (at most 15 s), then until the port really answers.
    deadline = time.time() + 15.0
    while url is None and time.time() < deadline and proc.poll() is None:
        time.sleep(0.05)
    if url is None:
        rc = proc.poll()
        print("\nThe Dev Console server did not start.", flush=True)
        if rc is None:
            proc.terminate()
            rc = 1
        open_url(OFFLINE.as_uri())
        return rc or 1

    ready = False
    while time.time() < deadline + 5.0 and proc.poll() is None:
        try:
            with urllib.request.urlopen(url + "api/status", timeout=1.0) as r:
                if r.status == 200:
                    ready = True
                    break
        except Exception:
            time.sleep(0.1)
    if ready:
        print(f"Server is ready. Opening {url} in the browser.", flush=True)
        open_url(url)
    else:
        print("The server did not answer on its port.", flush=True)

    try:
        rc = proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        try:
            rc = proc.wait(timeout=5)
        except Exception:
            proc.kill()
            rc = 0
    done.wait(timeout=1.0)
    if ready:
        print("\nThe Dev Console server stopped. The browser tab now shows the offline page.", flush=True)
    open_url(OFFLINE.as_uri())
    return rc


if __name__ == "__main__":
    sys.exit(main())
