#!/usr/bin/env python3
"""Frontborne online service: Armory purchase -> owned -> equip -> server profile test.

Run: python3 -m unittest test_armory
The new Armory test lives in its own file (split out of test_service.py to keep each
upload small); it uses the same Client helper and service setup.
"""

import base64
import hashlib
import json
import secrets
import tempfile
import threading
import unittest

import ed25519
import frontborne_service as svc
from test_service import Client

def signed_server_headers(seed, server_id, method, path, raw_body, at=None, nonce=None):
    t = str(int(at if at is not None else svc.now()))
    nonce = nonce or secrets.token_hex(8)
    sha = hashlib.sha256(raw_body).hexdigest()
    message = "\n".join([method, path, t, nonce, sha]).encode("utf-8")
    sig = ed25519.sign(message, seed)
    return {
        "X-TVAS-Server": str(server_id),
        "X-TVAS-Time": t,
        "X-TVAS-Nonce": nonce,
        "X-TVAS-Sig": base64.b64encode(sig).decode("ascii"),
    }



class ArmoryTests(unittest.TestCase):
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

    def test_shop_purchase_inventory_equip_and_server_profile(self):
        a = self.register("alice")
        at = a["token"]
        aid = a["me"]["id"]
        # Fund the account (as match rewards would).
        with self.httpd.store.lock:
            self.httpd.store.db["accounts"][str(aid)]["coins"] = 2000
            self.httpd.store.save()
        # Starter kit is owned from the start; other weapons are for sale.
        code, shop, _, _ = self.c.call("GET", "/v1/shop", token=at)
        self.assertEqual(code, 200, shop)
        by_code = {i["code"]: i for i in shop["items"]}
        self.assertTrue(by_code["A006"]["owned"])
        self.assertEqual(by_code["A013"]["kind"], "weapon")
        self.assertFalse(by_code["A013"]["owned"])
        self.assertIn("F1", by_code)
        self.assertEqual(by_code["F1"]["kind"], "force")
        part = next(i for i in shop["items"] if i["code"] == "B3892")
        self.assertEqual((part["kind"], part["force"]), ("item", 5))
        # Buy a gun: coins go down, ownership is recorded, a repeat buy is refused.
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=at)
        self.assertEqual(code, 200, body)
        self.assertIn("A013", body["me"]["owned"])
        self.assertEqual(body["me"]["coins"], 2000 - by_code["A013"]["price"])
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=at)
        self.assertEqual(code, 409, body)
        # An account with no coins cannot buy.
        b = self.register("bob")
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "A013"}, token=b["token"])
        self.assertEqual(code, 402, body)
        # Equip the bought gun in the primary slot; the /v1/me, /v1/loadout and /v1/shop views agree.
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A013", "A002", "K001", "A010", "", ""]}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["loadout"][0], "A013")
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(me["loadout"][0], "A013")
        self.assertIn("A013", me["owned"])
        code, shop, _, _ = self.c.call("GET", "/v1/shop", token=at)
        self.assertTrue(next(i for i in shop["items"] if i["code"] == "A013")["owned"])
        # The signed game server reads the same profile: it carries the bought gun and the loadout.
        seed = b"\x31" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        sid = body["server_id"]
        raw = json.dumps({"account": aid}).encode("utf-8")
        h = signed_server_headers(seed, sid, "POST", "/v1/server/profile", raw)
        code, prof, _, _ = self.c.call("POST", "/v1/server/profile", raw_body=raw, headers=h)
        self.assertEqual(code, 200, prof)
        self.assertEqual(prof["record"]["loadout"][0], "A013")
        self.assertIn("A013", prof["record"]["weapons"])
        self.assertIn("A013", prof["loadout"])
        # Buy a force and a part for that force, equip them; the record carries force + part id.
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "F5"}, token=at)
        self.assertEqual(code, 200, body)
        self.assertIn(5, body["me"]["owned_forces"])
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "B3892"}, token=at)
        self.assertEqual(code, 200, body)
        self.assertIn("B3892", body["me"]["owned_items"])
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"force": "F5", "equipped": ["B3892"]}, token=at)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["me"]["force"], 5)
        self.assertEqual(body["me"]["equipped_items"], ["B3892"])
        self.assertIsInstance(body["me"]["record"]["equipped"][0], int)
        self.assertEqual(body["me"]["record"]["equipped"], [part["id"]])
        self.assertEqual(body["me"]["record"]["force"], 5)
        self.assertIn("5", body["me"]["record"]["forces"])
        # A part bought for another force cannot be worn.
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"force": "F1", "equipped": ["B3892"]}, token=at)
        self.assertEqual(code, 400, body)
        # A boost item is bought and listed in the record items.
        code, body, _, _ = self.c.call("POST", "/v1/shop/buy", {"item": "E1031"}, token=at)
        self.assertEqual(code, 200, body)
        self.assertIn("E1031", body["me"]["owned_items"])
        self.assertIn(1031, [i["id"] for i in body["me"]["record"]["items"]])
        # Restart the service: ownership, loadout, force and equipped gear come back from disk.
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)
        code, me, _, _ = self.c.call("GET", "/v1/me", token=at)
        self.assertEqual(code, 200, me)
        self.assertIn("A013", me["owned"])
        self.assertEqual(me["loadout"][0], "A013")
        self.assertEqual(me["force"], 5)
        self.assertIn(5, me["owned_forces"])
        self.assertEqual(me["equipped_items"], ["B3892"])
        self.assertIn("E1031", me["owned_items"])
        code, body, _, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A013", "A002", "K001", "A010", "", ""], "force": 5, "equipped": ["B3892"]}, token=at)
        self.assertEqual(code, 200, body)
        code, shop, _, _ = self.c.call("GET", "/v1/shop", token=at)
        self.assertTrue(next(i for i in shop["items"] if i["code"] == "A019")["owned"] is False)
        self.assertTrue(next(i for i in shop["items"] if i["code"] == "A013")["owned"])


if __name__ == "__main__":
    unittest.main()
