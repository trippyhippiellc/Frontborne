"""Service tests (stdlib unittest). Run from game/service: python3 -m unittest test_service"""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import frontborne_service as svc


class Client:
    def __init__(self, base):
        self.base = base

    def call(self, method, path, body=None, token=None, headers=None, raw_body=None):
        h = dict(headers or {})
        data = raw_body
        if body is not None:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        if token:
            h["Authorization"] = "Bearer " + token
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, {"error": raw}

    def rank(self, token, body):
        return self.call("POST", "/v1/ranked/queue", body, token)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fbsvc_")
        self.service = svc.Service(self.dir)
        self.server = svc.ThreadingHTTPServer(("127.0.0.1", 0), svc.make_handler(self.service))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.c = Client("http://127.0.0.1:%d" % self.port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def register(self, name, password="secret123"):
        st, r = self.c.call("POST", "/v1/auth/register", {"username": name, "password": password})
        self.assertEqual(st, 200, r)
        return r["token"], r["account"]

    def add_server(self, owner, name="Ranked One", sid=101):
        rec = {"id": sid, "name": name, "address": "127.0.0.1", "port": 7777, "region": "EU", "owner": owner,
               "password": "", "xp": 1.0, "sp": 1.0, "allowed": True}
        self.service.data["servers"][str(sid)] = rec
        self.service.save()

    def signed_report(self, sid, body, key_id="srvkey1"):
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        sig = svc.hmac.new(b"server-secret", raw, svc.hashlib.sha256).hexdigest()
        return {"X-Server-Id": str(sid), "X-Key-Id": key_id, "X-Signature": sig,
                "Content-Type": "application/json"}, raw

    # ── existing account / server / chat tests ──────────────────────────────
    def test_register_login_profile(self):
        tok, acc = self.register("alpha")
        st, r = self.c.call("POST", "/v1/auth/login", {"username": "alpha", "password": "secret123"})
        self.assertEqual(st, 200)
        self.assertEqual(r["account"]["code_name"], "alpha")
        st, r = self.c.call("GET", "/v1/profile", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(r["profile"]["code_name"], "alpha")
        st, r = self.c.call("POST", "/v1/auth/register", {"username": "alpha", "password": "x"})
        self.assertEqual(st, 400)

    def test_server_list_and_chat(self):
        st, r = self.c.call("GET", "/v1/status")
        self.assertEqual(st, 200)
        self.assertIn("online", r)
        st, r = self.c.call("GET", "/v1/servers")
        self.assertEqual(st, 200)
        self.assertIsInstance(r["servers"], list)

    def test_dev_bots_status(self):
        st, r = self.c.call("GET", "/v1/status")
        self.assertEqual(st, 200)
        self.assertIn("ranked_dev_bots", r)
        self.assertFalse(r["ranked_dev_bots"])

    # ── ranked queue and match assignment ───────────────────────────────────
    def test_queue_match_assignment(self):
        t1, a1 = self.register("p1")
        t2, a2 = self.register("p2")
        self.add_server("p1", "EU Ranked", 55)
        st, r = self.c.rank(t1, {"server_id": 55})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["state"], "searching")
        self.assertEqual(r["position"], 1)
        st, r = self.c.rank(t2, {"server_id": 55})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["state"], "matched")
        self.assertTrue(r["match"]["host"])
        st, r = self.c.rank(t1, {})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["state"], "matched")
        m = r["match"]
        self.assertEqual(m["server_id"], 55)
        self.assertFalse(m["host"])
        self.assertTrue(m["room_title"])
        self.assertTrue(m["room_password"])
        # Both players see the same match id; server id is listed.
        self.assertEqual(self.service.data["ranked"]["queue"], [])

    def test_solo_queue_stays_waiting_without_opponent(self):
        t1, _ = self.register("solo")
        self.add_server("solo", "Solo", 56)
        st, r = self.c.rank(t1, {"server_id": 56})
        self.assertEqual(st, 200, r)
        self.assertEqual(r["state"], "searching")
        st, r = self.c.rank(t1, {})
        self.assertEqual(r["state"], "searching")
        self.assertEqual(r["position"], 1)
        st, r = self.c.call("DELETE", "/v1/ranked/queue", token=t1)
        self.assertEqual(st, 200)
        self.assertEqual(r["state"], "cancelled")

    def test_queue_requires_matching_server(self):
        t1, _ = self.register("qa")
        t2, _ = self.register("qb")
        self.add_server("qa", "A", 57)
        self.c.rank(t1, {"server_id": 57})
        # Another server: no cross-server match is made.
        st, r = self.c.call("POST", "/v1/ranked/queue", {"server_id": 999}, t2)
        self.assertEqual(st, 400)

    # ── rating update on win, loss and draw ─────────────────────────────────
    def test_rating_win_loss_draw(self):
        t1, _ = self.register("r1")
        t2, _ = self.register("r2")
        self.add_server("r1", "R", 58)
        self.c.rank(t1, {"server_id": 58})
        _, r2 = self.c.rank(t2, {"server_id": 58})
        mid = r2["match"]["id"]
        # Red wins 2-0 (server report says winner 0 = Red).
        body = {"ranked_match": mid, "players": [{"account": 1, "team": 0, "kills": 9}, {"account": 2, "team": 1, "kills": 3}],
                "winner": 0, "rounds": 1, "red": 2, "blue": 0}
        headers, raw = self.signed_report(58, body)
        st, r = self.c.call("POST", "/v1/server/report", token=None, headers=headers, raw_body=raw)
        self.assertEqual(st, 200, r)
        self.assertEqual(r["applied"], True)
        st, p1 = self.c.call("GET", "/v1/ranked/profile", token=t1)
        st, p2 = self.c.call("GET", "/v1/ranked/profile", token=t2)
        self.assertEqual(st, 200)
        self.assertGreater(p1["profile"]["rating"], 1000)
        self.assertLess(p2["profile"]["rating"], 1000)
        self.assertEqual(p1["profile"]["wins"], 1)
        self.assertEqual(p2["profile"]["losses"], 1)
        self.assertEqual(p1["profile"]["rating"] + p2["profile"]["rating"], 2000)
        self.assertEqual(len(p1["profile"]["history"]), 1)

    def test_rating_draw(self):
        t1, _ = self.register("d1")
        t2, _ = self.register("d2")
        self.add_server("d1", "D", 59)
        self.c.rank(t1, {"server_id": 59})
        _, r2 = self.c.rank(t2, {"server_id": 59})
        mid = r2["match"]["id"]
        body = {"ranked_match": mid, "players": [{"account": 1, "team": 0}, {"account": 2, "team": 1}],
                "winner": 2, "rounds": 1}
        headers, raw = self.signed_report(59, body)
        st, r = self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.assertEqual(st, 200, r)
        st, p1 = self.c.call("GET", "/v1/ranked/profile", token=t1)
        st, p2 = self.c.call("GET", "/v1/ranked/profile", token=t2)
        # Equal ratings: draw changes nothing, both get a draw.
        self.assertEqual(p1["profile"]["rating"], 1000)
        self.assertEqual(p2["profile"]["rating"], 1000)
        self.assertEqual(p1["profile"]["draws"], 1)
        self.assertEqual(p2["profile"]["draws"], 1)

    def test_duplicate_result_rejected(self):
        t1, _ = self.register("u1")
        t2, _ = self.register("u2")
        self.add_server("u1", "U", 60)
        self.c.rank(t1, {"server_id": 60})
        _, r2 = self.c.rank(t2, {"server_id": 60})
        mid = r2["match"]["id"]
        body = {"ranked_match": mid, "players": [{"account": 1, "team": 0}, {"account": 2, "team": 1}],
                "winner": 0, "rounds": 1}
        headers, raw = self.signed_report(60, body)
        st, r = self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.assertEqual(st, 200)
        st, r = self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.assertEqual(st, 409, r)
        st, p1 = self.c.call("GET", "/v1/ranked/profile", token=t1)
        self.assertEqual(p1["profile"]["wins"], 1)

    def test_unsigned_report_rejected(self):
        t1, _ = self.register("x1")
        t2, _ = self.register("x2")
        self.add_server("x1", "X", 61)
        self.c.rank(t1, {"server_id": 61})
        _, r2 = self.c.rank(t2, {"server_id": 61})
        mid = r2["match"]["id"]
        body = {"ranked_match": mid, "players": [{"account": 1}, {"account": 2}], "winner": 0}
        st, r = self.c.call("POST", "/v1/server/report", body)
        self.assertEqual(st, 401)
        st, r = self.c.call("POST", "/v1/server/report", body, t1)
        self.assertEqual(st, 401)

    def test_report_wrong_server_or_players_rejected(self):
        t1, _ = self.register("v1")
        t2, _ = self.register("v2")
        self.add_server("v1", "V", 62)
        self.c.rank(t1, {"server_id": 62})
        _, r2 = self.c.rank(t2, {"server_id": 62})
        mid = r2["match"]["id"]
        # Wrong server signs.
        body = {"ranked_match": mid, "players": [{"account": 1}, {"account": 2}], "winner": 0}
        headers, raw = self.signed_report(63, body)
        st, r = self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.assertEqual(st, 400)
        # Right server, wrong player set.
        bad = {"ranked_match": mid, "players": [{"account": 1}], "winner": 0}
        headers, raw = self.signed_report(62, bad)
        st, r = self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.assertEqual(st, 400)

    # ── dev bots and local reports ──────────────────────────────────────────
    def test_dev_bots_opt_in_and_local_report(self):
        self.service.data["ranked_dev_bots"] = True
        self.service.save()
        t1, _ = self.register("dev1")
        sid = 1
        rec = {"id": sid, "name": "This PC", "address": "127.0.0.1", "port": 0, "region": "LOCAL", "owner": 1,
               "password": "", "xp": 1.0, "sp": 1.0, "allowed": True}
        self.service.data["servers"][str(sid)] = rec
        self.service.save()
        st, r = self.c.call("POST", "/v1/ranked/queue", {"server_id": sid, "dev_bots": True}, t1)
        self.assertEqual(st, 200, r)
        self.assertEqual(r["state"], "matched")
        m = r["match"]
        self.assertTrue(m["host"])
        self.assertTrue(m["dev_bots"])
        self.assertEqual(m["bots"], 1)
        body = {"ranked_match": m["id"], "players": [{"account": 1, "team": 0}], "winner": 0, "rounds": 1, "bots": 1}
        headers, raw = self.signed_report(sid, body, key_id="local")
        st, rr = self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.assertEqual(st, 200, rr)
        self.assertEqual(rr["applied"], True)
        st, p = self.c.call("GET", "/v1/ranked/profile", token=t1)
        self.assertEqual(p["profile"]["wins"], 1)
        self.assertGreater(p["profile"]["rating"], 1000)

    def test_dev_bots_off_by_default(self):
        t1, _ = self.register("nodev")
        self.add_server("nodev", "ND", 64, 5)
        rec = self.service.data["servers"]["64"]
        rec["owner"] = t1  # owner field checked by account id normally; just ensure disabled
        self.service.save()
        st, r = self.c.call("POST", "/v1/ranked/queue", {"server_id": 64, "dev_bots": True}, t1)
        self.assertEqual(st, 400)

    # ── leaderboard order and history ───────────────────────────────────────
    def test_leaderboard_order(self):
        t1, _ = self.register("lb1")
        t2, _ = self.register("lb2")
        self.add_server("lb1", "L", 65)
        self.c.rank(t1, {"server_id": 65})
        _, r2 = self.c.rank(t2, {"server_id": 65})
        mid = r2["match"]["id"]
        body = {"ranked_match": mid, "players": [{"account": 1, "team": 0}, {"account": 2, "team": 1}], "winner": 0, "rounds": 1}
        headers, raw = self.signed_report(65, body)
        self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        st, r = self.c.call("GET", "/v1/ranked/leaderboard")
        self.assertEqual(st, 200)
        board = r["leaderboard"]
        self.assertEqual(board[0]["rating"] >= board[1]["rating"], True)
        self.assertEqual(board[0]["name"], "lb1")
        self.assertEqual(board[0]["wins"], 1)
        self.assertEqual(board[1]["losses"], 1)

    def test_leaderboard_requires_min_matches(self):
        self.register("never")
        st, r = self.c.call("GET", "/v1/ranked/leaderboard")
        self.assertEqual(st, 200)
        self.assertEqual(r["leaderboard"], [])

    # ── restart persistence ─────────────────────────────────────────────────
    def test_restart_persistence(self):
        t1, _ = self.register("p1")
        t2, _ = self.register("p2")
        self.add_server("p1", "P", 66)
        self.c.rank(t1, {"server_id": 66})
        _, r2 = self.c.rank(t2, {"server_id": 66})
        mid = r2["match"]["id"]
        body = {"ranked_match": mid, "players": [{"account": 1, "team": 0}, {"account": 2, "team": 1}], "winner": 0, "rounds": 1}
        headers, raw = self.signed_report(66, body)
        self.c.call("POST", "/v1/server/report", headers=headers, raw_body=raw)
        self.server.shutdown()
        self.server.server_close()
        self.service = svc.Service(self.dir)
        self.server = svc.ThreadingHTTPServer(("127.0.0.1", 0), svc.make_handler(self.service))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.c = Client("http://127.0.0.1:%d" % self.port)
        st, r = self.c.call("POST", "/v1/auth/login", {"username": "p1", "password": "secret123"})
        self.assertEqual(st, 200)
        st, p = self.c.call("GET", "/v1/ranked/profile", token=r["token"])
        self.assertEqual(st, 200)
        self.assertEqual(p["profile"]["wins"], 1)
        self.assertGreater(p["profile"]["rating"], 1000)
        st, b = self.c.call("GET", "/v1/ranked/leaderboard")
        self.assertEqual(len(b["leaderboard"]), 1)


if __name__ == "__main__":
    unittest.main()
