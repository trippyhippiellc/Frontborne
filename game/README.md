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
protection. The game and launcher still wait for the first Windows build. Round 8 fixes the
missing weapon models, swaps to Ctrl crouch / Shift sprint, rebuilds the launcher and Home
mode flow, and adds D-pad menu input. Round 9 fixes the Home VanGUI `Missing End()` error,
widens the hitboxes to the drawn soldier and tightens server hit checks, fixes first-person
ADS placement and FOV, fixes the 3D preview renderer and adds weapon previews, and gives the
menus and HUD the Frontborne gunmetal/slate/orange look. Round 10 adds the Frontborne Dev
Console (`game/devconsole/`, `game/Dev Console.cmd`): bulk export and import of assets, one
JSON registry, a dev layer and in-game placement mode, Blender scripts, and a build script that
finds Visual Studio 2022 or 2026.

## Where it came from

| Part | Upstream | Commit |
|---|---|---|
| Client + This PC server core + dedicated server | https://github.com/TsyVM/OpenSF-Client | `9c3c278dea08123c8a09a86f727b7e836c855f57` |
| Dedicated server (same `Server/Source` and `Shared` files) | https://github.com/TsyVM/OpenSF-Server | `c25e19dfff2d4d9532c697bff66e7f1c137628d3` |

The two upstream trees have identical `Shared/` and `Server/Source/` files, so this fork keeps one
copy. `FrontborneServer.exe` is built from `Server/Source/main.cpp` and the same core. The upstream protocol is 25; Frontborne's protocol version is 37 (throwables round 2: smoke grenade
and flashbang, `FragAction`/`FragFx` kind and counts, `FlashBlind`; 36 added the frag grenade, 35
the Battle Royale teams in ModeState, 28 the zone/item state and `BrAction`, 27 the Ranked match id,
and 26 the room view mode and the aiming flag).
The exact pins are also in `game\fork\UPSTREAM.txt`.

**How the fork is stored on `main`:** `game\` holds the Frontborne fork layer - `fork\patches`
(83 small unified diffs against the pinned upstream base), the new
`Client/Source/Game/Screens/Home.cpp`, `fork/devcontent/DevContent.hpp/.cpp` (copied to
`Shared/Game/` by `Get-Source.ps1`), `devconsole/`, `CMakeLists.txt`, the launcher, build/setup
scripts and this README. The remaining 4 MB upstream base tree is not copied file-by-file into this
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
6. **New Home menu.** After boot you land on a clean dark/gold landing screen
   (`Screens/Home.cpp`): three big tiles for Quick Play, Battle Royale and Training, with a
   tidy footer row for Profile, Loadout, Shop, Ranked, Social, Settings, Servers and Exit.
   Quick Play opens a mode screen (Team Deathmatch, Team Battle, Single Battle, Sniper Mode;
   team size and first or third person) whose PLAY button creates and starts a bot-filled local
   match with no room screen. Battle Royale opens a mode screen with Unranked/Ranked and
   Solo/Duo/Trio/Squad selectors plus lobby size; Ranked and the larger squads are shown
   disabled until they exist. The old room list stays reachable as Custom / Private room
   inside Quick Play. The old channels, lobby, room, bots, shops and matches still run behind
   it. A HOME button on the old top bar returns to the new menu. The Home profile chip and
   status panel show the player's ranked tier, rating and win/loss/draw record while signed in
   to the Frontborne service.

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

**Starting a match:** From Home open **Battle Royale**. The mode screen offers
**Unranked / Ranked**, **Solo / Duo / Trio / Squad** and a lobby size (8, 12 or 16 players) with
one **PLAY** button that starts a bot-filled match on This PC. Ranked and the non-Solo squads are
shown disabled for now. The old room-based path is still available through
**Custom / Private room** in Quick Play: Make Room keeps the game type `Battle Royale`, the `Bots`
selector (0 to 15), normal maps that offer Battle Royale, and First or Third Person view. BR rooms
show `BATTLE ROYALE` in the lobby Type column and `Battle Royale / First Person` (or
Third Person) with `players/max` in the room preview. No Team Vanilla wording is added.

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
  (buttons in the footer and in the old left status box), and the old lobby Shop/Inventory
  buttons send signed-in online players to those panels. Offline/guest profiles keep the old
  screens and cannot use the online shop or loadout.
- Capsules, reward boxes, item use, recharge, staff tools and XP level rewards are still not
  enabled (see `service/README.md`). Normal match reports now update stats and coins through
  signed server reports; only **ranked** reports also change ranked rating and history.
- Anti-cheat is basic server authority plus the ranked service checks above; see
  **Security and anti-cheat (Round 6)** for what is enforced and what is still not covered.

## Account progression, loadout, shop and rewards (Round 7)

Everything below is server/service-side: clients ask, and the signed game server plus the
Frontborne service decide and store the result. Offline/guest profiles have none of it.

- **Profile** (Home footer `PROFILE`): shows your code name, rank tier, XP, coins,
  matches, wins/losses, kills/deaths, headshots, accuracy and play time from `/v1/me`. A
  **Claim Daily** button grants 25 coins once per UTC day.
- **Match stats and coins**: when a normal or Ranked match ends, the game server sends its
  signed report to `/v1/server/report`. The service adds matches/wins/losses/kills/deaths/
  headshots/shots/hits/play time and pays coins: 10 per reported match, +10 for a win, +25 for
  your first reported match of the UTC day. Reports are deduplicated by match id (or ranked
  match id) so a retry cannot pay twice, and only the registered server's signature counts.
- **Loadout** (Home footer `LOADOUT`): six slots (primary, secondary, melee, three
  throwable cells). Click a slot to cycle through weapons your account owns that fit that cell;
  throwables cannot repeat. Saving sends `/v1/loadout`; the service validates ownership, cell
  fit and uniqueness, stores the codes in the account record and returns them on
  `/v1/server/profile`. The game server still checks ownership and fits each weapon into the
  right cell when the player joins a match, and replaces anything unowned with the starter kit.
  Battle Royale still starts with only a knife. The old inventory equip button also uses the
  same saved loadout endpoint.
- **Shop** (Home footer `SHOP`): the catalog is generated from the game's own weapon
  table (65 non-admin weapons: primaries, secondaries, melee and throwables). The starter kit
  (M4A1, Glock23, M9, M67) is owned by default; other items cost coins, priced from the game's
  SP price (`max(20, sp_price / 100)`). Buying calls `/v1/shop/buy`; the service checks the
  item exists, is not already owned, and your balance covers the price, then deducts and marks
  it owned in one locked step, so racing requests cannot go negative or buy twice. Coins show
  on the shop tabs.
- **Password reset**: on the service host run
  `py -3 service\frontborne_service.py --reset-token USERNAME --data service\data`. It prints a
  signed 15-minute reset code bound to that account (the service's Ed25519 key). In the
  launcher click **Forgot password?**, type username, code and a new password, and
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
`LOADOUT` and `SHOP` buttons in the footer. `BACK TO PLAY` closes the panel. Profile needs a
moment to load after sign-in; the shop loads when opened (tabs: Primary, Secondary, Melee,
Throw; 8 items per page).

## Build on your PC

Tools to install once:

- **Visual Studio 2022** (17.10 or newer) or **Visual Studio 2026** with the **Desktop
  development with C++** workload (MSVC C++23 tools and the Windows SDK). `Build-Frontborne.ps1`
  finds either one with `vswhere` and uses the matching CMake generator (`Visual Studio 17 2022`
  or `Visual Studio 18 2026`). If `build\` was configured by the other generator, the script
  removes it first and configures again.
- **CMake 3.28 or newer** (add it to PATH).
- **Python 3** with the `py` launcher on PATH (it embeds the shaders at build time, and runs
  the Dev Console and the service).

Steps:

1. Get the latest `main` of this repo onto the PC (GitHub **Code > Download ZIP**, then extract to
   a normal folder such as Desktop or Documents).
2. If you have not run the play kit before, run `play-soldier-front\Play Soldier Front.cmd` once.
   It puts the original game data in `play-soldier-front\data` (you can close the game and ignore
   Team Vanilla's sign-in window; the data is already on disk).
3. Double-click **`game\Build Frontborne.cmd`**. It:
   - runs `Get-Source.ps1`: downloads the pinned OpenSF source archive, extracts the full source
     tree into `game\`, applies the Frontborne fork patches and new files (including
     `Shared\Game\DevContent.hpp/.cpp`), and installs `vendor/` and `Client/Content` (first
     run only, about 130 MB);
   - picks the generator for the installed Visual Studio (2022 or 2026, found with vswhere),
     drops `build\` when its cached generator does not match, then configures with
     `-G "<generator>" -A x64 -DFRONTBORNE_DEV_BYPASS=ON`;
   - builds `bin\Frontborne.exe` and `bin\FrontborneServer.exe` in Release;
   - links `bin\data` to `play-soldier-front\data` with a folder junction (no second 1.3 GB copy).
4. Start the Frontborne service in a terminal (keep it open):

   ```powershell
   py -3 service\frontborne_service.py --host 127.0.0.1 --port 8787 --data service\data
   ```

   For dev-only ranked bot fill, add `--ranked-dev-bots` to that command (default off).

5. Double-click **`game\Play Frontborne.cmd`**. Leave Service address at
   `http://127.0.0.1:8787/` (or enter the URL of your service PC), create an account or sign in,
   then the game opens on the new Home menu signed in with that account. To play offline, close
   the service and use a local profile or **Continue as guest**; the launcher falls back to
   `--offline` automatically.

Exact commands if you prefer a terminal (from `game\`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Get-Source.ps1
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 -DFRONTBORNE_DEV_BYPASS=ON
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
  devconsole/                   Frontborne Dev Console (Python 3 stdlib tool, tests, Blender scripts)
  fork/patches/                 83 unified diffs against the pinned upstream base
  fork/devcontent/              DevContent.hpp/.cpp copied to Shared/Game by Get-Source.ps1
  fork/Apply-Fork.py            applies the patches with py -3
  fork/hitbox_selftest.cpp      standalone hitbox check (Round 9, not part of the build)
  fork/UPSTREAM.txt             upstream URLs and commit SHAs
  launcher/                     FrontborneLauncher.ps1 (service sign-in + offline fallback)
  Get-Source.ps1                fetches pinned base + vendor, applies the fork
  Build-Frontborne.ps1, *.cmd    build, play and Dev Console entry points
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

- `fork/Apply-Fork.py` was tested on a clean copy of the pinned upstream tree: all 83 patches
  applied (Round 10 added patches 0075-0083 on top of the Round 9 set), and the result matched
  the edited tree byte-for-byte (including `Home.cpp`, `DevContent.*` and `service/`).
- Every changed C++ file that can be checked on Linux passed `g++ -std=c++23 -fsyntax-only`
  (Round 10 changed files: `DevContent.cpp`, `Shared/Game/*` and `Server/Source/*` patch
  targets, `Client/Source/Game/App.cpp`, `World.cpp`, `Screens.hpp`, `Ui.cpp`; the
  Windows-only `Client/PC/main.cpp` was not checked here). This checks C++ syntax and types,
  not MSVC linking or runtime.
- Round 10 Python tests in `game\devconsole\tests` (31 tests: OBJ/MTL/glTF export, OBJ and
  glTF import, LMA/FXA/FXM writers, texture decode, registry, server endpoints; 1 optional
  real-data round trip is skipped unless `FRONTBORNE_DATA` points at shipped data). A C++
  harness linked with the game's own `Shared/SF/Lma.cpp` loaded the console's imported LMA.
- Round 9 hitbox self-test (`fork/hitbox_selftest.cpp`, built with `Ballistics.cpp`,
  `Movement.cpp` and `CollisionMesh.cpp`): 21 checks pass on Linux - center-mass hits at 20 m
  and 50 m, head, legs, shoulder edges at +/-24 cm and leg stance at 20 cm, the top of the head
  at 177 cm, neck and waist seams, miss outside the body and beyond range, crouch (141 cm) and
  air-tuck (118 cm) zones, and a side shot. It tests `ray_soldier` only, not the live server.
- Service tests pass on Linux (`python3 -m unittest test_service`, 14 tests: Ranked
  queue/match, rating, leaderboard, duplicate/invalid report rejection, nonce replay rejection,
  rate limits, match stats/coins/report dedupe, daily reward claim, shop balance/ownership and
  racing buys, loadout save/load/ownership validation, signed password reset and account
  deletion). Round 10 did not change the service.
- The launcher script is ASCII-only and its XAML parses as XML; it was not run in WPF.
  PowerShell scripts were brace/paren checked but not run on Windows.
- Nothing here was compiled with MSVC or run on Windows. Watch for MSVC-only warnings/errors,
  especially in `Home.cpp`, `App.cpp`, `Pages.cpp`, `DevContent.cpp` and the scripts.
- The Dev Console page was fetched headless and its script passed `node --check`, but the page
  was not viewed in a real browser here. The Blender scripts were not run inside Blender.
- Round 10 in-game checks for Windows: start the game with `--dev`, import a weapon in the
  console, confirm it replaces the slot (or appears as a new slot); open a map, press F8, F10,
  move/rotate/scale with the keys above, press Enter, restart and confirm the prop reloads from
  `bin\dev_registry.json`. Then start the game without `--dev` and confirm it behaves exactly as
  before (registry ignored).
- The launcher's WPF window and the Home menu layout have not been viewed on Windows yet.
- Round 9 Home: check no red VanGUI error box appears on Home, and open/close every Home panel
  (Profile, Loadout, Shop, Ranked, Social, Settings, Servers, Exit, all mode screens) and the
  other screens. Check the new landing cards and footer labels.
- Round 9 hitboxes: in a bot match shoot bots at center mass, head, legs and shoulders at normal
  range and in third person, and stab with the knife in first and third person. Hits must
  register every time at center mass. If a bot hit is still refused, note the weapon, range and
  stance; the server still validates range, spread allowance and line of sight.
- Round 9 ADS: check each gun in first person (rifle, SMG, pistol, sniper) - the gun must stay
  solid, point at the screen center and shots must land on the reticle; check the sniper scope
  still opens; check third-person ADS still centers and fires.
- Round 9 3D viewers: check Profile (soldier preview), Loadout (weapon preview changes with the
  slot), Shop (selected item preview) and the old model/weapon viewer. A slow box showing
  `LOADING 3D...` must turn into the model; `NO 3D PREVIEW` / `NO WEAPON IN SLOT` means the data
  pack or model is missing (`bin\data\weapon` and `bin\data` must exist).
- Round 8 weapon fix: check on Windows that the player's first-person viewmodel and every bot's
  third-person gun show in Quick Play and Training, and that a fresh local profile still starts
  with the starter kit. If a gun is still invisible, check `bin\data\weapon` exists and that the
  client log does not report a missing weapon model.
- Round 8 Home flow: check the three tiles, Quick Play mode screen and PLAY starting a bot match
  with no room screen, BR mode screen (Ranked and non-Solo disabled), Training PLAY, the footer
  buttons, and Custom / Private room opening the old room list.
- Round 8 controls and pad: check Left Shift runs and Left Ctrl crouches in a match and in the
  Options list; check an old settings file with Shift = crouch moves over; check an Xbox pad moves
  the menu pointer with sticks and D-pad, A confirms, B backs out, Start opens pause, and the
  match buttons fire, aim, reload, use and crouch.
- `This PC` online flow, dedicated server registration/listing and friends/whisper/clan in the
  game UI should be tested on Windows.
- Ranked and Battle Royale have not been compiled, linked, viewed or played on Windows yet. Use
  the earlier checklists for Ranked, Battle Royale, server authority and Round 7 progression.

## Round 8: weapons visible, new controls, clean launcher and Home

**Weapons fix.** A local profile with no saved `record` in its profile used to replace the
starter kit with empty slots, so the player and their view model had no gun. The server now
keeps the starter kit when a profile has no saved loadout, and the match fills an empty primary,
sidearm or knife with the issued starter weapon. Bots use the same starter kit. This makes the
player, the first-person view model and bots carry visible guns; the client still loads weapon
models from `bin\data\weapon` (the data folder must exist).

**Controls.** Left Ctrl crouches and Left Shift sprints/runs now (the action formerly called
"Walk" is labelled "Sprint"). Existing settings files that still had Shift = crouch and
Ctrl = walk are moved to the new keys once. The Options controls list shows the new names.
Controller support already existed for matches; the menu pointer now also moves with the
D-pad (A confirms, B goes back, X is right-click, Start is Esc), and a connected Xbox-style
pad switches on by itself.

**Launcher.** `launcher/FrontborneLauncher.ps1` is rebuilt: a quiet brand panel and one sign-in
card (username, password, Play, Create account, Continue as guest, Forgot password?, Delete
account, optional service address). Build-status text and the account-service box are gone.
Service sign-in, offline local profiles and guest mode are kept.

**Home menu.** The landing screen is now three large tiles: Quick Play, Battle Royale and
Training, with a tidy footer row for Profile, Loadout, Shop, Ranked, Social, Settings, Servers
and Exit. Quick Play opens a mode screen (Team Deathmatch, Team Battle, Single Battle, Sniper
Mode; 2v2 to 5v5; first or third person) with one big PLAY button that creates a bot-filled
local match and starts it without any room screen. Battle Royale opens a mode screen
(Unranked/Ranked, Solo/Duo/Trio/Squad, lobby size) with one PLAY button; Ranked Battle Royale
and Duo/Trio/Squad are shown as not available yet. The old room list and Make Room stay
reachable as "Custom / Private room" inside Quick Play.

**Still weak.** The in-game HUD, old lobby screens, shop/profile panels and fonts still use the
old layout; only the landing screen, mode screens and launcher got the clean pass. There is no
new art. Controller menu navigation is a virtual pointer, not focus-based highlight navigation.
Battle Royale squads and Ranked Battle Royale are not implemented. Weapon visuals depend on the
Soldier Front `bin\data` pack.

## Round 9: Home error, hitboxes, ADS, 3D viewers and the Frontborne look

**A. VanGUI `Missing End()` on Home.** `Home.cpp` called `begin_area("##frontborne_home", ...)` but
never called `end_area()` (`VanGui::End`), and its `if (!begin_area(...)) return;` path skipped
any close too. The new `draw_home` always calls `end_area()` after the body, including when
`begin_area` returns false, and every panel uses the same pattern.

**B. Hitboxes and hit registration.** Three separate causes:
- The shared shapes in `Shared/Game/Ballistics.cpp` were narrower and shorter than the drawn
  soldier: head +/-10 cm, chest +/-20 cm, legs +/-18 cm with the top at `h - 2`, and the chest
  ended at `h - 26` while the head started at `h - 28`. Shots at the head top, shoulders, arms,
  leg edges and the tiny seams could miss. Now: head +/-13 cm from `h - 30` to `h`, chest
  +/-26 cm from `0.45h` to `h - 28`, legs +/-21 cm from `0` to `0.47h`; the shapes overlap so
  there is no gap. Heights follow the hull (standing 178, crouch 141, air tuck 118).
- The server's own hit check in `Server/Source/Match.cpp` used different zone thresholds
  (`hh - 45` / `h * 0.48`) than the client (`h - 26` / `h * 0.48`), so a hit the client drew as
  a head shot could be re-zoned or rejected. Both now use `hh - 30` and `hh * 0.45`; the
  server's line-of-sight check now tests each body point it validates instead of only the five
  old points, so limb and shoulder hits are not rejected by a wall corner.
- Knife/stab: the server's cone was `dot < 0.2` and the reach was too short when the attacker
  was in third person, where the client traced from the chase camera 180 cm behind the player
  instead of the player. The server knife check is now `dot < 0.0` with reach
  `melee_range * 1.35 + 150`, and the client's melee trace adds 240 cm when in third person.
  The client's fire trace gets the same third-person allowance.
`fork/hitbox_selftest.cpp` checks the shared shapes (21 checks, passes on Linux).

**C. ADS.** The viewmodel ADS shift was applied as a world-axis translation
(`Mat4::translation(shift) * vm_world_`), so it depended on yaw, pulled the gun toward and
below the near plane, and the gun's butt came forward and its parts clipped (see-through). The
viewmodel was also drawn with the fixed `viewmodel_fov` while the world FOV narrowed, so it
looked twisted and did not line up with the reticle. Now the sight is placed in camera-local
axes so the bore line lands at the screen center, the gun is pushed 8 cm away from the eye so
it stays solid, and the viewmodel FOV blends to the world vertical FOV while aiming
(`vm_fov_deg_`, passed to `begin_view_model`). The sniper scope path is unchanged.

**D. 3D viewers.** `ModelStage` could render a posed soldier but not a weapon, and its MSAA
fallback returned before drawing (`samples_ > 1 && !shot.msaa`), which left previews blank on
render targets that did not get MSAA. It now has `weapon_live(id, yaw)` / `weapon_loading(id)`
and loads weapon view models from the Soldier Front data pack (`bin\data\weapon`), falls back
to non-MSAA, and skips a missing picture instead of failing. The Shop preview shows a clear
`LOADING 3D...` / `3D PREVIEW UNAVAILABLE` fallback instead of an empty box. Home Profile shows
the player's soldier, Loadout the weapon of the selected slot, Shop the selected item's weapon.
Previews still need the Soldier Front data pack (`bin\data\weapon`) for weapon models; without
it they show `NO WEAPON IN SLOT` / `NO 3D PREVIEW`.

**E. Look overhaul.** One palette in `Ui.hpp` (gunmetal blue-black background, slate panels,
signal orange accent, ice-white text, signal colours for teams and states) applied to the
buttons, panels, page kit and old pages (`Ui.cpp`, `Kit.cpp`, `Page.cpp`). `Home.cpp` is rebuilt
with drawn icons and an emblem made in code, shaped cards with corner brackets, a grid and
emblem backdrop, a profile card in the header, three mode cards (Quick Play / Battle Royale /
Training), Account panels (Profile stats + soldier preview, Loadout rows + weapon preview,
Shop categories/list + preview + BUY), and a footer of icon nav items with short labels. The in
match HUD was restyled to match: match header (slate bar, orange cap, team colour strips and
scores), vitals plate (health number, silhouette, HP bar), ammo plate (round counts, weapon
name/art), kill-feed rows, and a dark slate radar with an orange sweep. Long description text
was removed from Home.


## Round 10: Frontborne Dev Console (export, import, registry, placement)

A separate tool outside the game exe, in `game\devconsole\`, started by double-clicking
`game\Dev Console.cmd` (`py -3 devconsole\app.py`). Python 3.12 standard library only, local
web page at `http://127.0.0.1:8790/` (single inline HTML, gunmetal and orange).

- **Browse and export**: lists weapon models, soldier models, animations, textures, sounds and
  maps from the data folder (`bin\data` or `..\play-soldier-front\data`). Multi-select or
  select all; exports OBJ + MTL + PNG textures + glTF + GLB + a sidecar JSON (source key,
  scale, bones, textures) per model. TGA/BMP/DDS (DXT1/3/5) decode to PNG with the stdlib;
  JPEG stays JPEG. One bad file never stops a batch: the job lists each failure.
- **Import**: OBJ or glTF/GLB (+ texture) back to LMA geometry, using a template weapon's rig,
  hands and clips (or a template character's rig and other pieces, or a free prop model).
  Writes into `game\bin\devdata\<pack>\x001.sff` in the game's own archive format and into
  `game\bin\dev_registry.json` (name, type, slot, stats, sounds, label, placement).
  Round trip: export `bhw/sf_a_ak74/sf_a_g_ak74.lma`, import it as a new weapon on template
  `ak74`, replace code `A013` (AK-74), and the game loads the imported LMA via the dev layer.
- **Game side** (patches 0075-0083 and new `Shared/Game/DevContent.hpp/.cpp`): reads the
  registry and mounts the dev layer only with `--dev` (client), `--dev-console` (dedicated
  server) or `FRONTBORNE_DEV=1`. A weapon entry with `replace` overrides that base weapon's
  model, name and stats (empty = a new slot with code `x:dev:<name>`); a character entry adds
  a soldier skin (`x:dev:<name>`); props are drawn on their map at x/y/z/yaw/scale. With the
  flag off, or no registry, nothing is read and the game is unchanged.
- **Placement mode** (with `--dev`): in a map press F8, F10 spawns a prop, F9 selects the next,
  arrows move, PgUp/PgDn height, Z/X rotate, -/+ scale, B cycles behaviour
  (static/pickup/weapon_spawn), Enter saves to `dev_registry.json`, Backspace deletes. Labels
  and coordinates can also be edited in the console's Registry and Props tabs. Props are
  visual placements saved with their behaviour; pickup/weapon_spawn gameplay is not executed
  by the server yet.
- **Blender scripts**: `devconsole/blender/fb_import.py` and `fb_export.py` (with
  `fb_common.py`) add File > Import / Export entries and keep the sidecar's export scale so a
  round trip through Blender returns at native game size. Exact steps: `devconsole/README.md`.
- **Build fix**: `Build-Frontborne.ps1` no longer hardcodes Visual Studio 18 2026; it uses
  `vswhere`, accepts VS 2022 or 2026 and removes a mismatched `build\` folder.

Checks run in the Linux workspace: 31 Python tests (`py -3 -m unittest discover -s
devconsole/tests`; 1 optional real-data test skipped because no shipped data pack is in the
workspace), headless server API tests, `g++ -std=c++23 -fsyntax-only` on the changed C++
files, a C++ harness linked with the game's own `Shared/SF/Lma.cpp` reading the console's
imported LMA, the clean-upstream Apply-Fork simulation (83 files written, all changed files
byte-match), and the service tests. Not run here: the MSVC build, a real-data round trip and
in-game placement (no Windows, no shipped data pack, no GPU).
