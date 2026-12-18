#!/usr/bin/env python3
"""Tests for the Frontborne online service. Run: python3 -m unittest test_service"""

import base64
import hashlib
import json
import secrets
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import ed25519
import frontborne_service as svc


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def call(self, method, path, body=None, token=None, headers=None, raw_body=None):
        data = raw_body if raw_body is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                text = res.read()
                return res.status, json.loads(text.decode("utf-8")), dict(res.headers), res
        except urllib.error.HTTPError as err:
            text = err.read()
            return err.code, json.loads(text.decode("utf-8")), dict(err.headers), err


def signed_server_headers(seed, server_id, method, path, raw_body, at=None, nonce=None):
    t = str(int(at if at is not None else svc.now()))
    nonce = nonce or secrets.token_hex(8)
    sha = hashlib.sha256(raw_body).hexdigest()
    message = "\n".join([method, path, t, nonce, sha]).encode("utf-8")
    sig = ed25519.sign(message, seed)
    return {
        "X-TVAS-Server": str(server_id),
        "X-TVAS-Time": t,
        "X-TVAS-Nonce": nonce,
        "X-TVAS-Sig": base64.b64encode(sig).decode("ascii"),
    }


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def register(self, name, password="secret1"):
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": name, "password": password})
        self.assertEqual(code, 200, body)
        return body

    def test_status_and_ed25519_signing(self):
        code, status, _, _ = self.c.call("GET", "/v1/status")
        self.assertEqual(code, 200)
        pub = bytes.fromhex(status["keys"]["1"])
        seed = b"\x01" * 32
        sig = ed25519.sign(b"hello", seed)
        self.assertTrue(ed25519.verify(b"hello", sig, ed25519.public_key(seed)))
        self.assertFalse(ed25519.verify(b"other", sig, ed25519.public_key(seed)))
        self.assertEqual(len(pub), 32)

    def test_register_sign_in_and_me(self):
        a = self.register("alice", "hunter22")
        self.assertTrue(a["token"])
        self.assertEqual(a["me"]["code_name"], "alice")
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": "ALICE", "password": "hunter22"})
        self.assertEqual(code, 409)
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": "x", "password": "hunter22"})
        self.assertEqual(code, 400)
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": "bob", "password": "123"})
        self.assertEqual(code, 400)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "wrongpw"})
        self.assertEqual(code, 401)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "hunter22"})
        self.assertEqual(code, 200)
        token = body["token"]
        code, me, _, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 200)
        self.assertEqual(me["id"], a["me"]["id"])
        code, body, _, _ = self.c.call("GET", "/v1/me", token="not-a-token")
        self.assertEqual(code, 401)
        self.assertEqual(body["code"], "signed_out")
        # Accounts are stored hashed, not in plain text.
        raw = Path(self.tmp.name, "frontborne.json").read_text(encoding="utf-8")
        self.assertNotIn("hunter22", raw)
        self.assertIn("hash", raw)

    def test_ticket_and_server_flow(self):
        a = self.register("alice")
        token = a["token"]
        seed = b"\x07" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=token)
        self.assertEqual(code, 200)
        sid = body["server_id"]
        code, body, _, _ = self.c.call("POST", "/v1/ticket", {"server": sid}, token=token)
        self.assertEqual(code, 200)
        ticket = body["ticket"].split(".")
        self.assertEqual(len(ticket), 3)
        self.assertEqual(ticket[1], "1")
        payload = base64.urlsafe_b64decode(ticket[0] + "=" * (-len(ticket[0]) % 4))
        sig = base64.urlsafe_b64decode(ticket[2] + "=" * (-len(ticket[2]) % 4))
        status = self.c.call("GET", "/v1/status")[1]
        self.assertTrue(ed25519.verify(payload, sig, bytes.fromhex(status["keys"]["1"])))
        data = json.loads(payload)
        self.assertEqual(data["aid"], a["me"]["id"])
        self.assertEqual(data["sid"], sid)
        self.assertGreaterEqual(len(data["nonce"]), 16)

        # Dedicated server registration and signed heartbeat.
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "wrong", "pubkey": pub})
        self.assertEqual(code, 403)
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200)
        dsid = body["server_id"]
        heartbeat = json.dumps({"name": "Test Server", "port": 27240, "players": 1, "slots": 16, "listed": True}).encode("utf-8")
        headers = signed_server_headers(seed, dsid, "POST", "/v1/server/heartbeat", heartbeat)
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=heartbeat, headers=headers)
        self.assertEqual(code, 200, body)
        self.assertTrue(body["listed"])
        # A tampered body fails the signature check.
        bad = json.dumps({"name": "Evil", "port": 1, "players": 0, "slots": 1, "listed": True}).encode("utf-8")
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=bad, headers=headers)
        self.assertEqual(code, 403)

        # Clock skew rejected.
        old = signed_server_headers(seed, dsid, "POST", "/v1/server/heartbeat", heartbeat, at=svc.now() - 1000)
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=heartbeat, headers=old)
        self.assertEqual(code, 401)

        # Client server list is signed and contains the listed server.
        code, body, hdrs, _ = self.c.call("GET", "/v1/servers", token=token)
        self.assertEqual(code, 200)
        self.assertEqual(len(body["servers"]), 1)
        self.assertEqual(body["servers"][0]["name"], "Test Server")
        self.assertEqual(body["servers"][0]["address"], "127.0.0.1")
        sig_header = hdrs.get("X-TVAS-Sig") or hdrs.get("X-Tvas-Sig")
        kid, sig_b64 = sig_header.split(".", 1)
        self.assertEqual(kid, "1")
        self.assertTrue(ed25519.verify(svc.compact(body), base64.b64decode(sig_b64), bytes.fromhex(status["keys"]["1"])))

        # Signed GET from the server (reach jobs) works too.
        h = signed_server_headers(seed, dsid, "GET", "/v1/server/reach-jobs", b"")
        code, body, _, _ = self.c.call("GET", "/v1/server/reach-jobs", headers=h)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["jobs"], [])

        # Server can read the account profile it is serving.
        prof = json.dumps({"account": a["me"]["id"]}).encode("utf-8")
        headers = signed_server_headers(seed, dsid, "POST", "/v1/server/profile", prof)
        code, body, _, _ = self.c.call("POST", "/v1/server/profile", raw_body=prof, headers=headers)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["code_name"], "alice")
        self.assertEqual(body["id"], a["me"]["id"])

    def test_friends_whisper_and_mail(self):
        a = self.register("alice")
        b = self.register("bob")
        at, bt = a["token"], b["token"]
        code, body, _, _ = self.c.call("POST", "/v1/friends", {"op": "add", "code_name": "bob"}, token=at)
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])
        code, body, _, _ = self.c.call("GET", "/v1/friends", token=bt)
        self.assertEqual(body["entries"][0]["state"], 1)   # incoming
        self.assertTrue(body["entries"][0]["online"])
        code, body, _, _ = self.c.call("POST", "/v1/friends", {"op": "accept", "code_name": "alice"}, token=bt)
        self.assertTrue(body["ok"])
        code, body, _, _ = self.c.call("GET", "/v1/friends", token=at)
        self.assertEqual(body["entries"][0]["state"], 0)   # friend
        self.assertEqual(body["entries"][0]["where"], "Online")

        # Whisper to an online player arrives through poll.
        code, body, _, _ = self.c.call("POST", "/v1/whisper", {"to": "bob", "text": "hold the line"}, token=at)
        self.assertTrue(body["ok"])
        code, poll, _, _ = self.c.call("POST", "/v1/poll", {"cursor": 0, "first": True}, token=bt)
        cursor = poll["cursor"]
        code, poll, _, _ = self.c.call("POST", "/v1/poll", {"cursor": cursor, "first": True}, token=bt)
        # The first poll skipped older events, so send another whisper.
        self.assertTrue(poll["cursor"] >= cursor)
        self.c.call("POST", "/v1/whisper", {"to": "bob", "text": "second line"}, token=at)
        code, poll, _, _ = self.c.call("POST", "/v1/poll", {"cursor": poll["cursor"]}, token=bt)
        kinds = [(e["kind"], e["data"]) for e in poll["events"]]
        self.assertTrue(any(k == "whisper" and d["text"] == "second line" and d["from"] == "alice" for k, d in kinds), kinds)

        # Whisper to a signed-out player goes to their mailbox.
        self.c.call("POST", "/v1/session/end", token=bt)
        code, body, _, _ = self.c.call("POST", "/v1/whisper", {"to": "bob", "text": "read this later"}, token=at)
        self.assertTrue(body["ok"])
        self.assertIn("inbox", body["text"])
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "bob", "password": "secret1"})
        bt = body["token"]
        code, box, _, _ = self.c.call("GET", "/v1/mail", token=bt)
        self.assertEqual(len(box["items"]), 1)
        self.assertEqual(box["items"][0]["text"], "read this later")
        mid = box["items"][0]["id"]
        code, box, _, _ = self.c.call("POST", "/v1/mail", {"op": "read", "id": mid}, token=bt)
        self.assertTrue(box["items"][0]["read"])
        code, body, _, _ = self.c.call("POST", "/v1/mail/send", {"to": "alice", "text": "got it"}, token=bt)
        self.assertTrue(body["ok"])

        # Presence from a server updates where a friend is.
        seed = b"\x05" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        sid = body["server_id"]
        raw = json.dumps({"name": "S", "port": 27000, "players": 1, "slots": 8, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=h)[0], 200)
        raw = json.dumps({"players": [{"account": b["me"]["id"], "where": "Room 1", "channel": 1, "room": 4, "joinable": True}]}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/presence", raw)
        self.assertEqual(self.c.call("POST", "/v1/server/presence", raw_body=raw, headers=h)[0], 200)
        code, body, _, _ = self.c.call("GET", "/v1/friends", token=at)
        entry = body["entries"][0]
        self.assertEqual(entry["where"], "Room 1")
        self.assertTrue(entry["joinable"])
        self.assertEqual(entry["server"], sid)

    def test_clan_create_join_chat_and_leave(self):
        a = self.register("alice")
        b = self.register("bob")
        at, bt = a["token"], b["token"]
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "create", "name": "Iron Wolves", "text": "hold fast", "mark": {"background": 2, "frame": 1, "symbol": 3, "emblem": ""}}, token=at)
        self.assertEqual(code, 200, body)
        self.assertTrue(body["state"]["member"])
        self.assertEqual(body["state"]["name"], "Iron Wolves")
        self.assertEqual(body["state"]["my_rank"], 4)
        code, body, _, _ = self.c.call("GET", "/v1/clan", token=bt)
        self.assertFalse(body["member"])
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "apply", "clan": "Iron Wolves"}, token=bt)
        self.assertTrue(body["ok"])
        code, body, _, _ = self.c.call("GET", "/v1/clan", token=at)
        applicants = [x["name"] for x in body["applicants"]]
        self.assertEqual(applicants, ["bob"])
        # Drain bob's first poll so the older events are skipped.
        code, p, _, _ = self.c.call("POST", "/v1/poll", {"cursor": 0, "first": True}, token=bt)
        b_cursor = p["cursor"]
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "accept", "code_name": "bob"}, token=at)
        self.assertTrue(body["ok"], body)
        code, body, _, _ = self.c.call("GET", "/v1/clan", token=bt)
        self.assertTrue(body["member"])
        self.assertEqual(body["my_rank"], 1)
        # Clan chat goes to the other member, not the sender.
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "chat", "text": "ready"}, token=at)
        self.assertTrue(body["ok"])
        code, p, _, _ = self.c.call("POST", "/v1/poll", {"cursor": b_cursor}, token=bt)
        self.assertTrue(any(e["kind"] == "clan_chat" and e["data"]["text"] == "ready" for e in p["events"]), p["events"])
        # Directory lists the clan.
        code, body, _, _ = self.c.call("GET", "/v1/clans", token=bt)
        self.assertEqual(body["clans"][0]["name"], "Iron Wolves")
        self.assertEqual(body["clans"][0]["members"], 2)
        # Member leaves; owner cannot leave without disbanding.
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "leave"}, token=bt)
        self.assertTrue(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "leave"}, token=at)
        self.assertFalse(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/clan", {"op": "disband"}, token=at)
        self.assertTrue(body["ok"])
        self.assertFalse(body["state"]["member"])

    def test_ranked_queue_match_report_leaderboard_and_restart(self):
        alice = self.register("alice")
        bob = self.register("bob")
        carol = self.register("carol")
        at, bt, ct = alice["token"], bob["token"], carol["token"]
        # Initial profile: hidden rating 1000, visible Silver II.
        code, body, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["profile"]["rating"], 1000)
        self.assertEqual(body["profile"]["label"], "Silver II")
        self.assertEqual(body["profile"]["wins"], 0)
        # Register and heartbeat a dedicated ranked server.
        seed = b"\x17" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        dsid = body["server_id"]
        hb = json.dumps({"name": "Ranked Server", "port": 27250, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, dsid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=h)[0], 200)
        # One player waits instead of being dropped.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        self.assertEqual(body["position"], 1)
        self.assertEqual(body["size"], 1)
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "searching")
        # Second player is matched into the same room; host and guest see the same details.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        bm = body["match"]
        self.assertFalse(bm["host"])
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "matched")
        am = body["match"]
        self.assertTrue(am["host"])
        self.assertEqual(am["id"], bm["id"])
        self.assertEqual(am["room_title"], bm["room_title"])
        self.assertEqual(am["room_password"], bm["room_password"])
        self.assertEqual(am["server"]["id"], dsid)
        self.assertEqual(am["server"]["port"], 27250)
        self.assertEqual(am["bots"], 0)
        mid = am["id"]
        # A client cannot report a ranked result without server credentials.
        report = json.dumps({
            "ranked_match": mid, "winner": 0,
            "players": [{"account": alice["me"]["id"], "team": 0}, {"account": bob["me"]["id"], "team": 1}],
        }).encode("utf-8")
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report,
                                         headers={"Authorization": "Bearer " + at})
        self.assertEqual(code, 401)
        # The assigned server reports a win for alice.
        h = signed_server_headers(seed, dsid, "POST", "/v1/server/report", report)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report, headers=h)
        self.assertEqual(code, 200, body)
        code, ap, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        code, bp, _, _ = self.c.call("GET", "/v1/ranked/profile", token=bt)
        ap, bp = ap["profile"], bp["profile"]
        self.assertGreater(ap["rating"], 1000)
        self.assertLess(bp["rating"], 1000)
        self.assertEqual((ap["wins"], ap["losses"]), (1, 0))
        self.assertEqual((bp["wins"], bp["losses"]), (0, 1))
        self.assertEqual(ap["history"][0]["match"], mid)
        self.assertEqual(ap["history"][0]["result"], "win")
        self.assertGreater(ap["history"][0]["delta"], 0)
        self.assertEqual(bp["history"][0]["result"], "loss")
        self.assertLess(bp["history"][0]["delta"], 0)
        # The exact same signed request replayed is rejected before it is handled.
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report, headers=h)
        self.assertEqual(code, 401)
        # One result per match: a fresh signed duplicate report is rejected by the match record.
        h = signed_server_headers(seed, dsid, "POST", "/v1/server/report", report)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report, headers=h)
        self.assertEqual(code, 409)
        # Leaderboard orders by rating, highest first.
        code, lb, _, _ = self.c.call("GET", "/v1/ranked/leaderboard", token=ct)
        self.assertEqual(code, 200, lb)
        rows = lb["leaderboard"]
        self.assertEqual([r["name"] for r in rows[:2]], ["alice", "bob"])
        self.assertEqual(rows[0]["rank"], 1)
        self.assertEqual(rows[0]["wins"], 1)
        self.assertEqual(rows[1]["losses"], 1)
        self.assertGreaterEqual(rows[0]["rating"], rows[1]["rating"])
        # A draw against a player with a different rating changes both by a point.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=at)
        self.assertEqual(body["state"], "searching")
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=ct)
        self.assertEqual(body["state"], "matched")
        cm = body["match"]
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "matched")
        draw_id = body["match"]["id"]
        report2 = json.dumps({
            "ranked_match": draw_id, "winner": 2,
            "players": [{"account": alice["me"]["id"], "team": 0}, {"account": carol["me"]["id"], "team": 1}],
        }).encode("utf-8")
        h2 = signed_server_headers(seed, dsid, "POST", "/v1/server/report", report2)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report2, headers=h2)
        self.assertEqual(code, 200, body)
        code, cp, _, _ = self.c.call("GET", "/v1/ranked/profile", token=ct)
        cp = cp["profile"]
        self.assertEqual(cp["draws"], 1)
        self.assertEqual(cp["history"][0]["result"], "draw")
        self.assertNotEqual(cp["rating"], 1000)
        # Another server cannot report the draw for a different match.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=at)
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=bt)
        bad_id = body["match"]["id"]
        bad_report = json.dumps({
            "ranked_match": bad_id, "winner": 0,
            "players": [{"account": alice["me"]["id"], "team": 0}, {"account": bob["me"]["id"], "team": 1}],
        }).encode("utf-8")
        bad_seed = b"\x18" * 32
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": ed25519.public_key(bad_seed).hex()})
        other_sid = body["server_id"]
        hb = json.dumps({"name": "Other Server", "port": 27251, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        ho = signed_server_headers(bad_seed, other_sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=ho)[0], 200)
        ho = signed_server_headers(bad_seed, other_sid, "POST", "/v1/server/report", bad_report)
        self.assertEqual(self.c.call("POST", "/v1/server/report", raw_body=bad_report, headers=ho)[0], 403)
        # Restart: rating, history and leaderboard come back from frontborne.json.
        code, final, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        ap_final = final["profile"]
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)
        code, body, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["profile"]["rating"], ap_final["rating"])
        self.assertEqual(body["profile"]["wins"], 1)
        self.assertEqual(body["profile"]["draws"], 1)
        self.assertEqual(body["profile"]["history"][0]["match"], draw_id)
        code, lb, _, _ = self.c.call("GET", "/v1/ranked/leaderboard", token=at)
        self.assertEqual(lb["leaderboard"][0]["name"], "alice")

    def test_ranked_dev_bots_option_and_report_rules(self):
        # The default service does not offer dev bot filling.
        code, status, _, _ = self.c.call("GET", "/v1/status")
        self.assertFalse(status["ranked_dev_bots"])
        dave = self.register("dave")
        dt = dave["token"]
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": 0, "dev_bots": True}, token=dt)
        self.assertEqual(code, 403)
        # Restart with the dev-only option on.
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False, ranked_dev_bots=True)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)
        code, status, _, _ = self.c.call("GET", "/v1/status")
        self.assertTrue(status["ranked_dev_bots"])
        # One queued player with the opt-in is filled with one bot on This PC at once.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": 0, "dev_bots": True}, token=dt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertTrue(m["host"])
        self.assertEqual(m["bots"], 1)
        self.assertTrue(m["server"]["local"])
        self.assertEqual(len(m["players"]), 1)
        # The player's local server registers as This PC and reports the win with its own key.
        seed = b"\x19" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=dt)
        self.assertEqual(code, 200, body)
        sid = body["server_id"]
        report = json.dumps({
            "ranked_match": m["id"], "winner": 0,
            "players": [{"account": dave["me"]["id"], "team": 0}],
        }).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", report)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report, headers=h)
        self.assertEqual(code, 200, body)
        code, prof, _, _ = self.c.call("GET", "/v1/ranked/profile", token=dt)
        self.assertGreater(prof["profile"]["rating"], 1000)
        self.assertEqual(prof["profile"]["wins"], 1)
        # A report naming a player who was not assigned to the match is rejected.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": 0, "dev_bots": True}, token=dt)
        m2 = body["match"]
        code, body, _, _ = self.c.call("GET", "/v1/ranked/profile", token=dt)
        evil_report = json.dumps({
            "ranked_match": m2["id"], "winner": 0,
            "players": [{"account": dave["me"]["id"], "team": 0}, {"account": 9999, "team": 1}],
        }).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", evil_report)
        self.assertEqual(self.c.call("POST", "/v1/server/report", raw_body=evil_report, headers=h)[0], 400)
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "cancel"}, token=dt)
        self.assertTrue(body["ok"])

    def test_server_request_nonce_replay_is_rejected(self):
        seed = b"\x21" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        sid = body["server_id"]
        raw = json.dumps({"name": "Replay Server", "port": 27240, "players": 0, "slots": 8, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw, nonce="fixed-nonce-1234")
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=h)
        self.assertEqual(code, 200, body)
        # The same signed request again is refused as a replay.
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=h)
        self.assertEqual(code, 401)
        self.assertIn("nonce", body["error"].lower())
        # A new nonce from the same server still works.
        h2 = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw, nonce="fixed-nonce-5678")
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=h2)
        self.assertEqual(code, 200, body)

    def test_rate_limits_on_register_login_queue_and_report(self):
        # A dedicated low-limit service so each endpoint is easy to exhaust.
        httpd = svc.make_service("127.0.0.1", 0, tempfile.mkdtemp(dir=self.tmp.name), register_code="secret-code",
                                 rate_limits={"register": (2, 60), "login": (2, 60), "queue": (2, 60), "report": (2, 60), "server": (50, 60)})
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        c = Client("http://127.0.0.1:%d/" % port)
        try:
            # Register: two succeed, the third is rate limited.
            self.assertEqual(c.call("POST", "/v1/account/create", {"username": "alice", "password": "secret1"})[0], 200)
            self.assertEqual(c.call("POST", "/v1/account/create", {"username": "bob", "password": "secret1"})[0], 200)
            code, body, _, _ = c.call("POST", "/v1/account/create", {"username": "carol", "password": "secret1"})
            self.assertEqual(code, 429, body)
            # Login: two attempts (even failures) are allowed, the third is rate limited.
            self.assertEqual(c.call("POST", "/v1/session", {"username": "alice", "password": "wrongpw"})[0], 401)
            code, body, _, _ = c.call("POST", "/v1/session", {"username": "alice", "password": "secret1"})
            self.assertEqual(code, 200, body)
            token = body["token"]
            code, body, _, _ = c.call("POST", "/v1/session", {"username": "nobody", "password": "whatever"})
            self.assertEqual(code, 429, body)
            # Queue: two joins allowed, the third is rate limited.
            self.assertEqual(c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": 0}, token=token)[0], 200)
            self.assertEqual(c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=token)[0], 200)
            code, body, _, _ = c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=token)
            self.assertEqual(code, 429, body)
            # Reports: two signed reports allowed, the third is rate limited.
            seed = b"\x22" * 32
            pub = ed25519.public_key(seed).hex()
            code, body, _, _ = c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
            self.assertEqual(code, 200, body)
            sid = body["server_id"]
            raw = json.dumps({"ranked_match": 0, "winner": 0, "players": []}).encode("utf-8")
            for _ in range(2):
                h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw)
                self.assertEqual(c.call("POST", "/v1/server/report", raw_body=raw, headers=h)[0], 200)
            h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw)
            code, body, _, _ = c.call("POST", "/v1/server/report", raw_body=raw, headers=h)
            self.assertEqual(code, 429, body)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_persistence_across_restart(self):
        a = self.register("carol", "pass9911")
        aid = a["me"]["id"]
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "carol", "password": "pass9911"})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["me"]["id"], aid)
        # Old session token still works after restart (stored on disk).
        code, me, _, _ = self.c.call("GET", "/v1/me", token=a["token"])
        self.assertEqual(code, 200)

    def test_closed_registration(self):
        httpd = svc.make_service("127.0.0.1", 0, tempfile.mkdtemp(dir=self.tmp.name), registration_open=False)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            c = Client("http://127.0.0.1:%d/" % port)
            self.assertFalse(c.call("GET", "/v1/status")[1]["registration_open"])
            code, body, _, _ = c.call("POST", "/v1/account/create", {"username": "dave", "password": "secret1"})
            self.assertEqual(code, 403)
        finally:
            httpd.shutdown()
            httpd.server_close()


    def test_match_stats_coins_rewards_loadout_and_profile(self):
        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        aid, bid = alice["me"]["id"], bob["me"]["id"]
        # New account starts with the starter kit and no coins.
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(code, 200, me)
        self.assertEqual(me["coins"], 0)
        self.assertEqual(me["stats"]["matches"], 0)
        for starter in ("A006", "A002", "K001", "A010"):
            self.assertIn(starter, me["owned"])
        self.assertEqual(me["loadout"], ["A006", "A002", "K001", "A010", "", ""])
        self.assertTrue(me["daily"]["available"])

        # A signed server reports a normal match with fuller stats.
        seed = b"\x31" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        sid = body["server_id"]
        hb = json.dumps({"name": "Stats Server", "port": 27260, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=h)[0], 200)
        report = json.dumps({
            "match_id": 1001, "mode": 0, "seconds": 300, "winner": 0,
            "players": [
                {"account": aid, "team": 0, "won": True, "kills": 7, "deaths": 3, "headshots": 2, "shots": 40, "hits": 15},
                {"account": bid, "team": 1, "won": False, "kills": 2, "deaths": 5, "shots": 10, "hits": 3},
            ],
        }).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", report)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report, headers=h)
        self.assertEqual(code, 200, body)
        rewards = {r["account"]: r for r in body["rewards"]}
        self.assertEqual(rewards[aid]["coins"], 45)   # 10 match + 10 win + 25 first of day
        self.assertTrue(rewards[aid]["first_match"])
        self.assertEqual(rewards[bid]["coins"], 35)   # 10 match + 25 first of day
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        st = me["stats"]
        self.assertEqual((st["matches"], st["wins"], st["losses"]), (1, 1, 0))
        self.assertEqual((st["kills"], st["deaths"], st["headshots"]), (7, 3, 2))
        self.assertEqual((st["shots"], st["hits"], st["play_seconds"]), (40, 15, 300))
        self.assertEqual(me["coins"], 45)
        # The same report sent again (fresh nonce) cannot pay twice.
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", report)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report, headers=h)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["rewards"], [])
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["coins"], 45)
        self.assertEqual(me["stats"]["matches"], 1)
        # Daily reward is stored once per UTC day.
        code, rew, _, _ = self.c.call("GET", "/v1/rewards", token=at)
        self.assertEqual(code, 200, rew)
        self.assertTrue(rew["daily"]["available"])
        self.assertEqual(rew["daily"]["amount"], 25)
        code, body, _, _ = self.c.call("POST", "/v1/rewards/claim", {"kind": "daily"}, token=at)
        self.assertEqual(code, 200, body)
        self.assertTrue(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/rewards/claim", {"kind": "daily"}, token=at)
        self.assertEqual(code, 409, body)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["coins"], 70)
        self.assertTrue(me["daily"]["claimed"])
        # A second match on the same day pays the match and win coins only, and a loss counts.
        report2 = json.dumps({
            "match_id": 1002, "mode": 0, "seconds": 120, "winner": 1,
            "players": [
                {"account": aid, "team": 0, "won": False, "kills": 1, "deaths": 2, "shots": 5, "hits": 1},
                {"account": bid, "team": 1, "won": True, "kills": 4, "deaths": 1, "shots": 8, "hits": 4},
            ],
        }).encode("utf-8")
        h2 = signed_server_headers(seed, sid, "POST", "/v1/server/report", report2)
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=report2, headers=h2)
        self.assertEqual(code, 200, body)
        r2 = {r["account"]: r for r in body["rewards"]}
        self.assertEqual(r2[aid]["coins"], 10)
        self.assertFalse(r2[aid]["first_match"])
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["coins"], 80)
        self.assertEqual((me["stats"]["matches"], me["stats"]["wins"], me["stats"]["losses"]), (2, 1, 1))
        # The signed server profile endpoint carries stats and owned weapons for the game server.
        prof = json.dumps({"account": aid}).encode("utf-8")
        hp = signed_server_headers(seed, sid, "POST", "/v1/server/profile", prof)
        code, prof_body, _, _ = self.c.call("POST", "/v1/server/profile", raw_body=prof, headers=hp)
        self.assertEqual(code, 200, prof_body)
        self.assertEqual(prof_body["stats"]["kills"], 8)
        self.assertIn("A006", prof_body["record"]["weapons"])
        self.assertEqual(prof_body["loadout"][3], "A010")

    def test_shop_purchase_balance_race_and_loadout_validation(self):
        alice = self.register("alice")
        at = alice["token"]
        aid = alice["me"]["id"]
        # The catalog reuses the game's own weapons, with the starter kit owned.
        code, shop, _, _ = self.c.call("GET", "/v1/shop", token=at)
        self.assertEqual(code, 200, shop)
        items = {i["code"]: i for i in shop["items"]}
        self.assertGreaterEqual(len(items), 60)
        self.assertTrue(items["A006"]["owned"])
        self.assertFalse(items["A013"]["owned"])
        self.assertEqual(items["A015"]["price"], 20)
        # No coins yet: a purchase is refused and the balance stays zero.
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=at)
        self.assertEqual(code, 402, body)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["coins"], 0)
        self.assertNotIn("A013", me["owned"])
        # One signed match report gives 45 coins (win + first match of day).
        seed = b"\x32" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        sid = body["server_id"]
        hb = json.dumps({"name": "Shop Server", "port": 27261, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=h)[0], 200)
        rep = json.dumps({"match_id": 2001, "mode": 0, "seconds": 90, "winner": 0,
                          "players": [{"account": aid, "team": 0, "won": True, "kills": 1, "deaths": 0}]}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", rep)
        self.assertEqual(self.c.call("POST", "/v1/server/report", raw_body=rep, headers=h)[0], 200)
        # Two racing buys of the same throwable: one succeeds, one is refused; coins drop once.
        results = []
        def buy_once():
            results.append(self.c.call("POST", "/v1/shop/buy", {"item": "A015"}, token=at)[0])
        threads = [threading.Thread(target=buy_once) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [200, 409], results)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["coins"], 25)
        self.assertEqual(me["owned"].count("A015"), 1)
        # Already owned (including starter items) cannot be bought again.
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A015"}, token=at)
        self.assertEqual(code, 409, body)
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A010"}, token=at)
        self.assertEqual(code, 409, body)
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "NOPE"}, token=at)
        self.assertEqual(code, 404, body)
        # Buy one more throwable, leaving 5 coins; an expensive gun is refused with no negative balance.
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A016"}, token=at)
        self.assertEqual(code, 200, body)
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=at)
        self.assertEqual(code, 402, body)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["coins"], 5)
        self.assertNotIn("A013", me["owned"])
        # Loadout: only owned weapons in fitting cells; throwables may not repeat.
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A013", "A002", "K001", "A010", "", ""]}, token=at)
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A015", "K001", "A010", "", ""]}, token=at)
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A002", "K001", "A015", "A015", ""]}, token=at)
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A002", "K001", "A015", "A016", ""]}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["loadout"], ["A006", "A002", "K001", "A015", "A016", ""])
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["loadout"], ["A006", "A002", "K001", "A015", "A016", ""])
        self.assertEqual(me["record"]["loadout"], ["A006", "A002", "K001", "A015", "A016", ""])
        self.assertIn("A015", me["record"]["weapons"])
        self.assertIn("A016", me["record"]["weapons"])
        # The game server reads the saved loadout through its signed profile request.
        prof = json.dumps({"account": aid}).encode("utf-8")
        hp = signed_server_headers(seed, sid, "POST", "/v1/server/profile", prof)
        code, pb, _, _ = self.c.call("POST", "/v1/server/profile", raw_body=prof, headers=hp)
        self.assertEqual(code, 200, pb)
        self.assertEqual(pb["record"]["loadout"], ["A006", "A002", "K001", "A015", "A016", ""])
        self.assertIn("A015", pb["record"]["weapons"])

    def test_password_reset_and_account_deletion(self):
        alice = self.register("alice", "secret1")
        at = alice["token"]
        aid = alice["me"]["id"]
        # The host prints a signed reset code; the launcher submits it with a new password.
        store = self.httpd.store
        acc = store.find_account("alice")
        reset = svc.progression.make_reset_token(store, acc)
        code, body, _, _ = self.c.call("POST", "/v1/account/reset/confirm", {"username": "alice", "token": reset + "x", "new_password": "newpass9"})
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/account/reset/confirm", {"username": "bob", "token": reset, "new_password": "newpass9"})
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/account/reset/confirm", {"username": "alice", "token": reset, "new_password": "123"})
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/account/reset/confirm", {"username": "alice", "token": reset, "new_password": "newpass9"})
        self.assertEqual(code, 200, body)
        # The old sign-in and old password are gone, and the reset code cannot be used twice.
        code, body, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(code, 401, body)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "secret1"})
        self.assertEqual(code, 401, body)
        code, body, _, _ = self.c.call("POST", "/v1/account/reset/confirm", {"username": "alice", "token": reset, "new_password": "otherpass"})
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "newpass9"})
        self.assertEqual(code, 200, body)
        new_token = body["token"]
        # Account deletion needs the right password, then removes the account and its sessions.
        code, body, _, _ = self.c.call("POST", "/v1/account/delete", {"password": "wrongpw"}, token=new_token)
        self.assertEqual(code, 403, body)
        code, body, _, _ = self.c.call("POST", "/v1/account/delete", {"password": "newpass9"}, token=new_token)
        self.assertEqual(code, 200, body)
        self.assertTrue(body["ok"])
        self.assertNotIn(str(aid), store.db["accounts"])
        code, body, _, _ = self.c.call("GET", "/v1/me", token=new_token)
        self.assertEqual(code, 401, body)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "newpass9"})
        self.assertEqual(code, 401, body)
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": "alice", "password": "secret1"})
        self.assertEqual(code, 200, body)


if __name__ == "__main__":
    unittest.main()
