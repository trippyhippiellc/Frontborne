# Network test matrix (`tools/nettest`)

Repeatable local network tests against the real dedicated server core and real
protocol code. Nothing in the server path is mocked: `matrix_harness` links the
server sources (`Server/Source/*.cpp`, `Shared/Engine/Net/*.cpp`, ...) and speaks
the real wire protocol (`Shared/Game/Protocol.hpp`) through real UDP sockets.

## Files

| File | What it is |
|---|---|
| `proxy.py` | UDP impairment proxy: one-way delay, jitter, loss, duplication, reordering. Optional control port takes `cut <seconds>` (drop all traffic for that time) and `stats`. |
| `matrix_harness.cpp` | Two protocol clients (`Alpha`, `Bravo`) driving one server. Modes: `flow`, `authority`, `reconnect`. Prints `[PASS]`/`[FAIL]` lines and one `METRICS {json}` line. |
| `build.sh` | Compiles `FrontborneServer` (the real dedicated server, offline mode) and `matrix_harness` with g++ into an output dir (default `/tmp/frontborne-nettest`). |
| `run_matrix.py` | Starts one server and two proxies per scenario, runs the harness, writes a JSON report, prints a summary. |

## Build

Linux, g++ 13+ (same source list as `tools/baseline/build_and_run_linux.sh`).
Map data must exist first (synthetic maps from `tools/mapgen.py`, no game assets):

```bash
cd game
python3 tools/mapgen.py --all --install /tmp/fbdata     # once; a few minutes
bash tools/nettest/build.sh . /tmp/frontborne-nettest
```

## Run

```bash
cd game
# full matrix (about 4-5 minutes), JSON report at /tmp/frontborne-nettest/matrix_report.json
python3 tools/nettest/run_matrix.py --data /tmp/fbdata --bin /tmp/frontborne-nettest

# only some scenarios (by name or by mode)
python3 tools/nettest/run_matrix.py --data /tmp/fbdata --scenarios authority,reconnect
python3 tools/nettest/run_matrix.py --data /tmp/fbdata --scenarios flow

# short set (0/100/200 ms, authority)
python3 tools/nettest/run_matrix.py --data /tmp/fbdata --quick
```

The server ran with `--offline` (no service needed; this is the dedicated server
binary). Each scenario gets a fresh temp server folder, so scenario runs do not
share accounts, rooms or recordings.

## Scenarios

| Scenario | Impairment (each direction) | Harness mode |
|---|---|---|
| `latency_0ms` ... `latency_200ms` | 0/30/60/100/150/200 ms RTT | `flow` |
| `jitter_100ms_pm50` | 200 ms RTT, one-way 100 +-50 ms jitter | `flow` |
| `loss_1pct`, `loss_3pct`, `loss_5pct` | 1/3/5 % packet loss | `flow` |
| `loss_5pct_100ms` | 5 % loss, 100 ms RTT | `flow` |
| `duplicate_5pct` | 5 % duplicated packets, 60 ms RTT | `flow` |
| `reorder_60ms` | packets delayed by up to 60 ms extra (reorders them), 100 ms RTT | `flow` |
| `authority` | none | `authority` |
| `reconnect` | B's link cut 14 s, 30 ms RTT | `reconnect` |
| `server_restart` | none | `flow` twice around a server stop/start on the same folder and port |

## What `flow` checks (12 checks)

- A and B connect, `Hello`, dev-ticket join, channel list.
- Room create/join, ready, start; `MatchLoad`, `MatchBegin`, `RoundStart`, both spawn.
- 2.6 s measurement window: Alpha walks +X at 200 cm/s, inputs at 33 Hz.
  - snapshot arrivals (count, rate, interval average/max), server tick rate measured
    from snapshot tick numbers over wall time, RTT and loss from the connection's
    own stats;
  - server position never moves backwards along the walk (`backsteps == 0`);
  - server accepted distance is within the speed clamp of what was sent;
  - round clock (`Snapshot.round_time`) stays within 0.75 s of the local countdown.
- Combat: Alpha walks back to spawn, approaches Bravo, fires until a `Kill`
  arrives; Bravo respawns with 100 HP and is alive in snapshots.
- Alpha sends `LeaveRoom` and gets `RoomLeft`.

## What `authority` checks (21 checks)

- A newer `Input` tick is accepted within the speed allowance.
- An older (out-of-order) `Input` tick is ignored.
- A 5000 cm teleport request is clamped to the speed allowance.
- Bravo is killed and respawns; a dead soldier's injected position is ignored
  (the server's own spawn applies).
- `Shoot` with a weapon id the soldier does not carry is rejected.
- With the primary in hand, `Shoot` naming the carried sidearm is rejected (no
  `ShotFx`, no damage). After `Input::weapon_slot = 1` puts the sidearm in hand
  (seen in `Snapshot.weapon`), the same shot is accepted and Bravo sees `ShotFx`.
- With the sidearm in hand, `Throw` naming the carried frag grenade is rejected
  (no `GrenadeFx`). After `Input::weapon_slot` selects the grenade cell, the same
  throw is accepted and Bravo sees `GrenadeFx`.
- Chat flood (80 rapid `Chat`) is rate limited and warned in the server log.
- Room command flood (80 rapid `SetLoadout`) is throttled and produces a bounded
  number of `RoomState` replies (20 in the measured run).
- Malformed/truncated messages are ignored and the session continues.

## What `reconnect` checks (13 checks)

- B's proxy link is cut for 14 s (> 12 s connection timeout, < 45 s reconnect grace).
- B's client detects the dead link with reason "lost connection to server" (12.0 s);
  A stays connected.
- Server keeps the dropped soldier's seat during the grace (still in snapshots).
- The same profile rejoins with a new session id: `MatchLoad` names the new session
  as `you`, the returning soldier is spawned in place (`Spawn here=true`, alive,
  100 HP, 0 cm shift), the host sees a `Spawn` for the new id and snapshots drop
  the old id, the room list carries the new id, and the new session's inputs are
  accepted.

## Limits

- The harness is protocol-level, not the game client: it does not render, collide
  or predict locally. It measures server behaviour and wire behaviour.
- "Ping" (`Connection::stats().rtt`) is the connection's own measurement of its
  probe/keepalive exchange; the proxy delay is visible in it (RTT ~= configured
  RTT + ~8 ms loopback).
- Snapshot arrival rate at the client is affected by proxy jitter/reorder, so the
  rate in the `jitter` and `reorder` scenarios is lower than the 20 Hz send rate;
  the server tick rate measured from tick numbers stays ~118-119 Hz.
- `server_restart` tests the dedicated server process. Service (`game/service/`)
  restart is owned by Agent 4 and is not tested here.
- Windows/MSVC build and the real game client are not run in this environment.
