# Round 12: real online multiplayer (host, LAN discovery, join by IP, hosted-match list)

**What was wrong before.** The Servers screen was the old Soldier Front page. It had no way to
start a match on your own PC, no LAN discovery, and no join-by-IP dialog. The only cases that
worked were This PC (in-process server) and servers listed on the service. Nothing told the
server which address to announce, and the heartbeat did not carry the map or mode.

**New files (copied by `Get-Source.ps1` from `fork/online/` before the patches):**

- `Shared/Game/LanDiscovery.hpp`: the LAN discovery packet format, header only.
  Port UDP 27241, same on every server. Query 16 bytes: `FBLQ`, version (u16), reserved, nonce
  (u64). Reply 256 bytes at most: `FBLR`, version, game port, protocol, build, players, slots,
  flags (bit 0 = password), server id (u64), then length-prefixed name (48), map (32), mode (24).
  Bad magic, bad version, short packets, trailing bytes and oversized replies are refused.
- `Client/Source/Game/Net/Hosting.hpp/.cpp`: `Hosting::start` registers the match with the
  service (`POST /v1/thispc`, the same route This PC uses; the server key is the hosted
  server's), starts the local service when it is the loopback one and not running, writes
  `hosted\server.cfg` and `hosted\server.key` beside the game, starts
  `FrontborneServer.exe --dir hosted --tvas <service>/` hidden in a kill-on-close job object, and
  waits for the match port to answer. `stop` unlists the match at once with a last heartbeat
  signed by the server's own key (`listed: false`), then stops the server; the 90 s heartbeat
  timeout is the fallback. `allow_firewall` runs `FrontborneServer.exe --dir hosted --firewall`
  (UAC) to allow UDP in.
- `Client/Source/Game/Screens/Servers.cpp`: the Servers screen rewritten in the Home look.

**Patches 0260-0269 (on existing files):**

- `Session.hpp/.cpp`, `SessionTvas.cpp`: LAN discovery in the client. Every 2 s it sends queries
  (broadcast `255.255.255.255`, each local /24 broadcast and `127.0.0.1`) on UDP 27241. Replies
  become server rows marked `direct`, `lan` and `lan_seen`; they survive the service list refresh
  and are dropped after 8 s of silence. `ListedServer` gains `map`, `mode`, `lan`, `lan_seen`.
  The service list also reads `map` and `mode` from `/v1/servers`.
- `Server.hpp/.cpp`: the server opens the LAN socket on UDP 27241 and answers queries with its
  port, players, slots, password flag, server id, name, map and mode (from the busiest room).
  Its heartbeat now sends `map` and `mode` (the base service ignores unknown fields; LAN rows
  show them). `stop()` closes the socket and unlists the server.
- `App.hpp/.cpp`: `start_hosting`, `stop_hosting`, `hosting_online`, `hosting_handle`,
  `host_info`. The hosted server stops when the game exits.
- `Screens.hpp`, `Pages.cpp`: host options (`host_mode`, `host_map`, `host_slots`, `host_name`)
  and the join-by-IP dialog fields. In the lobby, `host_auto_room` creates the room once from the
  chosen mode, map and slots (free join, no bots, no autostart). The old `draw_servers` is gone
  (moved to `Servers.cpp`).
- `cmake/Sources.cmake`: adds `Hosting.cpp` and `Servers.cpp`.

**Service:** unchanged from main. A hosted match uses the existing routes: `POST /v1/thispc`
registers the hosted server's public key for the signed-in account and returns its server id;
`POST /v1/server/heartbeat` (signed by the hosted server) lists it with its name, address
(`public_address`), port, players and slots; a final signed heartbeat with `listed: false`
unlists it. Other players get a join ticket with `POST /v1/ticket` and join the same way as any
server. The service list shows name, players/slots and ping; the host panel and LAN rows show
map and mode.

**How players reach each other:** the server stays authoritative as before (same protocol,
handshake, tickets). On a LAN, discovery finds the host by itself and the IP is the host's LAN
address. Between two PC networks, the host forwards UDP 27240 (match) and 27241 (discovery) on
the router and gives its public IP; or both PCs use the same service address and the host opens
those ports. There is no paid relay in Frontborne.

**Tests (Linux):**

- `service/test_hosting.py`: hosted match registration (`/v1/thispc`), listing after the signed
  heartbeat, ticket for the match, unlist with a signed `listed: false` heartbeat, heartbeat
  timeout fallback, and a heartbeat signed with another key refused.
- `service/test_lan_discovery.py`: packet round trips and a real UDP loopback query/reply.
- `fork/online_selftest.cpp`: the same packet tests in C++ against `LanDiscovery.hpp`.
- `g++ -std=c++23 -fsyntax-only` on the changed Server and Client files.
- `Get-Source` simulation on a clean upstream tree: all patches apply and the files match.
