"""Tests for skills/bedrock-headless-modeling/scripts/bedrock_cli.py.

Run with either:
    python3 -m unittest discover -s tests -v
    python3 -m pytest tests -q          (if pytest is available)
No third-party dependencies.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parent.parent / "skills" / "bedrock-headless-modeling" / "scripts" / "bedrock_cli.py"


def run(*args, expect=0):
    proc = subprocess.run(
        [sys.executable, str(CLI), *[str(a) for a in args]],
        capture_output=True, text=True)
    if expect is not None and proc.returncode != expect:
        raise AssertionError(
            f"bedrock_cli {' '.join(map(str, args))} exited {proc.returncode}, expected {expect}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}")
    return proc


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="bbcli-"))
        self.geo = self.dir / "ghost.geo.json"
        run("new-geo", self.geo, "--id", "geometry.ghost", "--template", "ghost")

    def load(self, name="ghost.geo.json"):
        return json.loads((self.dir / name).read_text(encoding="utf-8"))

    def geo_entry(self, data=None):
        return (data or self.load())["minecraft:geometry"][0]

    def bone(self, name, data=None):
        return next(b for b in self.geo_entry(data)["bones"] if b["name"] == name)


class TestGeometryBasics(CliTestCase):
    def test_template_ghost_is_valid(self):
        proc = run("validate", self.geo)
        self.assertIn("OK", proc.stdout)

    def test_info_lists_bones(self):
        proc = run("info", self.geo)
        self.assertIn("geometry.ghost", proc.stdout)
        self.assertIn("head", proc.stdout)

    def test_add_bone_and_cube_with_negative_coords(self):
        run("add-bone", self.geo, "--name", "tail", "--parent", "body", "--pivot", "0,6,0")
        # Negative coordinates must not be mistaken for flags.
        run("add-cube", self.geo, "--bone", "tail",
            "--origin", "-2,0,-2", "--size", "4,6,4")
        cube = self.bone("tail")["cubes"][0]
        self.assertEqual(cube["origin"], [-2, 0, -2])
        self.assertEqual(cube["size"], [4, 6, 4])

    def test_add_bone_duplicate_is_rejected(self):
        run("add-bone", self.geo, "--name", "head", "--parent", "body",
            "--pivot", "0,0,0", expect=2)

    def test_rename_bone_fixes_children(self):
        run("rename-bone", self.geo, "--old", "body", "--new", "torso")
        self.assertEqual(self.bone("head")["parent"], "torso")
        self.assertEqual(self.bone("leftArm")["parent"], "torso")

    def test_mirror_bone_flips_x(self):
        before = json.loads(json.dumps(self.bone("leftArm")["cubes"][0]))
        run("mirror", self.geo, "--bone", "leftArm")
        after = self.bone("leftArm")["cubes"][0]
        self.assertEqual(after["origin"][0], -before["origin"][0] - before["size"][0])
        self.assertTrue(self.bone("leftArm")["mirror"])

    def test_transform_cube_grow(self):
        run("transform-cube", self.geo, "--bone", "head", "--index", 0, "--grow", "0.5")
        cube = self.bone("head")["cubes"][0]
        self.assertEqual(cube["size"], [11, 11, 11])
        self.assertEqual(cube["origin"], [-5.5, 15.5, -5.5])

    def test_delete_bone_needs_cascade_with_children(self):
        run("delete-bone", self.geo, "--name", "body", expect=2)
        run("delete-bone", self.geo, "--name", "body", "--cascade")
        names = [b["name"] for b in self.geo_entry()["bones"]]
        self.assertEqual(names, ["root"])

    def test_auto_uv_fills_missing_and_validates(self):
        run("add-cube", self.geo, "--bone", "root", "--origin", "0,0,0", "--size", "2,2,2")
        run("auto-uv", self.geo)
        self.assertIn("uv", self.bone("root")["cubes"][0])
        run("validate", self.geo)

    def test_auto_uv_overflow_is_an_error(self):
        run("add-cube", self.geo, "--bone", "root", "--origin", "0,0,0",
            "--size", "40,40,40", "--uv", "0,0")
        run("auto-uv", self.geo, "--force", "--tex-w", "16", "--tex-h", "16", expect=2)


class TestValidation(CliTestCase):
    def test_uv_out_of_bounds_fails(self):
        data = self.load()
        self.bone("head", data)["cubes"][0]["uv"] = [60, 60]
        (self.geo).write_text(json.dumps(data), encoding="utf-8")
        proc = run("validate", self.geo, expect=1)
        self.assertIn("ERROR", proc.stdout)

    def test_missing_parent_fails(self):
        data = self.load()
        self.bone("head", data)["parent"] = "nope"
        self.geo.write_text(json.dumps(data), encoding="utf-8")
        proc = run("validate", self.geo, expect=1)
        self.assertIn("does not exist", proc.stdout)

    def test_parent_cycle_fails(self):
        data = self.load()
        self.bone("root", data)["parent"] = "head"
        self.geo.write_text(json.dumps(data), encoding="utf-8")
        proc = run("validate", self.geo, expect=1)
        self.assertIn("cycle", proc.stdout)

    def test_duplicate_bone_names_fail(self):
        data = self.load()
        self.geo_entry(data)["bones"].append({"name": "head", "pivot": [0, 0, 0]})
        self.geo.write_text(json.dumps(data), encoding="utf-8")
        proc = run("validate", self.geo, expect=1)
        self.assertIn("duplicate", proc.stdout)


class TestBbmodelRoundTrip(CliTestCase):
    def test_geo_bbmodel_geo_round_trip(self):
        bbmodel = self.dir / "ghost.bbmodel"
        back = self.dir / "back.geo.json"
        run("geo-to-bbmodel", self.geo, bbmodel)
        run("bbmodel-to-geo", bbmodel, back)
        data = json.loads(back.read_text(encoding="utf-8"))
        entry = data["minecraft:geometry"][0]
        self.assertEqual(entry["description"]["identifier"], "geometry.ghost")
        self.assertEqual(len(entry["bones"]), 5)
        orig_cubes = sum(len(b.get("cubes", [])) for b in self.geo_entry()["bones"])
        new_cubes = sum(len(b.get("cubes", [])) for b in entry["bones"])
        self.assertEqual(new_cubes, orig_cubes)
        head = next(b for b in entry["bones"] if b["name"] == "head")
        self.assertEqual(head["cubes"][0]["origin"], [-5, 16, -5])
        self.assertEqual(head["cubes"][0]["size"], [10, 10, 10])
        run("validate", back)


class TestAnimation(CliTestCase):
    def setUp(self):
        super().setUp()
        self.anim = self.dir / "ghost.animation.json"
        run("new-anim", self.anim, "--id", "animation.ghost.idle", "--loop", "--length", "2")

    def test_add_keyframes_numeric_and_molang(self):
        run("anim-add-keyframe", self.anim, "--bone", "body", "--channel", "position",
            "--time", "0", "--value", "0,0,0")
        run("anim-add-keyframe", self.anim, "--bone", "body", "--channel", "position",
            "--time", "1", "--value", "0,1.5,0")
        run("anim-add-keyframe", self.anim, "--bone", "leftArm", "--channel", "rotation",
            "--time", "0.5", "--molang", "math.sin(query.anim_time * 180) * 10")
        data = json.loads(self.anim.read_text(encoding="utf-8"))
        anim = data["animations"]["animation.ghost.idle"]
        self.assertEqual(anim["bones"]["body"]["position"]["1"], [0, 1.5, 0])
        self.assertIn("math.sin", anim["bones"]["leftArm"]["rotation"]["0.5"])
        proc = run("anim-validate", self.anim, "--geo", self.geo)
        self.assertIn("OK", proc.stdout)

    def test_unknown_bone_fails_against_geometry(self):
        run("anim-add-keyframe", self.anim, "--bone", "noSuchBone", "--channel", "rotation",
            "--time", "0", "--value", "0,0,0")
        proc = run("anim-validate", self.anim, "--geo", self.geo, expect=1)
        self.assertIn("not in the geometry", proc.stdout)

    def test_length_auto_extends(self):
        run("anim-add-keyframe", self.anim, "--bone", "body", "--channel", "rotation",
            "--time", "3.5", "--value", "0,0,0")
        data = json.loads(self.anim.read_text(encoding="utf-8"))
        self.assertEqual(data["animations"]["animation.ghost.idle"]["animation_length"], 3.5)


class TestScaffoldPack(CliTestCase):
    def test_scaffold_creates_rp_bp_and_copies_files(self):
        anim = self.dir / "ghost.animation.json"
        run("new-anim", anim, "--id", "animation.ghost.idle", "--loop")
        out = self.dir / "GhostPack"
        run("scaffold-pack", out, "--name", "ghost", "--namespace", "wiki",
            "--geo-id", "geometry.ghost", "--anim-id", "animation.ghost.idle",
            "--geo-file", self.geo, "--anim-file", anim)
        for rel in [
            "RP/manifest.json", "BP/manifest.json",
            "RP/entity/ghost.entity.json",
            "RP/models/entity/ghost.geo.json",
            "RP/animations/ghost.animation.json",
        ]:
            self.assertTrue((out / rel).exists(), rel)
        entity = json.loads((out / "RP/entity/ghost.entity.json").read_text(encoding="utf-8"))
        desc = entity["minecraft:entity"]["description"]
        self.assertEqual(desc["identifier"], "wiki:ghost")
        self.assertEqual(desc["geometry"]["default"], "geometry.ghost")


if __name__ == "__main__":
    unittest.main()
