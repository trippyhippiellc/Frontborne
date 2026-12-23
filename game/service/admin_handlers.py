"""Admin ban, kick and unban endpoints for the Frontborne service.

Every request needs the local admin token from <data>/admin_token.txt in the
X-Admin-Token header (never a hardcoded value).  The CLI tool admin_tool.py
reads that file and calls these endpoints.
"""

from store import now


def require_admin(h):
    token = h.headers.get("X-Admin-Token", "")
    if not h.store.check_admin_token(token):
        h.fail(403, "Admin token is missing or wrong.", "admin_denied")
        return False
    return True


def handle_admin(h, method, path, body):
    if not require_admin(h):
        return
    ip = h.client_address[0] if h.client_address else ""
    if not h.rate_guard("admin_ip", ip):
        return
    s = h.store
    if path == "/v1/admin/bans" and method == "GET":
        h.send_json(200, {"ok": True, "bans": s.banned_accounts(), "time": now()})
        return
    if path == "/v1/admin/reports" and method == "GET":
        reports = list(s.db.get("reports", []))[-200:]
        h.send_json(200, {"ok": True, "reports": reports, "time": now()})
        return
    if path in ("/v1/admin/mute", "/v1/admin/unmute") and method == "POST":
        ref = body.get("account", body.get("id", body.get("name", "")))
        acc = s.find_account_ref(ref)
        if acc is None:
            h.fail(404, "No account has that name or id.", "account_not_found")
            return
        if path == "/v1/admin/mute":
            try:
                minutes = int(body.get("minutes", 60) or 60)
            except (TypeError, ValueError):
                minutes = 60
            minutes = max(1, min(minutes, 525600))
            acc["muted_until"] = now() + minutes * 60
            acc["rev"] = int(acc.get("rev", 1)) + 1
            s.save()
            h.send_json(200, {"ok": True, "account": int(acc["id"]), "name": acc["code_name"],
                              "muted_until": acc["muted_until"], "muted": True})
            return
        acc["muted_until"] = 0
        acc["rev"] = int(acc.get("rev", 1)) + 1
        s.save()
        h.send_json(200, {"ok": True, "account": int(acc["id"]), "name": acc["code_name"],
                          "muted_until": 0, "muted": False})
        return
    if path in ("/v1/admin/ban", "/v1/admin/unban", "/v1/admin/kick") and method == "POST":
        ref = body.get("account", body.get("id", body.get("name", "")))
        acc = s.find_account_ref(ref)
        if acc is None:
            h.fail(404, "No account has that name or id.", "account_not_found")
            return
        if path == "/v1/admin/kick":
            removed = s.kick_account(acc)
            s.save()
            h.send_json(200, {
                "ok": True, "account": int(acc["id"]), "name": acc["code_name"],
                "kicked": True, "sessions_removed": removed,
            })
            return
        banned = path == "/v1/admin/ban"
        reason = str(body.get("reason", "") or "").strip()[:200]
        if banned and not reason:
            reason = "No reason given"
        s.set_ban(acc, banned, reason)
        s.save()
        h.send_json(200, {
            "ok": True, "account": int(acc["id"]), "name": acc["code_name"],
            "banned": bool(banned), "reason": acc.get("ban_reason", ""),
        })
        return
    h.fail(404, "That admin action is not known.", "admin_unknown")
