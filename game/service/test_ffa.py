#!/usr/bin/env python3
"""Quick Play tests for the Free-for-All mode: its name, solo only, 8-seat fill.
Run from the service folder: python3 -m unittest test_ffa"""

import unittest

from test_meta import MetaBase


class FfaQuickQueueTests(MetaBase):
    def test_ffa_is_solo_only_and_fills_eight_seats(self):
        token = self.register("carol")["token"]
        # A party of two or more is refused: Free-for-All is solo only.
        for size in (2, 3, 5):
            code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                           {"op": "join", "mode": "ffa", "team_size": size, "view": 0}, token=token)
            self.assertEqual(code, 400, body)
            self.assertIn("solo", body["error"].lower())
        # Solo joins at once: bots fill the open seats up to 8, the player on team 0 (no teams).
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "ffa", "team_size": 1, "view": 0}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["mode"], "ffa")
        self.assertEqual(m["mode_name"], "Free-for-All")
        self.assertEqual(m["team_size"], 1)
        self.assertEqual(m["max_players"], 8)
        self.assertEqual(m["bots"], 7)
        self.assertTrue(m["bot_fill"])
        self.assertEqual([p["team"] for p in m["players"]], [0])
        # Two solo humans pair in the same queue: both on team 0, the rest bots.
        at = self.register("erin")["token"]
        bt = self.register("dave")["token"]
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "ffa", "team_size": 1, "view": 0, "bot_fill": False}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "ffa", "team_size": 1, "view": 0}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(len(m["players"]), 2)
        self.assertEqual(m["bots"], 6)
        self.assertEqual({p["team"] for p in m["players"]}, {0})


if __name__ == "__main__":
    unittest.main()
