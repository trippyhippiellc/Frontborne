#!/usr/bin/env python3
"""Headless test of the Dev Console server: start it in-process, fetch pages and drive the API."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import app as console_app  # noqa: E402
import sample_data as sample  # noqa: E402
import sfexport as sx  # noqa: E402


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = sample.build_sample_data(cls.root)
        cls.console = console_app.Console(data_dir=str(cls.data), out_dir=str(cls.root / "out"),
                                          registry=str(cls.root / "bin" / "dev_registry.json"),
                                          layer=str(cls.root / "bin" / "devdata"),
                                          inbox=str(cls.root / "inbox"))
        console_app.CONSOLE = cls.console
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), console_app.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def get(self, path):
        with urllib.request.urlopen(self.url(path), timeout=10) as r:
            return r.status, r.read()

    def get_json(self, path):
        code, body = self.get(path)
        self.assertEqual(code, 200)
        return json.loads(body)

    def post_json(self, path, obj):
        req = urllib.request.Request(self.url(path), data=json.dumps(obj).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def wait_job(self, jid, timeout=10):
        t0 = time.time()
        while time.time() - t0 < timeout:
            j = self.get_json("/api/job?id=" + urllib.parse.quote(jid))
            if j.get("state") != "running":
                return j
            time.sleep(0.05)
        self.fail("job did not finish")

    def test_index_page_is_designed_single_file(self):
        code, body = self.get("/")
        html = body.decode("utf-8")
        self.assertEqual(code, 200)
        self.assertIn("Frontborne Dev Console", html)
        self.assertIn("--orange:#ff8434", html)
        self.assertIn("Browse &amp; Export", html)
        # No external resources: no http(s) links to libraries, no script src.
        self.assertNotIn("<script src", html)
        self.assertNotIn("cdn.", html)
        self.assertNotIn("https://", html)

    def test_status_and_browse(self):
        st = self.get_json("/api/status")
        self.assertTrue(st["data_ok"])
        self.assertGreater(st["entries"], 10)
        self.assertEqual(st["data_dir_resolved"], str(self.data.resolve()))
        b = self.get_json("/api/browse?kind=weapon_model&q=ak74")
        self.assertGreaterEqual(len(b["rows"]), 1)
        self.assertIn("weapon_model", b["counts"])
        t = self.get_json("/api/templates")
        self.assertIn("ak74", [w["id"] for w in t["weapons"]])
        self.assertIn("delta", [c["id"] for c in t["characters"]])

    def test_export_job_and_bad_file_does_not_stop_batch(self):
        keys = ["bhw/sf_a_ak74/sf_a_g_ak74.lma", "no/such/file.lma", "sf_c_delta/sf_c_delta_bone.fxa", "sf_a_ak74_fire.wav"]
        r = self.post_json("/api/export", {"keys": keys, "out": str(self.root / "exp"), "gltf": True})
        self.assertNotIn("error", r)
        j = self.wait_job(r["job"])
        self.assertEqual((j["state"], j["ok"], j["failed"], j["done"], j["total"]), ("done", 3, 1, 4, 4))
        self.assertEqual(j["errors"][0]["item"], "no/such/file.lma")
        self.assertTrue((self.root / "exp" / "sf_a_g_ak74.obj").is_file())
        self.assertTrue((self.root / "exp" / "sf_a_g_ak74.gltf").is_file())
        self.assertTrue((self.root / "exp" / "sf_a_g_ak74.json").is_file())
        self.assertTrue((self.root / "exp" / "sf_c_delta_bone.obj").is_file())
        self.assertTrue((self.root / "exp" / "sf_a_ak74_fire.wav").is_file())

    def test_import_weapon_job_and_registry(self):
        ej = self.post_json("/api/export", {"keys": ["bhw/sf_a_ak74/sf_a_g_ak74.lma"], "out": str(self.root / "exp2")})
        self.assertEqual(self.wait_job(ej["job"])["state"], "done")
        obj = str(self.root / "exp2" / "sf_a_g_ak74.obj")
        tex = str(self.root / "exp2" / "sf_a_g_ak74.png")
        r = self.post_json("/api/import", {"kind": "weapon", "name": "webiak", "display": "Web AK", "template": "ak74",
                                           "mesh": obj, "textures": [tex], "replace": "A013",
                                           "stats": {"damage": 44, "rpm": 640}, "sounds": {"fire": "ak"}})
        j = self.wait_job(r["job"])
        self.assertEqual(j["state"], "done")
        reg = self.get_json("/api/registry")["registry"]
        w = [x for x in reg["weapons"] if x["name"] == "webiak"][0]
        self.assertEqual((w["replace"], w["model"], w["damage"]), ("A013", "x/dev/bhw/sf_a_webiak", 44))
        self.assertEqual(w["sounds"], {"fire": "ak"})
        entries = dict(sx.layer_read(self.root / "bin" / "devdata", "weapon"))
        self.assertIn("x/dev/bhw/sf_a_webiak/sf_a_g_webiak.lma", entries)
        m = sx.read_model_bytes(entries["x/dev/bhw/sf_a_webiak/sf_a_g_webiak.lma"])
        self.assertEqual(sx.model_stats(m)["triangles"], 12)

    def test_prop_upsert_delete_and_registry_save(self):
        r = self.post_json("/api/prop", {"action": "upsert", "id": "prop_crate", "model": "x/dev/props/crate.lma", "label": "Crate",
                                         "map": "crossroad", "behaviour": "weapon_spawn", "weapon": "ak74", "x": 10, "y": 2, "z": -5, "yaw": 90, "scale": 1.5})
        self.assertTrue(r["saved"])
        self.assertEqual(r["props"][0]["label"], "Crate")
        self.assertEqual(r["props"][0]["behaviour"], "weapon_spawn")
        saved = self.get_json("/api/registry")["registry"]
        self.assertEqual(saved["props"][0]["id"], "prop_crate")
        r = self.post_json("/api/prop", {"action": "delete", "id": "prop_crate"})
        self.assertEqual(r["props"], [])

    def test_import_prop_and_character_via_api(self):
        ej = self.post_json("/api/export", {"keys": ["bhw/sf_a_ak74/sf_a_g_ak74.lma", "sf_c_delta/sf_c_delta_body.lma"], "out": str(self.root / "exp3")})
        self.assertEqual(self.wait_job(ej["job"])["state"], "done")
        r = self.post_json("/api/import", {"kind": "prop", "name": "crate", "label": "Ammo Crate", "mesh": str(self.root / "exp3" / "sf_a_g_ak74.obj"),
                                           "map": "crossroad", "behaviour": "pickup", "x": 1, "y": 2, "z": 3, "yaw": 0, "scale": 1})
        self.assertEqual(self.wait_job(r["job"])["state"], "done")
        r = self.post_json("/api/import", {"kind": "character", "name": "ghost", "display": "Ghost", "template": "delta", "piece": "body",
                                           "mesh": str(self.root / "exp3" / "sf_c_delta_body.obj")})
        j = self.wait_job(r["job"])
        self.assertEqual((j["state"], j["errors"]), ("done", []))
        reg = self.get_json("/api/registry")["registry"]
        self.assertEqual(reg["characters"][0]["model"], "x/dev/sf_c_ghost")
        self.assertTrue(any(p["id"] == "prop_crate" for p in reg["props"]))

    def test_fs_endpoint_and_config(self):
        r = self.get_json("/api/fs?path=" + urllib.parse.quote(str(self.root)))
        self.assertIn("data", r["dirs"])
        self.assertTrue(r["is_data"] is False or r["is_data"] is True)
        st = self.post_json("/api/config", {"data_dir": str(self.data)})
        self.assertTrue(st["data_ok"])

    def test_upload_zip_and_batch_import(self):
        import io
        import zipfile
        exp = self.post_json("/api/export", {"keys": ["bhw/sf_a_ak74/sf_a_g_ak74.lma"], "out": str(self.root / "expzip")})
        self.assertEqual(self.wait_job(exp["job"])["state"], "done")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.write(self.root / "expzip" / "sf_a_g_ak74.obj", "gun_a/sf_a_g_ak74.obj")
            zf.write(self.root / "expzip" / "sf_a_g_ak74.mtl", "gun_a/sf_a_g_ak74.mtl")
            zf.write(self.root / "expzip" / "sf_a_g_ak74.png", "gun_a/sf_a_g_ak74.png")
            zf.writestr("../evil.txt", "no")
        req = urllib.request.Request(self.url("/api/upload?name=demo.zip"), data=buf.getvalue(), method="PUT",
                                     headers={"Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read())
        self.assertNotIn("error", up)
        self.assertEqual(up["meshes"], ["gun_a/sf_a_g_ak74.obj"])
        self.assertIn("gun_a/sf_a_g_ak74.png", up["textures"])
        self.assertNotIn("../evil.txt", " ".join(up["others"]))
        r = self.post_json("/api/import_batch", {"kind": "weapon", "dir": up["dir"], "template": "ak74",
                                                 "prefix": "zip_", "stats": {"damage": 50}, "sounds": {"fire": "ak"}})
        j = self.wait_job(r["job"])
        self.assertEqual((j["state"], j["ok"], j["failed"]), ("done", 1, 0))
        reg = self.get_json("/api/registry")["registry"]
        w = [x for x in reg["weapons"] if x["name"] == "zip_sf_a_g_ak74"][0]
        self.assertEqual(w["damage"], 50)
        self.assertEqual(w["sounds"], {"fire": "ak"})
        self.assertEqual(w["model"], "x/dev/bhw/sf_a_zip_sf_a_g_ak74")
        entries = dict(sx.layer_read(self.root / "bin" / "devdata", "weapon"))
        self.assertIn("x/dev/bhw/sf_a_zip_sf_a_g_ak74/sf_a_g_zip_sf_a_g_ak74.lma", entries)

    def test_prop_api_normalises_model_key_and_behaviour(self):
        r = self.post_json("/api/prop", {"action": "upsert", "id": "prop_gun", "model": "x/dev/props/gun.lma", "label": "Gun",
                                         "map": "crossroad", "behaviour": "weapon_spawn", "weapon": "ak74", "x": 1, "y": 2, "z": 3})
        gun = [p for p in r["props"] if p["id"] == "prop_gun"][0]
        self.assertEqual(gun["model"], "x/dev/props/gun")
        self.assertEqual(gun["behaviour"], "weapon_spawn")
        r = self.post_json("/api/prop", {"action": "upsert", "id": "prop_gun", "model": "x/dev/props/gun", "label": "Gun",
                                         "map": "crossroad", "behaviour": "nonsense"})
        self.assertEqual([p for p in r["props"] if p["id"] == "prop_gun"][0]["behaviour"], "static")
        r = self.post_json("/api/prop", {"action": "delete", "id": "prop_gun"})
        self.assertEqual([p for p in r["props"] if p["id"] == "prop_gun"], [])

    def test_status_lists_behaviours_and_inbox(self):
        st = self.get_json("/api/status")
        self.assertIn("weapon_spawn", st["behaviours"])
        self.assertIn("inbox_dir", st)

    def test_unknown_route_404(self):
        req = urllib.request.Request(self.url("/api/nope"))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
