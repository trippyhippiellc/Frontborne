# Agent 4 workstream: backend, accounts, matchmaking, persistence

Branch base: `main` at `f97ffe0253d8ef24265c70c5061e26bc773ac7dc` (December 23, 2026).
Owner of this file: Agent 4 only. Scope: `game/service/` and its tests. No fork patches were needed
or changed; the 2900-2949 range is untouched.

## Baseline (before changes)

- `cd game/service && python3 -m unittest test_service test_hosting test_lan_discovery test_meta test_armory test_attachments test_fairplay`
- Result: `Ran 41 tests in 80.431s` / `OK`.
- Active modules discovered: `frontborne_service.py`, `store.py`, `account_api.py`,
  `admin_handlers.py`, `admin_tool.py`, `join_handlers.py`, `server_handlers.py`,
  `social_handlers.py`, `matchmaking.py`, `ranked.py`, `ranked_handlers.py`, `progression.py`,
  `progression_extra.py`, `challenges.py`, `fairplay.py`, `ed25519.py`, `service_ops.py` (new),
  and catalogs `catalog*.py`.
- Dead modules found: `account_handlers.py`, `clan_handlers.py`, `clan_handlers.py`-style mixins
  are not imported by `frontborne_service.py`; live code is `account_api.py` and
  `social_handlers.py`. Left in place (no edits) to avoid breaking anything that imports them.

## Audit table (statuses use the owner's list)

| Area | Finding | Status |
|---|---|---|
| Persistence: atomic save | Was temp write + replace with no fsync and fixed temp name; no backup. Now unique temp, fsync, `.bak` copy, atomic replace, lock inside `save()`. | RUNTIME VERIFIED (test_agent4) |
| Persistence: corruption recovery | Was: corrupt `frontborne.json` renamed to `.broken.json` and started empty (data loss). Now: keep timestamped `.broken-*.json`, restore from `.bak`, write repaired main. | RUNTIME VERIFIED |
| Persistence: schema evolution | Added `schema` = 2 and `migrations` log; old files load with defaults filled, existing data kept. | RUNTIME VERIFIED |
| Persistence: concurrent writes | All routes run under `Store.lock`; concurrent registrations and logins tested. The store is one process per data folder (documented). | RUNTIME VERIFIED (single process) |
| Persistence: backup/restore | Added `--backup FILE` / `--restore FILE` zip with validation, pre-restore copy, key preservation. | RUNTIME VERIFIED |
| Server nonce replay across restart | Nonces were memory-only. Now saved in `server_nonces.json`; replay after restart returns 401. | RUNTIME VERIFIED |
| Accounts: creation / unique identity | Serialized under lock; duplicate username race returns one 200 and 409s for the rest. | RUNTIME VERIFIED |
| Accounts: auth, session expiry | Expired sessions removed on use; expired sessions pruned on new sign-in; concurrent sign-in capped at 12 newest. | RUNTIME VERIFIED |
| Accounts: session revocation | Password change now ends other sessions and bumps `rev`; admin kick and ban unchanged and tested. | RUNTIME VERIFIED |
| Accounts: password reset / recovery | Ed25519 reset code, 15 min, rev-bound, single-use; password change now also invalidates old reset codes. No email recovery (by design). | RUNTIME VERIFIED |
| Accounts: deletion | Now also cleans quick/ranked queues, abandons pending assigned matches, removes owned This PC servers, join codes and reconnect windows. | RUNTIME VERIFIED |
| Accounts: guest/offline profiles | Client-side only (`--offline`, local profile store); no service endpoint. Not changed. | NOT APPLICABLE to service |
| Accounts: admin enforcement | Ban blocks auth, queue, tickets, reports; kick clears sessions/presence; new mute/unmute. | RUNTIME VERIFIED |
| Matchmaking: Quick Play | Bot fill, pairing, fields, server now validated as registered+online when `server_id` given, queue timeout 300 s, abandoned matches after 6 h. | RUNTIME VERIFIED |
| Matchmaking: Ranked | Queue join/status/cancel, report-only rating, duplicate 409, leaderboard. Added skill-based pairing (closest rating first within bucket), timeout, banned/deleted pruning, abandoned match cleanup. Team queue / parties are not specified in the existing contract and remain cut. | RUNTIME VERIFIED |
| Matchmaking: reservation / reconnection | Join codes + 45 s reconnect grace covered by existing `test_friends.py` (not part of baseline list; passes). Assigned matches expire after 6 h. | RUNTIME VERIFIED |
| Progression: XP/levels | Fixed clamp bug that capped XP at 10,000,000 while the rank table goes to 300,000,000. | RUNTIME VERIFIED |
| Progression: coins, daily/first-match, shop, loadout | Existing locking and validation kept; existing tests pass. | RUNTIME VERIFIED |
| Progression: challenges | Fixed BR metric check to accept mode 12 as well as 13. | RUNTIME VERIFIED |
| Progression: ranked rating/history/seasons | Existing Elo/tiers/leaderboard kept. End-of-season reset/rewards not implemented (still reported as fields only). | PARTIALLY IMPLEMENTED |
| Social: friends, presence, mail, whispers, clans, invites | Block now stops whisper/mail/invite both ways; mute stops whisper/mail/clan chat; malformed mail id returns clean error; offline mail delivery kept. | RUNTIME VERIFIED |
| Social: reporting | Added `POST /v1/report` and `GET /v1/admin/reports` plus `admin_tool.py reports`. | RUNTIME VERIFIED |
| Social: parties | No service party system exists in the contract; ranked team queue is cut. Not invented. | NOT STARTED (not in contract) |
| Production: health | Added `/v1/health`, `/v1/ready`, `/healthz` with counts, storage size, uptime, request/error metrics. | RUNTIME VERIFIED |
| Production: graceful shutdown | SIGTERM/SIGINT stop the listener and save the database; tested with a real subprocess. | RUNTIME VERIFIED |
| Production: logging + redaction + rotation | Added `service_ops.py`: JSON lines, 5 MB x 5 rotating file, redaction of tokens/passwords/admin token/seeds; register code never printed. | RUNTIME VERIFIED |
| Production: env separation | `--env dev|prod`, env vars for host/port/data/log file; `prod` refuses default register code. | RUNTIME VERIFIED |
| Production: backup/restore procedures | CLI plus README section. | RUNTIME VERIFIED |
| Production: rate limits | Added whisper/mail, report, join-code scopes. | RUNTIME VERIFIED |
| Real game / Windows client integration | No Windows build or client run was possible here. Service contracts were kept backward compatible. | NOT VERIFIED |

## Shared contract changes

None. No game protocol patch was needed. All existing endpoints keep their request and response
fields; new fields (`schema`, `service`, `version` in `/v1/status`) are additive. New endpoints:
`GET /v1/health`, `GET /v1/ready`, `GET /healthz`, `POST /v1/report`, `GET /v1/admin/reports`,
`POST /v1/admin/mute`, `POST /v1/admin/unmute`.

## Coordination

- `game/docs/workstreams/` did not exist at baseline; this file was created by Agent 4. No other
  AGENT*.md files were present to read for shared changes. Re-read before future pushes.
- `test_friends.py` (join codes/reconnect, from an earlier round) is not in the baseline test list
  but passes; it is now included in the documented full test command.
- Did not touch patches 2600-2999, `game/devconsole/`, `game/assets/`, `game/audio/`, gameplay
  rules, or client files.
- New unused modules `account_handlers.py` and `clan_handlers.py` were left untouched; they are not
  loaded by the service.

## Remaining blocked / not done

- Windows build and real client/launcher/dedicated-server integration could not be run here.
- No email account recovery or email verification; reset still uses the host CLI code (by design, no
  paid services or keys).
- Team ranked queue, parties, end-of-season reset/reward pass and rank decay are still not
  implemented; they are documented as missing rather than stubbed.
- One service process per data folder; cross-process file locking is not implemented.
- Service listener is plain HTTP; TLS requires a reverse proxy as documented.
