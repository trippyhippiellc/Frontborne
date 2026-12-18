#!/usr/bin/env python3
"""Unit tests for sfexport.py: formats, bulk export, import round trip, registry.

Run:  py -3 -m unittest discover -s game/devconsole/tests -v
      (from the game folder: py -3 -m unittest discover -s devconsole/tests -v)

The tests build their own sample data folder in the real archive and LMA formats
(see sample_data.py). If FRONTBORNE_DATA points at a real Soldier Front data
folder, one extra test exports and re-imports its AK-74 gun file.
"""
from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import sample_data as sample  # noqa: E402
import sfexport as sx  # noqa: E402


class ArchiveTests(unittest.TestCase):
    def test_sff_roundtrip(self):
        entries = [("bhw\\sf_a_x\\sf_a_x.lma", b"hello" * 100), ("sf_a_texture\\foo.tga", bytes(range(256)))]
        blob = sx.build_archive(entries)
        self.assertEqual(struct.unpack_from("<I", blob, 0)[0], 2)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.sff"
            sx.write_archive(p, entries)
            back = sx.read_archive_all(p)
            self.assertEqual([(n, b) for n, b in back], entries)

    def test_mrg_xor(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.mrg"
            sx.write_archive(p, [("a\\b.tga", b"ABCD")])
            raw = p.read_bytes()
            # payload begins after the table; it is XOR 0x94
            base = 4 + 136
            self.assertEqual(bytes(b ^ 0x94 for b in raw[base:base + 4]), b"ABCD")
            self.assertEqual(sx.read_archive_all(p)[0][1], b"ABCD")


class ModelTests(unittest.TestCase):
    def test_lma_roundtrip_with_skin_and_motion(self):
        m = sample.make_body_piece()
        blob = sx.write_lma(m)
        self.assertEqual(blob[:4], b"LMA ")
        back = sx.read_model_bytes(blob)
        self.assertEqual(len(back["nodes"]), len(m["nodes"]))
        self.assertEqual([n["name"] for n in back["nodes"]], [n["name"] for n in m["nodes"]])
        self.assertEqual(sx.model_stats(back)["triangles"], 2)
        self.assertTrue(sx.model_stats(back)["skinned"])
        s2 = back["meshes"][0]["skin"][2]
        self.assertEqual([i[0] for i in s2], [1, 0])
        self.assertAlmostEqual(s2[0][1], 0.6, places=5)
        self.assertAlmostEqual(s2[1][1], 0.4, places=5)
        self.assertEqual(back["materials"][0]["layers"], ["sf_c_delta_texture"])

        clip = sample.make_clip_lma()
        cback = sx.read_model_bytes(sx.write_lma(clip))
        self.assertEqual(len(cback["motion"]), 1)
        self.assertEqual(len(cback["motion"][0]["positions"]), 3)
        self.assertEqual(len(cback["motion"][0]["rotations"]), 2)

    def test_fxa_and_fxm_read(self):
        bones = sx.read_model_bytes(sample._make_fxa_bones(sample.make_force_bone()))
        self.assertEqual(bones["kind"], "FXA")
        self.assertEqual([n["name"] for n in bones["nodes"]], ["sf_c_delta_bone_root", "Bip01 Spine2", "Bip01 R Hand"])
        clip = sx.read_model_bytes(sample._make_fxm_clip())
        self.assertEqual(clip["kind"], "FXM")
        self.assertEqual(clip["motion"][0]["name"], "SF_B_root")
        self.assertEqual(len(clip["motion"][0]["rotations"]), 2)

    def test_lma_layout_matches_upstream_loader(self):
        """Shared/SF/Lma.cpp: 7-byte header, 12-byte chunk headers, no trailing bytes, node payload 184."""
        m = sample.make_gun_lma()
        m["materials"] = [{"name": "A", "layers": ["tex_a"]}, {"name": "B", "layers": ["tex_b"]}]
        blob = sx.write_lma(m)
        self.assertEqual(blob[:7], b"LMA " + bytes((1, 0, 0)))
        at = 7
        seen = []
        while at < len(blob):
            cid, csize, ver = struct.unpack_from("<III", blob, at)
            seen.append((cid, csize, ver))
            at += 12 + csize
        self.assertEqual(at, len(blob))  # no trailing bytes (the C++ loader rejects them)
        nodes = [c for c in seen if c[0] == 0]
        self.assertTrue(nodes and all(c[1] == 184 for c in nodes))
        # Material chunks each followed by their own layer (the C++ loader attaches a layer to the
        # material chunk just before it).
        ids = [c[0] for c in seen]
        first_mat = ids.index(6)
        self.assertEqual(ids[first_mat:first_mat + 4], [6, 7, 6, 7])
        back = sx.read_model_bytes(blob)
        self.assertEqual([m["layers"] for m in back["materials"]], [["tex_a"], ["tex_b"]])

    def test_gun_model_stats(self):
        m = sample.make_gun_lma()
        s = sx.model_stats(m)
        self.assertEqual(s["vertices"], 8)
        self.assertEqual(s["triangles"], 12)
        self.assertFalse(s["skinned"])


class ImageTests(unittest.TestCase):
    def test_png_encode_is_png(self):
        png = sx.png_encode(2, 2, bytes(range(16)))
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")

    def test_tga_bmp_dds_decode_to_png(self):
        for blob in (sample.make_tga(8, 8), sample.make_bmp(8, 8), sample.make_dds_dxt1(8, 8)):
            mode, data, ext = sx.image_to_png(blob)
            self.assertEqual((mode, ext), ("png", ".png"))
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")

    def test_jpeg_passthrough(self):
        jpg = b"\xff\xd8\xff\xe0" + b"\x00" * 16
        self.assertEqual(sx.image_to_png(jpg), ("copy", jpg, ".jpg"))


class DataIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = sample.build_sample_data(cls.root)
        cls.index = sx.DataIndex(cls.data)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_find_data_dir_variants(self):
        self.assertEqual(sx.find_data_dir(self.data), self.data.resolve())
        self.assertEqual(sx.find_data_dir(self.root), self.data.resolve())

    def test_browse_kinds(self):
        kinds = {}
        for r in self.index.browse():
            kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        self.assertGreaterEqual(kinds.get("weapon_model", 0), 3)
        self.assertGreaterEqual(kinds.get("soldier_model", 0), 2)
        self.assertGreaterEqual(kinds.get("texture", 0), 3)
        self.assertGreaterEqual(kinds.get("sound", 0), 1)
        self.assertGreaterEqual(kinds.get("map", 0), 1)
        self.assertGreaterEqual(kinds.get("animation", 0), 2)
        rows = self.index.browse(kind="weapon_model", text="ak74")
        self.assertGreaterEqual(len(rows), 1)
        self.assertIn("bhw/sf_a_ak74/sf_a_g_ak74.lma", [r["key"] for r in rows])

    def test_mrg_payload_browsable(self):
        blob = self.index.read_key("lobby/banner.tga")
        self.assertEqual(blob, sample.make_tga(4, 4))


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = sample.build_sample_data(cls.root)
        cls.index = sx.DataIndex(cls.data)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_export_weapon_obj_mtl_png_gltf_sidecar(self):
        out = self.root / "out" / "ak74"
        side = sx.export_model_asset(self.index, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        names = {f.name for f in out.iterdir()}
        self.assertIn("sf_a_g_ak74.obj", names)
        self.assertIn("sf_a_g_ak74.mtl", names)
        self.assertIn("sf_a_g_ak74.gltf", names)
        self.assertIn("sf_a_g_ak74.glb", names)
        self.assertIn("sf_a_g_ak74.json", names)
        self.assertIn("sf_a_g_ak74.png", names)  # the TGA texture decoded to PNG
        sides = json.loads((out / "sf_a_g_ak74.json").read_text(encoding="utf-8"))
        self.assertEqual(sides["source"]["key"], "bhw/sf_a_ak74/sf_a_g_ak74.lma")
        self.assertAlmostEqual(sides["scale"]["export_scale"], 0.00233, places=6)
        self.assertEqual(sides["stats"]["triangles"], 12)
        self.assertEqual([b["name"] for b in sides["bones"]][:2], ["SF_B_root", "flame"])
        self.assertEqual(sides["textures"][0]["file"], "sf_a_g_ak74.png")
        # Blender export preset is recorded in the sidecar.
        bl = sides["blender"]
        self.assertEqual((bl["obj_units"], bl["up_axis"], bl["forward_axis"], bl["unit_scale"]), ("metres", "Y", "-Z", 1.0))
        obj = (out / "sf_a_g_ak74.obj").read_text(encoding="utf-8")
        self.assertIn("mtllib sf_a_g_ak74.mtl", obj)
        self.assertIn("vt ", obj)
        self.assertIn("f ", obj)
        mtl = (out / "sf_a_g_ak74.mtl").read_text(encoding="utf-8")
        self.assertIn("map_Kd sf_a_g_ak74.png", mtl)
        # OBJ is in metres: the 405-unit gun is ~0.94 m long along X.
        xs = [float(line.split()[1]) for line in obj.splitlines() if line.startswith("v ")]
        self.assertAlmostEqual(max(xs) - min(xs), 405 * 0.00233, places=4)
        # glTF references the PNG and is valid JSON; GLB has the right magic and total length.
        doc = json.loads((out / "sf_a_g_ak74.gltf").read_text(encoding="utf-8"))
        self.assertEqual(doc["asset"]["version"], "2.0")
        self.assertEqual(doc["images"][0]["uri"], "sf_a_g_ak74.png")
        glb = (out / "sf_a_g_ak74.glb").read_bytes()
        self.assertEqual(glb[:4], b"glTF")
        self.assertEqual(struct.unpack_from("<I", glb, 8)[0], len(glb))

    def test_export_character_fxa_and_fxm(self):
        out = self.root / "out" / "char"
        side = sx.export_model_asset(self.index, "sf_c_delta/sf_c_delta_bone.fxa", out)
        self.assertEqual(side["stats"]["nodes"], 3)
        self.assertTrue((out / "sf_c_delta_bone.obj").is_file())
        clip = sx.export_model_asset(self.index, "sf_c_delta/sf_c_delta_motion_run.fxm", out)
        self.assertEqual(clip["stats"]["animations"], 1)

    def test_export_texture_sound_map(self):
        out = self.root / "out" / "misc"
        t = sx.export_texture_asset(self.index, "bhw/sf_a_gold_ak47s/sf_a_g_gold_ak47s.tga", out)
        self.assertEqual(t["output"]["file"], "sf_a_g_gold_ak47s.png")
        s = sx.export_sound_asset(self.index, "sf_a_ak74_fire.wav", out)
        self.assertEqual(s["output"]["file"], "sf_a_ak74_fire.wav")
        m = sx.export_map_asset(self.index, "ground/sf_m_crossroad/sf_m_crossroad.map", out)
        self.assertEqual(m["output"]["file"], "sf_m_crossroad.map")
        self.assertGreaterEqual(m["neighbour_files"], 1)

    def test_exported_obj_and_gltf_are_valid_for_blender(self):
        out = self.root / "out" / "valid"
        sx.export_model_asset(self.index, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        # OBJ: every face index in range, normals unit length, UVs present, MTL maps an existing PNG.
        obj = (out / "sf_a_g_ak74.obj").read_text(encoding="utf-8").splitlines()
        nv = sum(1 for ln in obj if ln.startswith("v "))
        nt = sum(1 for ln in obj if ln.startswith("vt "))
        nn = sum(1 for ln in obj if ln.startswith("vn "))
        faces = [ln.split()[1:] for ln in obj if ln.startswith("f ")]
        self.assertTrue(faces and nv == nt == nn and nv >= 8)
        for face in faces:
            self.assertEqual(len(face), 3)
            for corner in face:
                vi, ti, ni = (int(x) for x in corner.split("/"))
                self.assertTrue(1 <= vi <= nv and 1 <= ti <= nt and 1 <= ni <= nn)
        for ln in obj:
            if ln.startswith("vn "):
                x, y, z = (float(v) for v in ln.split()[1:4])
                self.assertAlmostEqual(x * x + y * y + z * z, 1.0, places=3)
        mtl = (out / "sf_a_g_ak74.mtl").read_text(encoding="utf-8")
        for ln in mtl.splitlines():
            if ln.startswith("map_Kd "):
                self.assertTrue((out / ln.split(None, 1)[1]).is_file())
        # glTF 2.0: buffer length matches, accessors have min/max, indices in range, images exist.
        doc = json.loads((out / "sf_a_g_ak74.gltf").read_text(encoding="utf-8"))
        import base64
        buf = base64.b64decode(doc["buffers"][0]["uri"].split(",", 1)[1])
        self.assertEqual(len(buf), doc["buffers"][0]["byteLength"])
        for acc in doc["accessors"]:
            view = doc["bufferViews"][acc["bufferView"]]
            self.assertEqual(view["byteOffset"] % 4, 0)
            self.assertLessEqual(view["byteOffset"] + view["byteLength"], len(buf))
        for prim in doc["meshes"][0]["primitives"]:
            pos = doc["accessors"][prim["attributes"]["POSITION"]]
            idx = doc["accessors"][prim["indices"]]
            self.assertEqual(len(pos["min"]), 3)
            self.assertEqual(len(pos["max"]), 3)
            iv = doc["bufferViews"][idx["bufferView"]]
            fmt = "<H" if idx["componentType"] == 5123 else "<I"
            off = iv["byteOffset"]
            size = 2 if fmt == "<H" else 4
            for k in range(idx["count"]):
                v = struct.unpack_from(fmt, buf, off + k * size)[0]
                self.assertLess(v, pos["count"])
            self.assertEqual(idx["count"] % 3, 0)
        for img in doc.get("images", []):
            self.assertTrue((out / img["uri"]).is_file())
        for mat in doc["materials"]:
            self.assertIn("pbrMetallicRoughness", mat)

    def test_export_asset_bad_key_raises(self):
        with self.assertRaises(sx.FormatError):
            sx.export_asset(self.index, "no/such/file.lma", self.root / "out" / "bad")


class ImportRoundTripTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = sample.build_sample_data(self.root)
        self.index = sx.DataIndex(self.data)
        self.layer = sx.default_layer_dir(self.root)
        self.reg_path = sx.default_registry_path(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_weapon_export_import_roundtrip(self):
        out = self.root / "out"
        key = "bhw/sf_a_ak74/sf_a_g_ak74.lma"
        exported = sx.export_model_asset(self.index, key, out)
        obj = out / "sf_a_g_ak74.obj"
        reg = sx.load_registry(self.reg_path)
        entry = sx.import_weapon(self.index, reg, self.layer, "myak", "ak74", obj, [out / "sf_a_g_ak74.png"],
                                 replace_code="A013", display_name="My AK", stats={"damage": 41, "rpm": 640}, sounds={"fire": "ak"})
        sx.save_registry(self.reg_path, reg)
        # The generated LMA is in the dev layer archive, in the folder discover_weapons scans.
        archive = self.layer / "weapon" / "x001.sff"
        self.assertTrue(archive.is_file())
        entries = dict(sx.layer_read(self.layer, "weapon"))
        gun_key = "x/dev/bhw/sf_a_myak/sf_a_g_myak.lma"
        self.assertIn(gun_key, entries)
        self.assertIn("x/dev/bhw/sf_a_myak/sf_a_b_ak74.lma", entries)
        self.assertIn("x/dev/bhw/sf_a_myak/sf_a_m_idle.lma", entries)
        # The game's loader (read_model_bytes mirrors Shared/SF/Lma.cpp) reads it back.
        m = sx.read_model_bytes(entries[gun_key])
        self.assertEqual(sx.model_stats(m)["vertices"], 8)
        self.assertEqual(sx.model_stats(m)["triangles"], 12)
        self.assertEqual([n["name"] for n in m["nodes"]][0], "SF_B_root")
        self.assertIn("flame", [n["name"] for n in m["nodes"]])
        self.assertEqual(m["materials"][0]["layers"], ["dev_myak"])
        self.assertIn("x/dev/bhw/sf_a_myak/dev_myak.png", entries)
        # The template's config and manifest are renamed to the new gun; its rig, hands and clips come along.
        self.assertIn("x/dev/bhw/sf_a_myak/sf_a_myak.sfc", entries)
        self.assertIn("x/dev/bhw/sf_a_myak/sf_a_myak.sfm", entries)
        self.assertIn("x/dev/bhw/sf_a_myak/sf_a_m_idle.lma", entries)
        # Geometry matches the exported OBJ (in native units again): 405 units along X.
        xs = [v["pos"][0] for v in m["meshes"][0]["submeshes"][0]["vertices"]]
        self.assertAlmostEqual(max(xs) - min(xs), 405.0, places=1)
        # Registry: one JSON registry with the manifest entry, stats and sounds.
        saved = json.loads(self.reg_path.read_text(encoding="utf-8"))
        w = saved["weapons"][0]
        self.assertEqual(w["template"], "ak74")
        self.assertEqual((w["name"], w["code"], w["replace"], w["model"]), ("myak", "x:dev:myak", "A013", "x/dev/bhw/sf_a_myak"))
        self.assertEqual(w["stats"], {"damage": 41, "rpm": 640})
        self.assertEqual(w["sounds"], {"fire": "ak"})
        self.assertEqual(w["damage"], 41)
        asset = [a for a in saved["assets"] if a["name"] == "myak"][0]
        self.assertEqual(asset["type"], "weapon")
        self.assertEqual(asset["slot"]["weapon"], "myak")
        # The layer archive is a normal .sff: raw archive reads find the shared texture beside the gun.
        raw = dict(sx.read_archive_all(archive))
        self.assertIn("x\\dev\\bhw\\sf_a_myak\\dev_myak.png", raw)
        self.assertEqual(raw["x\\dev\\bhw\\sf_a_myak\\dev_myak.png"][:8], b"\x89PNG\r\n\x1a\n")

    def test_weapon_import_without_texture_keeps_template_layer(self):
        out = self.root / "out2"
        sx.export_model_asset(self.index, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        reg = sx.load_registry(self.reg_path)
        sx.import_weapon(self.index, reg, self.layer, "plain", "ak74", out / "sf_a_g_ak74.obj")
        entries = dict(sx.layer_read(self.layer, "weapon"))
        m = sx.read_model_bytes(entries["x/dev/bhw/sf_a_plain/sf_a_g_plain.lma"])
        self.assertEqual(m["materials"][0]["layers"], ["sf_a_g_ak74"])
        # The template's texture is copied into the dev folder so the layer resolves in the game.
        self.assertIn("x/dev/bhw/sf_a_plain/sf_a_g_ak74.tga", entries)

    def test_gltf_import_roundtrip(self):
        out = self.root / "out3"
        sx.export_model_asset(self.index, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        reg = sx.load_registry(self.reg_path)
        sx.import_weapon(self.index, reg, self.layer, "fromgltf", "ak74", out / "sf_a_g_ak74.gltf")
        entries = dict(sx.layer_read(self.layer, "weapon"))
        m = sx.read_model_bytes(entries["x/dev/bhw/sf_a_fromgltf/sf_a_g_fromgltf.lma"])
        self.assertEqual(sx.model_stats(m)["triangles"], 12)
        xs = [v["pos"][0] for v in m["meshes"][0]["submeshes"][0]["vertices"]]
        self.assertAlmostEqual(max(xs) - min(xs), 405.0, places=1)

    def test_character_import_roundtrip(self):
        out = self.root / "outc"
        side = sx.export_model_asset(self.index, "sf_c_delta/sf_c_delta_body.lma", out)
        tex_file = out / side["output"]["textures"][0]
        self.assertEqual(tex_file.name, "sf_c_delta_texture.png")
        reg = sx.load_registry(self.reg_path)
        entry = sx.import_character(self.index, reg, self.layer, "ghost", "delta", out / "sf_c_delta_body.obj", "body",
                                    [tex_file])
        entries = dict(sx.layer_read(self.layer, "force"))
        folder = "x/dev/sf_c_ghost/"
        self.assertIn(folder + "sf_c_delta_bone.fxa", entries)
        self.assertIn(folder + "sf_c_delta_body.lma", entries)
        self.assertIn(folder + "sf_c_delta_vest.lma", entries)
        m = sx.read_model_bytes(entries[folder + "sf_c_delta_body.lma"])
        self.assertEqual(sx.model_stats(m)["triangles"], 2)
        self.assertTrue(sx.model_stats(m)["skinned"])
        self.assertEqual(entry["model"], "x/dev/sf_c_ghost")
        self.assertEqual(entry["art"], "delta")
        self.assertEqual(entry["force"], "delta")
        saved = json.loads(self.reg_path.read_text(encoding="utf-8")) if self.reg_path.is_file() else reg
        self.assertEqual(saved["characters"][0]["code"], "x:dev:ghost")

    def test_prop_import(self):
        out = self.root / "outp"
        sx.export_model_asset(self.index, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        reg = sx.load_registry(self.reg_path)
        e = sx.import_prop(self.index, reg, self.layer, "crate", out / "sf_a_g_ak74.obj", [out / "sf_a_g_ak74.png"],
                           placement={"map": "crossroad", "x": 100, "y": 0, "z": -50, "yaw": 45, "scale": 1.0}, label="Ammo Crate")
        entries = dict(sx.layer_read(self.layer, "force"))
        self.assertIn("x/dev/props/crate.lma", entries)
        self.assertIn("devprop_crate.png", entries)
        m = sx.read_model_bytes(entries["x/dev/props/crate.lma"])
        self.assertEqual(sx.model_stats(m)["triangles"], 12)
        self.assertEqual(m["materials"][0]["layers"], ["devprop_crate"])
        self.assertEqual(e["label"], "Ammo Crate")
        self.assertEqual(e["behaviour"], "static")
        self.assertEqual((e["x"], e["z"], e["yaw"]), (100.0, -50.0, 45.0))
        self.assertEqual(reg["props"][0]["id"], "prop_crate")
        # load_force_prop() appends ".lma" itself: the registry key has no extension.
        self.assertEqual(e["model"], "x/dev/props/crate")
        self.assertEqual(sx.PROP_BEHAVIOURS, ("static", "pickup", "weapon_spawn", "loot_spawn", "door", "cover"))

    def test_texture_sound_item(self):
        out = self.root / "outm"
        tex = out / "new.png"
        tx = sx.export_texture_asset(self.index, "sf_c_delta/sf_c_delta_texture.tga", out)
        reg = sx.load_registry(self.reg_path)
        sx.import_texture_into(out / tx["output"]["file"], "mypattern", self.layer, "weapon")
        entries = dict(sx.layer_read(self.layer, "weapon"))
        self.assertIn("mypattern.png", entries)
        wav = out / "beep.wav"
        wav.write_bytes(b"RIFF" + b"\x00" * 32)
        snd = sx.import_sound(reg, self.layer, "beep", wav)
        self.assertEqual(snd["output"]["file"], "x/dev/sound/beep.wav")
        dentries = dict(sx.layer_read(self.layer, "sound"))
        self.assertIn("x/dev/sound/beep.wav", dentries)
        it = sx.import_item(reg, "medkit", "Medkit", slot={"map": "crossroad"}, stats={"heal": 50})
        self.assertEqual(it["type"], "item")
        sx.save_registry(self.reg_path, reg)
        self.assertEqual(len(sx.load_registry(self.reg_path)["sounds"]), 1)

    def test_registry_upsert_and_existing_layer_kept(self):
        out = self.root / "outr"
        sx.export_model_asset(self.index, "bhw/sf_a_ak74/sf_a_g_ak74.lma", out)
        reg = sx.load_registry(self.reg_path)
        sx.import_weapon(self.index, reg, self.layer, "one", "ak74", out / "sf_a_g_ak74.obj")
        sx.import_weapon(self.index, reg, self.layer, "two", "ak74", out / "sf_a_g_ak74.obj")
        sx.import_weapon(self.index, reg, self.layer, "one", "ak74", out / "sf_a_g_ak74.obj", stats={"damage": 99})
        self.assertEqual([w["name"] for w in reg["weapons"]], ["one", "two"])
        self.assertEqual(reg["weapons"][0]["damage"], 99)
        entries = dict(sx.layer_read(self.layer, "weapon"))
        self.assertIn("x/dev/bhw/sf_a_one/sf_a_g_one.lma", entries)
        self.assertIn("x/dev/bhw/sf_a_two/sf_a_g_two.lma", entries)
        sx.save_registry(self.reg_path, reg)
        self.assertEqual(len(sx.load_registry(self.reg_path)["weapons"]), 2)


@unittest.skipUnless(os.environ.get("FRONTBORNE_DATA"), "FRONTBORNE_DATA not set (no real data pack in the workspace)")
class RealDataTests(unittest.TestCase):
    """Optional: export/import the shipped AK-74 when a real data folder is given."""

    def test_real_ak74_roundtrip(self):
        index = sx.DataIndex(os.environ["FRONTBORNE_DATA"])
        sets = sx.weapon_sets(index)
        ak = next((s for s in sets if s["id"] == "ak74"), None)
        self.assertIsNotNone(ak, "AK-74 folder not found in the real data")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out"
            sx.export_model_asset(index, ak["gun"], out)
            name = sx.sanitise(sx.stem_of(ak["gun"]))
            reg = sx.new_registry()
            layer = sx.default_layer_dir(root)
            sx.import_weapon(index, reg, layer, "rtak74", "ak74", out / f"{name}.obj")
            entries = dict(sx.read_archive_all(layer / "weapon" / "x001.sff"))
            m = sx.read_model_bytes(entries["x/dev/bhw/sf_a_rtak74/sf_a_g_rtak74.lma"])
            self.assertGreater(sx.model_stats(m)["triangles"], 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
