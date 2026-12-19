"""Weapon camo and operator look shop, unlock, ownership, equip and server profile tests.

Run from game/service:  python3 -m unittest test_cosmetics
"""

import base64
import hashlib
import json
import secrets
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import ed25519
import frontborne_service as svc
from catalog_cosmetics import CAMOS, LOOKS, LOOK_KEYS, STARTER_LOOK


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def call(self, method, path, body=None, token=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, json.loads(res.read().decode("utf-8")), dict(res.headers)
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8")), dict(err.headers)


def server_headers(seed, server_id, method, path, raw_body):
    t = str(int(svc.now()))
    nonce = secrets.token_hex(8)
    sha = hashlib.sha256(raw_body).hexdigest()
    message = "\n".join([method, path, t, nonce, sha]).encode("utf-8")
    sig = ed25519.sign(message, seed)
    return {
        "X-TVAS-Server": str(server_id),
        "X-TVAS-Time": t,
        "X-TVAS-Nonce": nonce,
        "X-TVAS-Sig": base64.b64encode(sig).decode("ascii"),
    }


class CosmeticTests(unittest.TestCase):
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

    def register(self, name="alice", coins=3000):
        code, body, _ = self.c.call("POST", "/v1/account/create", {"username": name, "password": "secret1"})
        self.assertEqual(code, 200, body)
        aid = body["me"]["id"]
        with self.httpd.store.lock:
            self.httpd.store.db["accounts"][str(aid)]["coins"] = coins
            self.httpd.store.save()
        return body["token"], aid

    def patch_account(self, aid, **fields):
        with self.httpd.store.lock:
            acc = self.httpd.store.db["accounts"][str(aid)]
            for key, value in fields.items():
                if key == "stats":
                    acc.setdefault("stats", {}).update(value)
                else:
                    acc[key] = value
            self.httpd.store.save()

    def buy(self, token, code):
        return self.c.call("POST", "/v1/shop/buy", {"item": code}, token=token)

    def test_catalogue(self):
        self.assertGreaterEqual(len(CAMOS), 4)
        self.assertLessEqual(len(CAMOS), 6)
        self.assertGreaterEqual(len(LOOKS), 5)
        self.assertLessEqual(len(LOOKS), 10)
        # Soldier look v3 (patches 2180-2219): four full-model looks, ids 8107-8110, buy-only.
        v3 = [(8107, "LOOK07", "Standard V3", 900), (8108, "LOOK08", "Recon V3", 1000),
              (8109, "LOOK09", "Heavy V3", 1500), (8110, "LOOK10", "Urban V3", 1200)]
        by_code_l = {l["code"]: l for l in LOOKS}
        for lid, code, name, price in v3:
            self.assertIn(code, by_code_l)
            self.assertEqual((by_code_l[code]["id"], by_code_l[code]["name"], by_code_l[code]["price"]),
                             (lid, name, price))
            self.assertFalse(by_code_l[code].get("starter"))
            self.assertEqual(by_code_l[code]["unlock"]["metric"], "")
        codes = [c["code"] for c in CAMOS] + [l["code"] for l in LOOKS]
        ids = [c["id"] for c in CAMOS] + [l["id"] for l in LOOKS]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(len(ids), len(set(ids)))
        for c in CAMOS:
            self.assertTrue(c["name"] and c["light"].startswith("#") and c["dark"].startswith("#"))
            self.assertGreater(c["price"], 0)
            self.assertTrue(c["unlock"]["text"] and c["unlock"]["metric"])
        for lo in LOOKS:
            self.assertTrue(lo["name"])
            self.assertEqual(set(lo["colors"]), set(LOOK_KEYS))
            for value in lo["colors"].values():
                self.assertTrue(value.startswith("#") and len(value) == 7)
            if lo.get("starter"):
                self.assertEqual(lo["price"], 0)
            else:
                self.assertGreater(lo["price"], 0)
            self.assertTrue(lo["unlock"]["text"])
        starter = [l for l in LOOKS if l.get("starter")]
        self.assertEqual([l["code"] for l in starter], [STARTER_LOOK])

    def test_shop_lists_cosmetics_and_starter_ownership(self):
        token, _ = self.register()
        code, me, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 200, me)
        self.assertEqual(me["owned_looks"], [STARTER_LOOK])
        self.assertEqual(me["look"], STARTER_LOOK)
        self.assertEqual(me["owned_camos"], [])
        self.assertEqual(me["camos"], {})
        code, shop, _ = self.c.call("GET", "/v1/shop", token=token)
        self.assertEqual(code, 200, shop)
        by_code = {i["code"]: i for i in shop["items"]}
        for c in CAMOS:
            entry = by_code[c["code"]]
            self.assertEqual(entry["kind"], "camo")
            self.assertEqual(entry["slot"], "camo")
            self.assertEqual(entry["price"], c["price"])
            self.assertEqual(entry["light"], c["light"])
            self.assertEqual(entry["dark"], c["dark"])
            self.assertFalse(entry["owned"])
            self.assertEqual(entry["unlock"]["text"], c["unlock"]["text"])
            self.assertFalse(entry["unlock"]["met"])
        for lo in LOOKS:
            entry = by_code[lo["code"]]
            self.assertEqual(entry["kind"], "look")
            self.assertEqual(entry["colors"], lo["colors"])
            self.assertEqual(entry["owned"], bool(lo.get("starter")))
        self.assertEqual(shop["owned_looks"], [STARTER_LOOK])
        self.assertEqual(shop["look"], STARTER_LOOK)

    def test_buy_camo_and_look_with_coins(self):
        token, aid = self.register(coins=1000)
        code, body, _ = self.buy(token, "CAM02")
        self.assertEqual(code, 200, body)
        self.assertIn("CAM02", body["me"]["owned_camos"])
        self.assertEqual(body["me"]["camos"], {})
        self.assertEqual(body["me"]["coins"], 1000 - 150)
        code, body, _ = self.buy(token, "CAM02")
        self.assertEqual(code, 409, body)
        # Buying by numeric id also resolves to the camo (LOOK03 = 8103).
        code, body, _ = self.buy(token, "8103")
        self.assertEqual(code, 200, body)
        self.assertIn("LOOK03", body["me"]["owned_looks"])
        # Starter look is already owned.
        code, body, _ = self.buy(token, STARTER_LOOK)
        self.assertEqual(code, 409, body)
        # Not enough coins.
        self.patch_account(aid, coins=1)
        code, body, _ = self.buy(token, "CAM05")
        self.assertEqual(code, 402, body)

    def test_play_unlocks_cosmetics_for_free(self):
        token, aid = self.register(coins=0)
        # Level 4 (SGT, xp above 5338 and at most 6077) grants Urban Slate and Ranger Olive.
        self.patch_account(aid, xp=6000)
        code, me, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 200, me)
        self.assertGreaterEqual(me["level"], 4)
        self.assertIn("CAM01", me["owned_camos"])
        self.assertIn("LOOK02", me["owned_looks"])
        self.assertNotIn("CAM03", me["owned_camos"])
        # Kills, headshots and wins unlock the others with no coins spent.
        self.patch_account(aid, stats={"kills": 150, "headshots": 25, "wins": 10})
        code, me, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 200, me)
        for c in CAMOS:
            if c["code"] != "CAM03":
                self.assertIn(c["code"], me["owned_camos"])
        self.assertIn("LOOK03", me["owned_looks"])
        self.assertIn("LOOK04", me["owned_looks"])
        self.assertIn("LOOK06", me["owned_looks"])
        self.assertNotIn("CAM03", me["owned_camos"])
        self.assertNotIn("LOOK05", me["owned_looks"])
        # An earned cosmetic cannot be bought again.
        code, body, _ = self.buy(token, "CAM02")
        self.assertEqual(code, 409, body)
        # Level 10 (SFC1, xp above 11042 and at most 12352) unlocks the last two for free.
        self.patch_account(aid, xp=12000)
        code, shop, _ = self.c.call("GET", "/v1/shop", token=token)
        by_code = {i["code"]: i for i in shop["items"]}
        self.assertEqual(set(shop["owned_camos"]), {c["code"] for c in CAMOS})
        self.assertIn("LOOK05", shop["owned_looks"])
        self.assertTrue(by_code["CAM03"]["owned"])
        self.assertTrue(by_code["CAM03"]["unlock"]["met"])
        self.assertTrue(by_code["LOOK05"]["owned"])

    def test_equip_validation_and_persistence(self):
        token, aid = self.register(coins=5000)
        # Not owned yet.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"camos": {"A006": "CAM01"}}, token=token)
        self.assertEqual(code, 400, body)
        code, body, _ = self.c.call("POST", "/v1/loadout", {"look": "LOOK02"}, token=token)
        self.assertEqual(code, 400, body)
        self.assertEqual(self.buy(token, "CAM01")[0], 200)
        self.assertEqual(self.buy(token, "CAM04")[0], 200)
        self.assertEqual(self.buy(token, "LOOK02")[0], 200)
        # Unknown weapon, unowned weapon, unknown camo.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"camos": {"ZZZZ": "CAM01"}}, token=token)
        self.assertEqual(code, 400, body)
        code, body, _ = self.c.call("POST", "/v1/loadout", {"camos": {"B301": "CAM01"}}, token=token)
        self.assertEqual(code, 400, body)
        code, body, _ = self.c.call("POST", "/v1/loadout", {"camos": {"A006": "CAM99"}}, token=token)
        self.assertEqual(code, 400, body)
        code, body, _ = self.c.call("POST", "/v1/loadout", {"look": "LOOK99"}, token=token)
        self.assertEqual(code, 400, body)
        # Valid picks for the two starter guns and a look.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"camos": {"A006": "CAM01", "A002": "CAM04"}, "look": "LOOK02"}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["camos"], {"A006": "CAM01", "A002": "CAM04"})
        self.assertEqual(body["look"], "LOOK02")
        self.assertEqual(body["me"]["camos"], {"A006": "CAM01", "A002": "CAM04"})
        self.assertEqual(body["me"]["look"], "LOOK02")
        self.assertEqual(body["me"]["record"]["camos"], {"A006": "CAM01", "A002": "CAM04"})
        self.assertEqual(body["me"]["record"]["look"], "LOOK02")
        # Another loadout save (weapons only) keeps camos and the look.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A002", "K001", "A010", "", ""]}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["me"]["camos"]["A006"], "CAM01")
        self.assertEqual(body["me"]["look"], "LOOK02")
        # Clearing one camo leaves the other.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"camos": {"A006": ""}}, token=token)
        self.assertEqual(code, 200, body)
        self.assertNotIn("A006", body["camos"])
        self.assertEqual(body["camos"]["A002"], "CAM04")
        code, body, _ = self.c.call("GET", "/v1/loadout", token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["camos"]["A002"], "CAM04")
        self.assertEqual(body["look"], "LOOK02")
        self.assertIn("CAM01", body["owned_camos"])
        self.assertIn("LOOK02", body["owned_looks"])
        # The signed game-server profile carries the equipped camos and the look.
        seed = b"\x52" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        raw = json.dumps({"account": aid}).encode("utf-8")
        headers = server_headers(seed, body["server_id"], "POST", "/v1/server/profile", raw)
        req = urllib.request.Request(self.c.base + "/v1/server/profile", data=raw, method="POST")
        req.add_header("Content-Type", "application/json")
        for k, v in headers.items():
            req.add_header(k, v)
        with urllib.request.urlopen(req, timeout=10) as res:
            prof = json.loads(res.read().decode("utf-8"))
        self.assertEqual(prof["record"]["camos"], {"A002": "CAM04"})
        self.assertEqual(prof["record"]["look"], "LOOK02")
        self.assertEqual(prof["camos"], {"A002": "CAM04"})
        self.assertEqual(prof["look"], "LOOK02")
        self.assertIn("CAM01", prof["owned_camos"])
        self.assertIn("LOOK02", prof["owned_looks"])

    def test_v3_looks_are_bought_not_unlocked_by_play(self):
        # Soldier look v3 looks have no play condition: maxed play stats do not grant them.
        token, aid = self.register(coins=5000)
        self.patch_account(aid, xp=12000, stats={"kills": 9999, "headshots": 9999, "wins": 9999})
        code, me, _ = self.c.call("GET", "/v1/me", token=token)
        self.assertEqual(code, 200, me)
        for code_l in ("LOOK07", "LOOK08", "LOOK09", "LOOK10"):
            self.assertNotIn(code_l, me["owned_looks"])
        # Not owned yet: equip is refused.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"look": "LOOK09"}, token=token)
        self.assertEqual(code, 400, body)
        # Bought with coins through the same shop path, at the catalog price; one by numeric id.
        spent = 0
        for key, code_l, price in (("LOOK07", "LOOK07", 900), ("LOOK08", "LOOK08", 1000),
                                   ("8109", "LOOK09", 1500), ("LOOK10", "LOOK10", 1200)):
            code, body, _ = self.buy(token, key)
            self.assertEqual(code, 200, body)
            self.assertIn(code_l, body["me"]["owned_looks"])
            spent += price
            self.assertEqual(body["me"]["coins"], 5000 - spent)
        # Equip one and check it persists; buying it again is refused.
        self.assertEqual(self.buy(token, "LOOK09")[0], 409)
        code, body, _ = self.c.call("POST", "/v1/loadout", {"look": "LOOK09"}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["look"], "LOOK09")
        self.assertEqual(body["me"]["record"]["look"], "LOOK09")
        code, body, _ = self.c.call("GET", "/v1/loadout", token=token)
        self.assertEqual(body["look"], "LOOK09")
        self.assertIn("LOOK09", body["owned_looks"])


if __name__ == "__main__":
    unittest.main()
