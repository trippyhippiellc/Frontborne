#!/usr/bin/env python3
"""Quick Play tests for the Domination mode: its name, teams only, team seat fill.
Run from the service folder: python3 -m unittest test_domination"""

import unittest

from test_meta import MetaBase


class DominationQuickQueueTests(MetaBase):
    def test_domination_needs_teams_and_fills_two_sides(self):
        token = self.register("carol")["token"]
        # Solo is refused: Domination is a team mode (team size 2 to 5).
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "dom", "team_size": 1, "view": 0}, token=token)
        self.assertEqual(code, 400, body)
        self.assertIn("team", body["error"].lower())
        # Team size 2 joins at once: 6 seats (two teams of 3), bots fill the 5 open seats, player on team 0.
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "dom", "team_size": 2, "view": 0}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["mode"], "dom")
        self.assertEqual(m["mode_name"], "Domination")
        self.assertEqual(m["team_size"], 2)
        self.assertEqual(m["max_players"], 6)
        self.assertEqual(m["bots"], 5)
        self.assertTrue(m["bot_fill"])
        self.assertEqual([p["team"] for p in m["players"]], [0])
        # Two humans pair in the same queue: one on each side, the rest bots.
        at = self.register("erin")["token"]
        bt = self.register("dave")["token"]
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "dom", "team_size": 5, "view": 0, "bot_fill": False}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "dom", "team_size": 5, "view": 0}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["max_players"], 12)
        self.assertEqual(len(m["players"]), 2)
        self.assertEqual(m["bots"], 10)
        self.assertEqual([p["team"] for p in m["players"]], [0, 1])


if __name__ == "__main__":
    unittest.main()
