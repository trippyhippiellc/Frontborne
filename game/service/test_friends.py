#!/usr/bin/env python3
"""Round 14: friends join codes and reconnect grace (game/service/join_handlers.py).

Run from game/service:  python3 -m unittest test_friends

A host's game makes a short join code for its hosted match; a friend redeems it to learn the
match's address, port, map, mode, state and get a fresh join ticket. Friends-only matches stay
off /v1/servers but are still found by their code. A redeem opens a short reconnect window: the
same account can ask again for a new ticket while the match is still heartbeating. Expired
codes, closed codes, a stale server and a closed reconnect window each give a clear refusal.
"""

import json
import re
import tempfile
import threading
import unittest

import ed25519
import frontborne_service as svc
import join_handlers
from test_service import Client, signed_server_headers


class FriendJoinTests(unittest.TestCase):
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

    def register(self, name):
        code, body, _, _ = self.c.call("POST", "/v1/account/create", {"username": name, "password": "secret1"})
        self.assertEqual(code, 200, body)
        return body

    def heartbeat(self, seed, sid, body):
        raw = json.dumps(body).encode("utf-8")
        headers = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw)
        return self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=headers)

    def hosted(self, host, listed=False):
        seed = b"\x31" * 32
        pub = ed25519.public_key(seed).hex()
        code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=host["token"])
        self.assertEqual(code, 200, res)
        sid = res["server_id"]
        hb = {"name": "Hostuser's match", "port": 27240, "players": 1, "slots": 4, "listed": listed,
              "locked": False, "public_address": "192.168.1.50", "build": 1, "map": "killhouse",
              "mode": "TDM", "state": "waiting", "join_code": ""}
        code, hbres, _, _ = self.heartbeat(seed, sid, hb)
        self.assertEqual(code, 200, hbres)
        return seed, sid, hb

    def make_code(self, host, sid):
        code, res, _, _ = self.c.call("POST", "/v1/joincode", {"server": sid}, token=host["token"])
        self.assertEqual(code, 200, res)
        self.assertRegex(res["code"], r"^[A-Z2-9]{5}$")
        self.assertEqual(res["server"], sid)
        # The code is written into the server's next heartbeat, so the list and the code agree.
        return res["code"]

    def test_friends_only_code_create_redeem_and_listing(self):
        host = self.register("hostuser")
        guest = self.register("guestuser")
        other = self.register("otheruser")
        seed, sid, hb = self.hosted(host, listed=False)
        jc = self.make_code(host, sid)
        # The host's server reports the code and its state in its heartbeat.
        code_hb = dict(hb, join_code=jc, state="waiting")
        self.assertEqual(self.heartbeat(seed, sid, code_hb)[0], 200)
        # Friends-only: not on the public list.
        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=guest["token"])
        self.assertEqual(code, 200)
        self.assertEqual([x for x in lst["servers"] if x["id"] == sid], [])
        # Only the host can make or close a code for the match.
        code, _, _, _ = self.c.call("POST", "/v1/joincode", {"server": sid}, token=guest["token"])
        self.assertEqual(code, 403)
        code, _, _, _ = self.c.call("POST", "/v1/joincode", {"server": sid}, token=None)
        self.assertEqual(code, 401)
        # A wrong or malformed code is refused with a clear message.
        code, res, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": "ZZZZZ"}, token=guest["token"])
        self.assertEqual(code, 404, res)
        code, res, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": "A"}, token=guest["token"])
        self.assertEqual(code, 400, res)
        # The guest redeems the code (lower case and spaces are fine) and gets the match and a ticket.
        code, res, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": " " + jc.lower() + " "}, token=guest["token"])
        self.assertEqual(code, 200, res)
        srv = res["server"]
        self.assertEqual(srv["id"], sid)
        self.assertEqual(srv["address"], "192.168.1.50")
        self.assertEqual(srv["port"], 27240)
        self.assertEqual(srv["map"], "killhouse")
        self.assertEqual(srv["mode"], "TDM")
        self.assertEqual(srv["state"], "waiting")
        self.assertEqual(srv["join_code"], jc)
        self.assertTrue(res["ticket"])
        self.assertGreater(res["reconnect_until"], 0)
        self.assertEqual(res["reconnect_grace"], join_handlers.RECONNECT_GRACE)
        # Reconnect grace: the same account gets a fresh ticket and the same match within the window.
        code, rc, _, _ = self.c.call("POST", "/v1/joincode/reconnect", {"server": sid}, token=guest["token"])
        self.assertEqual(code, 200, rc)
        self.assertTrue(rc["ticket"])
        self.assertNotEqual(rc["ticket"], res["ticket"])
        self.assertGreater(rc["grace_left"], 0)
        self.assertEqual(rc["server"]["id"], sid)
        # Somebody who never redeemed the code has nothing to reconnect to.
        code, res2, _, _ = self.c.call("POST", "/v1/joincode/reconnect", {"server": sid}, token=other["token"])
        self.assertEqual(code, 404, res2)
        # The reconnect window runs out.
        for rec in self.httpd.store.db["reconnects"].values():
            rec["until"] = svc.now() - 5
        code, res2, _, _ = self.c.call("POST", "/v1/joincode/reconnect", {"server": sid}, token=guest["token"])
        self.assertEqual(code, 410, res2)
        self.assertIn("window", res2["error"].lower())
        # The host closes the code: it can no longer be redeemed.
        code, res2, _, _ = self.c.call("POST", "/v1/joincode/close", {"server": sid}, token=guest["token"])
        self.assertEqual(code, 403)
        code, res2, _, _ = self.c.call("POST", "/v1/joincode/close", {"server": sid}, token=host["token"])
        self.assertEqual(code, 200, res2)
        code, res2, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": code_hb["join_code"]}, token=guest["token"])
        self.assertEqual(code, 404, res2)

    def test_listed_match_shows_code_state_and_join_code_headline(self):
        host = self.register("hostuser")
        guest = self.register("guestuser")
        seed, sid, hb = self.hosted(host, listed=True)
        jc = self.make_code(host, sid)
        playing = dict(hb, join_code=jc, state="playing", players=3, listed=True)
        self.assertEqual(self.heartbeat(seed, sid, playing)[0], 200)
        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=guest["token"])
        self.assertEqual(code, 200)
        found = [x for x in lst["servers"] if x["id"] == sid]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["join_code"], jc)
        self.assertEqual(found[0]["state"], "playing")
        self.assertEqual(found[0]["map"], "killhouse")
        self.assertEqual(found[0]["mode"], "TDM")
        self.assertEqual(found[0]["players"], 3)

    def test_code_expiry_and_stale_server(self):
        host = self.register("hostuser")
        guest = self.register("guestuser")
        seed, sid, hb = self.hosted(host, listed=False)
        jc = self.make_code(host, sid)
        # The join code runs out.
        for rec in self.httpd.store.db["joincodes"].values():
            rec["expires"] = svc.now() - 1
        code, res, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": jc}, token=guest["token"])
        self.assertEqual(code, 410, res)
        self.assertIn("run out", res["error"].lower())
        # A fresh code works, but a server that stopped heartbeating cannot be joined or rejoined.
        '''the host asks again for a code'''
        code, res2, _, _ = self.c.call("POST", "/v1/joincode", {"server": sid}, token=host["token"])
        self.assertEqual(code, 200, res2)
        fresh = res2["code"]
        code, first, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": fresh}, token=guest["token"])
        self.assertEqual(code, 200, first)
        for server in self.httpd.store.db["servers"].values():
            if server.get("id") == sid:
                server["last_seen"] = svc.now() - svc.HEARTBEAT_SECONDS - 10
        code, res3, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": fresh}, token=guest["token"])
        self.assertEqual(code, 410, res3)
        self.assertIn("not running", res3["error"].lower())
        code, res4, _, _ = self.c.call("POST", "/v1/joincode/reconnect", {"server": sid}, token=guest["token"])
        self.assertEqual(code, 410, res4)
        self.assertIn("not running", res4["error"].lower())

    def test_making_a_new_code_replaces_the_old_one(self):
        host = self.register("hostuser")
        guest = self.register("guestuser")
        seed, sid, hb = self.hosted(host, listed=False)
        first = self.make_code(host, sid)
        second = self.make_code(host, sid)
        code, res, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": first}, token=guest["token"])
        self.assertEqual(code, 404, res)
        code, res, _, _ = self.c.call("POST", "/v1/joincode/redeem", {"code": second}, token=guest["token"])
        self.assertEqual(code, 200, res)


if __name__ == "__main__":
    unittest.main()
