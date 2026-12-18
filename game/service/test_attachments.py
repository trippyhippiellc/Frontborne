"""Weapon attachment shop, ownership, loadout picking and server profile tests.

Run from game/service:  python3 -m unittest test_attachments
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
from catalog_attachments import ATTACHMENTS, ATTACH_SLOTS, compatible
from catalog import WEAPON_BY_CODE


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


class AttachmentTests(unittest.TestCase):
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

    def buy(self, token, code):
        return self.c.call("POST", "/v1/shop/buy", {"item": code}, token=token)

    def test_catalog_has_four_slots_and_eight_or_fewer_items_each(self):
        self.assertEqual(len(ATTACH_SLOTS), 4)
        for slot in ATTACH_SLOTS:
            items = [a for a in ATTACHMENTS if a["slot"] == slot]
            self.assertGreaterEqual(len(items), 4)
            self.assertLessEqual(len(items), 8)
        codes = [a["code"] for a in ATTACHMENTS]
        ids = [a["id"] for a in ATTACHMENTS]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(len(ids), len(set(ids)))
        for a in ATTACHMENTS:
            self.assertTrue(a["name"] and a["color"].startswith("#") and a["price"] > 0)
            self.assertTrue(a["classes"] and set(a["classes"]) <= {"Rifle", "Smg", "Sniper", "MachineGun", "Shotgun", "Pistol"})

    def test_shop_buy_own_and_duplicate(self):
        token, _ = self.register()
        code, shop, _ = self.c.call("GET", "/v1/shop", token=token)
        self.assertEqual(code, 200)
        by_code = {i["code"]: i for i in shop["items"]}
        for a in ATTACHMENTS:
            entry = by_code[a["code"]]
            self.assertEqual(entry["kind"], "attachment")
            self.assertEqual(entry["slot"], a["slot"])
            self.assertEqual(entry["price"], a["price"])
            self.assertEqual(entry["color"], a["color"])
            self.assertEqual(entry["classes"], a["classes"])
            self.assertEqual(entry["mods"]["recoil"], a["mods"]["recoil"])
            self.assertFalse(entry["owned"])
        code, body, _ = self.buy(token, "AT204")
        self.assertEqual(code, 200, body)
        self.assertIn("AT204", body["me"]["owned_attachments"])
        self.assertNotIn("AT204", body["me"]["owned_items"])
        self.assertEqual(body["me"]["coins"], 3000 - by_code["AT204"]["price"])
        self.assertIn("AT204", body["me"]["record"]["owned_attachments"])
        code, body, _ = self.buy(token, "AT204")
        self.assertEqual(code, 409, body)
        # Buying by numeric id also resolves to the attachment.
        code, body, _ = self.buy(token, "7001")
        self.assertEqual(code, 200, body)
        self.assertIn("AT101", body["me"]["owned_attachments"])
        # Not enough coins.
        with self.httpd.store.lock:
            self.httpd.store.db["accounts"][str(body["me"]["id"])]["coins"] = 1
            self.httpd.store.save()
        code, body, _ = self.buy(token, "AT105")
        self.assertEqual(code, 402, body)

    def test_equip_validation_and_persistence(self):
        token, aid = self.register(coins=5000)
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"muzzle": "AT201"}}}, token=token)
        self.assertEqual(code, 400, body)   # not owned yet
        for c in ("AT101", "AT201", "AT204", "AT303", "AT304", "AT401"):
            code, body, _ = self.buy(token, c)
            self.assertEqual(code, 200, body)
        # Wrong slot.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"optic": "AT201"}}}, token=token)
        self.assertEqual(code, 400, body)
        # Incompatible class: the sniper-only scope does not fit the M4A1.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"optic": "AT304"}}}, token=token)
        self.assertEqual(code, 400, body)
        # Weapon not owned.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"B301": {"optic": "AT304"}}}, token=token)
        self.assertEqual(code, 400, body)
        # Valid kit for the starter M4A1 and Glock23.
        valid = {"A006": {"optic": "AT101", "muzzle": "AT204", "underbarrel": "AT303", "magazine": "AT401"},
                 "A002": {"muzzle": "AT201"}}
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": valid}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["attachments"]["A006"]["muzzle"], "AT204")
        self.assertEqual(body["attachments"]["A002"]["muzzle"], "AT201")
        self.assertEqual(body["me"]["record"]["attachments"], body["attachments"])
        # Saving the weapons alone keeps the attachments.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A002", "K001", "A010", "", ""]}, token=token)
        self.assertEqual(code, 200, body)
        self.assertIn("A006", body["me"]["attachments"])
        # Clearing one slot.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"muzzle": ""}}}, token=token)
        self.assertEqual(code, 200, body)
        self.assertNotIn("muzzle", body["me"]["attachments"]["A006"])
        self.assertIn("optic", body["me"]["attachments"]["A006"])
        # The signed game-server profile carries attachments for the match.
        seed = b"\x51" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        raw = json.dumps({"account": aid}).encode("utf-8")
        headers = server_headers(seed, body["server_id"], "POST", "/v1/server/profile", raw)
        # call() has no raw_body helper here: send the exact signed bytes.
        req = urllib.request.Request(self.c.base + "/v1/server/profile", data=raw, method="POST")
        req.add_header("Content-Type", "application/json")
        for k, v in headers.items():
            req.add_header(k, v)
        with urllib.request.urlopen(req, timeout=10) as res:
            prof = json.loads(res.read().decode("utf-8"))
        rec = prof["record"]
        self.assertEqual(rec["attachments"]["A006"]["optic"], "AT101")
        self.assertNotIn("muzzle", rec["attachments"]["A006"])
        self.assertEqual(rec["attachments"]["A006"]["magazine"], "AT401")
        self.assertEqual(rec["attachments"]["A002"]["muzzle"], "AT201")
        self.assertIn("AT204", rec["owned_attachments"])
        self.assertEqual(prof["attachments"]["A006"]["underbarrel"], "AT303")

    def test_compatibility_helper(self):
        optic_sniper = next(a for a in ATTACHMENTS if a["code"] == "AT104")
        self.assertTrue(compatible(optic_sniper, WEAPON_BY_CODE["B301"]))
        self.assertFalse(compatible(optic_sniper, WEAPON_BY_CODE["A006"]))
        choke = next(a for a in ATTACHMENTS if a["code"] == "AT206")
        self.assertTrue(compatible(choke, WEAPON_BY_CODE["A022"]))
        self.assertFalse(compatible(choke, WEAPON_BY_CODE["A006"]))


if __name__ == "__main__":
    unittest.main()
