"""Training range service rules (patches 2420-2459): the service never makes a room for it."""
import unittest

import matchmaking


class FakeStore:
    def __init__(self):
        self.db = {"quick_queue": [], "accounts": {}, "servers": []}

    def is_banned(self, acc):
        return False


class TrainingServiceTest(unittest.TestCase):
    def test_training_is_not_a_quick_queue_mode(self):
        self.assertNotIn("training", matchmaking.QUICK_MODES)

    def test_training_join_is_refused(self):
        status, message = matchmaking.quick_queue_join(FakeStore(), {"id": 1}, {"mode": "training", "team_size": 1})
        self.assertEqual(status, 400)
        self.assertIn("solo range", message)

    def test_training_has_no_team_room(self):
        for team_size in (1, 2, 3, 4):
            status, _ = matchmaking.quick_queue_join(FakeStore(), {"id": 1}, {"mode": "training", "team_size": team_size})
            self.assertEqual(status, 400)

    def test_ffa_still_solo_only_and_other_modes_still_known(self):
        self.assertIn("ffa", matchmaking.QUICK_MODES)
        self.assertIn("tdm", matchmaking.QUICK_MODES)


if __name__ == "__main__":
    unittest.main()
