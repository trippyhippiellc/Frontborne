#!/usr/bin/env python3
"""Agent 4 tests: persistence, accounts, matchmaking, economy, social, production readiness.

Run from game/service:  python3 -m unittest test_agent4

These tests cover real defects fixed in the backend: atomic/backup saves, corruption recovery,
schema migration, nonce persistence across restart, session expiry and revocation, account
deletion cleanup, concurrent registration, queue timeouts, skill pairing, blocked/muted players,
report/mute admin controls, XP above 10M, BR mode numbers, health monitoring and log redaction.
"""

import json
import logging
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
from pathlib import Path

import ed25519
import frontborne_service as svc
import service_ops
import store as store_mod
from test_service import Client, signed_server_headers


class Agent4Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False,
                                      rate_limits={"login_account": (1000, 60), "login": (1000, 60)})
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

    def restart(self, **kwargs):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False,
                                      rate_limits={"login_account": (1000, 60), "login": (1000, 60)}, **kwargs)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)

    def admin_headers(self):
        token = (self.httpd.store.dir / "admin_token.txt").read_text(encoding="utf-8").strip()
        return {"X-Admin-Token": token}

    def server(self, seed_byte=0x61):
        seed = bytes([seed_byte]) * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        sid = body["server_id"]
        hb = json.dumps({"name": "Test Server", "port": 27250, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        headers = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=headers)[0], 200)
        return seed, sid


class PersistenceTests(Agent4Base):
    def test_backup_written_and_corrupt_database_recovers_from_backup(self):
        alice = self.register("alice")
        # The second save writes the previous good file as .bak.
        self.c.call("POST", "/v1/account/create", {"username": "bob", "password": "secret1"})
        backup_file = self.httpd.store.dir / "frontborne.json.bak"
        self.assertTrue(backup_file.is_file())
        # Damage the live file; a restart must recover from the backup, not start empty.
        (self.httpd.store.dir / "frontborne.json").write_text("{broken", encoding="utf-8")
        self.restart()
        acc = self.httpd.store.find_account("alice")
        self.assertIsNotNone(acc)
        self.assertEqual(acc["id"], alice["me"]["id"])
        broken = list(self.httpd.store.dir.glob("frontborne.broken-*.json"))
        self.assertEqual(len(broken), 1)
        # The broken file is kept for inspection, not overwritten.
        self.assertEqual(broken[0].read_text(encoding="utf-8"), "{broken")

    def test_schema_migration_is_backward_compatible(self):
        old = {
            "accounts": {"1": {"id": 1, "username": "olduser", "code_name": "olduser", "salt": "00", "hash": "00",
                               "created": 1, "xp": 500, "coins": 70, "stats": {"kills": 4}}},
            "next_account": 2,
            "sessions": {},
        }
        data_dir = tempfile.mkdtemp(dir=self.tmp.name)
        (Path(data_dir) / "frontborne.json").write_text(json.dumps(old), encoding="utf-8")
        loaded = store_mod.Store(data_dir)
        self.assertEqual(loaded.db["schema"], store_mod.SCHEMA_VERSION)
        self.assertEqual(loaded.db["accounts"]["1"]["xp"], 500)
        self.assertEqual(loaded.db["accounts"]["1"]["coins"], 70)
        self.assertEqual(loaded.db["migrations"][-1]["from"], 1)
        self.assertEqual(loaded.db["migrations"][-1]["to"], store_mod.SCHEMA_VERSION)
        self.assertIn("quick_queue", loaded.db)
        self.assertIn("reports", loaded.db)

    def test_concurrent_saves_and_registrations_do_not_corrupt_database(self):
        errors = []
        results = []

        def create(name):
            client = Client("http://127.0.0.1:%d/" % self.port)
            code, body, _, _ = client.call("POST", "/v1/account/create", {"username": name, "password": "secret1"})
            results.append((name, code, body))

        threads = [threading.Thread(target=create, args=("user%d" % i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(results), 6)
        for name, code, body in results:
            if code != 200:
                errors.append((name, code, body))
        self.assertEqual(errors, [])
        db = json.loads((self.httpd.store.dir / "frontborne.json").read_text(encoding="utf-8"))
        self.assertEqual(len(db["accounts"]), 6)

    def test_duplicate_username_race_allows_only_one_account(self):
        outcomes = []

        def create():
            client = Client("http://127.0.0.1:%d/" % self.port)
            code, body, _, _ = client.call("POST", "/v1/account/create", {"username": "racer", "password": "secret1"})
            outcomes.append(code)

        threads = [threading.Thread(target=create) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(outcomes), [200, 409, 409, 409])
        self.assertEqual(len([a for a in self.httpd.store.db["accounts"].values() if a["username"].lower() == "racer"]), 1)

    def test_signed_request_nonce_cannot_be_replayed_after_restart(self):
        seed, sid = self.server(0x62)
        raw = json.dumps({"name": "Replay Server", "port": 27250, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        headers = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw, nonce="fixed-replay-nonce-1")
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=headers)[0], 200)
        self.assertTrue((self.httpd.store.dir / "server_nonces.json").is_file())
        self.restart()
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=headers)
        self.assertEqual(code, 401, body)
        self.assertIn("nonce", body["error"].lower())

    def test_backup_and_restore_validation_and_rollback_copy(self):
        alice = self.register("alice")
        aid = alice["me"]["id"]
        out = Path(self.tmp.name) / "backup.zip"
        ok, text = service_ops.backup_data(self.httpd.store.dir, out)
        self.assertTrue(ok, text)
        # Change the live data after the backup.
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": "bob", "password": "secret1"})
        self.assertEqual(code, 200, body)
        # A bad zip is refused and leaves the live database alone.
        bad = Path(self.tmp.name) / "bad.zip"
        with zipfile.ZipFile(str(bad), "w") as archive:
            archive.writestr("frontborne.json", "not json")
        ok, text = service_ops.restore_data(self.httpd.store.dir, bad)
        self.assertFalse(ok)
        self.assertIsNotNone(self.httpd.store.find_account("bob"))
        # Restoring the backup brings the old state back and keeps the pre-restore copy.
        ok, text = service_ops.restore_data(self.httpd.store.dir, out)
        self.assertTrue(ok, text)
        self.assertTrue((self.httpd.store.dir / "frontborne.pre-restore.json").is_file())
        restored = json.loads((self.httpd.store.dir / "frontborne.json").read_text(encoding="utf-8"))
        self.assertIn(str(aid), restored["accounts"])
        self.assertNotIn("bob", [a["username"] for a in restored["accounts"].values()])

    def test_session_expiry_removes_session(self):
        alice = self.register("alice")
        token = alice["token"]
        with self.httpd.store.lock:
            self.httpd.store.db["sessions"][token]["last_seen"] = svc.now() - svc.SESSION_SECONDS - 10
        code, body, _, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 401, body)
        self.assertNotIn(token, self.httpd.store.db["sessions"])


class AccountTests(Agent4Base):
    def test_concurrent_login_caps_sessions_and_keeps_newest(self):
        self.register("alice", "secret1")
        tokens = []
        for _ in range(15):
            code, body, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "secret1"})
            self.assertEqual(code, 200, body)
            tokens.append(body["token"])
        self.assertEqual(len(self.httpd.store.db["sessions"]), 12)
        self.assertIn(tokens[-1], self.httpd.store.db["sessions"])
        self.assertNotIn(tokens[0], self.httpd.store.db["sessions"])
        code, body, _, _ = self.c.call("GET", "/v1/me", token=tokens[-1])
        self.assertEqual(code, 200, body)

    def test_password_change_revokes_other_sessions_and_reset_codes(self):
        alice = self.register("alice", "secret1")
        code, second, _, _ = self.c.call("POST", "/v1/session", {"username": "alice", "password": "secret1"})
        self.assertEqual(code, 200, second)
        store = self.httpd.store
        with store.lock:
            reset = svc.progression.make_reset_token(store, store.find_account("alice"))
        code, body, _, _ = self.c.call("POST", "/v1/account/password",
                                       {"old": "secret1", "new": "newpass2"}, token=alice["token"])
        self.assertEqual(code, 200, body)
        # The session that made the change still works; the other one is gone.
        self.assertEqual(self.c.call("GET", "/v1/me", token=alice["token"])[0], 200)
        self.assertEqual(self.c.call("GET", "/v1/me", token=second["token"])[0], 401)
        # A reset code made before the password change is no longer valid.
        code, body, _, _ = self.c.call("POST", "/v1/account/reset/confirm",
                                       {"username": "alice", "token": reset, "new_password": "otherpass"})
        self.assertEqual(code, 400, body)
        self.assertEqual(self.c.call("POST", "/v1/session", {"username": "alice", "password": "newpass2"})[0], 200)

    def test_account_deletion_cleans_queues_matches_and_hosted_servers(self):
        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        aid = alice["me"]["id"]
        # Alice has a queued ranked entry, a queued quick entry and a hosted server with a join code.
        seed = b"\x44" * 32
        pub = ed25519.public_key(seed).hex()
        code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=at)
        self.assertEqual(code, 200, res)
        sid = res["server_id"]
        hb = json.dumps({"name": "Alice match", "port": 27240, "players": 1, "slots": 4, "listed": False}).encode("utf-8")
        headers = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=headers)[0], 200)
        code, jc, _, _ = self.c.call("POST", "/v1/joincode", {"server": sid}, token=at)
        self.assertEqual(code, 200, jc)
        self.c.call("POST", "/v1/queue/quick", {"op": "join", "mode": "tdm", "team_size": 1, "view": 0,
                                                "bot_fill": False}, token=at)
        dsid = self.server(0x63)[1]
        self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": dsid}, token=at)
        self.assertIn(str(aid), [str(e["account"]) for e in self.httpd.store.db["ranked_queue"]])
        code, body, _, _ = self.c.call("POST", "/v1/account/delete", {"password": "secret1"}, token=at)
        self.assertEqual(code, 200, body)
        db = self.httpd.store.db
        self.assertNotIn(str(aid), db["accounts"])
        self.assertNotIn(str(sid), db["servers"])
        self.assertEqual(db["joincodes"], {})
        self.assertEqual([e for e in db["quick_queue"] if int(e["account"]) == aid], [])
        self.assertEqual([e for e in db["ranked_queue"] if int(e["account"]) == aid], [])
        # Bob is not affected.
        self.assertEqual(self.c.call("GET", "/v1/me", token=bt)[0], 200)


class MatchmakingTests(Agent4Base):
    def test_quick_queue_timeout_clears_stale_entry(self):
        alice = self.register("alice")
        at = alice["token"]
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 0,
                                        "bot_fill": False}, token=at)
        self.assertEqual(body["state"], "searching")
        with self.httpd.store.lock:
            for entry in self.httpd.store.db["quick_queue"]:
                entry["since"] = svc.now() - 301
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "idle")
        self.assertEqual(self.httpd.store.db["quick_queue"], [])

    def test_quick_play_rejects_offline_server(self):
        alice = self.register("alice")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 0,
                                        "server_id": 999}, token=alice["token"])
        self.assertEqual(code, 409, body)
        self.assertIn("offline", body["error"].lower())

    def test_ranked_queue_timeout_and_skill_pairing(self):
        alice = self.register("alice")
        bob = self.register("bob")
        carol = self.register("carol")
        seed, sid = self.server(0x64)
        # Ratings: alice is high, bob low, carol close to bob. With all three queued at once,
        # the closest pair (bob + carol) must be matched first and alice left waiting.
        with self.httpd.store.lock:
            store = self.httpd.store
            for name, rating in (("alice", 1500), ("bob", 900), ("carol", 1000)):
                acc = store.find_account(name)
                store.db["ranked_records"][str(acc["id"])] = {
                    "rating": rating, "best": rating, "wins": 1, "losses": 0, "draws": 0,
                    "matches": 1, "history": [],
                }
            store.db["ranked_queue"] = [
                {"account": store.find_account("alice")["id"], "name": "alice", "since": svc.now() - 5, "server_id": sid,
                 "dev_bots": False, "mode": "tdm", "team_size": 1, "view": 0},
                {"account": store.find_account("bob")["id"], "name": "bob", "since": svc.now() - 4, "server_id": sid,
                 "dev_bots": False, "mode": "tdm", "team_size": 1, "view": 0},
            ]
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid}, token=carol["token"])
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        names = sorted(p["name"] for p in body["match"]["players"])
        self.assertEqual(names, ["bob", "carol"])
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=alice["token"])
        self.assertEqual(body["state"], "searching")
        # The waiting entry times out instead of staying forever.
        with self.httpd.store.lock:
            for entry in self.httpd.store.db["ranked_queue"]:
                entry["since"] = svc.now() - 301
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=alice["token"])
        self.assertEqual(body["state"], "idle")

    def test_ranked_matchmake_skips_banned_and_abandons_old_matches(self):
        alice = self.register("alice")
        bob = self.register("bob")
        seed, sid = self.server(0x65)
        # Put a banned account and a stale assigned match in the store.
        with self.httpd.store.lock:
            store = self.httpd.store
            bob_acc = store.find_account("bob")
            store.set_ban(bob_acc, True, "test")
            store.db["ranked_queue"] = [
                {"account": bob_acc["id"], "name": "bob", "since": svc.now(), "server_id": sid,
                 "dev_bots": False, "mode": "tdm", "team_size": 1, "view": 0},
                {"account": store.find_account("alice")["id"], "name": "alice", "since": svc.now(), "server_id": sid,
                 "dev_bots": False, "mode": "tdm", "team_size": 1, "view": 0},
            ]
            store.db["ranked_matches"]["77"] = {
                "id": 77, "server_id": sid, "players": [{"account": store.find_account("alice")["id"], "name": "alice", "team": 0}],
                "host_account": store.find_account("alice")["id"], "room_title": "Ranked #77", "room_password": "x",
                "bots": 0, "dev_bots": False, "mode": "tdm", "team_size": 1, "view": 0, "max_players": 2,
                "created": svc.now() - 7 * 3600, "status": "assigned", "delivered": [],
            }
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=alice["token"])
        self.assertEqual(body["state"], "searching")
        self.assertEqual([int(e["account"]) for e in self.httpd.store.db["ranked_queue"]],
                         [alice["me"]["id"]])
        self.assertEqual(self.httpd.store.db["ranked_matches"]["77"]["status"], "abandoned")


class EconomyAndSocialTests(Agent4Base):
    def test_xp_above_ten_million_is_not_clamped(self):
        alice = self.register("alice")
        with self.httpd.store.lock:
            acc = self.httpd.store.find_account("alice")
            acc["xp"] = 10_500_000
            grant = svc.progression.grant_xp(acc, 100)
            self.assertEqual(acc["xp"], 10_500_100)
            self.assertGreater(acc["xp"], 10_000_000)
            self.assertIn("level", grant)

    def test_br_mode_12_counts_for_br_challenges(self):
        import challenges
        deltas = challenges.metric_deltas({"kills": 2}, {"mode": 12, "seconds": 60}, False, 3)
        self.assertEqual(deltas.get("br_matches"), 1)
        self.assertEqual(deltas.get("br_top10"), 1)

    def test_blocking_stops_whispers_mail_and_invites(self):
        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        code, body, _, _ = self.c.call("POST", "/v1/friends", {"op": "block", "code_name": "bob"}, token=at)
        self.assertTrue(body["ok"], body)
        # Neither side can whisper or mail the other.
        code, body, _, _ = self.c.call("POST", "/v1/whisper", {"to": "bob", "text": "hi"}, token=at)
        self.assertFalse(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/mail/send", {"to": "bob", "text": "hi"}, token=at)
        self.assertFalse(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/whisper", {"to": "alice", "text": "hi"}, token=bt)
        self.assertFalse(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/mail/send", {"to": "alice", "text": "hi"}, token=bt)
        self.assertFalse(body["ok"])
        # Friend request from the blocked side is refused.
        code, body, _, _ = self.c.call("POST", "/v1/friends", {"op": "add", "code_name": "alice"}, token=bt)
        self.assertFalse(body["ok"])
        # Unblock restores messaging.
        self.c.call("POST", "/v1/friends", {"op": "unblock", "code_name": "bob"}, token=at)
        code, body, _, _ = self.c.call("POST", "/v1/mail/send", {"to": "bob", "text": "hello"}, token=at)
        self.assertTrue(body["ok"], body)

    def test_admin_mute_blocks_social_messages_and_unmute_restores(self):
        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        code, body, _, _ = self.c.call("POST", "/v1/admin/mute", {"account": "alice", "minutes": 5},
                                       headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        self.assertTrue(body["muted"])
        code, body, _, _ = self.c.call("POST", "/v1/whisper", {"to": "bob", "text": "hi"}, token=at)
        self.assertFalse(body["ok"])
        self.assertIn("muted", body["text"].lower())
        code, body, _, _ = self.c.call("POST", "/v1/mail/send", {"to": "bob", "text": "hi"}, token=at)
        self.assertFalse(body["ok"])
        self.assertIn("muted", body["text"].lower())
        # Bob is not muted.
        code, body, _, _ = self.c.call("POST", "/v1/mail/send", {"to": "alice", "text": "hello"}, token=bt)
        self.assertTrue(body["ok"], body)
        # A signed ticket carries the mute time so the game server can enforce it too.
        seed, sid = self.server(0x66)
        code, ticket, _, _ = self.c.call("POST", "/v1/ticket", {"server": sid}, token=at)
        self.assertEqual(code, 200, ticket)
        part = ticket["ticket"].split(".")[0]
        payload = json.loads(svc.base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        self.assertGreater(payload["gmute"], svc.now())
        code, body, _, _ = self.c.call("POST", "/v1/admin/unmute", {"account": "alice"}, headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        self.assertFalse(body["muted"])
        code, body, _, _ = self.c.call("POST", "/v1/whisper", {"to": "bob", "text": "hi again"}, token=at)
        self.assertTrue(body["ok"], body)

    def test_player_report_and_admin_report_list(self):
        alice = self.register("alice")
        bob = self.register("bob")
        code, body, _, _ = self.c.call("POST", "/v1/report", {"code_name": "bob", "reason": "aimbot", "text": "see log"},
                                       token=alice["token"])
        self.assertEqual(code, 200, body)
        self.assertTrue(body["ok"])
        code, body, _, _ = self.c.call("POST", "/v1/report", {"code_name": "alice", "reason": "self"}, token=alice["token"])
        self.assertFalse(body["ok"])
        code, body, _, _ = self.c.call("GET", "/v1/admin/reports", headers=self.admin_headers())
        self.assertEqual(code, 200, body)
        self.assertEqual(len(body["reports"]), 1)
        self.assertEqual(body["reports"][0]["target_name"], "bob")
        self.assertEqual(body["reports"][0]["reason"], "aimbot")

    def test_malformed_mail_id_returns_clean_error(self):
        alice = self.register("alice")
        code, body, _, _ = self.c.call("POST", "/v1/mail", {"op": "read", "id": "abc"}, token=alice["token"])
        self.assertEqual(code, 200, body)
        self.assertFalse(body["ok"])


class ProductionTests(Agent4Base):
    def test_health_endpoint_reports_state_without_secrets(self):
        alice = self.register("alice")
        self.server(0x67)
        code, body, _, _ = self.c.call("GET", "/v1/health")
        self.assertEqual(code, 200, body)
        self.assertTrue(body["ok"])
        self.assertEqual(body["schema"], store_mod.SCHEMA_VERSION)
        self.assertEqual(body["counts"]["accounts"], 1)
        self.assertGreaterEqual(body["counts"]["servers_online"], 1)
        self.assertGreaterEqual(body["metrics"]["requests"], 1)
        self.assertGreaterEqual(body["uptime_seconds"], 0)
        admin_token = (self.httpd.store.dir / "admin_token.txt").read_text(encoding="utf-8").strip()
        text = json.dumps(body)
        self.assertNotIn(admin_token, text)
        self.assertNotIn(alice["token"], text)
        self.assertNotIn("secret1", text)

    def test_log_redaction_and_rotating_json_log(self):
        sample = ('Bearer abc123 "password": "hunter22" X-Admin-Token: deadbeef "token":"tokvalue"')
        clean = service_ops.redact(sample)
        for secret in ("abc123", "hunter22", "deadbeef", "tokvalue"):
            self.assertNotIn(secret, clean)
        log_file = Path(self.tmp.name) / "logs" / "service.log"
        logger = service_ops.setup_logging(str(log_file), verbose=False)
        try:
            logger.info("login failed " + sample)
            handlers = [h for h in logger.handlers if hasattr(h, "maxBytes")]
            self.assertEqual(len(handlers), 1)
            self.assertEqual(handlers[0].maxBytes, 5 * 1024 * 1024)
            self.assertEqual(handlers[0].backupCount, 5)
            line = json.loads(log_file.read_text(encoding="utf-8").splitlines()[-1])
            self.assertIn("[redacted]", line["message"])
            self.assertNotIn("hunter22", line["message"])
        finally:
            for handler in list(logger.handlers):
                logger.removeHandler(handler)
                handler.close()

    def test_prod_refuses_default_register_code(self):
        data_dir = tempfile.mkdtemp(dir=self.tmp.name)
        code = svc.main(["--env", "prod", "--data", data_dir, "--port", "0"])
        self.assertEqual(code, 2)

    def test_thispc_reuses_key_and_caps_registrations(self):
        alice = self.register("alice")
        token = alice["token"]
        seed = b"\x68" * 32
        pub = ed25519.public_key(seed).hex()
        code, first, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=token)
        self.assertEqual(code, 200, first)
        code, again, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=token)
        self.assertEqual(code, 200, again)
        self.assertEqual(first["server_id"], again["server_id"])
        # Up to the cap with distinct keys; the next one is refused cleanly.
        for i in range(15):
            key = bytes([0x70 + i]) * 32
            code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": ed25519.public_key(key).hex()}, token=token)
            self.assertEqual(code, 200, res)
        # While all 16 are fresh (heartbeating), a 17th is refused instead of piling up.
        with self.httpd.store.lock:
            for srv in self.httpd.store.db["servers"].values():
                if srv.get("this_pc"):
                    srv["last_seen"] = svc.now()
        code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": ed25519.public_key(b"\x90" * 32).hex()}, token=token)
        self.assertEqual(code, 409, res)

    def test_bad_heartbeat_numbers_do_not_cause_500(self):
        seed, sid = self.server(0x69)
        raw = json.dumps({"name": "Odd", "port": "nope", "players": 999999, "slots": -4, "listed": True,
                          "min_rank": "x", "build": "bad"}).encode("utf-8")
        headers = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw)
        code, body, _, _ = self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=headers)
        self.assertEqual(code, 200, body)
        server = self.httpd.store.db["servers"][str(sid)]
        self.assertEqual(server["port"], 27240)
        self.assertEqual(server["players"], 1024)
        self.assertEqual(server["slots"], 0)

    def test_service_startup_health_and_graceful_sigterm(self):
        if os.name == "nt":
            self.skipTest("SIGTERM graceful shutdown check is for POSIX hosts")
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        data_dir = tempfile.mkdtemp(dir=self.tmp.name)
        log_file = Path(self.tmp.name) / "run.log"
        script = str(Path(svc.__file__).resolve())
        proc = subprocess.Popen(
            [sys.executable, script, "--host", "127.0.0.1", "--port", str(port), "--data", data_dir,
             "--register-code", "custom-code", "--log-file", str(log_file), "--quiet"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            health = None
            for _ in range(80):
                try:
                    with urllib.request.urlopen("http://127.0.0.1:%d/v1/health" % port, timeout=1) as res:
                        health = json.loads(res.read().decode("utf-8"))
                        break
                except Exception:
                    time.sleep(0.1)
            self.assertIsNotNone(health, "service did not answer /v1/health")
            self.assertTrue(health["ok"])
            proc.send_signal(signal.SIGTERM)
            exit_code = proc.wait(timeout=10)
            self.assertEqual(exit_code, 0)
            log_text = log_file.read_text(encoding="utf-8")
            self.assertIn("service started", log_text)
            self.assertIn("shutdown requested", log_text)
            self.assertIn("service stopped", log_text)
            # The log never printed the register code value.
            self.assertNotIn("custom-code", log_text)
            events = [json.loads(line) for line in log_text.splitlines() if line.strip()]
            self.assertTrue(all("message" in e and "time" in e for e in events))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()

    def test_main_backup_and_restore_cli(self):
        self.register("alice")
        zip_path = Path(self.tmp.name) / "cli-backup.zip"
        self.assertEqual(svc.main(["--data", str(self.httpd.store.dir), "--backup", str(zip_path)]), 0)
        self.assertTrue(zip_path.is_file())
        data2 = Path(self.tmp.name) / "data2"
        self.assertEqual(svc.main(["--data", str(data2), "--restore", str(zip_path)]), 0)
        restored = json.loads((data2 / "frontborne.json").read_text(encoding="utf-8"))
        self.assertEqual(len(restored["accounts"]), 1)
        self.assertTrue((data2 / "signing_key.json").is_file())


if __name__ == "__main__":
    unittest.main()
