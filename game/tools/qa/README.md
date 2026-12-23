# Frontborne QA runner (Agent 5)

Repeatable local checks for the client systems, content pipeline, tooling and service
persistence. Python 3.12 standard library only. No internet; localhost only.

```
cd game
python3 tools/qa/qa_runner.py                 # all 22 checks (about 6 minutes)
python3 tools/qa/qa_runner.py --quick         # skip the 68-test service suite and slow installer
python3 tools/qa/qa_runner.py --only cpp      # only C++ self-tests + settings recovery
python3 tools/qa/qa_runner.py --list
python3 tools/qa/qa_runner.py --json report.json
```

Checks that cannot run on this host (Windows build, dedicated server, two clients, network
impairment, long session, performance baseline, clean Windows install) are listed as SKIP with
the exact reason. They are never reported as PASS.

## C++ self-tests on Linux

The C++ checks need a prepared source tree (the pinned OpenSF base with all fork patches
applied) and `g++` or `clang++`.

```
python3 tools/reconstruct/reconstruct_source.py --archive <OpenSF-Client zip> --out /tmp/fb_src
FRONTBORNE_PREPARED=/tmp/fb_src python3 tools/qa/qa_runner.py --only cpp
```

On a Windows PC after `Get-Source.ps1`, `game/` itself is the prepared tree, so the C++ checks
are picked up automatically when a host compiler is on PATH.

The runner covers: options, keybinds and feedback self-tests; the corrupt settings.cfg
regression (`tests/settings_recovery_test.cpp`); static fork-layer, patch-number and launcher
checks; protocol 40 consistency; service register/restart/sign-in persistence; Dev Console
export/validation/corrupt-registry handling; and the automated part of the 32-step player
journey (`game/docs/TEST_MATRIX.md`).

Results and status are recorded in `game/docs/TEST_MATRIX.md` and
`game/docs/ENGINEERING_COMPLETION.md`.
