#!/usr/bin/env python3
"""Frontborne admin tool: ban, unban, kick and list bans through the service.

The admin token is read from <data>/admin_token.txt (the same data folder as
the running service; the service creates it on first start).  It is never
hardcoded.  Standard library only.

Examples (from game\\ on Windows):
    py -3 service\\admin_tool.py --data service\\data ban NAME --reason "aimbot"
    py -3 service\\admin_tool.py --data service\\data ban 7 --reason "cheating"
    py -3 service\\admin_tool.py --data service\\data unban NAME
    py -3 service\\admin_tool.py --data service\\data kick NAME
    py -3 service\\admin_tool.py --data service\\data list
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def read_token(data_dir, token_file=None):
    path = Path(token_file) if token_file else Path(data_dir) / "admin_token.txt"
    if not path.is_file():
        raise FileNotFoundError("Admin token file not found: %s (start the service once, or create it with a random token)" % path)
    token = path.read_text(encoding="utf-8").strip()
    if len(token) < 16:
        raise ValueError("Admin token file is too short: %s" % path)
    return token


def call(service, token, method, path, body=None, timeout=15):
    url = service.rstrip("/") + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Admin-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            text = res.read().decode("utf-8")
            return res.status, json.loads(text) if text else {}
    except urllib.error.HTTPError as err:
        text = err.read().decode("utf-8", "replace")
        try:
            payload = json.loads(text) if text else {}
        except ValueError:
            payload = {"ok": False, "error": text}
        return err.code, payload


def main(argv=None):
    parser = argparse.ArgumentParser(description="Frontborne admin tool (ban, unban, kick, list)")
    parser.add_argument("--service", default="http://127.0.0.1:8787", help="Service URL (default http://127.0.0.1:8787)")
    parser.add_argument("--data", default=str(Path(__file__).resolve().parent / "data"), help="Service data folder (for admin_token.txt)")
    parser.add_argument("--token-file", default="", help="Use this admin token file instead of <data>/admin_token.txt")
    sub = parser.add_subparsers(dest="command")
    p_ban = sub.add_parser("ban", help="Ban an account by name or id")
    p_ban.add_argument("account")
    p_ban.add_argument("--reason", default="No reason given")
    p_unban = sub.add_parser("unban", help="Remove a ban by name or id")
    p_unban.add_argument("account")
    p_kick = sub.add_parser("kick", help="Sign an account out everywhere and clear its presence")
    p_kick.add_argument("account")
    p_mute = sub.add_parser("mute", help="Stop an account from chatting, whispering and mailing for a time")
    p_mute.add_argument("account")
    p_mute.add_argument("--minutes", type=int, default=60)
    p_unmute = sub.add_parser("unmute", help="Let a muted account talk again")
    p_unmute.add_argument("account")
    sub.add_parser("list", help="List banned accounts")
    sub.add_parser("reports", help="List player reports")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    try:
        token = read_token(args.data, args.token_file or None)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    if args.command == "list":
        status, payload = call(args.service, token, "GET", "/v1/admin/bans")
    elif args.command == "reports":
        status, payload = call(args.service, token, "GET", "/v1/admin/reports")
    else:
        path = "/v1/admin/" + args.command
        body = {"account": args.account}
        if args.command == "ban":
            body["reason"] = args.reason
        elif args.command == "mute":
            body["minutes"] = args.minutes
        status, payload = call(args.service, token, "POST", path, body)
    if status == 200 and payload.get("ok", True):
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0
    print("ERROR (%d): %s" % (status, payload.get("error", payload)), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
