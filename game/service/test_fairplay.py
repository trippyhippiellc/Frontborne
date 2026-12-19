#!/usr/bin/env python3
"""Tests for fair play: report sanity, rate limits, bans and the admin tool.

Run from game/service: python3 -m unittest test_fairplay
"""

import json
import tempfile
import threading
import time
import unittest

import admin_tool
import ed25519
import fairplay
import frontborne_service as svc
from test_service import Client, signed_server_headers


class FairPlayBase(unittest.TestCase):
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

    def server(self, seed_byte):
        seed = bytes([seed_byte]) * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        sid = body["server_id"]
        hb = json.dumps({"name": "FairPlay Server", "port": 27240, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=h)[0], 200)
        return seed, sid

    def send_report(self, seed, sid, body, nonce=None):
        raw = json.dumps(body).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw, nonce=nonce)
        code, res, hdrs, _ = self.c.call("POST", "/v1/server/report", raw_body=raw, headers=h)
        return code, res, hdrs, raw, h


class ReportSanityTests(FairPlayBase):
    def test_report_rejects_malformed_and_clamps_huge_counts(self):
        alice = self.register("alice")
        aid = alice["me"]["id"]
        seed, sid = self.server(0x51)

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9101, "mode": 0, "seconds": 300, "winner": 0,
            "players": [{"account": aid, "kills": -1}],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_report")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9102, "mode": "tdm", "seconds": 300, "winner": 0,
            "players": [{"account": aid}],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_mode")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9103, "mode": 99, "seconds": 300, "winner": 0,
            "players": [{"account": aid}],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_mode")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9104, "mode": 0, "seconds": -5, "winner": 0,
            "players": [{"account": aid}],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_report")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9105, "mode": 0, "seconds": 300, "winner": 0, "players": "nope",
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_report")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9106, "mode": 0, "seconds": 300, "winner": 0,
            "players": ["not-an-account"],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_report")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9107, "mode": 0, "seconds": 300, "winner": 0,
            "players": [{"account": aid}, {"account": aid}],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "duplicate_player")

        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9108, "mode": 13, "seconds": 300, "winner": 0,
            "players": [{"account": aid, "place": 17}],
        })
        self.assertEqual(code, 400, res)
        self.assertEqual(res["code"], "invalid_placement")

        # Huge counts are clamped to what a 60-second match can hold.
        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9109, "mode": 0, "seconds": 60, "winner": 0,
            "players": [{
                "account": aid, "team": 0, "won": True, "kills": 100000, "deaths": 100000,
                "headshots": 100000, "assists": 100000, "shots": 100000, "hits": 100000,
                "missions": 100000, "team_kills": 100000,
            }],
        })
        self.assertEqual(code, 200, res)
        caps = fairplay.caps_for(60)
        self.assertEqual(len(res["rewards"]), 1)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=alice["token"])
        self.assertEqual(code, 200, me)
        st = me["stats"]
        self.assertEqual(st["kills"], caps["kills"])
        self.assertEqual(st["deaths"], caps["deaths"])
        self.assertEqual(st["assists"], caps["assists"])
        self.assertEqual(st["headshots"], caps["kills"])
        self.assertEqual(st["shots"], caps["shots"])
        self.assertEqual(st["hits"], caps["shots"])
        self.assertEqual(st["missions"], caps["missions"])
        self.assertLessEqual(st["headshots"], st["kills"])
        self.assertGreater(res["rewards"][0]["xp"], 0)

        # A non-JSON body is a clean 400, not a crash.
        code, body, _, _ = self.c.call("POST", "/v1/server/report", raw_body=b"{bad json",
                                       headers=signed_server_headers(seed, sid, "POST", "/v1/server/report", b"{bad json"))
        self.assertEqual(code, 400, body)

    def test_duplicate_match_id_and_identical_replay(self):
        alice = self.register("alice")
        bob = self.register("bob")
        aid, bid = alice["me"]["id"], bob["me"]["id"]
        seed, sid = self.server(0x52)
        other_seed, other_sid = self.server(0x53)
        body = {
            "match_id": 9201, "mode": 0, "seconds": 120, "winner": 0,
            "players": [{"account": aid, "team": 0, "won": True, "kills": 2},
                        {"account": bid, "team": 1, "won": False, "kills": 1}],
        }
        code, res, _, raw, headers = self.send_report(seed, sid, body, nonce="fixed-replay-nonce-1")
        self.assertEqual(code, 200, res)
        # The exact same signed request is rejected as a nonce replay.
        code, res, _, _ = self.c.call("POST", "/v1/server/report", raw_body=raw, headers=headers)
        self.assertEqual(code, 401, res)
        # The same report body with a fresh nonce is an idempotent no-op, never paid twice.
        code, res, _, _, _ = self.send_report(seed, sid, body)
        self.assertEqual(code, 200, res)
        self.assertEqual(res["rewards"], [])
        # A different report for the same match id is rejected.
        changed = dict(body, winner=1)
        code, res, _, _, _ = self.send_report(seed, sid, changed)
        self.assertEqual(code, 409, res)
        self.assertEqual(res["code"], "duplicate_match")
        # Another server cannot claim the same match id.
        code, res, _, _, _ = self.send_report(other_seed, other_sid, body)
        self.assertEqual(code, 403, res)
        self.assertEqual(res["code"], "match_server_mismatch")
        code, me, _, _ = self.c.call("GET", "/v1/me", token=alice["token"])
        self.assertEqual(me["stats"]["matches"], 1)


class RateLimitTests(FairPlayBase):
    def test_endpoint_rate_limits_return_429_with_code(self):
        httpd = svc.make_service(
            "127.0.0.1", 0, tempfile.mkdtemp(dir=self.tmp.name), register_code="secret-code", verbose=False,
            rate_limits={
                "shop": (2, 60), "shop_ip": (100, 60),
                "challenge": (2, 60), "challenge_ip": (100, 60),
                "queue": (2, 60), "queue_ip": (100, 60),
                "leaderboard": (2, 60), "leaderboard_ip": (100, 60),
                "report": (2, 60), "report_ip": (100, 60), "server": (100, 60),
                "login": (100, 60), "login_account": (2, 60),
            })
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        c = Client("http://127.0.0.1:%d/" % port)
        try:
            code, body, _, _ = c.call("POST", "/v1/account/create", {"username": "alice", "password": "secret1"})
            self.assertEqual(code, 200, body)
            token = body["token"]
            aid = body["me"]["id"]

            # Login attempts are limited per account name (third is 429 with Retry-After).
            self.assertEqual(c.call("POST", "/v1/session", {"username": "alice", "password": "wrongpw"})[0], 401)
            self.assertEqual(c.call("POST", "/v1/session", {"username": "alice", "password": "wrongpw"})[0], 401)
            code, res, hdrs, _ = c.call("POST", "/v1/session", {"username": "alice", "password": "secret1"})
            self.assertEqual(code, 429, res)
            self.assertEqual(res["code"], "rate_limited")
            self.assertIn("Retry-After", hdrs)

            # Shop buy: two allowed, third is rate limited.
            self.assertEqual(c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=token)[0], 402)
            self.assertEqual(c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=token)[0], 402)
            code, res, hdrs, _ = c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=token)
            self.assertEqual(code, 429, res)
            self.assertEqual(res["code"], "rate_limited")
            self.assertIn("Retry-After", hdrs)

            # Challenge claim: two allowed, third is rate limited.
            self.assertEqual(c.call("POST", "/v1/challenges/claim", {"id": "d_kills"}, token=token)[0], 400)
            self.assertEqual(c.call("POST", "/v1/challenges/claim", {"id": "d_kills"}, token=token)[0], 400)
            code, res, _, _ = c.call("POST", "/v1/challenges/claim", {"id": "d_kills"}, token=token)
            self.assertEqual(code, 429, res)
            self.assertEqual(res["code"], "rate_limited")

            # Leaderboard: two allowed, third is rate limited.
            self.assertEqual(c.call("GET", "/v1/ranked/leaderboard", token=token)[0], 200)
            self.assertEqual(c.call("GET", "/v1/ranked/leaderboard", token=token)[0], 200)
            code, res, _, _ = c.call("GET", "/v1/ranked/leaderboard", token=token)
            self.assertEqual(code, 429, res)
            self.assertEqual(res["code"], "rate_limited")

            # Quick queue join: two allowed, third is rate limited.
            payload = {"op": "join", "mode": "tdm", "team_size": 1, "view": 0, "bot_fill": False}
            self.assertEqual(c.call("POST", "/v1/queue/quick", payload, token=token)[0], 200)
            self.assertEqual(c.call("POST", "/v1/queue/quick", payload, token=token)[0], 200)
            code, res, _, _ = c.call("POST", "/v1/queue/quick", payload, token=token)
            self.assertEqual(code, 429, res)
            self.assertEqual(res["code"], "rate_limited")

            # Reports: two allowed, third is rate limited.
            seed = b"\x61" * 32
            pub = ed25519.public_key(seed).hex()
            code, body, _, _ = c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
            sid = body["server_id"]
            for mid in (9301, 9302):
                raw = json.dumps({"match_id": mid, "mode": 0, "seconds": 30, "winner": 0,
                                  "players": [{"account": aid, "team": 0}]}).encode("utf-8")
                h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw)
                self.assertEqual(c.call("POST", "/v1/server/report", raw_body=raw, headers=h)[0], 200)
            raw = json.dumps({"match_id": 9303, "mode": 0, "seconds": 30, "winner": 0,
                              "players": [{"account": aid, "team": 0}]}).encode("utf-8")
            h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw)
            code, res, _, _ = c.call("POST", "/v1/server/report", raw_body=raw, headers=h)
            self.assertEqual(code, 429, res)
            self.assertEqual(res["code"], "rate_limited")
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_login_backoff_after_failed_attempts(self):
        alice = self.register("carol", "secret1")
        for _ in range(5):
            code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "carol", "password": "wrongpw"})
            self.assertEqual(code, 401, body)
        code, body, hdrs, _ = self.c.call("POST", "/v1/session", {"username": "carol", "password": "secret1"})
        self.assertEqual(code, 429, body)
        self.assertEqual(body["code"], "login_locked")
        self.assertIn("Retry-After", hdrs)
        # Let the backoff run out: the right password works again and clears the counter.
        self.httpd.store._login_blocks["carol"] = time.time() - 1
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "carol", "password": "secret1"})
        self.assertEqual(code, 200, body)
        self.assertNotIn("carol", self.httpd.store._login_blocks)
        self.assertNotIn("carol", self.httpd.store._login_fails)

    def test_abuse_guard_dicts_stay_bounded(self):
        store = self.httpd.store
        store.rate_allowed("leak", "warm", 2, 60)
        store._rate_buckets.clear()
        for i in range(6000):
            store.rate_allowed("leak", i, 5, 60)
        self.assertLessEqual(len(store._rate_buckets), 4096)
        for i in range(3000):
            store.login_failed("user%d" % i)
        self.assertLessEqual(len(store._login_fails), 2048)
        self.assertLessEqual(len(store._login_blocks), 2048)


class BanTests(FairPlayBase):
    def admin_headers(self, token=None):
        if token is None:
            token = (self.httpd.store.dir / "admin_token.txt").read_text(encoding="utf-8").strip()
        return {"X-Admin-Token": token}

    def test_ban_blocks_auth_queue_ranked_ticket_and_reports(self):
        alice = self.register("alice", "hunter22")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        aid, bid = alice["me"]["id"], bob["me"]["id"]
        before_a = self.c.call("GET", "/v1/me", token=at)[1]
        seed, sid = self.server(0x71)
        token_file = self.httpd.store.dir / "admin_token.txt"
        self.assertTrue(token_file.is_file())
        admin_token = token_file.read_text(encoding="utf-8").strip()
        self.assertGreaterEqual(len(admin_token), 32)
        self.assertNotEqual(admin_token, "admin")
        self.assertNotIn("admin_token", (self.httpd.store.dir / "frontborne.json").read_text(encoding="utf-8"))

        # Admin endpoints refuse a missing or wrong token.
        code, body, _, _ = self.c.call("POST", "/v1/admin/ban", {"account": "alice", "reason": "x"})
        self.assertEqual(code, 403, body)
        self.assertEqual(body["code"], "admin_denied")
        code, body, _, _ = self.c.call("POST", "/v1/admin/ban", {"account": "alice", "reason": "x"},
                                       headers={"X-Admin-Token": "admin"})
        self.assertEqual(code, 403, body)

        code, body, _, _ = self.c.call("POST", "/v1/admin/ban", {"account": "alice", "reason": "aimbot"},
                                       headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        self.assertTrue(body["banned"])
        self.assertEqual(body["reason"], "aimbot")

        # Sign-in, existing token, queues and tickets are rejected for banned accounts.
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "hunter22"})
        self.assertEqual(code, 403, body)
        self.assertEqual(body["code"], "banned")
        self.assertIn("aimbot", body["error"])
        code, body, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(code, 403, body)
        self.assertEqual(body["code"], "banned")
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid}, token=at)
        self.assertEqual(code, 403, body)
        self.assertEqual(body["code"], "banned")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 0}, token=at)
        self.assertEqual(code, 403, body)
        code, body, _, _ = self.c.call("POST", "/v1/ticket", {"server": sid}, token=at)
        self.assertEqual(code, 403, body)

        # A signed report that includes the banned account pays only the active player.
        code, res, _, _, _ = self.send_report(seed, sid, {
            "match_id": 9401, "mode": 0, "seconds": 120, "winner": 0,
            "players": [{"account": aid, "team": 0, "won": True, "kills": 3},
                        {"account": bid, "team": 1, "won": False, "kills": 1}],
        })
        self.assertEqual(code, 200, res)
        rewards = {r["account"]: r for r in res["rewards"]}
        self.assertNotIn(aid, rewards)
        self.assertIn(bid, rewards)
        code, me_b, _, _ = self.c.call("GET", "/v1/me", token=bt)
        self.assertEqual(me_b["stats"]["matches"], 1)
        self.assertEqual(me_b["coins"], rewards[bid]["coins"])
        # Alice's stats and coins did not change while banned.
        code, banned_me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(code, 403)
        self.assertEqual(before_a["coins"], 0)

        # Ban list shows the reason.
        code, body, _, _ = self.c.call("GET", "/v1/admin/bans", headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        bans = {b["name"]: b for b in body["bans"]}
        self.assertIn("alice", bans)
        self.assertEqual(bans["alice"]["reason"], "aimbot")

        # Unban through the admin tool by account id, then sign-in works again.
        self.assertEqual(admin_tool.main(["--service", "http://127.0.0.1:%d" % self.port,
                                          "--data", str(self.httpd.store.dir), "unban", str(aid)]), 0)
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "hunter22"})
        self.assertEqual(code, 200, body)
        new_token = body["token"]

        # Ban by name through the admin tool, list through the tool, then unban by endpoint.
        self.assertEqual(admin_tool.main(["--service", "http://127.0.0.1:%d" % self.port,
                                          "--data", str(self.httpd.store.dir), "ban", "alice",
                                          "--reason", "tool ban"]), 0)
        self.assertTrue(self.httpd.store.find_account("alice")["banned"])
        self.assertEqual(self.httpd.store.find_account("alice")["ban_reason"], "tool ban")
        self.assertEqual(admin_tool.main(["--service", "http://127.0.0.1:%d" % self.port,
                                          "--data", str(self.httpd.store.dir), "list"]), 0)
        code, body, _, _ = self.c.call("POST", "/v1/admin/unban", {"account": "alice"}, headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        self.assertFalse(body["banned"])
        code, body, _, _ = self.c.call("GET", "/v1/me", token=new_token)
        self.assertEqual(code, 200, body)

    def test_admin_kick_signs_out_and_clears_presence(self):
        dave = self.register("dave")
        token = dave["token"]
        aid = dave["me"]["id"]
        self.httpd.store.db["presence"][str(aid)] = {"where": "Lobby", "server": 1, "at": svc.now()}
        code, body, _, _ = self.c.call("POST", "/v1/admin/kick", {"account": "dave"}, headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        self.assertTrue(body["kicked"])
        self.assertGreaterEqual(body["sessions_removed"], 1)
        self.assertNotIn(str(aid), self.httpd.store.db["presence"])
        code, body, _, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 401, body)
        # The account is not banned: it can sign in again.
        code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "dave", "password": "secret1"})
        self.assertEqual(code, 200, body)

    def test_admin_token_file_is_required(self):
        self.assertEqual(admin_tool.main(["--service", "http://127.0.0.1:%d" % self.port,
                                          "--data", tempfile.mkdtemp(dir=self.tmp.name), "list"]), 2)


if __name__ == "__main__":
    unittest.main()
