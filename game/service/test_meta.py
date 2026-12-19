#!/usr/bin/env python3
"""Tests for Frontborne meta game: XP/SP progression, challenges, ranked BR and seasons,
leaderboard pagination, quick play queue. Run: python3 -m unittest test_meta"""

import json
import tempfile
import threading
import unittest

import challenges
import ranked
from test_service import Client, signed_server_headers
import frontborne_service as svc
import progression


class MetaBase(unittest.TestCase):
    dev_bots = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False,
                                      ranked_dev_bots=self.dev_bots)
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

    def server_key(self, seed_byte, name="Test Server"):
        seed = bytes([seed_byte]) * 32
        import ed25519
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        sid = body["server_id"]
        hb = json.dumps({"name": name, "port": 27240, "players": 0, "slots": 16, "listed": True}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", hb)
        self.assertEqual(self.c.call("POST", "/v1/server/heartbeat", raw_body=hb, headers=h)[0], 200)
        return seed, sid

    def report(self, seed, sid, body):
        raw = json.dumps(body).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw)
        code, res, _, _ = self.c.call("POST", "/v1/server/report", raw_body=raw, headers=h)
        self.assertEqual(code, 200, res)
        return res


class ProgressionTests(MetaBase):
    def test_xp_sp_rules_levels_and_persistence(self):
        # Pure level-up rules: the game's own rank table drives levels, SP bonus and crates.
        acc = {"xp": 0, "sp": 0, "crates": 0}
        g = progression.grant_xp(acc, 3500)
        self.assertEqual(g["levels_gained"], 1)
        self.assertEqual(g["sp_bonus"], 100)
        self.assertEqual(acc["sp"], 100)
        self.assertEqual(acc["crates"], 0)
        self.assertEqual(progression.xp_level(acc["xp"]), 1)
        # Reaching level 5 (xp 6078) pays one crate.
        acc2 = {"xp": 6077, "sp": 0, "crates": 0}
        g2 = progression.grant_xp(acc2, 1)
        self.assertEqual(g2["levels_gained"], 1)
        self.assertEqual(acc2["crates"], 1)
        self.assertEqual(progression.xp_level(6077), 4)
        self.assertEqual(progression.xp_level(6078), 5)
        self.assertEqual(progression.XP_RANK_SHORT[progression.xp_level(6078)], "SSG1")

        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        aid, bid = alice["me"]["id"], bob["me"]["id"]
        seed, sid = self.server_key(0x41)
        # Won match: base 100 + 7 kills*25 + 2 assists*15 + 1 objective*40 + 2 headshots*5 + win 150 = 505 XP
        res = self.report(seed, sid, {
            "match_id": 5001, "mode": 1, "seconds": 300, "winner": 0,
            "players": [
                {"account": aid, "team": 0, "won": True, "kills": 7, "deaths": 2, "headshots": 2, "assists": 2,
                 "missions": 1, "shots": 30, "hits": 12, "class_kills": [5, 2, 0, 0, 0, 0, 0, 0]},
                {"account": bid, "team": 1, "won": False, "kills": 1, "deaths": 7, "headshots": 0},
            ],
        })
        rew = {r["account"]: r for r in res["rewards"]}
        self.assertEqual(rew[aid]["xp"], 505)
        self.assertEqual(rew[aid]["sp"], 50)     # 505 // 10, no level up yet
        self.assertEqual(rew[aid]["levels_gained"], 0)
        # Loss: 100 + 1*25 = 125 XP, 12 SP.
        self.assertEqual(rew[bid]["xp"], 125)
        self.assertEqual(rew[bid]["sp"], 12)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["xp"], 505)
        self.assertEqual(me["sp"], 50)
        self.assertEqual(me["level"], 0)
        self.assertEqual(me["rank"], "PVT")
        self.assertEqual(me["stats"]["assists"], 2)
        # A second big match levels Alice up (505 + 3300 = 3805 > 3499): +1 level, +100 SP bonus.
        res = self.report(seed, sid, {
            "match_id": 5002, "mode": 1, "seconds": 300, "winner": 0,
            "players": [{"account": aid, "team": 0, "won": True, "kills": 100, "deaths": 5, "headshots": 10,
                         "assists": 20, "missions": 5}],
        })
        rew = res["rewards"][0]
        self.assertEqual(rew["xp"], 100 + 100 * 25 + 20 * 15 + 5 * 40 + 10 * 5 + 150)
        self.assertEqual(rew["levels_gained"], 1)
        self.assertTrue(rew["level_up"])
        self.assertEqual(rew["sp_bonus"], 100)
        self.assertEqual(rew["sp"], 330 + 100)   # 3300 // 10 + level bonus
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["level"], 1)
        self.assertEqual(me["rank"], "PV2")
        self.assertEqual(me["sp"], 50 + 430)
        # A forfeit still counts a match but pays only the small forfeit XP.
        res = self.report(seed, sid, {
            "match_id": 5003, "mode": 1, "seconds": 100, "winner": 1,
            "players": [{"account": aid, "team": 0, "forfeit": True}],
        })
        self.assertEqual(res["rewards"][0]["xp"], progression.XP_FORFEIT)
        self.assertEqual(res["rewards"][0]["sp"], progression.XP_FORFEIT // progression.SP_PER_XP)
        before = self.c.call("GET", "/v1/me", token=at)[1]
        # Restart: XP, SP, level and stats come back from frontborne.json.
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)
        after = self.c.call("GET", "/v1/me", token=at)[1]
        self.assertEqual(after["xp"], before["xp"])
        self.assertEqual(after["sp"], before["sp"])
        self.assertEqual(after["level"], before["level"])
        self.assertEqual(after["stats"]["assists"], before["stats"]["assists"])


class ChallengeRuleTests(unittest.TestCase):
    def test_rotation_no_duplicates_and_day_change(self):
        day1 = 1790553600  # 2026-09-28 UTC
        day2 = day1 + 86400
        per1, ids1 = challenges.rotation("daily", day1)
        self.assertEqual(len(ids1), challenges.DAILY_COUNT)
        self.assertEqual(len(set(ids1)), len(ids1))
        self.assertTrue(all(i.startswith("d_") for i in ids1))
        self.assertEqual(challenges.rotation("daily", day1), (per1, ids1))   # deterministic
        self.assertEqual(per1, challenges.period("daily", day1))
        seen = set()
        for k in range(14):
            _, ids = challenges.rotation("daily", day1 + k * 86400)
            self.assertEqual(len(set(ids)), len(ids))
            seen.add(tuple(ids))
        self.assertGreater(len(seen), 1)   # the rotation does change from day to day
        wper, wids = challenges.rotation("weekly", day1)
        self.assertEqual(len(wids), challenges.WEEKLY_COUNT)
        self.assertEqual(len(set(wids)), len(wids))
        self.assertTrue(all(i.startswith("w_") for i in wids))
        self.assertRegex(wper, r"^\d{4}-W\d{2}$")
        # Different weeks pick from the weekly pool without duplicates.
        self.assertNotEqual(wper, challenges.rotation("weekly", day1 + 7 * 86400)[0])


class ChallengeServiceTests(MetaBase):
    def test_progress_claim_rotation_and_restart(self):
        alice = self.register("alice")
        at = alice["token"]
        aid = alice["me"]["id"]
        seed, sid = self.server_key(0x42)
        code, ch, _, _ = self.c.call("GET", "/v1/challenges", token=at)
        self.assertEqual(code, 200, ch)
        self.assertEqual(len(ch["daily"]), 3)
        self.assertEqual(len(ch["weekly"]), 3)
        self.assertNotIn(ch["daily"][0]["id"], [c["id"] for c in ch["daily"][1:]])
        # Claiming an incomplete challenge is refused.
        cid = ch["daily"][0]["id"]
        code, body, _, _ = self.c.call("POST", "/v1/challenges/claim", {"id": cid}, token=at)
        self.assertEqual(code, 409, body)
        # One big BR win with big stats moves the needle on every metric.
        res = self.report(seed, sid, {
            "match_id": 7001, "mode": 13, "seconds": 900, "winner": 0,
            "players": [{"account": aid, "won": True, "place": 1, "kills": 120, "headshots": 30, "assists": 25,
                         "missions": 12, "class_kills": [120, 0, 0, 0, 0, 0, 0, 0]}],
        })
        rew = res["rewards"][0]
        self.assertEqual(rew["place"], 1)
        # BR win pays base+placement bonus: 100 + 2500(cap 100 kills) + 375 + 480 + 150 + 150 + 300
        self.assertEqual(rew["xp"], 100 + 100 * 25 + 25 * 15 + 12 * 40 + 30 * 5 + 150 + 300)
        # More big BR wins complete every active challenge in today's and this week's
        # rotation (any rotation: 15 matches covers win 8, play 15, 100 kills, 5 BR,
        # top 10 x3, 25 headshots, 20 assists, 10 objectives, 80 rifle kills).
        for i in range(14):
            self.report(seed, sid, {
                "match_id": 7002 + i, "mode": 13, "seconds": 900, "winner": 0,
                "players": [{"account": aid, "won": True, "place": 1, "kills": 120, "headshots": 30,
                             "assists": 25, "missions": 12, "class_kills": [120, 120, 30, 0, 0, 0, 0, 0]}],
            })
        # Ranked-match challenges only count ranked reports.
        deltas = challenges.metric_deltas({"kills": 1}, {"mode": 1}, True, None, ranked_mode="tdm")
        self.assertEqual(deltas["ranked_matches"], 1)
        code, ch, _, _ = self.c.call("GET", "/v1/challenges", token=at)
        daily = {c["id"]: c for c in ch["daily"]}
        weekly = {c["id"]: c for c in ch["weekly"]}
        active = dict(daily)
        active.update(weekly)
        claimable = {k: c for k, c in active.items() if c["metric"] != "ranked_matches"}
        self.assertTrue(claimable)
        self.assertTrue(all(c["complete"] for c in claimable.values()), active)
        self.assertEqual(len(claimable) + sum(1 for c in active.values() if c["metric"] == "ranked_matches"), 6)
        # rewards endpoint exposes the same real quests.
        code, rew_payload, _, _ = self.c.call("GET", "/v1/rewards", token=at)
        self.assertEqual(len(rew_payload["quests"]), 6)
        self.assertTrue(any(q["complete"] for q in rew_payload["quests"]))
        code, me_before, _, _ = self.c.call("GET", "/v1/me", token=at)
        coins_before, xp_before = me_before["coins"], me_before["xp"]
        claimed_any = None
        for c in list(claimable.values()):
            code, body, _, _ = self.c.call("POST", "/v1/challenges/claim", {"id": c["id"]}, token=at)
            self.assertEqual(code, 200, body)
            self.assertTrue(body["ok"])
            self.assertEqual(body["reward"]["coins"], c["reward"]["coins"])
            claimed_any = c["id"]
            # A second claim of the same challenge is refused.
            code, again, _, _ = self.c.call("POST", "/v1/challenges/claim", {"id": c["id"]}, token=at)
            self.assertEqual(code, 409, again)
        code, me_after, _, _ = self.c.call("GET", "/v1/me", token=at)
        total_coins = sum(c["reward"]["coins"] for c in claimable.values())
        total_xp = sum(c["reward"]["xp"] for c in claimable.values())
        self.assertEqual(me_after["coins"], coins_before + total_coins)
        self.assertEqual(me_after["xp"], min(me_after["xp"], xp_before + total_xp))
        self.assertGreaterEqual(me_after["xp"], xp_before + total_xp if me_after["xp"] < progression.XP_RANK_MAX[-1] else 0)
        # A challenge id that is not in the active rotation is refused.
        code, body, _, _ = self.c.call("POST", "/v1/challenges/claim", {"id": "not_a_challenge"}, token=at)
        self.assertEqual(code, 400, body)
        # Restart: progress and claimed state survive.
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)
        code, ch2, _, _ = self.c.call("GET", "/v1/challenges", token=at)
        after = {c["id"]: c for c in ch2["daily"] + ch2["weekly"]}
        self.assertTrue(after[claimed_any]["claimed"])
        self.assertEqual(after[claimed_any]["progress"], after[claimed_any]["target"])

    def test_skirmish_metrics_do_not_count_br(self):
        alice = self.register("alice")
        at = alice["token"]
        seed, sid = self.server_key(0x43)
        # A ranked TDM match with a rifle kill count from class_kills[0].
        self.report(seed, sid, {
            "match_id": 7101, "mode": 1, "seconds": 300, "winner": 0,
            "players": [{"account": alice["me"]["id"], "won": True, "kills": 4, "headshots": 1,
                         "class_kills": [4, 0, 0, 0, 0, 0, 0, 0]}],
        })
        code, ch, _, _ = self.c.call("GET", "/v1/challenges", token=at)
        by_metric = {c["metric"]: c for c in ch["daily"] + ch["weekly"]}
        if "rifle_kills" in by_metric:
            self.assertEqual(by_metric["rifle_kills"]["progress"], 4)
        if "br_matches" in by_metric:
            self.assertEqual(by_metric["br_matches"]["progress"], 0)
        if "kills" in by_metric:
            self.assertEqual(by_metric["kills"]["progress"], 4)
        if "matches" in by_metric:
            self.assertEqual(by_metric["matches"]["progress"], 1)


class RankedMetaTests(MetaBase):
    def test_seasons_and_placement_maths(self):
        anchor = 1790553600
        # 2026-09-28 is in season 4 (four 90-day blocks from 1 Jan 2026).
        s1 = ranked.season_info(anchor)
        self.assertEqual(s1["season"], 4)
        self.assertEqual(s1["name"], "Season 4")
        self.assertGreater(s1["days_left"], 0)
        self.assertEqual(ranked.season_info(anchor + 100 * 86400)["season"], 5)
        self.assertEqual(ranked.season_of(anchor - 300 * 86400), 1)
        self.assertGreater(ranked.placement_delta(1000, 1, 16), 0)
        self.assertLess(ranked.placement_delta(1000, 16, 16), 0)
        self.assertGreater(ranked.placement_delta(1000, 3, 16), ranked.placement_delta(1000, 12, 16))
        self.assertEqual(ranked.placement_score(1, 16), 1.0)
        self.assertEqual(ranked.placement_score(16, 16), 0.0)

    def test_ranked_sd_queue_and_br_placement_report(self):
        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        aid, bid = alice["me"]["id"], bob["me"]["id"]
        seed, sid = self.server_key(0x44)
        # Queue field validation.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "mode": "nope"}, token=at)
        self.assertEqual(code, 400, body)
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "team_size": 9}, token=at)
        self.assertEqual(code, 400, body)
        # S&D ranked: pairs two humans with the mode carried into the match.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "mode": "sd", "team_size": 1, "view": 0}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        self.assertEqual(body["mode"], "sd")
        # A different mode does not pair with the waiting S&D player.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "mode": "br"}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        self.assertEqual(body["mode"], "br")
        # Bob cancels; Alice stays waiting; Bob rejoins S&D and they match.
        self.c.call("POST", "/v1/ranked/queue", {"op": "cancel"}, token=bt)
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "mode": "sd"}, token=bt)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["mode"], "sd")
        self.assertEqual(m["max_players"], 2)
        sd_id = m["id"]
        res = self.report(seed, sid, {
            "ranked_match": sd_id, "winner": 0, "mode": 0,
            "players": [{"account": aid, "team": 0}, {"account": bid, "team": 1}],
        })
        self.assertTrue(res["ranked"])
        code, prof, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        prof = prof["profile"]
        self.assertGreater(prof["rating"], 1000)
        self.assertGreaterEqual(prof["season"], 1)
        self.assertIn("season_name", prof)
        self.assertTrue(prof["history"][0]["mode"] == "sd")
        code, bp, _, _ = self.c.call("GET", "/v1/ranked/profile", token=bt)
        self.assertLess(bp["profile"]["rating"], 1000)

        # BR ranked: two humans queue mode br on the server, a lobby of 16 opens with 14 bots.
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "mode": "br"}, token=at)
        self.assertEqual(body["state"], "searching")
        self.assertEqual(body["message"], "Waiting for ranked Battle Royale players. Bots fill the lobby when the match starts.")
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "join", "server_id": sid, "mode": "br"}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        bm = body["match"]
        self.assertEqual(bm["mode"], "br")
        self.assertEqual(bm["max_players"], 16)
        self.assertEqual(bm["bots"], 14)
        self.assertEqual(len(bm["players"]), 2)
        self.assertEqual(bm["room_title"], "Ranked BR #%d" % bm["id"])
        code, body, _, _ = self.c.call("POST", "/v1/ranked/queue", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "matched")
        self.assertEqual(body["match"]["id"], bm["id"])
        br_id = bm["id"]
        code, before_a, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        code, before_b, _, _ = self.c.call("GET", "/v1/ranked/profile", token=bt)
        ra, rb = before_a["profile"]["rating"], before_b["profile"]["rating"]
        # Placement report: Alice wins (1st), Bob finishes last (16th).
        res = self.report(seed, sid, {
            "ranked_match": br_id, "mode": 13, "seconds": 600,
            "players": [
                {"account": aid, "place": 1, "kills": 9, "won": True},
                {"account": bid, "place": 16, "kills": 1, "won": False},
            ],
        })
        self.assertEqual(res["mode"], "br")
        code, after_a, _, _ = self.c.call("GET", "/v1/ranked/profile", token=at)
        code, after_b, _, _ = self.c.call("GET", "/v1/ranked/profile", token=bt)
        pa, pb = after_a["profile"], after_b["profile"]
        self.assertGreater(pa["rating"], ra)
        self.assertLess(pb["rating"], rb)
        self.assertEqual(pa["history"][0]["mode"], "br")
        self.assertEqual(pa["history"][0]["place"], 1)
        self.assertEqual(pa["history"][0]["total"], 16)
        self.assertEqual(pa["history"][0]["result"], "win")
        self.assertEqual(pb["history"][0]["place"], 16)
        self.assertEqual(pb["history"][0]["result"], "loss")
        # XP for the BR win includes the placement bonus.
        rew = {r["account"]: r for r in res["rewards"]}
        self.assertGreater(rew[aid]["xp"], 300)
        self.assertEqual(rew[aid]["place"], 1)
        # A second report for the same ranked match is refused.
        raw = json.dumps({"ranked_match": br_id, "mode": 13,
                          "players": [{"account": aid, "place": 1}, {"account": bid, "place": 16}]}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/report", raw)
        code, _, _, _ = self.c.call("POST", "/v1/server/report", raw_body=raw, headers=h)
        self.assertEqual(code, 409)

    def test_leaderboard_pagination(self):
        rows = []
        for i in range(7):
            acc = self.register("pilot%d" % i)
            rows.append((acc, 1000 + (7 - i) * 40))
        with self.httpd.store.lock:
            db = self.httpd.store.db
            for acc, rating in rows:
                db["ranked_records"][str(acc["me"]["id"])] = {
                    "rating": rating, "best": rating, "wins": i + 1 if False else 1, "losses": 0, "draws": 0,
                    "matches": 1, "history": [], "season": ranked.season_of(),
                }
            self.httpd.store.save()
        token = rows[0][0]["token"]
        code, p1, _, _ = self.c.call("GET", "/v1/ranked/leaderboard?page=1&per_page=3", token=token)
        self.assertEqual(code, 200, p1)
        self.assertEqual(p1["page"], 1)
        self.assertEqual(p1["per_page"], 3)
        self.assertEqual(p1["pages"], 3)
        self.assertEqual(p1["total"], 7)
        self.assertEqual(p1["season"], ranked.season_of())
        self.assertEqual(len(p1["leaderboard"]), 3)
        self.assertEqual([r["rank"] for r in p1["leaderboard"]], [1, 2, 3])
        self.assertEqual(p1["leaderboard"][0]["name"], "pilot0")
        code, p2, _, _ = self.c.call("GET", "/v1/ranked/leaderboard?page=2&limit=3", token=token)
        self.assertEqual([r["rank"] for r in p2["leaderboard"]], [4, 5, 6])
        code, p3, _, _ = self.c.call("GET", "/v1/ranked/leaderboard?page=9&per_page=3", token=token)
        self.assertEqual(p3["page"], 3)   # clamped to the last page
        self.assertEqual(len(p3["leaderboard"]), 1)
        self.assertEqual(p3["leaderboard"][0]["rank"], 7)
        # Without query parameters the first page is returned (old clients keep working).
        code, default, _, _ = self.c.call("GET", "/v1/ranked/leaderboard", token=token)
        self.assertEqual(default["page"], 1)
        self.assertEqual(len(default["leaderboard"]), 7)
        self.assertEqual(default["leaderboard"][0]["rank"], 1)


class QuickQueueTests(MetaBase):
    def test_quick_queue_fields_bot_fill_and_pairing(self):
        alice = self.register("alice")
        bob = self.register("bob")
        at, bt = alice["token"], bob["token"]
        # Joined alone: no wait, bots fill the open seats at once.
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 2, "view": 1, "ranked": False}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["mode"], "tdm")
        self.assertEqual(m["team_size"], 2)
        self.assertEqual(m["view"], 1)
        self.assertFalse(m["ranked"])
        self.assertTrue(m["bot_fill"])
        self.assertEqual(m["max_players"], 6)
        self.assertEqual(m["bots"], 5)
        # Ranked is not part of Quick Play: refused honestly.
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 0, "ranked": True}, token=at)
        self.assertEqual(code, 409, body)
        self.assertIn("Ranked", body["error"])
        # Invalid fields are rejected.
        for bad in ({"mode": "chess"}, {"team_size": 9}, {"view": 5}):
            payload = {"op": "join", "mode": "ffa", "team_size": 1, "view": 0}
            payload.update(bad)
            code, body, _, _ = self.c.call("POST", "/v1/queue/quick", payload, token=at)
            self.assertEqual(code, 400, body)
        # Bot fill off: wait honestly, and only pair with the same options.
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 0, "bot_fill": False}, token=at)
        self.assertEqual(body["state"], "searching")
        self.assertIn("Waiting", body["message"])
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 1, "bot_fill": False}, token=bt)
        self.assertEqual(body["state"], "searching")   # different view does not pair
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "searching")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick", {"op": "cancel"}, token=bt)
        self.assertEqual(body["state"], "idle")
        # Same options now pair: two humans, bots fill the rest of a 2v2 (4 seats).
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "tdm", "team_size": 1, "view": 0, "bot_fill": False}, token=bt)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(len(m["players"]), 2)
        self.assertEqual(m["max_players"], 4)
        self.assertEqual(m["bots"], 2)
        self.assertFalse(m["bot_fill"])
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick", {"op": "status"}, token=at)
        self.assertEqual(body["state"], "matched")
        self.assertEqual(body["match"]["id"], m["id"])


if __name__ == "__main__":
    unittest.main()
