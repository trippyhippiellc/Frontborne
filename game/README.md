# Frontborne game (first build)

This folder is Frontborne's fork of the OpenSF **Soldier Front Legacy** client and its server core.
It is the real playable game (maps, weapons, bots, rooms, shops and matches), not the small Unreal
test room in `ue/`. The old `play-soldier-front/` kit stays as it is: it downloads Team Vanilla's
prebuilt game and the original game data to your PC.

**Status: code changed and statically checked here, but not compiled yet.** This machine has no
Windows or Visual Studio, so the owner must run the build on their PC. Read "Build on your PC"
below. Round 2 adds Frontborne's own online service in `game\service\` (Python 3, tested here)
and wires the launcher, game and dedicated server to it. Round 3 adds aiming down sights (right
mouse on guns with sights), separate hip-fire, ADS and scope sensitivity settings, and First
Person / Third Person as server-enforced room view modes. Round 7 replaces the stubbed account
progression on the service and Home menu: player stats and profile, saved loadouts, a real coin
shop, daily/first-match rewards, and password reset / account deletion in the service and
launcher. Round 4 makes Ranked real: solo queue,
Elo rating and visible tiers, a leaderboard, server-reported results and ranked history. Round 5
adds solo Battle Royale: server-owned shrinking zone, loot crates, timed medkits, bot fill and
placement results. Round 6 adds server-authority checks (movement clamping, server ammo/reload,
weapon ownership, hit-zone validation) and service rate limits plus signed-request nonce replay
protection. The game and launcher still wait for the first Windows build.

## Where it came from

| Part | Upstream | Commit |
|---|---|---|
| Client + This PC server core + dedicated server | https://github.com/TsyVM/OpenSF-Client | `9c3c278dea08123c8a09a86f727b7e836c855f57` |
| Dedicated server (same `Server/Source` and `Shared` files) | https://github.com/TsyVM/OpenSF-Server | `c25e19dfff2d4d9532c697bff66e7f1c137628d3` |

The two upstream trees have identical `Shared/` and `Server/Source/` files, so this fork keeps one
copy. `FrontborneServer.exe` is built from `Server/Source/main.cpp` and the same core. The
upstream protocol is 25; Frontborne's protocol version is 28 (Battle Royale's zone/item state and
`BrAction`; 27 added the Ranked match id, and 26 added the room view mode and the aiming flag).
The exact pins are also in `game\fork\UPSTREAM.txt`.

**How the fork is stored on `main`:** `game\` holds the Frontborne fork layer - `fork\patches`
(52 small unified diffs against the pinned upstream base), the new
`Client/Source/Game/Screens/Home.cpp`, `CMakeLists.txt`, the launcher, build/setup scripts
and this README. The remaining 4 MB upstream base tree is not copied file-by-file into this
repo; `Get-Source.ps1` downloads the pinned archive above, extracts the complete source tree
into `game\`, then applies `fork\patches`. This keeps the fork reviewable and avoids storing
upstream's SDKs and art. After the first setup, `game\` contains the full working source.

What is not stored in the repo: `vendor/` (prebuilt third-party SDKs: VanGUI, ANGLE, DXC,
SPIRV-Cross, stb, minimp3), `Client/Content/fidelity` (two small art files), the upstream base
files and all game data. `Get-Source.ps1` fetches the base source, `vendor/` and
`Client/Content` from the pinned upstream commit. No game data or game `.exe` is stored in
this repo.

## What Frontborne changes

1. **Frontborne online service.** `service/` holds Frontborne's own account, ticket, server-list
   and social service: Python 3 standard library only, JSON data in its own `data/` folder,
   PBKDF2-SHA256 password hashes, Ed25519 signed tickets and server lists. Start it with
   `py -3 service\frontborne_service.py`; see [service/README.md](service/README.md) for PC and
   server setup, what is real and what is stubbed. The game's default service address is now
   `http://127.0.0.1:8787/` (was Team Vanilla's hosted service). The launcher, game and
   dedicated server talk to it.
2. **Offline dev profile still works.** `FRONTBORNE_DEV_BYPASS` is `ON` by default. With
   `--offline` (or the dev-bypass build with no service URL/token), the game skips every online
   call, `TvasClient` stays offline, and the local profile comes from `--profile NAME` (2 to 16
   letters, digits or underscore). This PC works offline exactly as before.
3. **This PC without registration offline.** In the offline dev profile the local server core
   starts in `dev_mode`: no service registration, no server key, no signed ticket. It accepts the
   local ticket string `frontborne-dev:<name>` and makes a local Owner account. The dedicated
   server has the same path with `--offline`. Online This PC registers with the Frontborne
   service and uses a signed ticket and profile from it.
4. **Aiming down sights and room view modes.** Guns with iron sights (everything but sniper
   rifles' scopes, blades and throwables) aim down the right mouse button: the view eases in,
   movement slows slightly, the reticle tightens, and spread/recoil settle faster and kick less.
   Sniper rifles keep their existing scope. Options > Controls has a SENSITIVITY section: Hip-fire,
   ADS, Scope and ADS field of view, saved in `settings.cfg` (`sensitivity`, `ads_sensitivity`,
   `scope_speed`, `ads_fov`) and applied live. A room now has a View choice on Make Room and in
   the waiting room: First Person forces first-person for everyone, Third Person forces the
   shoulder camera for everyone. The server sends the room's view in MatchLoad and clients cannot
   switch it locally; the room list and preview show `[1P]`/`[3P]` and the waiting room shows
   `View: First Person` / `View: Third Person`.
5. **Frontborne launcher.** `Play Frontborne.cmd` opens `launcher\FrontborneLauncher.ps1`, a WPF
   sign-in window. Set SERVICE URL to the Frontborne service (default
   `http://127.0.0.1:8787/`, or env `FRONTBORNE_SERVICE`). Register or sign in: the launcher calls
   the service, saves the token in `%LOCALAPPDATA%\Frontborne\session.json`, and starts
   `bin\Frontborne.exe --service URL --profile NAME --token TOKEN`. If the service cannot be
   reached, it falls back to local profiles (`%LOCALAPPDATA%\Frontborne\accounts.json`, PBKDF2
   hash) and starts `--offline --profile NAME`. **Continue as guest** starts offline `Recruit`.
6. **New Home menu.** After boot you land on a clean dark/gold deployment menu (`Screens/Home.cpp`):
   large tiles for Team Deathmatch, Single Battle, Team Battle, Sniper Mode, Training and Battle
   Royale, plus Settings, a Ranked panel and a Social / Friends / Clan area. A play tile starts
   This PC, enters a channel that plays that mode, opens New Room with the mode already set, then
   you confirm and play. The old channels, lobby, room, bots, shops and matches still run behind
   it. A HOME button on the old top bar returns to the new menu. The Home profile chip and status
   panel show the player's ranked tier, rating and win/loss/draw record while signed in to the
   Frontborne service.

Battle Royale has its own Home tile and panel (see "Battle Royale mode" below). Ranked is real:
the Home Ranked panel is the entry point (see "Ranked mode" below).

## Ranked mode (Round 4)

Ranked is solo queue only. Team queue is not implemented; it is cut rather than stubbed. From the
Home menu, open **Ranked**, check your rank and press **QUEUE SOLO**. The panel shows the search
state (position, size, elapsed time) and a **Cancel** button. If no second human is queued, the
queue keeps waiting and says so; the player is not dropped.

- **Match:** the service assigns two solo players to one standard Team Deathmatch room with
  First Person view, two seats, standard TDM goal and duration, and a service-generated room
  title (`Ranked #<id>`) and password. The service picks the listed dedicated server the clients
  pass when queueing. The host client creates the room on that server; the guest client joins it
  by title and password; the guest readies and the host starts when all are ready. If there is no
  listed ranked server online, the queue waits (or the dev-only bot fill can be used).
- **Dev bot fill:** start the service with `--ranked-dev-bots` (or env
  `FRONTBORNE_RANKED_DEV_BOTS=1`; default off). Then a dev-only checkbox appears in the Ranked
  panel. With it ticked, one queued player gets one bot as the opponent on their own This PC
  local server. The dev bypass default is unchanged.
- **Rating:** hidden Elo MMR starts at 1000; K factor 32; expected score
  `1 / (1 + 10^((opponent - own) / 400))`; win score 1, draw 0.5, loss 0. Every win or loss
  moves the rating by at least 1 point. A solo-vs-bot dev match treats the bot side as rating
  1000. A human vs human match uses the opponent's rating. Rating never drops below 100.
- **Tiers:** Bronze (0-899, three 300-point divisions), Silver (900-1199), Gold (1200-1499),
  Platinum (1500-1799) and Diamond (1800+, divisions III at 1800-1999, II at 2000-2199, I at
  2200+). Silver, Gold and Platinum have three 100-point divisions (III, II, I). Starting rating
  1000 is Silver II. The client shows the tier name (for example `Silver II`), rating, best
  rating, wins/losses/draws, last results, and the rating change on the match result screen and
  again on Home. The rank is also shown under the in-game clock.
- **Leaderboard:** the client's Ranked panel has a Leaderboard tab with rank, code name, tier,
  rating and wins/losses, served from `/v1/ranked/leaderboard` (top 100, sorted by rating, then
  wins, then fewer losses).
- **Anti-cheat basics:** ranked results are applied only from the signed game-server report
  (`/v1/server/report`, server credentials verified like other server requests), never from a
  client request. The service checks the match exists, is still assigned, belongs to that server
  (or for a local dev-bot match, to a This PC server registered to the assigned player) and names
  exactly the assigned players. Only the first result is applied; a duplicate is rejected with
  409. The client cannot submit a ranked result.
- **History and persistence:** each player's rating, best, wins/losses/draws, last 50 results
  and the queue/matches live in `service/data/frontborne.json` (`ranked_records`,
  `ranked_queue`, `ranked_matches`) and survive restarts.
- **Still missing:** team queue, skill-based opponent matching (the queue pairs the two waiting
  players on the same server in arrival order), placement matches, seasonal resets, rank decay,
  leaver/abandon penalties, a separate ranked server pool, and any UI beyond the Home Ranked
  panel plus the result/HUD/Home rank lines.

## Battle Royale mode (Round 5)

Battle Royale is solo (last player standing). Squads/teams are not implemented and are cut rather
than stubbed. It is a normal game type on the dedicated server (`FrontborneServer`) and This PC;
room settings, MatchLoad and MatchOver flow through the same server-authoritative game host.
Room view is chosen per room like any other mode (First Person or Third Person; no new camera).
The wire protocol is **28**: `Mode::BattleRoyale`, `Objective::Crate`, the zone/armour/medkit fields
at the end of `ModeState`, and the client-to-server `BrAction` message (crate pickup / medkit use).
Client and server both use `kProtocolVersion = 28`.

**Starting a match:** From Home open **Battle Royale**. The panel offers **CREATE A BR ROOM**
(This PC: enters a channel and opens Make Room with Battle Royale preset) and **JOIN A BR ROOM**
(opens the same room list on This PC). In Make Room the game type is `Battle Royale`; the `Bots`
selector (0 to 15) fills the room up to `max players - humans`, the map list uses normal maps that
offer Battle Royale, and View chooses First or Third Person. Make the room, ready/start as usual.
To play solo against bots immediately, keep the default (7 bots) and start; the room's max players is set on the same card.
Humans can join the same BR room from the lobby room list; BR conversations are ordinary rooms
and show `BATTLE ROYALE` in the lobby Type column and `Battle Royale / First Person` (or Third
Person) with `players/max` in the room preview. No Team Vanilla wording is added.

**Rules:** Every soldier (human or bot) starts with only a knife, 100 HP and no armour, medkits
or guns. There is no respawn: a dead player is eliminated and spectates until the match ends.
The last living soldier wins; a time limit ends the match with the last soldier alive as winner.
Kills go to the usual score/kill feed. When a soldier dies their place is recorded as the number
of soldiers still standing at that moment (last of N is N, winner is 1).

**Zone:** The server owns one circle (centre, radius, phase, damage) and sends it to every client
in `ModeState`; clients only draw it. The starting circle is centred on the map's walkable nav
mesh (average walkable cell, snapped to a node) with radius 95% of the greatest distance to a
walkable node in that component. Four server phases run in order, each a wait followed by a
shrink: (wait 45 s, shrink 30 s, to 65%, 2 dmg/s), (35 s, 25 s, 42%, 4/s), (30 s, 20 s, 22%, 7/s),
(20 s, 18 s, 8%, 10/s). Outside the current radius a living soldier takes that phase's damage once
a second (bots too; armour does not stop zone damage). After the fourth shrink the final circle
stays and damage continues. The HUD shows alive count, kills, zone phase and seconds to the next
shrink/shrink end, outside warning, armour/medkits and the crate/medkit prompts; the world draws
the boundary as an orange wall (ground ring, tall pillars and upper rings) in both first and third
person plus the next circle on the ground; the radar dial draws the current and next circles.

**Loot crates:** At match start the server places up to 24 crates on walkable nav nodes (soldier-
fits cells, typically not crouch-only) inside the starting circle, spaced apart and never inside
geometry. Each crate is a server `Objective::Crate` with a fixed cycling table: Gun, Ammo, Gun,
Armor, Medkit, Ammo, Gun, Medkit (repeated). Gun crates pick from the base primary weapons
(Rifle/SMG/Shotgun/Sniper, non-admin) and give that gun with a full magazine and its reserve;
Ammo refills all carried guns; Armor adds 50 armour up to 100 and absorbs half of incoming
combat damage up to its remaining value; Medkit adds one medkit up to 3. Crates show as gold boxes in the
world and on the radar; `Use` (E) takes the nearest crate within reach. The server validates the
crate exists, the player is alive and within reach before applying it (`BrAction`). Guns already on
the floor from dead players use the existing drop/pickup system. Medkits are the timed variant:
`Item1` starts a 4-second use that heals 75 HP; taking a hit from another soldier interrupts it and
it is not consumed. HUD shows the medkit bar. Existing inventory/ammo rules apply to guns.

**Bots:** `Bots` in Make Room sets the fill (default 7, up to one short of the room cap, up to 15).
Bots spawn like players with only a knife, run to crates when unarmed, pick up crates they walk
onto, fight with the existing server bot aiming/firing logic once armed, take zone damage and
stay inside the circle when the zone pushes them. They have no special BR-only cheats; their
normal Easy/Normal/Hard skill applies.

**Map:** Any map that offers the standard modes (`mode_offers`: not the horror-only or Pirate
Ship maps); maps are listed normally in Make Room and All/Hot Random works.

**Cut / not included:** squads and team scoring, multiple item tiers or attachments, crate
opening animations, a custom crate model (drawn as a simple gold line box), revive/bleed-out,
knockdowns, vehicles, loot dropping on zone death beyond the existing gun drop, and map-specific
hand-authored loot tables (crates come from each map's nav data). Bots cannot use medkits (they
still carry/gain armour/ammo and only auto-pick crates they walk onto). No service changes were
needed: rooms already list mode, player count and view mode.

## Security and anti-cheat (Round 6)

This is a plain-language summary. It is not a claim that the game is hack proof.

**What the game server enforces now**
- **Movement:** each `Input` must be finite and within the speed cap; a soldier's reported position is clamped to what running speed plus a lag allowance can cover since the last packet. Impossible jumps are corrected in place (not a disconnect), counted, and included in the automatic cheat review at match end. A small spawn allowance lets the first packet settle at the server's spawn point.
- **Shooting:** the weapon must be carried, the shot's origin must be near the eye and its end within the weapon's range, the weapon's own fire rate is enforced (with a 15 % timing tolerance), and the server keeps its own magazine and reserve for every slot. A shot spends a round, an empty magazine cannot fire, and a reload takes the weapon's `reload_time` from the reload flag before the magazine refills (with 0.25 s timing slack for lag). Knife hits must be in front of the swing and within reach. Hits on a soldier the shooter cannot see (or saw a moment ago) are rejected; more hits than pellets are rejected; hit points must be on the victim and the hit zone (head/chest/legs) is taken from where that point is on the body, not from the zone the client says. Wall penetration still uses the existing penetration rules.
- **Grenades:** a throw must be finite, leave from near the thrower, be within the throw speed cap and have a grenade carried; throwing spends it and a blast is only accepted for a throw the server recorded.
- **Damage, health, armour, medkits, zone:** all damage, kills, health, armour absorption, Battle Royale medkit timing/count, zone damage and respawns are computed on the server. Clients cannot send damage, health, kills or revives, and dead soldiers cannot act. Battle Royale crate and medkit actions check alive state, distance and the server's crate contents; weapon/ammo crates update the server's ammo mirror too.
- **Rooms and matches:** joining needs a valid server-issued ticket for that account; full rooms are refused; host-only start and rule changes are kept, and rules cannot change after start. Ranked rooms keep their forced rules (First Person Team Deathmatch, 2 seats, no observers/free join, at most one bot) and `ChangeRoom` cannot clear or replace the server's `ranked_match` id. Battle Royale forces `free_join` off and refuses any join after the match starts. Ranked and Battle Royale options are forced by the server's rule sanitiser, not chosen by the client.
- **Results:** match results, scores, stats and reports are produced by the game server. A ranked rating changes only through the service's signed server report, never a client request.

**What the service enforces**
- Every account action except register, sign-in, status and server registration requires a valid bearer session token.
- Server requests (`/v1/server/*`) must be signed with the registered server's Ed25519 key, carry a timestamp within 600 seconds, and now also carry a nonce that is remembered for the clock window, so the exact same signed request cannot be replayed. A semantic duplicate ranked report (fresh nonce, same match) is still refused with 409.
- In-memory rate limits (per process; reset on restart) are applied: register and sign-in per client IP (20 per 60 s), ranked queue per account (30 per 60 s), result reports per server (120 per 60 s), other server requests per server (600 per 60 s), and server registration per IP (20 per 60 s). Over-limit requests get HTTP 429.
- Ranked reports still must come from the assigned server, name exactly the assigned players, and only the first report for a match changes rating.

**What is not covered**
- Aimbots, triggerbots, macros, wallhack/ESP overlays and other cheats inside a modified client are not detected. The server only hides enemies it cannot see and checks hits for visibility; it does not inspect screenshots, mouse input or memory.
- Modified client visuals, models, textures, sounds, radar markers or UI are not stopped.
- Movement is bounded and corrected but not fully re-simulated from input commands; a speed hack under the generous cap or a small position nudge within the lag allowance may not be caught immediately, only counted for review.
- Hit validation trusts the client's hit point within a 260 cm lag ball and does not re-trace every pellet's full ballistic path; a cheat that knows a visible enemy's position can still fake a plausible hit.
- Room passwords, social endpoints and other service endpoints are not all rate-limited; the service rate limits are in-memory per process and there is no built-in TLS (use a reverse proxy). Nonces and rate counters are not persisted across service restarts.
- This is basic cheat resistance, not a guarantee. Logs and automatic reports still need staff review.

**What to test on Windows**
- Two clients on normal ping: run, jump, crouch, walk, ladder, falls, ADS and third person should not rubber-band or get corrected during normal play; then try a teleport/speed edit and confirm the server clamps it and logs/counts it.
- Fire a full magazine, reload, switch weapons, empty a gun, drop and pick up a gun, take a Battle Royale gun/ammo crate, take a Team Slayer magazine, take an ammunition supply box, throw grenades and use a knife; HUD ammo and received shots/reloads must stay in sync, including on 150-300 ms lag.
- Headshot vs chest/leg hits, wall penetration, shots on an unseen enemy, shotgun pellets, dead-player shooting/medkit attempts, Battle Royale armour/medkit interruption and zone damage.
- Rooms: join a full room, join in-progress with and without free join, join a started Battle Royale match, non-host start/rule change, rule change after start, ranked room rule/ranked-match tampering, and spectators.
- Service: over-limit register/sign-in/queue/report returns 429; replaying the same signed server request returns 401; a fresh signed duplicate ranked report returns 409; ranked rating changes only from the assigned server's report.
- Confirm protocol **28** still handshakes (no wire format changed in this round).

## Look and wording

- Frontborne's dark military green and gold look from Home now covers the server list, channels,
  lobby, waiting room / Make Room, in-match HUD and scoreboard, shop, inventory, character shop,
  options, credits and the dialogs built on the same window kit. Menus keep the old page layout
  underneath so every function works as before (This PC, channels, rooms, mode preset, bots,
  matches, shop data, HOME button and sounds).
- Player-facing Team Vanilla wording is replaced with Frontborne wording on every screen, dialog,
  launcher text and server chat notice. The Dragonfly / Soldier Front credits stay. The old
  importer and the OpenSF license notes still name the upstream project.
- The offline dev profile never opens a network request: the account client is switched off and
  the local server uses local tickets. Online mode talks only to the configured Frontborne
  service.

## What is still old

- The old page scripts still supply the pixel positions of the server list, channel page, lobby,
  room, shop, inventory and options. They are rethemed in code, not rebuilt as new layouts, so
  some old art (map thumbnails, weapon pictures, icons, scroll arrows, in-match digits and scope
  art) and the old menu sounds remain.
- The old social/clan/staff/editor dialogs use the same rethemed widgets, and their layouts are
  unchanged. Friends, requests, blocked, inbox and whisper now use real data from the Frontborne
  service. The Home Friends/Clan summary reads live data; the old lobby clan panels call the real
  clan endpoints but keep their old layout.
- In the offline dev profile the Sign in / Sign out button is replaced by "Offline profile".
  `This PC` works; other servers do not.
- Online accounts now have a real **Profile**, **Loadout** and **Shop** panel on the Home menu
  (buttons at the bottom of the left status box), and the old lobby Shop/Inventory buttons send
  signed-in online players to those panels. Offline/guest profiles keep the old screens and
  cannot use the online shop or loadout.
- Capsules, reward boxes, item use, recharge, staff tools and XP level rewards are still not
  enabled (see `service/README.md`). Normal match reports now update stats and coins through
  signed server reports; only **ranked** reports also change ranked rating and history.
- Anti-cheat is basic server authority plus the ranked service checks above; see
  **Security and anti-cheat (Round 6)** for what is enforced and what is still not covered.

## Account progression, loadout, shop and rewards (Round 7)

Everything below is server/service-side: clients ask, and the signed game server plus the
Frontborne service decide and store the result. Offline/guest profiles have none of it.

- **Profile** (Home left status box, `PROFILE`): shows your code name, rank tier, XP, coins,
  matches, wins/losses, kills/deaths, headshots, accuracy and play time from `/v1/me`. A
  **Claim Daily** button grants 25 coins once per UTC day.
- **Match stats and coins**: when a normal or Ranked match ends, the game server sends its
  signed report to `/v1/server/report`. The service adds matches/wins/losses/kills/deaths/
  headshots/shots/hits/play time and pays coins: 10 per reported match, +10 for a win, +25 for
  your first reported match of the UTC day. Reports are deduplicated by match id (or ranked
  match id) so a retry cannot pay twice, and only the registered server's signature counts.
- **Loadout** (Home left status box, `LOADOUT`): six slots (primary, secondary, melee, three
  throwable cells). Click a slot to cycle through weapons your account owns that fit that cell;
  throwables cannot repeat. Saving sends `/v1/loadout`; the service validates ownership, cell
  fit and uniqueness, stores the codes in the account record and returns them on
  `/v1/server/profile`. The game server still checks ownership and fits each weapon into the
  right cell when the player joins a match, and replaces anything unowned with the starter kit.
  Battle Royale still starts with only a knife. The old inventory equip button also uses the
  same saved loadout endpoint.
- **Shop** (Home left status box, `SHOP`): the catalog is generated from the game's own weapon
  table (65 non-admin weapons: primaries, secondaries, melee and throwables). The starter kit
  (M4A1, Glock23, M9, M67) is owned by default; other items cost coins, priced from the game's
  SP price (`max(20, sp_price / 100)`). Buying calls `/v1/shop/buy`; the service checks the
  item exists, is not already owned, and your balance covers the price, then deducts and marks
  it owned in one locked step, so racing requests cannot go negative or buy twice. Coins show
  on the shop tabs.
- **Password reset**: on the service host run
  `py -3 service\frontborne_service.py --reset-token USERNAME --data service\data`. It prints a
  signed 15-minute reset code bound to that account (the service's Ed25519 key). In the
  launcher click **Forgot password? (reset code)**, type username, code and a new password, and
  press **Set new password**. Old sessions are signed out.
- **Account deletion**: in the launcher type your username and password and click **Delete
  account**. The launcher signs in, then calls `/v1/account/delete` with the password
  confirmation and session token; the service removes the account and its sessions.

Still missing or stubbed (not faked): capsules and reward boxes, item use/recharge, staff tools
(`/v1/staff/*` still 403) and admin ban tooling, XP level-up bonuses, and ranked team queue.
Levels were cut: rank tiers come from Ranked rating, and the cheap reward chosen is the daily
claim plus first-match-of-day bonus. The old lobby shop/inventory screens remain as legacy
screens for offline/guest profiles and still show old local data.

How to use it from Home: sign in on the launcher, open the game, then use the `PROFILE`,
`LOADOUT` and `SHOP` buttons at the bottom of the left status box. `BACK TO PLAY` closes the
panel. Profile needs a moment to load after sign-in; the shop loads when opened (tabs:
Primary, Secondary, Melee, Throw; 8 items per page).

## Build on your PC

Tools to install once:

- **Visual Studio 2026** with the **Desktop development with C++** workload (MSVC C++23 tools and
  the Windows SDK). The CMake generator is `Visual Studio 18 2026`.
- **CMake 3.28 or newer** (add it to PATH).
- **Python 3** with the `py` launcher on PATH (it embeds the shaders at build time).

Steps:

1. Get the latest `main` of this repo onto the PC (GitHub **Code > Download ZIP**, then extract to
   a normal folder such as Desktop or Documents).
2. If you have not run the play kit before, run `play-soldier-front\Play Soldier Front.cmd` once.
   It puts the original game data in `play-soldier-front\data` (you can close the game and ignore
   Team Vanilla's sign-in window; the data is already on disk).
3. Double-click **`game\Build Frontborne.cmd`**. It:
   - runs `Get-Source.ps1`: downloads the pinned OpenSF source archive, extracts the full source
     tree into `game\`, applies the Frontborne fork patches and new files, and installs
     `vendor/` and `Client/Content` (first run only, about 130 MB);
   - configures with `-G "Visual Studio 18 2026" -A x64 -DFRONTBORNE_DEV_BYPASS=ON`;
   - builds `bin\Frontborne.exe` and `bin\FrontborneServer.exe` in Release;
   - links `bin\data` to `play-soldier-front\data` with a folder junction (no second 1.3 GB copy).
4. Start the Frontborne service in a terminal (keep it open):

   ```powershell
   py -3 service\frontborne_service.py --host 127.0.0.1 --port 8787 --data service\data
   ```

   For dev-only ranked bot fill, add `--ranked-dev-bots` to that command (default off).

5. Double-click **`game\Play Frontborne.cmd`**. Leave SERVICE URL at
   `http://127.0.0.1:8787/` (or enter the URL of your service PC), create an account or sign in,
   then the game opens on the new Home menu signed in with that account. To play offline, close
   the service and use a local profile or **Continue as guest**; the launcher falls back to
   `--offline` automatically.

Exact commands if you prefer a terminal (from `game\`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Get-Source.ps1
cmake -S . -B build -G "Visual Studio 18 2026" -A x64 -DFRONTBORNE_DEV_BYPASS=ON
cmake --build build --config Release --target Frontborne FrontborneServer
```

If `bin\data` is missing after a manual build, create a junction or copy the data folder:

```powershell
New-Item -ItemType Junction -Path .\bin\data -Target ..\play-soldier-front\data
```

Then start the service (step 4 above) and `game\Play Frontborne.cmd`. Offline profiles and guest
mode still work without the service. See [service/README.md](service/README.md) for the service
commands, dedicated server registration and what is stubbed.

### Run the dedicated server offline (optional)

From `game\`:

```powershell
.\bin\FrontborneServer.exe --offline
```

It runs on UDP 27301 with no registration and no account service, loopback only. It needs
`bin\data` (included by the junction above) and writes its files (`accounts`, `channels.cfg`, ...)
under `bin\`. The normal game's This PC mode already starts this same core for you.

## Layout

```
game/
  service/                      Frontborne online service (Python 3, tests, README)
  fork/patches/                 52 unified diffs against the pinned upstream base
  fork/Apply-Fork.py            applies the patches with py -3
  fork/UPSTREAM.txt             upstream URLs and commit SHAs
  launcher/                     FrontborneLauncher.ps1 (service sign-in + offline fallback)
  Get-Source.ps1                fetches pinned base + vendor, applies the fork
  Build-Frontborne.ps1, *.cmd    build and play entry points
  README.md, .gitignore          fork docs
  --- filled in by Get-Source.ps1 (ignored by git) ---
  CMakeLists.txt, cmake/        build files (Frontborne.exe + FrontborneServer.exe targets)
  Client/PC/                    Windows entry point (main.cpp)
  Client/Source/Game/           app, screens (Home.cpp is new), net session, UI, world
  Client/Source/Engine/         window, D3D11/D3D12/OpenGL, audio, input
  Shared/                       shared engine, Soldier Front loaders, protocol, rules, modes
  Server/Source/                server core, bots, matches, dedicated main.cpp
  vendor/                       fetched build dependencies
  build/, bin/                  build output
```

## Checks done here and known risks for the first compile

- `fork/Apply-Fork.py` was tested on a clean copy of the pinned upstream tree: all 52 patches
  applied, and the result matched the edited tree byte-for-byte (including   `Home.cpp` and `service/`). Re-run after Round 7: all 52 patches apply cleanly with the account
  progression, loadout, shop, reward, password reset/deletion and Home panel changes.
- Every changed C++ file that can be checked on Linux (`Home.cpp`, `App.cpp`, `App.hpp`,
  `SessionTvas.cpp`, `Session.hpp`, `Tvas.hpp`, `Tvas.cpp`, `Https.cpp`, `Server.cpp`,
  `Pages.cpp`, `Common.cpp`, `Front.cpp`, `Screens.hpp`, `TvasClient.cpp/.hpp`, `Ui.hpp`,
  `Ui.cpp`, `Page.cpp`, `Kit.cpp`, `Options.cpp`, `Credits.cpp`, `Social.cpp`, `Staff.cpp`,
  `ShopEditor.cpp`, `Match.cpp`, `Hud.cpp`, `Session.cpp`, `Server.hpp`, `Server/Shop.cpp`,
  `Server/Staff.cpp`, `Server/TvasLink.cpp`, server `main.cpp`, `Rules.hpp/.cpp`,
  `Protocol.hpp`, `Settings.hpp/.cpp`, `Lobby.cpp`, `GameWorld.hpp/.cpp`) passed
  `g++ -std=c++23 -fsyntax-only` with the dev-bypass define. Round 5 added syntax-only passes for
  `Shared/Game/Modes.hpp/.cpp`, `Shared/Game/Protocol.cpp`, `Server/Source/Match.hpp`,
  `Server/Source/Modes.cpp`, `Client/Source/Game/World/Objectives.cpp` and `Radar.cpp` (along with
  the earlier changed files). `Client/PC/main.cpp` includes `windows.h` and was not re-checked
  here (only `--service` and `--token` parsing lines changed). This checks C++ syntax and types,
  not MSVC linking or runtime.
- The service's own tests pass on Linux (`python3 -m unittest test_service`, 11 tests including
  Ranked queue/match, win/loss/draw rating, leaderboard, duplicate/invalid report rejection,
  nonce replay rejection, rate limits on register/sign-in/queue/report and restart persistence),
  and the service's Ed25519 signatures were checked against the game's C++ Ed25519 code both ways.
- Round 6 re-ran `g++ -std=c++23 -fsyntax-only` on the changed server/shared files
  (`Server/Source/Match.cpp`, `Match.hpp`, `Modes.cpp`, `Server.cpp`, `Shared/Game/Rules.cpp`).
- Round 7 service tests pass on Linux (`python3 -m unittest test_service`, 14 tests: the earlier
  11 plus match stats/coins/report dedupe, daily reward claim, shop balance/ownership and racing
  buys, loadout save/load/ownership validation, signed password reset and account deletion).
  Round 7 changed C++ files (`Session.hpp`, `SessionTvas.cpp`, `Screens.hpp`, `Home.cpp`,
  `Common.cpp`, `Match.cpp`, `Server.cpp`) passed `g++ -std=c++23 -fsyntax-only` with the
  dev-bypass define. The launcher additions were not run in WPF.
- The launcher script is ASCII-only and its XAML parses as XML; it was not run in WPF.
  PowerShell scripts were brace/paren checked but not run on Windows.
- Nothing here was compiled with MSVC or run on Windows. Watch for MSVC-only warnings/errors,
  especially in `Home.cpp`, `App.cpp`, `Pages.cpp` and the scripts.
- The launcher's WPF window and the Home menu layout have not been viewed yet.
- `This PC` online flow, dedicated server registration/listing and friends/whisper/clan in the
  game UI should be tested first on Windows.
- Ranked in the game UI has not been compiled, linked, viewed or played on Windows. Check on
  Windows: Home Ranked panel layout and buttons; solo queue searching/cancel and waiting state;
  two-client match assignment on a listed dedicated server; host room creation and guest join by
  `Ranked #` title/password; guest auto-ready and host auto-start; dev-bot fill with
  `--ranked-dev-bots`; rank line in Home/profile/in-game HUD/result screen; leaderboard tab;
  and that the service receives one signed ranked report per match.
- Battle Royale has not been compiled, linked, viewed or played on Windows either. Check on
  Windows: Home Battle Royale tile/panel layout (new 4th tile row and moved Social panel); create
  BR room with presets and `Bots` count; join from the room list; start on This PC with default
  bots; bots loot/fight/take zone damage; crate models/markers/pickup prompt and Use pickup; ammo,
  armor and medkit pickup and HUD values; timed medkit plus hit interruption; zone wall in first
  and third person, radar circles and crate marks; HUD alive/zone/kills/outside warning; no respawn
  and spectating after death; result screen placement and winner; dedicated-server BR room with
  two clients and protocol 28 handshake; and that Ranked/other modes still start as before.
- Round 6 server authority and service hardening have not been compiled, linked or played on
  Windows either. Use the **What to test on Windows** list in the security section above.
- Round 7 account progression, loadout, shop, rewards and password reset/deletion have not been
  compiled, linked, viewed or played on Windows. Check on Windows: Home Profile/Loadout/Shop
  button layout and panel heights; Profile loading after sign-in and daily claim; Loadout clicks
  cycling owned weapons and saving; Shop tabs/pages and BUY with enough/too few coins; old lobby
  Shop/Inventory redirect for signed-in players; a normal and a Ranked match paying coins and
  updating Profile stats (and no double pay on retry); the saved loadout appearing in the next
  match on a dedicated server and an unowned code being refused/replaced; launcher Forgot
  password and Delete account against the service; and that offline/guest still opens the old
  screens. Re-run `--reset-token USERNAME` on the service host to get a code for the launcher.
