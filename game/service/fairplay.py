"""Match report sanity checks and server-side caps for the Frontborne service.

Signed server reports are trusted to come from a registered game server, but a
broken or modified server can still send impossible numbers.  validate_report()
rejects malformed or contradictory reports with clear error codes and
progression.apply_report() clamps counts that are above what a match of the
reported length could hold.  No external packages.
"""

import hashlib
import json
import math

from store import now

MAX_REPORT_KEYS = 5000
MAX_MATCH_SECONDS = 6 * 3600
MAX_BR_PLAYERS = 16
# Game mode numbers: 0..12 are the Rules.hpp modes (12 = Battle Royale).  Older
# service builds and tests also use 13 for Battle Royale; accept both.
VALID_MODES = tuple(range(0, 14))
BR_MODES = (12, 13)
COUNT_FIELDS = (
    "kills", "deaths", "headshots", "assists", "shots", "hits", "missions",
    "rounds", "survived", "team_kills", "bot_kills", "bot_deaths",
)


class ReportError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = int(status)
        self.code = str(code)
        self.message = str(message)


def _to_int(value, field, code="invalid_report"):
    if isinstance(value, bool) or value is None:
        raise ReportError(400, code, "The report field '%s' must be a whole number." % field)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ReportError(400, code, "The report field '%s' is not a finite number." % field)
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text and (text.isdigit() or (text[0] in "+-" and text[1:].isdigit())):
            return int(text)
    raise ReportError(400, code, "The report field '%s' must be a whole number." % field)


def report_key(body):
    if not isinstance(body, dict):
        return ""
    try:
        mid = _to_int(body.get("match_id", 0) or 0, "match_id")
    except ReportError:
        mid = 0
    if mid > 0:
        return "m:%d" % mid
    try:
        rid = _to_int(body.get("ranked_match", 0) or 0, "ranked_match")
    except ReportError:
        rid = 0
    if rid > 0:
        return "r:%d" % rid
    return ""


def report_digest(body):
    try:
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    except (TypeError, ValueError):
        raw = repr(body).encode("utf-8", "replace")
    return hashlib.sha256(raw).hexdigest()


def entry_time(entry):
    if isinstance(entry, dict):
        value = entry.get("at", 0)
    else:
        value = entry
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def entry_server(entry):
    if isinstance(entry, dict):
        value = entry.get("server")
        if value is not None:
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
    return None


def entry_digest(entry):
    if isinstance(entry, dict):
        return str(entry.get("digest", "") or "")
    return ""


def caps_for(seconds):
    """Per-player caps for a match of the reported length in seconds."""
    try:
        base = max(1, min(int(seconds or 0), MAX_MATCH_SECONDS))
    except (TypeError, ValueError):
        base = 1
    kills = min(2000, 100 + base // 2)
    assists = min(2000, 50 + base // 2)
    return {
        "kills": kills,
        "deaths": kills,
        "assists": assists,
        "headshots": kills,
        "shots": min(50000, 200 + base * 20),
        "missions": min(1000, 5 + base // 2),
        "rounds": min(255, 1 + base // 5),
        "survived": min(255, 1 + base // 5),
        "team_kills": kills,
        "class_kills": kills,
    }


def clamp_counts(player, seconds):
    """Clamp one player's reported counters to the match-length caps. Never negative."""
    caps = caps_for(seconds)
    out = {}
    source = player if isinstance(player, dict) else {}
    for field in ("kills", "deaths", "assists", "missions", "rounds", "survived", "team_kills"):
        value = _safe_int(source.get(field, 0))
        out[field] = max(0, min(value, caps[field]))
    shots = max(0, min(_safe_int(source.get("shots", 0)), caps["shots"]))
    hits = max(0, min(_safe_int(source.get("hits", 0)), shots))
    headshots = max(0, min(_safe_int(source.get("headshots", 0)), out["kills"]))
    out["shots"] = shots
    out["hits"] = hits
    out["headshots"] = headshots
    out["bot_kills"] = max(0, min(_safe_int(source.get("bot_kills", 0)), out["kills"]))
    out["bot_deaths"] = max(0, min(_safe_int(source.get("bot_deaths", 0)), out["deaths"]))
    raw_ck = source.get("class_kills")
    if isinstance(raw_ck, list):
        out["class_kills"] = [max(0, min(_safe_int(v), caps["class_kills"])) for v in raw_ck[:32]]
    return out


def _safe_int(value, limit=10_000_000):
    try:
        if isinstance(value, bool) or value is None:
            n = 0
        elif isinstance(value, float):
            n = int(value) if math.isfinite(value) else 0
        else:
            n = int(value)
    except (TypeError, ValueError):
        n = 0
    return max(-limit, min(n, limit))


def _check_bool(body, key):
    if key in body and not isinstance(body.get(key), bool):
        raise ReportError(400, "invalid_mode", "The report field '%s' must be true or false." % key)


def validate_report(store, body, sid):
    """Validate one signed report. Returns None when good, else raises ReportError."""
    if not isinstance(body, dict):
        raise ReportError(400, "invalid_report", "A match report must be a JSON object.")
    try:
        _validate(store, body, sid)
    except ReportError:
        raise
    except Exception:
        raise ReportError(400, "invalid_report", "The match report could not be read.")


def _validate(store, body, sid):
    ranked_mode = None
    rm_id = 0
    if "ranked_match" in body:
        rm_id = _to_int(body.get("ranked_match", 0) or 0, "ranked_match")
        if rm_id < 0:
            raise ReportError(400, "invalid_report", "The ranked match id cannot be negative.")
    if rm_id > 0:
        match = store.db.get("ranked_matches", {}).get(str(rm_id))
        if isinstance(match, dict):
            ranked_mode = str(match.get("mode", "tdm") or "tdm")

    mode_num = None
    if "mode" in body:
        mode_num = _to_int(body.get("mode"), "mode", code="invalid_mode")
        if mode_num not in VALID_MODES:
            raise ReportError(400, "invalid_mode", "That game mode number is not valid.")
    for key in ("battle_royale", "teams"):
        _check_bool(body, key)
    if "winner" in body:
        winner = _to_int(body.get("winner"), "winner")
        if winner not in (0, 1, 2):
            raise ReportError(400, "invalid_report", "The winner field must be 0, 1 or 2.")

    seconds = 0
    if "seconds" in body:
        seconds = _to_int(body.get("seconds"), "seconds")
        if seconds < 0:
            raise ReportError(400, "invalid_report", "Match seconds cannot be negative.")
        seconds = min(seconds, MAX_MATCH_SECONDS)

    is_br = bool(body.get("battle_royale")) or mode_num in BR_MODES or ranked_mode == "br"
    if bool(body.get("battle_royale")) and mode_num is not None and mode_num not in BR_MODES:
        raise ReportError(400, "invalid_mode", "The report calls a non-Battle-Royale mode Battle Royale.")
    if ranked_mode == "br" and mode_num is not None and mode_num not in BR_MODES:
        raise ReportError(400, "invalid_mode", "A ranked Battle Royale report has a non-BR mode number.")
    if ranked_mode in ("tdm", "sd") and mode_num in BR_MODES:
        raise ReportError(400, "invalid_mode", "A ranked team report has a Battle Royale mode number.")

    players = body.get("players", [])
    if players is None:
        players = []
    if not isinstance(players, list):
        raise ReportError(400, "invalid_report", "The report players field must be a list.")
    if len(players) > 64:
        raise ReportError(400, "invalid_report", "The report lists too many players.")

    seen = set()
    for player in players:
        if not isinstance(player, dict):
            raise ReportError(400, "invalid_report", "Every report player must be an object.")
        aid = _to_int(player.get("account", 0) or 0, "account")
        if aid <= 0:
            raise ReportError(400, "invalid_report", "Every report player needs a positive account id.")
        if aid in seen:
            raise ReportError(400, "duplicate_player", "The report lists account %d more than once." % aid)
        seen.add(aid)
        if "team" in player:
            team = _to_int(player.get("team"), "team")
            if team not in (0, 1, 2):
                raise ReportError(400, "invalid_report", "A player's team must be 0, 1 or 2.")
        for key in ("won", "forfeit"):
            if key in player and not isinstance(player.get(key), bool):
                raise ReportError(400, "invalid_report", "The player field '%s' must be true or false." % key)
        for field in COUNT_FIELDS:
            if field in player:
                value = _to_int(player.get(field), field)
                if value < 0:
                    raise ReportError(400, "invalid_report", "The report field '%s' cannot be negative." % field)
        if "class_kills" in player:
            raw_ck = player.get("class_kills")
            if not isinstance(raw_ck, list):
                raise ReportError(400, "invalid_report", "The player class_kills field must be a list.")
            if len(raw_ck) > 32:
                raise ReportError(400, "invalid_report", "The player class_kills list is too long.")
            for value in raw_ck:
                if _to_int(value, "class_kills") < 0:
                    raise ReportError(400, "invalid_report", "class_kills cannot be negative.")
        if "place" in player:
            place = _to_int(player.get("place"), "place", code="invalid_placement")
            if place < 0:
                raise ReportError(400, "invalid_placement", "A Battle Royale placement cannot be negative.")
            if is_br and place > MAX_BR_PLAYERS:
                raise ReportError(400, "invalid_placement",
                                  "A Battle Royale placement cannot be above %d." % MAX_BR_PLAYERS)

    # Duplicate match ids: a second server cannot claim another server's match,
    # and a different report for the same match id is rejected.  The exact same
    # report body sent again is handled as an idempotent no-op by apply_report.
    key = report_key(body)
    reports = store.db.get("match_reports", {})
    if key.startswith("m:") and isinstance(reports, dict) and key in reports:
        entry = reports.get(key)
        prev_server = entry_server(entry)
        if prev_server is not None and sid is not None and int(prev_server) != int(sid):
            raise ReportError(403, "match_server_mismatch", "That match id was reported by another server.")
        prev_digest = entry_digest(entry)
        if prev_digest and prev_digest != report_digest(body):
            raise ReportError(409, "duplicate_match", "A different report was already recorded for that match id.")


def claim_entry(body, server_id, digest=None):
    return {
        "at": now(),
        "server": int(server_id) if server_id is not None else None,
        "digest": digest or report_digest(body),
    }
