#!/usr/bin/env python3
"""Quick Play tests for Kill Confirmed: its name, team-mode team size rules and 2v2 fill.
Run from the service folder: python3 -m unittest test_killconfirmed"""

import unittest

from test_meta import MetaBase


class KillConfirmedQuickQueueTests(MetaBase):
    def test_kill_confirmed_is_a_team_mode(self):
        token = self.register("kc_carol")["token"]
        # Solo is refused: Kill Confirmed is teams only in Quick Play.
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "kc", "team_size": 1, "view": 0}, token=token)
        self.assertEqual(code, 400, body)
        self.assertIn("team mode", body["error"].lower())
        # Team size 2 joins at once: bots fill the open seats up to 6 (2v2 plus two bots a side).
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "kc", "team_size": 2, "view": 0}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["mode"], "kc")
        self.assertEqual(m["mode_name"], "Kill Confirmed")
        self.assertEqual(m["team_size"], 2)
        self.assertEqual(m["max_players"], 6)
        self.assertEqual(m["bots"], 5)
        self.assertTrue(m["bot_fill"])
        self.assertEqual([p["team"] for p in m["players"]], [0])

    def test_kill_confirmed_pairs_two_humans_on_opposite_sides(self):
        at = self.register("kc_erin")["token"]
        bt = self.register("kc_dave")["token"]
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "kc", "team_size": 2, "view": 0, "bot_fill": False}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "kc", "team_size": 2, "view": 0}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(len(m["players"]), 2)
        self.assertEqual(m["bots"], 4)
        self.assertEqual([p["team"] for p in m["players"]], [0, 1])


if __name__ == "__main__":
    unittest.main()
