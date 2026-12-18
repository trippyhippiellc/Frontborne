#!/usr/bin/env python3
"""Round 12: hosted matches on the Frontborne service. Run: python3 -m unittest test_hosting

A player hosts from the game: the game registers the hosted server's key with the service
(POST /v1/thispc, the same route This PC uses) and starts FrontborneServer.exe with that id
and key. The server's own signed heartbeat (POST /v1/server/heartbeat, listed = true) puts
the match in every player's server list with its name, address, port, players and slots.
When the host stops, a last heartbeat signed with the same key (listed = false) unlists it
at once; the heartbeat timeout is the fallback. This test speaks the same requests as the
game and the hosted server, with no C++ build needed.
"""

import json
import tempfile
import threading
import unittest

import ed25519
import frontborne_service as svc
from test_service import Client, signed_server_headers


class HostedMatchTests(unittest.TestCase):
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

    def heartbeat(self, seed, sid, body):
        raw = json.dumps(body).encode("utf-8")
        headers = signed_server_headers(seed, sid, "POST", "/v1/server/heartbeat", raw)
        return self.c.call("POST", "/v1/server/heartbeat", raw_body=raw, headers=headers)

    def test_hosted_match_registration_listing_join_and_unlist(self):
        a = self.register("hostuser")
        b = self.register("guestuser")
        seed = b"\x11" * 32
        pub = ed25519.public_key(seed).hex()

        # 1. The host's game registers the hosted server's key; the service gives it an id.
        code, _, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": "zz"}, token=a["token"])
        self.assertEqual(code, 400)
        code, _, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=None)
        self.assertEqual(code, 401)
        code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=a["token"])
        self.assertEqual(code, 200, res)
        sid = res["server_id"]

        # 2. Registered but not yet heartbeating: not listed.
        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=a["token"])
        self.assertEqual(code, 200)
        self.assertEqual([x for x in lst["servers"] if x["id"] == sid], [])

        # 3. The hosted server heartbeats: the match is listed for players on the same service.
        hb = {"name": "Hostuser's match", "port": 27240, "players": 1, "slots": 8, "listed": True,
              "locked": False, "public_address": "192.168.1.50", "build": 1, "map": "killhouse", "mode": "TDM"}
        code, hbres, _, _ = self.heartbeat(seed, sid, hb)
        self.assertEqual(code, 200, hbres)
        self.assertTrue(hbres["listed"])
        self.assertEqual(hbres["address"], "192.168.1.50")

        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=b["token"])
        self.assertEqual(code, 200)
        found = [x for x in lst["servers"] if x["id"] == sid]
        self.assertEqual(len(found), 1)
        entry = found[0]
        self.assertEqual(entry["name"], "Hostuser's match")
        self.assertEqual(entry["address"], "192.168.1.50")
        self.assertEqual(entry["port"], 27240)
        self.assertEqual(entry["players"], 1)
        self.assertEqual(entry["slots"], 8)

        # 4. The other player gets a join ticket for the match (the server checks it on join).
        code, tk, _, _ = self.c.call("POST", "/v1/ticket", {"server": sid}, token=b["token"])
        self.assertEqual(code, 200, tk)
        self.assertTrue(tk["ticket"])

        # 5. The host stops: the game's last signed heartbeat (listed = false) unlists it at once.
        code, res, _, _ = self.heartbeat(seed, sid, dict(hb, players=0, listed=False))
        self.assertEqual(code, 200, res)
        self.assertFalse(res["listed"])
        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=b["token"])
        self.assertEqual([x for x in lst["servers"] if x["id"] == sid], [])

        # 6. Fallback: a host that crashes stops heartbeating, and the timeout drops the match.
        code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": pub}, token=a["token"])
        self.assertEqual(code, 200, res)
        sid2 = res["server_id"]
        code, _, _, _ = self.heartbeat(seed, sid2, hb)
        self.assertEqual(code, 200)
        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=b["token"])
        self.assertEqual(len([x for x in lst["servers"] if x["id"] == sid2]), 1)
        for server in self.httpd.store.db["servers"].values():
            if server.get("id") == sid2:
                server["last_seen"] = svc.now() - svc.HEARTBEAT_SECONDS - 5
        code, lst, _, _ = self.c.call("GET", "/v1/servers", token=b["token"])
        self.assertEqual([x for x in lst["servers"] if x["id"] == sid2], [])

        # 7. A heartbeat signed with another key cannot list someone else's server.
        other = b"\x22" * 32
        code, res, _, _ = self.c.call("POST", "/v1/thispc", {"pubkey": ed25519.public_key(other).hex()}, token=a["token"])
        sid3 = res["server_id"]
        code, _, _, _ = self.heartbeat(seed, sid3, hb)
        self.assertEqual(code, 403)


if __name__ == "__main__":
    unittest.main()
