#!/usr/bin/env python3
"""Tests for the Frontborne online service. Run: python3 -m unittest test_service"""

import base64
import hashlib
import json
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


def signed_server_headers(seed, server_id, method, path, raw_body, at=None):
    t = str(int(at if at is not None else svc.now()))
    nonce = "a1b2c3d4e5f60718"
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


if __name__ == "__main__":
    unittest.main()
