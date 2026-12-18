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
| `--quiet` | Less request logging. |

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
- starts `bin\Frontborne.exe --service URL --profile NAME --token TOKEN`.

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
  Solo queue only; two waiting players on the same listed server are assigned a
  standard First Person Team Deathmatch room with a service title and password.
  With `--ranked-dev-bots` on, a solo queue with the client's dev-bot opt-in
  gets one bot on This PC. Ratings start at 1000 (Elo, K=32) and map to visible
  tiers Bronze, Silver, Gold, Platinum and Diamond with three divisions each
  (Silver II at 1000). Ranked results are applied only from a signed game-server
  report for an existing assigned match, once per match; the service checks the
  server id and the exact assigned players. Ranked records, queue and matches
  persist in `frontborne.json` and survive restarts.
- ID card, card message, room invites to friends, join-friend.
- Persistence: all state is saved to `frontborne.json` after each change, so it
  works from any PC that reaches the service and survives restarts.

## What is stubbed or still old

- Shop purchases, capsules, bag opens, item use, recharge, loadout/equip
  changes and rewards/boxes/quests return "not enabled on this Frontborne
  service yet". They do not take or give currency.
- Staff tools are not enabled (`/v1/staff/*` returns 403). There is no admin
  command-line tool for bans or password resets; the service data file can be
  edited by the host. Password reset message tells the player to ask the host.
- Normal (non-ranked) match reports are accepted with `ok` but do not change
  XP, SP, coins or stats yet; only ranked reports change ranked rating and
  history. Server reachability jobs return an empty list, and the server shop
  price table (`/v1/server/tvshop`) is not served.
- Ranked team queue is not implemented (solo only). Ranked has no seasonal
  resets, placement matches, rank decay, leaver penalties or skill-based
  pairing beyond arrival order on the same server.
- In-memory rate limits are applied per process (register/sign-in per IP,
  ranked queue per account, server requests and reports per server); they reset
  on restart and are not shared between instances. Server request nonces are
  remembered in memory for the accepted 600-second time window, so an exact
  replay is rejected with 401; duplicates with a fresh nonce are still handled
  by the one-result-per-match rule (409). There is no email verification, no
  account recovery by email and no built-in TLS (use a reverse proxy).
- The Home social summary and the old Friends window (friends, requests,
  blocked, inbox, whisper) use live service data. The clan summary on Home and
  the old lobby clan panels call the real clan endpoints, but the clan screens
  keep their old layout. Friends, mail and clan layouts are unchanged.
- The game UI, launcher WPF window and client/server networking were not
  compiled or run on Windows here. The service itself is tested on Linux.

## Tests

From `game\service`:

```powershell
py -3 -m unittest test_service
```

or on Linux:

```bash
cd game/service && python3 -m unittest test_service
```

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
