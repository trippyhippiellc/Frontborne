# Agent 3 handoff: multiplayer, networking, server authority

Start: `main` at `f97ffe0253d8ef24265c70c5061e26bc773ac7dc` (December 23, 2026).
Owner: Agent 3 (multiplayer, networking, server authority). Only Agent 3 writes this file.

Environment: Linux (Ubuntu 24.04, g++ 13.3, Python 3.12), no Windows, no MSVC, no GPU.
**No Windows build was run here. The game client was not built or run here.** The dedicated
server core and protocol code were compiled with g++ and run on loopback through a UDP
impairment proxy. All statuses below reflect exactly that.

Statuses used: NOT STARTED, PARTIALLY IMPLEMENTED, IMPLEMENTED, STATICALLY VERIFIED, COMPILED,
RUNTIME VERIFIED, INTEGRATION VERIFIED, BLOCKED, COMPLETE.

## What changed in this workstream

No shared wire contract changed. Protocol version stays `kProtocolVersion = 40`,
`kBuildNumber = 1` (`Shared/Game/Rules.hpp`).

| Path | Change |
|---|---|
| `game/fork/patches/2800-Server_Source_Match.hpp.patch` | `Match::Player` gains `last_input_tick` / `have_input_tick` (newest accepted `Input` tick). |
| `game/fork/patches/2801-Server_Source_Match.cpp.patch` | `Input`: drop out-of-order/duplicate ticks (wrap-safe `i32` compare) without penalty; a dead soldier's or spectator's position is no longer client-driven (server position stands until the next `Spawn`); tick state reset on `spawn()`. `Match::reconnect`: returning player is `loaded=false`; per-player references rekeyed old id -> new id (`sees`, `nemesis`, `vs`, `damaged_by`, bot targets); others get a `Spawn` (`here=true`) for the alive returning soldier. `LoadDone` late arrival: alive branch sends the player his own `Spawn` (`here=true`) with the server's health and `Rearm` per slot (no free heal/refill/respawn); dead branch keeps its respawn timer. |
| `game/fork/patches/2802-Shared_Engine_Net_Connection.cpp.patch` | Unreliable payloads delivered by a stale (earlier-sequence) datagram are dropped; reliable payloads are still processed. |
| `game/fork/patches/2803-Server_Source_Server.hpp.patch` | `Peer` gains a lobby/room command token bucket (`cmd_at`, `cmd_tokens = 20`, `cmd_dropped`). |
| `game/fork/patches/2804-Server_Source_Server.cpp.patch` | Token bucket (8/s refill, burst 20, drop + `LOG_WARN` on first and every 50th) on `CreateRoom`, `JoinRoom`, `QuickJoin`, `LeaveRoom`, `ChangeRoom`, `SetTeam`, `SetReady`, `SetLoadout`, `KickPlayer`, `StartMatch`. `join_room` joins the match while the room is `Loading` or `Playing` (was `Playing` only), so a seat taken during load gets a soldier and `MatchLoad`. |
| `game/fork/patches/2805-Client_Source_Game_World_GameWorld.hpp.patch` | `GameWorld` gains `last_snap_tick_` / `have_snap_tick_`. |
| `game/fork/patches/2806-Client_Source_Game_World_GameWorld.cpp.patch` | Snapshot tick is monotonic (wrap-safe guard); reset on load. `round_time_` is only snapped when the local countdown is unset/finished or disagrees by more than 1 s (removes countdown jitter/drift from network timing). A remote soldier whose last snapshot state is older than 1.5 s is not drawn (ghost cull). |
| `game/fork/patches/2807-Client_Source_Game_World_Effects.cpp.patch` | Same 1.5 s stale-remote cull in the effects layer. |
| `game/fork/patches/2808-Server_Source_Match.cpp.patch` | Follow-up round. `Msg::Shoot`: a carried gun must be the one in hand (`carried_slot == me->hand`), else `rejected_shots` and drop. `Msg::Throw`: only a grenade weapon can be thrown, it must be carried and its cell must be the one in hand (`slot == me->hand`), else `bad_actions` and drop. |
| `game/fork/patches/2809-fork_domination_selftest.cpp.patch` | Follow-up round. The Domination self-test reads the protocol floor from `dom::kMinProtocolVersion` (shared `Game/Domination.hpp`) and the current version from `kProtocolVersion` (`Game/Rules.hpp`); no number is written in the test. |
| `game/fork/devcontent/Domination.hpp` | Follow-up round. Adds `kMinProtocolVersion = 39` (first protocol that carries Domination) next to the mode's other values; copied to `Shared/Game/Domination.hpp` by `Get-Source.ps1`. |
| `game/tools/nettest/proxy.py` | UDP impairment proxy: one-way delay, jitter, loss, duplication, reordering; control port `cut <seconds>` / `stats`. |
| `game/tools/nettest/matrix_harness.cpp` | Two protocol clients against one real server. Modes `flow`, `authority`, `reconnect`; PASS/FAIL lines and one `METRICS {json}` line. Follow-up: records `ShotFx`/`GrenadeFx`, `make_input` takes `weapon_slot`, `authority` has 4 hand-slot cases (21 checks). |
| `game/tools/nettest/build.sh` | g++ build of the real dedicated server (`FrontborneServer`, same source list as `tools/baseline/build_and_run_linux.sh`) and the harness into `/tmp/frontborne-nettest`. |
| `game/tools/nettest/run_matrix.py` | Scenario runner: fresh server folder + two proxies per scenario, JSON report. |
| `game/tools/nettest/README.md` | Commands, scenario list, what each mode checks, limits. |
| `game/docs/workstreams/AGENT3.md` | This file. |

Patch numbers used: 2800-2809 (inside 2800-2899). No other agent's patches, `game/service/`,
`game/devconsole/`, gameplay rules, or creative assets were touched.

## Protocol audit

### Version and framing

| Item | Value (from source) |
|---|---|
| Protocol version | `kProtocolVersion = 40` (`Shared/Game/Rules.hpp`); `Hello` carries version + build (`kBuildNumber = 1`) and is refused on mismatch |
| Transport | UDP (`Shared/Engine/Net/Socket.*`, `Connection.*`, `NetHost.*`) |
| Datagram size | `kMaxDatagram = 1200` bytes; unreliable payload `<= kMaxUnreliable = 1100`; fragmented reliable payload cut into `kFragmentSize = 1000` byte pieces |
| Message size | `kMaxMessage = 64 KiB`; `kMaxInbox = 4096` queued messages; reliable window `kReliableWindow = 1024` |
| Reliable channel | sequence numbers, ACK, retransmit window, reassembly of fragments, deduplicated by sequence; receiver rejects out-of-window sequences |
| Unreliable channel | one datagram = one message; no retransmit; duplicates dropped by datagram sequence; stale datagrams no longer deliver unreliable payloads (patch 2802) |
| Ack / keepalive | ACK delay 15 ms; probe 0.25 s when idle; keepalive 0.1 s |
| Timeout | `kTimeoutSeconds = 12.0` without any packet from the peer -> disconnect ("lost connection to server" on the client) |
| Reconnect grace | `kReconnectGrace = 45.0` s on the server: the seat (room slot, side, squad, stats, health, position) is held for the same profile |
| Server tick | thread target 120 Hz (`Server::start_thread`); measured 117-119.5 Hz in all scenarios |
| Snapshot cadence | `kSnapshotInterval = 1/20` s; measured 19.9-20.0 Hz on the client without jitter |
| Client Input rate | 1/30 s, unreliable (`Input.tick` increments per packet) |
| Limits per peer/IP | `NetLimits`: 16 peers per IP (64 on loopback), 30 connects/min/IP, 256 msg/s with burst 768, 256 datagrams/s with burst 768; lobby/room commands additionally 8/s burst 20 (patch 2804) |
| Serialization | `encode`/`decode` per message struct in `Shared/Game/Protocol.cpp`; `ByteStream` bounds-checked; `decode` fails on truncated or oversized variable fields; `Hello`/`Join` checked before any signed-in command; unknown message ids ignored |

Reliability split (verified in source): client -> server, **only `Input` is unreliable**, every
other client message is reliable. Server -> client, **only `Snapshot` is unreliable**, every
other server message (including `ShotFx`, `GrenadeFx`, `SprayFx`, `FragFx`, `CannonFx`,
`RadioFx`, `Damage`, `Kill`, `Score`, `RoundStart`, `RoundEnd`, `MatchOver`) is reliable.

Ordering and duplicates:
- Reliable messages: in-order, exactly once (connection sequence + dedup).
- Unreliable `Input`: may reorder or duplicate; the server keeps the newest accepted tick and
  drops anything with `ahead <= 0` (`eng::i32` wrap-safe), before touching position or counting
  bad actions (patch 2801). Verified: out-of-order tick moved 0.0 cm; duplicate tick moved 0.0 cm.
- Unreliable `Snapshot`: tick guard client-side (`Snapshot.tick` must advance, wrap-safe), so a
  reordered or duplicated snapshot never rewinds the client (patch 2806, client-side only).
- Unreliable payloads in stale datagrams dropped (patch 2802).

Time sync and clock drift:
- The server's round clock travels in `Snapshot.round_time`; the client counts down locally.
  Patch 2806 stops snapping the local countdown back on every snapshot (only on round start/end
  or a disagreement over 1 s). Measured drift (server value at arrival vs local countdown):
  `<= 0.021 s` without jitter/reorder, `0.061 s` under 100 +-50 ms jitter, `0.049 s` under
  reordering. Server tick rate measured from `Snapshot.tick` over wall time: 117.3-119.5 Hz.

Reconnection and session recovery (server side, runtime verified):
1. Link cut -> server peer timeout 12 s; the room/match keeps the soldier frozen in place and
   reserved for 45 s (still present in snapshots during the grace).
2. The returning client sends `Hello` + `Join` with the same dev ticket/profile, gets `Welcome`,
   and the server restores the seat under a new peer/session id (`Match::reconnect`).
3. Returning client gets `MatchLoad` with `you = new session id`, `RoundStart`, and `Spawn`
   (`here=true`) at the old position with the server's health (0.0 cm shift measured). If a
   `LoadDone` arrives late after the match went live, he gets his own `Spawn` + `Rearm` instead
   of being healed/refilled (patch 2801).
4. Other clients get `Spawn(here=true)` for the new session id; `MatchLoad` is not re-sent to
   them (that would reload the map). The old id disappears from snapshots and room members.

Lobby and match sync:
- `RoomState` is the whole room; `RoomSummaryMsg` / `LobbyState` / `LobbyUser` / `RoomRemoved`
  keep the channel list in step. Room starts in `Waiting`; host `StartMatch` -> `Loading`
  (`MatchLoad` to all, wait for `LoadDone`) -> `Playing` (`MatchBegin`, `RoundStart`).
- `JoinRoom` during `Loading` now joins the match too (patch 2804), so the new seat gets a
  soldier, `Spawn` and is included in the load wait.
- Room command flood is bounded: 80 rapid `SetLoadout` produced 20 `RoomState` replies and a
  `LOG_WARN` in the server log (measured).

Spectator sync: spectators and dead soldiers receive the same snapshots; objective/score state
travels in `Score`, `ModeStateMsg`, `ModeEventMsg`. A dead or spectator client's `Input` no
longer moves any body on the server (patch 2801, the server's own position stands).

### Message table

Every value in `enum class Msg : u8` (`Shared/Game/Protocol.hpp`), 141 entries. Direction: c2s =
client to server, s2c = server to client. "Server file" = file in `Server/Source` that handles
(c2s) or builds/sends (s2c) it; `-` under NOT ON GAME WIRE means the id is declared in the shared
protocol header but has no handler on the game server in this tree (clan/friend/mail/rewards/ID
card requests are service-side, TVAS / `game/service`, Agent 4, and `Login`/`Register`/
`SetCodeName` are retired). "RUNTIME VERIFIED" means exercised by `tools/nettest` against the
running server; "IMPLEMENTED" means present and reviewed here but not exercised by the matrix.

| ID | Message | Dir | Reliability | Server file | Status | Notes |
|---|---|---|---|---|---|---|
| 1 | `Hello` | c2s | reliable | Server.cpp | RUNTIME VERIFIED | the protocol, the build, the platform; the server answers ServerInfo |
| 2 | `Login` | c2s | reliable | - | RETIRED | retired: sign-in is TVAS's (ID-1) |
| 3 | `Register` | c2s | reliable | - | RETIRED | retired |
| 4 | `SetCodeName` | c2s | reliable | - | RETIRED | retired: the code name is chosen at TVAS |
| 5 | `ListChannels` | c2s | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 6 | `JoinChannel` | c2s | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 7 | `LeaveChannel` | c2s | reliable | Server.cpp | IMPLEMENTED |  |
| 8 | `Chat` | c2s | reliable | Server.cpp | IMPLEMENTED |  |
| 9 | `CreateRoom` | c2s | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 10 | `JoinRoom` | c2s | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 11 | `QuickJoin` | c2s | reliable | Server.cpp | IMPLEMENTED |  |
| 12 | `LeaveRoom` | c2s | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 13 | `ChangeRoom` | c2s | reliable | Server.cpp | IMPLEMENTED | host: the room's settings |
| 14 | `SetTeam` | c2s | reliable | Server.cpp | IMPLEMENTED |  |
| 15 | `SetReady` | c2s | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 16 | `SetLoadout` | c2s | reliable | Server.cpp | IMPLEMENTED | force and the four weapon slots |
| 17 | `KickPlayer` | c2s | reliable | Server.cpp | IMPLEMENTED |  |
| 18 | `StartMatch` | c2s | reliable | Server.cpp | RUNTIME VERIFIED | host |
| 19 | `LoadDone` | c2s | reliable | Match.cpp | IMPLEMENTED |  |
| 20 | `Input` | c2s | unreliable | Match.cpp | RUNTIME VERIFIED | unreliable, every tick: where I am and what I am doing |
| 21 | `Shoot` | c2s | reliable | Match.cpp | RUNTIME VERIFIED | a shot and what it hit (the server checks it) |
| 22 | `Throw` | c2s | reliable | Match.cpp | IMPLEMENTED | a grenade leaves the hand |
| 23 | `Radio` | c2s | reliable | Match.cpp | IMPLEMENTED |  |
| 24 | `LeaveMatch` | c2s | reliable | Match.cpp | IMPLEMENTED |  |
| 25 | `Buy` | c2s | reliable | Server.cpp, Shop.cpp | IMPLEMENTED |  |
| 26 | `Equip` | c2s | reliable | Server.cpp | IMPLEMENTED |  |
| 27 | `RechargeSp` | c2s | reliable | - | NOT ON GAME WIRE |  |
| 28 | `ClanRequest` | c2s | reliable | - | NOT ON GAME WIRE | my clan, as it stands |
| 29 | `CreateClan` | c2s | reliable | - | NOT ON GAME WIRE |  |
| 30 | `LeaveClan` | c2s | reliable | - | NOT ON GAME WIRE |  |
| 31 | `ClanInvite` | c2s | reliable | - | NOT ON GAME WIRE | master: ask a soldier in |
| 32 | `ClanAnswer` | c2s | reliable | - | NOT ON GAME WIRE | yes or no to an invitation |
| 33 | `ClanKick` | c2s | reliable | - | NOT ON GAME WIRE | master: put a member out |
| 34 | `UseItem` | c2s | reliable | - | NOT ON GAME WIRE | an Item Shop item that asks for something: a new code name, a colour, a rank mark |
| 35 | `ReportPlayer` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED | anyone: a soldier to staff's queue, with a reason |
| 36 | `CallVote` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED | a vote to put a teammate out of the room |
| 37 | `CastVote` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED | yes or no to the vote running on your side |
| 38 | `StaffListReports` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED |  |
| 39 | `StaffResolveReport` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED |  |
| 40 | `StaffAction` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED | kick, mute, unmute, ban, unban, set rank |
| 41 | `StaffFindAccount` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED |  |
| 42 | `StaffEditAccount` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED | Game Master: code name, SP, XP, rank, what is owned |
| 43 | `StaffListRecordings` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED |  |
| 44 | `StaffRequestReplay` | c2s | reliable | Server.cpp, Staff.cpp | IMPLEMENTED |  |
| 45 | `ClanSetMark` | c2s | reliable | - | NOT ON GAME WIRE | master: the clan's mark (its own emblem, or Soldier Front's pieces) |
| 46 | `RewardsRequest` | c2s | reliable | - | NOT ON GAME WIRE | the day's rewards and the events, as they stand |
| 47 | `RewardsClaim` | c2s | reliable | - | NOT ON GAME WIRE | a sign-in, an hour of play, a quest, the day's quests all done |
| 48 | `OpenBox` | c2s | reliable | - | NOT ON GAME WIRE | a duffle bag or a gift box from the Event tab |
| 49 | `StaffRewardsRequest` | c2s | reliable | - | NOT ON GAME WIRE | Game Master: the rewards and events to edit |
| 50 | `StaffRewardsSave` | c2s | reliable | - | NOT ON GAME WIRE | Game Master: all of them, edited |
| 51 | `UseSkill` | c2s | reliable | Match.cpp | IMPLEMENTED | an undead's skill (Game/Modes.hpp Skill) |
| 52 | `PickClass` | c2s | reliable | Match.cpp | IMPLEMENTED | Horror Mode 2: the undead's class for the next life |
| 53 | `FriendAction` | c2s | reliable | - | NOT ON GAME WIRE | ask, accept, decline, cancel, remove, block, unblock (Social.cpp) |
| 54 | `MailAction` | c2s | reliable | - | NOT ON GAME WIRE | read, delete: the inbox of messages left while you were away |
| 55 | `ChatPrefs` | c2s | reliable | Server.cpp, Social.cpp | IMPLEMENTED | global chat heard or not |
| 56 | `ClanAction` | c2s | reliable | - | NOT ON GAME WIRE | ranks, the notice, applications, open or closed, handing over, disbanding |
| 57 | `ClanBrowse` | c2s | reliable | - | NOT ON GAME WIRE | the clans there are, to apply to one |
| 58 | `RoomInvite` | c2s | reliable | Server.cpp, Social.cpp | IMPLEMENTED | from a room: ask a soldier in, by code name |
| 59 | `RoomInviteAnswer` | c2s | reliable | Server.cpp, Social.cpp | IMPLEMENTED | yes or no to a room's invitation |
| 60 | `Request` | c2s | reliable | Server.cpp, Shop.cpp | IMPLEMENTED | the shop asked for; a spray, capsule coins, a capsule, mending, selling back; your matches' recordings |
| 61 | `Spray` | c2s | reliable | Match.cpp | IMPLEMENTED | in a match: your spray on the wall in front of you |
| 62 | `StaffShopSave` | c2s | reliable | Server.cpp, Shop.cpp | IMPLEMENTED | Game Master: the shop, edited (Game/Shop.hpp) |
| 63 | `UseStreak` | c2s | reliable | Match.cpp | IMPLEMENTED | in a match: cycle the selected scorestreak (op 0) or call it in (op 1, aim) |
| 64 | `Welcome` | s2c | reliable | Server.cpp, main.cpp | RUNTIME VERIFIED | accepted; the profile follows |
| 65 | `Refused` | s2c | reliable | Server.cpp | IMPLEMENTED | why a Hello/Login/Register failed |
| 66 | `Profile` | s2c | reliable | Accounts.cpp | RUNTIME VERIFIED |  |
| 67 | `Notice` | s2c | reliable | Server.cpp | IMPLEMENTED | a line for a toast |
| 68 | `ChannelList` | s2c | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 69 | `ChannelJoined` | s2c | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 70 | `LobbyState` | s2c | reliable | Server.cpp | RUNTIME VERIFIED | everyone in the channel's lobby and every room |
| 71 | `RoomSummaryMsg` | s2c | reliable | Server.cpp | RUNTIME VERIFIED | one room changed (or appeared) |
| 72 | `RoomRemoved` | s2c | reliable | Server.cpp | IMPLEMENTED |  |
| 73 | `LobbyUser` | s2c | reliable | Server.cpp | IMPLEMENTED | one lobby user changed (or arrived) |
| 74 | `LobbyUserLeft` | s2c | reliable | Server.cpp | IMPLEMENTED |  |
| 75 | `ChatLine` | s2c | reliable | Match.cpp, Server.cpp, Social.cpp | IMPLEMENTED |  |
| 76 | `RoomState` | s2c | reliable | Server.cpp | RUNTIME VERIFIED | the room you are in, whole |
| 77 | `RoomLeft` | s2c | reliable | Server.cpp | RUNTIME VERIFIED |  |
| 78 | `MatchLoad` | s2c | reliable | Match.cpp, Server.cpp | RUNTIME VERIFIED | everyone load this map |
| 79 | `MatchBegin` | s2c | reliable | Match.cpp | RUNTIME VERIFIED |  |
| 80 | `Snapshot` | s2c | unreliable | Match.cpp | RUNTIME VERIFIED | unreliable: everyone's position and state |
| 81 | `Spawn` | s2c | reliable | Bots.cpp, Match.cpp, Modes.cpp | RUNTIME VERIFIED |  |
| 82 | `Damage` | s2c | reliable | Match.cpp | RUNTIME VERIFIED |  |
| 83 | `Kill` | s2c | reliable | Match.cpp, Modes.cpp | RUNTIME VERIFIED |  |
| 84 | `ShotFx` | s2c | reliable | Bots.cpp, Match.cpp | IMPLEMENTED | someone else fired (tracer, muzzle flash, sound) |
| 85 | `GrenadeFx` | s2c | reliable | Match.cpp, Modes.cpp | IMPLEMENTED |  |
| 86 | `RoundStart` | s2c | reliable | Match.cpp | RUNTIME VERIFIED |  |
| 87 | `RoundEnd` | s2c | reliable | Match.cpp | IMPLEMENTED |  |
| 88 | `Score` | s2c | reliable | Match.cpp | RUNTIME VERIFIED |  |
| 89 | `MatchOver` | s2c | reliable | Match.cpp | RUNTIME VERIFIED |  |
| 90 | `Inventory` | s2c | reliable | Server.cpp | IMPLEMENTED |  |
| 91 | `ShopResult` | s2c | reliable | Shop.cpp | IMPLEMENTED |  |
| 92 | `ClanStateMsg` | s2c | reliable | - | NOT ON GAME WIRE | your clan (or that you have none) |
| 93 | `ClanInvited` | s2c | reliable | - | NOT ON GAME WIRE | an officer asks you in |
| 94 | `RadioFx` | s2c | reliable | Match.cpp | IMPLEMENTED | a teammate's radio line: say it in their voice |
| 95 | `StaffResult` | s2c | reliable | Staff.cpp | IMPLEMENTED | what a staff action (or a report) came to |
| 96 | `StaffReportList` | s2c | reliable | Staff.cpp | IMPLEMENTED |  |
| 97 | `StaffAccountCard` | s2c | reliable | Staff.cpp | IMPLEMENTED |  |
| 98 | `StaffRecordingList` | s2c | reliable | Staff.cpp | IMPLEMENTED |  |
| 99 | `ReplayChunk` | s2c | reliable | Staff.cpp | IMPLEMENTED | a piece of a match recording on its way to staff |
| 100 | `VoteState` | s2c | reliable | Staff.cpp | IMPLEMENTED | the vote running on your side (or that it ended, and how) |
| 101 | `RewardsStateMsg` | s2c | reliable | - | NOT ON GAME WIRE | the day's rewards, your boxes, the events |
| 102 | `BoxOpened` | s2c | reliable | - | NOT ON GAME WIRE | what a box held |
| 103 | `StaffRewardsMsg` | s2c | reliable | - | NOT ON GAME WIRE | the rewards and events, for a Game Master to edit |
| 104 | `ModeStateMsg` | s2c | reliable | Modes.cpp | IMPLEMENTED | the game type's state: objectives, roles, counts (Game/Modes.hpp) |
| 105 | `ModeEventMsg` | s2c | reliable | Modes.cpp | IMPLEMENTED | something the game type did: a bomb set, an item taken, a soldier infected |
| 106 | `FriendListMsg` | s2c | reliable | - | NOT ON GAME WIRE | your friends (and requests, and whom you block), where each one is |
| 107 | `MailboxMsg` | s2c | reliable | - | NOT ON GAME WIRE | your inbox |
| 108 | `ClanDirectoryMsg` | s2c | reliable | - | NOT ON GAME WIRE | the clans there are |
| 109 | `RoomInvited` | s2c | reliable | Social.cpp | IMPLEMENTED | a soldier in a room asks you in |
| 110 | `ShopStateMsg` | s2c | reliable | Shop.cpp | IMPLEMENTED | the shop as it stands: the catalog's changes, the prices, the capsules, the lobby's line |
| 111 | `ServiceResult` | s2c | reliable | Shop.cpp | IMPLEMENTED | what a request to the shop came to (mending, selling back, coins, a gift opened) |
| 112 | `CapsuleResult` | s2c | reliable | Shop.cpp | IMPLEMENTED | what a capsule held |
| 113 | `SprayFx` | s2c | reliable | Match.cpp | IMPLEMENTED | a soldier's spray on a wall |
| 114 | `ReplayListMsg` | s2c | reliable | Shop.cpp, Staff.cpp | IMPLEMENTED | the matches you played that this server still keeps a recording of |
| 115 | `Rearm` | s2c | reliable | Match.cpp, Modes.cpp | RUNTIME VERIFIED | a soldier's weapon slot changed mid-life: a gun put down or taken up |
| 116 | `IdCardMsg` | s2c | reliable | - | NOT ON GAME WIRE | a soldier's ID card: who they are, their record, what they wear and carry |
| 117 | `SpecialPointMsg` | s2c | reliable | Match.cpp | IMPLEMENTED | in a match: you did one of the round's challenges (Rules.hpp Special) |
| 118 | `HorrorItemUsed` | s2c | reliable | Modes.cpp | IMPLEMENTED | in a Horror game: a soldier used an item (or his Rebirth went) |
| 119 | `CannonFx` | s2c | reliable | Modes.cpp | IMPLEMENTED | Pirate Mode: a cannon fired: its ball, to be flown |
| 120 | `ServerInfo` | s2c | reliable | Server.cpp | RUNTIME VERIFIED | who this server is and what it asks before anyone signs in: its id, gates, its packs' size |
| 121 | `ManifestPart` | s2c | reliable | Content.cpp | IMPLEMENTED | a piece of the server's manifest (§11.6): its packs and what they add, with this session's numbers |
| 122 | `ContentChunk` | s2c | reliable | Content.cpp | IMPLEMENTED | a piece of one of the server's packs (§11.7), or why it cannot be sent |
| 123 | `MatchRewards` | s2c | reliable | Match.cpp, Server.cpp | IMPLEMENTED | TVAS's answer for a match's pay, when it came after MatchOver (PR-3, PR-7) |
| 124 | `GamesState` | s2c | reliable | Server.cpp | IMPLEMENTED | the game types and maps this server has switched off (Rules.hpp ServerGames) |
| 125 | `FragFx` | s2c | reliable | Match.cpp | IMPLEMENTED | a built-in throwable (kind): thrown (op 0, fly it) or gone off / popped (op 1) |
| 126 | `FlashBlind` | s2c | reliable | Match.cpp | IMPLEMENTED | the server blinded you: white-out for `seconds` (your own peer only) |
| 160 | `DropWeapon` | c2s | reliable | Match.cpp | IMPLEMENTED | in a match: the gun in a slot on the floor |
| 161 | `PickUpWeapon` | c2s | reliable | Match.cpp | IMPLEMENTED | in a match: the gun at your feet into its slot |
| 162 | `IdCardRequest` | c2s | reliable | - | NOT ON GAME WIRE | a soldier's ID card by code name; or your own card's line, written |
| 163 | `SendGift` | c2s | reliable | Server.cpp, Shop.cpp | IMPLEMENTED | something from the shop, bought for a friend: it waits in their Gift tab |
| 164 | `UseHorrorItem` | c2s | reliable | Match.cpp | IMPLEMENTED | in a Horror game: one of the items you carry (Game/Modes.hpp HorrorItem), used |
| 165 | `CannonUse` | c2s | reliable | Match.cpp | IMPLEMENTED | Pirate Mode: a cannon manned, left or fired |
| 166 | `Join` | c2s | reliable | Server.cpp | RUNTIME VERIFIED | the ticket TVAS signed for this server (ID-3): who you are, here |
| 167 | `Ready` | c2s | reliable | Server.cpp | IMPLEMENTED | the manifest's packs are mounted: in to the channel list |
| 168 | `Refresh` | c2s | reliable | Server.cpp | IMPLEMENTED | your record changed at TVAS (a purchase, a clan, a loadout): read it again |
| 169 | `ContentRequest` | c2s | reliable | Server.cpp | IMPLEMENTED | one of the manifest's packs, from an offset (DL-2), or the download cancelled |
| 170 | `ChannelEdit` | c2s | reliable | Server.cpp | IMPLEMENTED | the Owner or a Server Admin: a channel made, changed, moved or deleted (§10.2) |
| 171 | `MotdEdit` | c2s | reliable | Server.cpp | IMPLEMENTED | the Owner or a Server Admin: the message of the day (ML-8) |
| 172 | `GamesEdit` | c2s | reliable | Server.cpp | IMPLEMENTED | a Game Master: the game types and maps switched off on this server |
| 173 | `BrAction` | c2s | reliable | Match.cpp | IMPLEMENTED | Battle Royale: 0 take the crate at your feet (index), 1 use a medkit |
| 174 | `FragAction` | c2s | reliable | Match.cpp | IMPLEMENTED | frag grenade: 0 start cooking in hand (G held), 1 release the throw |

## Server authority audit

| Area | Status | Where / notes |
|---|---|---|
| Positions and movement | RUNTIME VERIFIED | Server clamps every `Input` position delta to `kMaxSpeed * 1.15 * gap` (gap capped 0.75 s; horizontal and vertical allowances, first packet after spawn gets extra), counts teleports (`teleports`) and rejects non-finite values. Fixed: new-tick ordering, dead/observer positions (2801). Measured: 5000 cm teleport clamped to 1380 cm; stale/duplicate ticks moved 0.0 cm; honest walk accepted within clamp at 0-200 ms and loss. |
| Health, damage, death, respawn | RUNTIME VERIFIED | `Match::damage`/`kill`/`Spawn` server-side; client `Shoot` claims hits, server checks weapon owned, fire-rate timing, range, ray/LOS (`point_open`/`line_of_sight`/`sees`), body pose history. `Kill` + respawn at 100 HP verified; a dead soldier's injected `Input` position ignored (2801). |
| Inventory ownership / equipment | RUNTIME VERIFIED | `Shoot` with a weapon id not carried is rejected (measured). `Shoot` with a carried weapon that is not the one in hand is rejected, and `Throw` with a carried grenade not in hand (or any non-grenade weapon) is rejected; both accepted when `Input::weapon_slot` moves the matching cell to hand (patch 2808, measured). Loadout sets (`SetLoadout`) are bounded by the room token bucket; equip/rearm rules stay in existing server code. |
| Ammo and reload | STATICALLY VERIFIED | Server-side ammo mirror and reload timing in `Match.cpp` (pre-existing); not exercised by my harness (no reload scenario). |
| Action timing (fire rate, slide/mantle, throw, skills, streaks) | STATICALLY VERIFIED | Pre-existing checks: `last_shot` gap, `check_special_move`, throw/streak cooldowns. Harness fires at its own weapon cadence; rejected shots counted as `bad_actions` and shown in the server's anticheat line. |
| Hit registration / visibility | RUNTIME VERIFIED (basic) | Kill by `Shoot` with hits confirmed; shots at a hidden target rejected (server log "hits on soldiers out of sight"). Under 1-5 % loss and 0-200 ms, kills still landed (lag up to 35 cm compensated by server pose history). |
| Chat and lobby command rate limiting | RUNTIME VERIFIED | Chat flood (80 rapid `Chat`) rate limited + warned; 80 rapid `SetLoadout` -> 20 `RoomState` (patch 2804). |
| Malformed / fuzzed messages | RUNTIME VERIFIED (basic) | Truncated and malformed payloads ignored; session continues (existing `decode` bounds checks, non-finite `Input` check). |
| Snapshot cadence and tick rate | RUNTIME VERIFIED | 20 Hz snapshots (avg 50.0 ms, max 54-55 ms clean link); server tick 117-119.5 Hz measured from snapshot ticks. |
| Round clock sync | RUNTIME VERIFIED (server side) | Measured drift <= 0.061 s worst case; client countdown snap fix (2806) is STATICALLY VERIFIED only (client not compiled here). |
| Reconnect / session recovery | RUNTIME VERIFIED (server side) | 12.0 s timeout, seat held, new session id, in-place spawn at 100 HP, others notified; late `LoadDone` fix (2801). |
| Ghost players | RUNTIME VERIFIED (server side) / STATICALLY VERIFIED (client) | Dropped peer's soldier is frozen then replaced on reconnect; on reconnect the old id leaves snapshots. Client draws no remote soldier whose snapshot state is older than 1.5 s (2806/2807, not compiled here). |
| Lobby / room / match state consistency | RUNTIME VERIFIED (basic) | Create/join/ready/start/load/play/leave all observed; join during Loading fixed; empty rooms removed (pre-existing). Not tested: 3+ players, team change, kick, mid-match map change. |
| Objectives, modes, timers, match results | STATICALLY VERIFIED | Server-owned in `Modes.cpp`/`Match.cpp` (`ModeStateMsg`, `RoundEnd`, `MatchOver`, report id), reviewed as existing code; not exercised by the matrix. |
| Ranked/results/rewards/XP/currency | STATICALLY VERIFIED (service boundary) | Server reports results to TVAS (`TvasLink`, pending report when offline); offline mode has no progression. Reward/XP writing is `game/service/` (Agent 4), not changed or tested here. |
| Battle Royale state (crates, medkits, downed crawl) | STATICALLY VERIFIED | `BrAction`, `downed` handling, `kBrCrawlSpeed` cap in existing `Match.cpp`; not exercised by the matrix. |
| Dedicated server operation | RUNTIME VERIFIED (Linux, offline) | Real server binary built from source with g++ and run in 16 scenarios; `server_restart` stops and restarts the server on the same folder and port and a full flow passes again (no stuck room/peer). Windows server build: BLOCKED (no MSVC here). |

## Network test matrix: measured results

Commands (from `game/`):

```bash
python3 tools/mapgen.py --all --install /tmp/fbdata          # once, synthetic maps
bash tools/nettest/build.sh . /tmp/frontborne-nettest
python3 tools/nettest/run_matrix.py --data /tmp/fbdata --out /tmp/frontborne-nettest/matrix_report.json
```

Result: **16/16 scenarios passed** (report generated 2026-12-23T17:51:41Z). Every scenario has 12
checks (`flow`), 13 (`reconnect`) or a full flow before and after restart. (`authority` has 21
checks since patch 2808; see the follow-up round at the end of this file.)

| Scenario | Result | Time | Snap rate Hz | Snap avg / max ms | Tick Hz | RTT ms | Loss reported | Walk sent / server cm | Lag cm | Backsteps | Clock drift s | Checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| latency_0ms | PASS | 7.45 s | 19.94 | 50.1 / 54.5 | 119.28 | 8.9 | 0.0000 | 519.7 / 515.9 | 3.8 | 0 | 0.003 | 12/12 |
| latency_30ms | PASS | 11.83 s | 19.98 | 50.1 / 52.5 | 119.47 | 40.6 | 0.0000 | 519.9 / 516.2 | 3.7 | 0 | 0.004 | 12/12 |
| latency_60ms | PASS | 12.48 s | 20.04 | 49.9 / 54.4 | 119.05 | 57.7 | 0.0000 | 519.9 / 509.8 | 10.1 | 0 | 0.004 | 12/12 |
| latency_100ms | PASS | 18.16 s | 19.95 | 50.1 / 54.3 | 118.92 | 94.2 | 0.0000 | 519.6 / 509.6 | 10.0 | 0 | 0.005 | 12/12 |
| latency_150ms | PASS | 18.90 s | 19.95 | 50.1 / 54.4 | 119.30 | 152.6 | 0.0000 | 519.8 / 498.1 | 21.7 | 0 | 0.004 | 12/12 |
| latency_200ms | PASS | 15.67 s | 19.96 | 50.1 / 54.6 | 118.97 | 199.5 | 0.0000 | 519.9 / 486.0 | 34.0 | 0 | 0.004 | 12/12 |
| jitter_100ms_pm50 (200 ms RTT) | PASS | 14.57 s | 12.90 | 77.5 / 187.7 | 119.22 | 181.4 | 0.0000 | 519.6 / 484.3 | 35.3 | 0 | 0.061 | 12/12 |
| loss_1pct | PASS | 11.44 s | 20.00 | 50.0 / 67.7 | 117.29 | 7.3 | 0.0000 | 519.7 / 513.8 | 5.9 | 0 | 0.004 | 12/12 |
| loss_3pct | PASS | 10.70 s | 19.19 | 52.1 / 102.8 | 118.59 | 10.5 | 0.0400 | 519.9 / 519.4 | 0.4 | 0 | 0.021 | 12/12 |
| loss_5pct | PASS | 15.67 s | 18.80 | 53.2 / 151.0 | 118.94 | 9.1 | 0.0506 | 519.9 / 518.3 | 1.7 | 0 | 0.005 | 12/12 |
| loss_5pct_100ms | PASS | 11.39 s | 19.20 | 52.1 / 101.0 | 117.88 | 110.6 | 0.0685 | 519.7 / 508.0 | 11.7 | 0 | 0.003 | 12/12 |
| duplicate_5pct (60 ms RTT) | PASS | 21.33 s | 19.94 | 50.1 / 54.8 | 118.89 | 69.6 | 0.0000 | 519.7 / 514.6 | 5.1 | 0 | 0.003 | 12/12 |
| reorder_60ms (100 ms RTT) | PASS | 17.23 s | 17.65 | 56.7 / 151.9 | 117.78 | 130.8 | 0.0000 | 519.7 / 500.7 | 18.9 | 0 | 0.049 | 12/12 |
| authority | PASS | 12.10 s | - | - | - | - | - | teleport 1380.0 cm (requested 5000), dup/stale 0.0 cm, RoomState replies 20 | - | - | - | 13/13 |
| reconnect (link cut 14 s) | PASS | 16.44 s | - | - | - | - | - | client timeout 12.0 s, cut-to-done 14.8 s, session 2 -> 3, spawn shift 0.0 cm | - | - | - | 13/13 |
| server_restart | PASS | - | before 20.00, after 20.01 | - | - | - | - | flow exit 0 before and after stop/start on same folder and port | - | 0 / 0 | - | 2x12/12 |

Integration check with Agent 1's patches: on top of this prepared tree (base + patches up to 2573 +
my 2800-2807) Agent 1's `2600-2605` patches applied cleanly with no hunk conflict, the combined
server and harness built with `tools/nettest/build.sh`, and `latency_0ms`, `authority` and
`reconnect` all passed again on the combined binary (20.0 Hz snapshots, 119.2 Hz server tick,
0 backsteps, 20 room-state replies to the flood, 12.0 s timeout, 0.0 cm reconnect spawn shift).

Observations from the measurements:
- Server tick measured at 117-119.5 Hz (target 120 Hz); snapshot send rate stays ~20 Hz even under
  loss and reorder. Client-side snapshot arrival rate drops under jitter/reorder (12.9 / 17.7 Hz)
  because the proxy spreads the same packets irregularly; the snapshot tick rate is unchanged.
- Position lag grows with RTT as expected (3.8 cm at 0 ms up to 34 cm at 200 ms, one 2.6 s walk)
  and never produced a backstep in any scenario. Reordered and duplicated inputs were ignored.
- The round clock drift stayed <= 0.061 s in every scenario (the server owns the clock; the
  client-side snap reduction in 2806 is not measurable here because the client was not run).
- Reconnect: client timed out at 12.0 s after the cut, rejoined by 14.8 s, got the same seat with a
  new session id and spawned in place; the host saw the new id and not the old one.
- Teleport clamp: with a 0.75 s gap the allowance is `kMaxSpeed * 1.15 * 0.75 = 1380 cm`.

## Shared contract changes

None. Protocol version 40, message ids and struct layouts are unchanged. Patches 2800-2807 only
change server-side validation/state handling and client-side local behaviour.

## Coordination

- Agent 1: `2605-Server_Source_Server.cpp.patch` changes the server tick thread near the top of
  `Server.cpp`; my `2804` changes command handling and `join_room` further down. Hunk contexts do
  not overlap. Agent 1's docs contain no shared contract change. The patches were applied and
  run together (see the integration check above). Note: Agent 1's Linux helper
  `tools/reconstruct/reconstruct_source.py` on latest `main` stops at
  `0004-Client_Source_Game_App.cpp.patch` (hunk at line 42 does not match); this happens before
  any of my patches and is not caused by 2800-2807. Agent 1 owns that helper.
- Agent 4 (`game/service/`): the service-side messages are the ones marked NOT ON GAME WIRE
  (clan, friends, mail, rewards, boxes, ID card, login/register). Service restart and TVAS
  reward/progression behaviour were not tested here (server was run `--offline`). Agent 4's
  handoff lists no shared contract change; it adds service endpoints only. Agent 4's
  `game/service/` files and Agent 5's patches 2950-2955 / `AGENT5` changes were not modified by me.
- Agent 5: patches 2950-2955 touch client screens/settings and `App.cpp`; no overlap with
  2800-2807.
- Agent 2 (gameplay rules): no rule change was needed. `kMaxSpeed` and movement constants are
  used as they are; the new input checks only reject impossible claims.
- Agent 5 (client/QA/release): patches 2805-2807 touch `Client/Source/Game/World/GameWorld.{hpp,cpp}`
  and `Effects.cpp`. They are reviewed and encoded as fork patches, **not compiled or run** here.
  Need a Windows build and a visual check of the countdown and a dropped-player ghost.
- No creative assets were needed, created or modified.

## Blocked / not verified here

| Item | Status | Reason |
|---|---|---|
| Windows/MSVC build of client and server | BLOCKED | Linux VM only, no MSVC/Windows. |
| Client countdown/ghost-cull/interpolation runtime | STATICALLY VERIFIED | Patches 2806/2807 are client files; not compiled or run. Need Windows build + visual test. |
| Service (`game/service/`) restart and TVAS reward/XP flow | BLOCKED (owner Agent 4) | Not part of the game server binary; offline run only. |
| Real WAN / hardware / multiple machines | NOT STARTED | Tests use loopback and a UDP proxy with simulated impairment. |
| 3+ player rooms, team switching, kick, mid-match map change, reload/ammo, mode objectives, Battle Royale | NOT STARTED | Present in existing server code (reviewed, `STATICALLY VERIFIED`), not covered by the harness. |

Known limitation (no wire change made): on other clients a reconnected soldier's `Spawn` carries
no name and `MatchLoad` is not re-sent to them, so their name/loadout for the new session id may
stay blank until the next `MatchLoad`. The server-side model, id and seat are correct.

## Follow-up round: hand-slot authority and Domination protocol assertion

Main at `0e813386fd88a5374f6e419816d415ca7fede2c9` (551 fork patches before this round). Patches
2808-2809 added. No shared wire contract changed: protocol stays `kProtocolVersion = 40`.

### 1. Stale Domination protocol assertion (patch 2809 + `fork/devcontent/Domination.hpp`)

Cause: `fork/domination_selftest.cpp` compared `kProtocolVersion` with the literal `39`; the
protocol had moved to 40, so one of 117 checks failed. Patch 2562 had changed `== 39` to `>= 39`
in the prepared tree, which passes today but still hard-codes the number in the test.
Fix: `fork/devcontent/Domination.hpp` now declares the single value for the mode:

```cpp
inline constexpr u32 kMinProtocolVersion = 39;   // first protocol that carries Domination
```

and the self-test checks `kProtocolVersion >= dom::kMinProtocolVersion`. The current version
comes from `kProtocolVersion` (`Shared/Game/Rules.hpp`), the mode's floor comes from
`dom::kMinProtocolVersion` (`Game/Domination.hpp`); the test holds no number of its own.

Command (prepared tree, from `game/`):

```bash
g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/domination_selftest.cpp \
  Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement,Modes,Navigation}.cpp \
  Shared/Engine/Physics/CollisionMesh.cpp \
  Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp \
  -o /tmp/a3fix/domination_selftest
/tmp/a3fix/domination_selftest
```

Result: `Result: 117 checks, 0 failed`.

### 2. Shoot and Throw without the right item in hand (patch 2808)

The gap was real. In `Server/Source/Match.cpp` the `Msg::Shoot` handler looked up the weapon in
`me->loadout[]` and checked `last_shot`/clip, but never compared the cell with `me->hand`; the
`Msg::Throw` handler checked that a grenade was carried and its origin/velocity, but not that
its cell was in hand, and a `Throw` naming a non-grenade weapon skipped validation and was
broadcast as `GrenadeFx`. A client could therefore fire any carried gun from the sling, throw a
carried grenade from its pouch, or make a rifle "throw".

Close on the server (same rejection style as the existing unowned-weapon shot):

- `Msg::Shoot`: after `carried_slot` is found, `if (carried_slot != int(me->hand)) { ++me->rejected_shots; break; }`.
- `Msg::Throw`: `if (!tw || tw->klass != WeaponClass::Grenade) { ++me->bad_actions; break; }`,
  then after finding the grenade cell `if (slot < 0 || slot != int(me->hand)) { ++me->bad_actions; break; }`.

`me->hand` is the server's own state, set from `Input::weapon_slot` (only a carried cell is
accepted). The real client blocks firing during the draw animation and sends `weapon_slot` at
30 Hz, so the hand state is ahead of any shot or throw it sends.

Authority cases added to `game/tools/nettest/matrix_harness.cpp` (authority mode, now 21 checks;
the harness also records `ShotFx` and `GrenadeFx`):

- primary in hand, `Shoot` naming the carried sidearm: rejected (no `ShotFx`, no damage);
- `Input::weapon_slot = 1` puts the sidearm in hand (`Snapshot.weapon`); same shot accepted,
  Bravo sees `ShotFx` for that weapon;
- sidearm in hand, `Throw` naming the carried frag grenade: rejected (no `GrenadeFx`);
- `Input::weapon_slot` = grenade cell puts it in hand; same throw accepted, Bravo sees
  `GrenadeFx` for that weapon.

### Commands and results of this round

```bash
cd game
bash tools/nettest/build.sh . /tmp/frontborne-nettest          # built FrontborneServer + matrix_harness
python3 tools/nettest/run_matrix.py --data /tmp/fbdata --bin /tmp/frontborne-nettest \
  --out /tmp/a3fix/matrix_report.json
```

Result: **16/16 scenarios passed** (report generated 2026-12-23T18:58:21Z), all 12-check `flow`
scenarios + 13-check `reconnect` + 21-check `authority` + `server_restart` (flow exit 0 before
and after stop/start). `authority`: 21 checks, 0 failed, teleport 1380.0 cm, dup/stale 0.0 cm,
RoomState replies 20.

Negative control (same authority scenario against the server built without patch 2808): 21
checks, **2 failed** — "shoot with a carried sidearm that is not in hand is rejected" and
"throw with a carried grenade that is not in hand is rejected". With patch 2808: 21 checks,
0 failed. This proves the gap was real and the new checks detect it.

Patch chain check: patch 2562 then 2809 applied to the repository's `fork/domination_selftest.cpp`
base, and 2808 applied to the pre-fix `Server/Source/Match.cpp`, all applied cleanly with
`patch -p1`.

### Still blocked / not verified

- Windows/MSVC build and the real game client: not available on this Linux VM (unchanged).
- `game/service/` restart and TVAS flow (Agent 4), 3+ player rooms, real WAN/hardware (unchanged).
- The harness does not test a full match with the real client's input timing; it drives
  `Input::weapon_slot` and `Shoot`/`Throw` directly on the wire.
