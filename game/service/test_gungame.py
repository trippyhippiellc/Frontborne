#!/usr/bin/env python3
"""Quick Play tests for Gun Game: its name, solo only, 12-seat fill.
Run from the service folder: python3 -m unittest test_gungame"""

import unittest

from test_meta import MetaBase


class GunGameQuickQueueTests(MetaBase):
    def test_gun_game_is_solo_only_and_fills_twelve_seats(self):
        token = self.register("gg_carol")["token"]
        # A party of two or more is refused: Gun Game is solo only.
        for size in (2, 3, 5):
            code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                           {"op": "join", "mode": "gg", "team_size": size, "view": 0}, token=token)
            self.assertEqual(code, 400, body)
            self.assertIn("solo", body["error"].lower())
        # Solo joins at once: bots fill the open seats up to 12, the player on team 0 (no teams).
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "gg", "team_size": 1, "view": 0}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(m["mode"], "gg")
        self.assertEqual(m["mode_name"], "Gun Game")
        self.assertEqual(m["team_size"], 1)
        self.assertEqual(m["max_players"], 12)
        self.assertEqual(m["bots"], 11)
        self.assertTrue(m["bot_fill"])
        self.assertEqual([p["team"] for p in m["players"]], [0])
        # Two solo humans pair in the same queue: both on team 0, the rest bots.
        at = self.register("gg_erin")["token"]
        bt = self.register("gg_dave")["token"]
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "gg", "team_size": 1, "view": 0, "bot_fill": False}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "searching")
        code, body, _, _ = self.c.call("POST", "/v1/queue/quick",
                                       {"op": "join", "mode": "gg", "team_size": 1, "view": 0}, token=bt)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["state"], "matched")
        m = body["match"]
        self.assertEqual(len(m["players"]), 2)
        self.assertEqual(m["bots"], 10)
        self.assertEqual({p["team"] for p in m["players"]}, {0})


if __name__ == "__main__":
    unittest.main()
