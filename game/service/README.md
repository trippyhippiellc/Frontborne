# Frontborne online service

This folder is Frontborne's own account, server-list, ticket and social service.
It replaces the old Team Vanilla account service for Frontborne. It uses Python 3
standard library only (no packages, no paid host, no GitHub Actions). Python 3 is
already needed for the Frontborne build scripts.

## Start the service on a PC

From `game\` on Windows (PowerShell or Command Prompt):

```powershell
py -3 service\frontborne_service.py --host 127.0.0.1 --port 8787 --data service\data
```

On Linux or macOS:

```bash
python3 service/frontborne_service.py --host 127.0.0.1 --port 8787 --data service/data
```

Default address: `http://127.0.0.1:8787/`. Keep this window open while playing.
All accounts, sessions, friends, mail, clans, server registrations and ranked data
are stored in `service\data\frontborne.json`. The service's signing key is in
`service\data\signing_key.json`; back up that file (or keep the whole data
folder) so existing tickets and the server key stay valid.

Useful options:

| Option | Meaning |
|---|---|
| `--host 0.0.0.0` | Listen on all network interfaces (other PCs can reach it). |
| `--port 8787` | TCP port. |
| `--data DIR` | Data folder (default `./data` beside the script). |
| `--register-code CODE` | Code a dedicated server gives to `--register` (default `frontborne`; also env `FRONTBORNE_REGISTER_CODE`). |
| `--closed-registration` | Refuse new accounts (existing accounts still sign in). |
| `--ranked-dev-bots` | Dev/testing only: allow solo ranked queue to fill the opponent with one bot on This PC (default off; also env `FRONTBORNE_RANKED_DEV_BOTS=1`). |
| `--reset-token USERNAME` | Host helper: print a signed 15-minute password reset code for USERNAME, then exit (same `--data` folder as the running service). |
| `--quiet` | Less request logging. |

## Admin tool: ban, unban, kick

The service creates `<data>\admin_token.txt` (random 64-character token, never hardcoded)
on first start. The local admin tool reads that file and calls the service over HTTP
(`admin_tool.py --data <same data folder> ...`). Keep the data folder private.

```powershell
py -3 service\admin_tool.py --data service\data ban NAME --reason "aimbot"
py -3 service\admin_tool.py --data service\data ban 7 --reason "cheating"
py -3 service\admin_tool.py --data service\data unban NAME
py -3 service\admin_tool.py --data service\data kick NAME
py -3 service\admin_tool.py --data service\data list
```

A banned account cannot sign in, use an existing session token, join Quick Play or
ranked queues, get a join ticket, or receive stats/coins/XP/rating from match reports.
The admin endpoints (`/v1/admin/ban`, `/v1/admin/unban`, `/v1/admin/kick`,
`/v1/admin/bans`) need the `X-Admin-Token` header; requests without the right token get
`403 admin_denied`. `kick` signs the account out everywhere and clears its presence
without banning it.

## Start it on a server (other PCs)

Run:

```powershell
py -3 service\frontborne_service.py --host 0.0.0.0 --port 8787 --data service\data
```

Open TCP 8787 in the host firewall. Other PCs point the launcher at
`http://SERVER_IP:8787/`. For use over the public internet, put the service
behind an HTTPS reverse proxy (for example Caddy, nginx or IIS) and point
clients at `https://your.domain/`. The Python listener itself is plain HTTP.
Set `FRONTBORNE_SERVICE` or type the URL in the launcher's SERVICE URL field.

## Launcher

`game\Play Frontborne.cmd` opens the launcher. Set **SERVICE URL** to the
service address and sign in or create an account. The launcher:

- creates or signs in the account on the service (`/v1/account/create` or `/v1/session`);
- saves the session token in `%LOCALAPPDATA%\Frontborne\session.json` and the
  service URL in `%LOCALAPPDATA%\Frontborne\launcher.json`;
- starts `bin\Frontborne.exe --service URL --profile NAME --token TOKEN`;
- **Forgot password? (reset code)** opens a small panel: username, the code printed by
  `frontborne_service.py --reset-token USERNAME` on the service host, and a new password
  (twice), then calls `/v1/account/reset/confirm`. Old sessions are signed out;
- **Delete account** signs in with the username and password above, then calls
  `/v1/account/delete` with the password confirmation and bearer token. It deletes the
  service account and its sessions.

Password reset works with a reset code only (there is no email service): the host runs the CLI
above and gives the player the code. Account deletion is immediate, with no undo.

If the service cannot be reached, the launcher falls back to the old local
profile store (`%LOCALAPPDATA%\Frontborne\accounts.json`) and starts
`Frontborne.exe --offline --profile NAME`. **Continue as guest** always starts
the offline dev profile `Recruit`. The offline dev profile makes no network
calls.

## Dedicated server

1. Start the service.
2. From `game\`, register the server once:

   ```powershell
   .\bin\FrontborneServer.exe --register frontborne --tvas http://127.0.0.1:8787/
   ```

   For a service on another PC, replace the URL with that address. The service
   returns a server id; the server writes it to `server.cfg`.
3. Start the server normally, with the same service URL:

   ```powershell
   .\bin\FrontborneServer.exe --tvas http://127.0.0.1:8787/
   ```

The server signs its heartbeats with its own key from `server.key`; the
service verifies them. When `listed = yes` in `server.cfg`, the server appears
in the client's server list from `/v1/servers` (signed by the service). Set
`public_address` in `server.cfg` when the service sees the server on a
different address than players use (for example, service and server on the
same PC, players on a LAN). `--offline` on the dedicated server is unchanged:
no registration, no service, local tickets only.

## What is real

- Accounts: username + password registration, PBKDF2-SHA256 salted password
  hashes, sign-in, session tokens, token check on every account endpoint,
  sign-out, code name change, password change, social settings.
- Signing: the service generates an Ed25519 signing key on first start and
  signs join tickets and server lists in the format the game and server check.
  Server requests (heartbeat, presence, profile, reports) are verified with the
  server's registered public key.
- Server list: dedicated server registration code (`--register`), heartbeat,
  listing (online within 90 seconds), client `/v1/servers`, This PC local
  server registration (`/v1/thispc`), join tickets (`/v1/ticket`), and the
  account profile the server reads (`/v1/server/profile`).
- Friends: add by username/code name, accept, decline, cancel, remove, block,
  unblock, online state, where a friend is (from server presence), and friend
  event notices to online clients.
- Whispers: to online players through poll events; to signed-out players as an
  inbox message.
- Mail: list, read, delete, mark all read, delete read, save, unsave, send.
- Clans: create, apply, accept/decline application, cancel apply, invite,
  answer invite, leave, kick, promote, demote, transfer, notice, open/closed,
  mark, disband, clan chat events, clan directory.
- Ranked: `/v1/ranked/profile`, `/v1/ranked/leaderboard`, `/v1/ranked/queue`
  (join/status/cancel) and ranked result handling in `/v1/server/report`.
  Modes: Team Deathmatch (`tdm`), Search & Destroy (`sd`) and Battle Royale
  (`br`, placement-based). Queue fields `mode`, `team_size` (1-5) and `view`
  (0=1P, 1=3P) are respected; players on the same listed server with the same
  options are paired. With `--ranked-dev-bots` on, a solo queue with the
  client's dev-bot opt-in gets one bot on This PC. Team modes use Elo (start
  1000, K=32) by winner; ranked BR rates by placement against the average
  opponent rating (`(n - place) / (n - 1)` score, K=32). Tiers: Bronze, Silver,
  Gold, Platinum, Diamond and Master with three divisions each (Silver II at
  1000). Seasons are 90-day blocks counted from 2026-01-01; profile and
  leaderboard return season number, name and days left. Leaderboard supports
  pagination (`?page=1&per_page=12` or `limit=`) and returns `leaderboard`,
  `page`, `per_page`, `pages`, `total` and season fields. Ranked results are
  applied only from a signed game-server report for an existing assigned match,
  once per match; the service checks the server id and the exact assigned
  players. Ranked records, queue and matches persist in `frontborne.json` and
  survive restarts.
- XP, SP and challenges (Round 8): signed match reports grant XP from match
  result and play: base 100, kills 25 each (cap 100), assists 15 each,
  objectives 40, headshots 5 each, win 150, forfeit 25, BR placement 300/150/75/25
  for 1st/2nd/3rd/top-half. XP uses the game's own 75-rank military table so
  service level matches the client; each level-up pays +100 SP, and every 5th
  level pays one crate. Each match also pays SP = XP // 10. `/v1/me` and
  `/v1/rewards` return level, rank name, xp, xp_next, sp, crates and the active
  challenges. Challenges: 3 daily and 3 weekly, picked by deterministic
  date-based rotation with no duplicates in a set; progress comes from signed
  match reports (kills, rifle kills, headshots, wins, matches, BR matches,
  top-10 finishes, etc.), all server-side. `POST /v1/challenges/claim` with
  `id` pays coins and XP once when complete. Rotation uses UTC day and ISO week.
- Quick Play: `POST /v1/queue/quick` (join), `GET /v1/queue/quick` (status),
  `POST /v1/queue/quick/cancel`. Unranked only; fields `mode`, `team_size`,
  `view`, `server_id`, `bot_fill` (default true). Two humans with identical
  options on the same server are paired; otherwise the player is bot-filled
  immediately. `ranked: true` is rejected with 409.
- Progression (Round 7): signed server match reports update per-account stats (matches, wins,
  losses, draws, kills, deaths, headshots, shots, hits, play seconds) and pay coins: 10 per
  reported match, +10 for a win, +25 for the first reported match of the UTC day. Reports use the
  same server signature/nonce checks as ranked and are deduplicated by match id (or ranked
  match id), so retries or duplicate reports cannot pay twice. The signed `/v1/server/profile`
  answer includes stats plus owned weapon codes, saved loadout codes and record weapons for the
  game server. `/v1/me` and `/v1/rewards` return stats, owned codes, loadout, coins and daily
  state; `POST /v1/rewards/claim` with `kind: daily` pays 25 coins once per UTC day.
- Shop and loadout: `/v1/shop` lists the catalog built from the game's own weapon table (65
  non-admin weapons, starter kit free, price `max(20, sp_price / 100)`). `/v1/shop/buy` checks
  the item exists, is not already owned, and the balance covers the price, then deducts and
  credits ownership in one locked step (racing buys cannot go negative or duplicate).
  `GET/POST /v1/loadout` saves six weapon codes (primary, secondary, melee, three throwable
  cells), validating ownership, cell fit and no repeated throwables; the result is stored in the
  account record for the game server.
- Account actions: `POST /v1/account/reset/confirm` accepts username + Ed25519-signed reset code
  + new password (codes come from the host CLI `--reset-token USERNAME`, last 15 minutes, bound
  to account id/username/revision and cannot be reused). `POST /v1/account/delete` needs the
  session bearer token plus the current password and removes the account and sessions.
- Persistence: all state is saved to `frontborne.json` after each change, so it
  works from any PC that reaches the service and survives restarts.

## What is stubbed or still old

- Capsules, bag opens, reward boxes, item use and recharge still return
  "not enabled on this Frontborne service yet". They do not take or give currency.
  The old lobby shop/inventory screens are still legacy screens for offline/guest
  profiles; signed-in online players are sent from them to the Home Shop/Loadout
  panels. The old `record.xp`/`sp` profile fields are mirrored from XP/SP; the
  active progression is `/v1/me` (level, rank name, xp, sp, crates, challenges).
- The old staff screens are not enabled (`/v1/staff/*` returns 403). Host
  moderation is the local CLI `admin_tool.py` (ban/unban/kick by name or id with a
  reason, using `<data>/admin_token.txt`); there is no web admin page.
  Password reset is the host CLI `--reset-token USERNAME` plus launcher panel.
- Normal (non-ranked) match reports now update stats, pay coins, grant XP/SP
  and advance daily/weekly challenges; ranked reports do all of that plus
  rated rating/history. Rewards are claimable through the daily claim and
  challenge claim. Server reachability jobs return an empty list, and the
  server shop price table (`/v1/server/tvshop`) is not served.
- Ranked has no rank decay or leaver penalties, and pairing is by arrival order
  on the same server and options (no hidden MMR). Seasons are reported as
  fields for display; there is no end-of-season reset or reward pass yet.
- In-memory rate limits are applied per process with clear `429 rate_limited`
  replies and `Retry-After` headers: register and sign-in per IP, sign-in per account
  (after 5 bad passwords the account waits 30 seconds, doubling to 15 minutes), shop
  buy, challenge claim, queue join, leaderboard, reports and admin calls, plus server
  requests per server. Dictionaries are bounded and pruned, and limits reset on
  restart (not shared between instances). Server request nonces are remembered in
  memory for the accepted 600-second time window, so an exact replay is rejected
  with 401; a different report for the same match id is `409 duplicate_match`, a
  match id claimed by another server is `403 match_server_mismatch`, and the same
  report body with a fresh nonce is an idempotent no-op (no double pay). There is
  no email verification, no account recovery by email and no built-in TLS (use a
  reverse proxy).
- Match report sanity: signed reports with negative counters, wrong mode or team
  fields, duplicate players or impossible Battle Royale placements (above 16) are
  rejected with `400` and a clear `code` (`invalid_report`, `invalid_mode`,
  `invalid_placement`, `duplicate_player`); counters above what the reported match
  length can hold are clamped before stats/XP/coins/rating are applied.
- The Home social summary and the old Friends window (friends, requests,
  blocked, inbox, whisper) use live service data. The clan summary on Home and
  the old lobby clan panels call the real clan endpoints, but the clan screens
  keep their old layout. Friends, mail and clan layouts are unchanged.
- The game UI, launcher WPF window and client/server networking were not
  compiled or run on Windows here. The service itself is tested on Linux
  (14 tests in `test_service.py`, including the Round 7 stats, rewards, shop
  race/balance, loadout validation, password reset and account deletion tests).

## Tests

From `game\service`:

```powershell
py -3 -m unittest test_service
```

or on Linux:

```bash
cd game/service && python3 -m unittest test_service test_hosting test_lan_discovery test_meta test_armory test_attachments test_fairplay
```

`test_fairplay.py` covers report sanity and clamping, duplicate match ids and signed
report replay, per-endpoint rate limits and login backoff, bounded abuse guards,
ban/unban/kick and the admin tool.

`test_meta.py` covers XP/SP/level-up rewards, challenge rotation and claiming,
ranked BR placement rating, leaderboard pagination, seasons and Quick Play
matchmaking.

The tests start the service on a temporary port and data folder and cover
status/keys, Ed25519 signing, registration (including duplicate and bad input),
sign-in, token checks, signed tickets, This PC and dedicated server
registration, signed heartbeat and GET requests, tamper and clock checks,
signed server list, profile fetch, friends, whispers (online and offline
inbox), mail, server presence, clans, closed registration, and restart
persistence. Ranked tests cover solo queue waiting and two-player match
assignment, win/loss and draw rating updates, leaderboard ordering, duplicate
and unsigned/wrong-server/extra-player report rejection, the dev-bot opt-in
option, and ranked persistence across a restart.

## Operations, persistence and hardening (Workstream 4)

**Storage and recovery.** All state stays in `frontborne.json` (schema version 2, migrations recorded
in `migrations`). Every save writes a unique temp file, fsyncs it, keeps the previous good file as
`frontborne.json.bak`, then atomically replaces the live file. On start the service tries the live
file; if it is damaged it keeps a copy named `frontborne.broken-<time>.json` and restores
`frontborne.json.bak`. Old data files without `schema` are upgraded in place with defaults filled
in; no existing account or progression data is dropped. Server request nonces are kept in
`server_nonces.json` so a signed request cannot be replayed after a restart. The service is a
single-process store for one data folder; do not point two live instances at the same folder.

**Backup and restore.** Stop the service first, then:

```powershell
py -3 service\frontborne_service.py --data service\data --backup service\backups\frontborne-2026-12-23.zip
py -3 service\frontborne_service.py --data service\data --restore service\backups\frontborne-2026-12-23.zip
```

`--backup` zips `frontborne.json`, `frontborne.json.bak`, `signing_key.json`, `server_nonces.json`
and `admin_token.txt` (keep the zip private; it holds the signing key). `--restore` checks that the
zip has a valid database with an accounts table, saves the current database as
`frontborne.pre-restore-<time>.json` and `frontborne.pre-restore.json`, then swaps the restored one
in. It keeps an existing `signing_key.json` and only copies the backup key when the folder has none.

**Health and monitoring.** `GET /v1/health` (also `/v1/ready`, `/healthz`) returns `ok`, uptime,
schema version, account/session/server/queue/report counts, database size in bytes and request and
error counters. It needs no sign-in and contains no tokens or secrets. `/v1/status` keeps the older
fields plus `service`, `version` and `schema`.

**Logging.** `--log-file FILE` (or env `FRONTBORNE_LOG_FILE`) writes JSON lines to a rotating log:
5 MB per file, 5 old files kept. Messages are redacted: bearer tokens, passwords, reset/session
tokens, admin tokens, seeds and public key fields show `[redacted]`. The server register code is
never printed; startup says `default`, `set` or `off`.

**Environment separation.** `--env dev|prod` (env `FRONTBORNE_ENV`, default `dev`) and env
`FRONTBORNE_HOST`, `FRONTBORNE_PORT`, `FRONTBORNE_DATA`. `prod` refuses to start with the default
server register code unless `--allow-default-code` is given. Listening on a non-loopback address
with the default code prints a warning in dev. The listener is plain HTTP: put it behind a TLS
reverse proxy for the public internet. The service handles SIGTERM/SIGINT: it stops accepting
requests, closes the listener and saves the database before exit.

**Matchmaking, accounts and social fixes.**
- Quick Play and Ranked queue entries time out after 300 seconds. Assigned matches not completed in
  6 hours are marked abandoned and are no longer delivered. Quick Play with a `server_id` checks
  that the server is registered and heartbeating.
- Ranked pairing is skill-based inside each server/mode/team size/view bucket: closest ratings are
  paired first, arrival order breaks ties. Banned or deleted accounts and abandoned matches are
  removed before pairing.
- Password change bumps the account revision, ends every other session and invalidates old reset
  codes. Account deletion also removes the account's queue entries, hosted This PC servers, join
  codes, reconnect windows, and abandons pending matches that named it.
- A block stops whispers, mail and invites in both directions. Admin mute (`/v1/admin/mute` with
  `minutes`, `/v1/admin/unmute`; tool: `admin_tool.py mute|unmute NAME --minutes N`) stops whispers,
  mail and clan chat until the mute time ends, and the mute time still travels in the join ticket.
  `POST /v1/report` (account, reason, optional text) stores a player report; `GET /v1/admin/reports`
  and `admin_tool.py reports` list the latest 200.
- `/v1/thispc` reuses the server id for the same account and public key and refuses more than 16
  fresh local server registrations per account. Heartbeat numbers are clamped instead of failing
  with 500. Register code checks use a constant-time compare. Whisper, mail, report and join-code
  calls have rate limits.

**Tests.** `python3 -m unittest test_agent4` covers the above, including concurrent registrations
and logins, corrupt database recovery from backup, schema migration, nonce replay after restart,
backup/restore validation and rollback copy, queue timeouts, skill pairing, blocking/muting, XP
above 10M, BR mode 12 challenges, health output and a real subprocess SIGTERM shutdown. Run all
service tests with:

```bash
cd game/service && python3 -m unittest test_service test_hosting test_lan_discovery test_meta test_armory test_attachments test_fairplay test_friends test_agent4
```
