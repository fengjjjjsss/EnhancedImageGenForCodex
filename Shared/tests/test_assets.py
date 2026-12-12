import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Shared/scripts"))
from asset_lib import FIELDS, KINDS, resolve_asset, inside
from register_asset import register
from validate_assets import validate
from prepare_references import prepare

class AssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for kind, folder in KINDS.items():
            directory = self.root / "assets" / folder
            (directory / "_template").mkdir(parents=True)
            self.save(directory / "registry.yaml", {"schema_version": 1, "assets": []})
            profile = dict.fromkeys(FIELDS[kind], "")
            for key in {"character": ["clothing", "accessories", "palette", "immutable_traits", "mutable_traits"], "style": ["palette", "avoid", "use_cases"], "pose": ["strict_features"]}[kind]:
                profile[key] = []
            for key in {"character": ["hair"], "style": ["output", "backend"], "pose": ["extensions"]}[kind]:
                profile[key] = {}
            if kind == "character":
                profile["default_style"] = None
            profile.update(schema_version=1, kind=kind, id="template", name="Template", version="1.0.0", references=[])
            self.save(directory / "_template" / "profile.yaml", profile)

    def save(self, path, data):
        path.write_text(yaml.safe_dump(data), encoding="utf-8")

    def add_reference(self, kind, asset_id):
        directory = register(self.root, kind, asset_id, asset_id)
        image = directory / "references" / "test.png"
        Image.new("RGB", (12, 8), "red").save(image)
        path = directory / "profile.yaml"
        profile = yaml.safe_load(path.read_text())
        profile["references"] = [{"path": image.relative_to(self.root).as_posix(), "purpose": kind + " only", "priority": 0, "approved": True}]
        self.save(path, profile)
        return path, profile

    def test_registration_read_and_collision(self):
        for kind in KINDS:
            register(self.root, kind, "first", "First")
            self.assertEqual(resolve_asset(self.root, kind + ":first")["id"], "first")
            with self.assertRaises(ValueError):
                register(self.root, kind, "first", "Duplicate")
        self.assertEqual(validate(self.root), [])

    def test_bad_ids_and_escape(self):
        for bad in ["../evil", "CON", "con", "nul", "com1", "_template", "a/b", "", "first.second"]:
            with self.assertRaises(ValueError):
                register(self.root, "character", bad, "Bad")
        with self.assertRaises(ValueError):
            inside(self.root, "../outside.png")

    def test_independent_combination_contact_sheet(self):
        selectors = []
        for kind in KINDS:
            self.add_reference(kind, "first")
            selectors.append(kind + ":first")
        output, manifest = prepare(self.root, selectors, [], self.root / "sheet.png", 2, 64)
        import json
        data = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(len(data["references"]), 3)
        self.assertEqual({e["asset"] for e in data["references"]}, set(selectors))
        with Image.open(output) as image:
            self.assertEqual(image.size, (128, 208))
        with self.assertRaises(ValueError):
            prepare(self.root, selectors, [], output)
        self.assertEqual(validate(self.root), [])

    def test_missing_and_invalid_reference_and_approval(self):
        path, profile = self.add_reference("character", "first")
        source = self.root / profile["references"][0]["path"]
        source.unlink()
        self.assertTrue(any("missing image" in e for e in validate(self.root)))
        source.write_text("not an image")
        self.assertTrue(any("Invalid" in e for e in validate(self.root)))
        Image.new("RGB", (4, 4)).save(source)
        profile["references"][0]["approved"] = False
        self.save(path, profile)
        self.assertTrue(any("approved" in e for e in validate(self.root)))

    def test_invalid_yaml_and_orphan_and_duplicate(self):
        path = self.root / "assets" / "characters" / "registry.yaml"
        path.write_text("assets: [", encoding="utf-8")
        self.assertTrue(validate(self.root))
        self.save(path, {"schema_version": 1, "assets": []})
        (path.parent / "orphan").mkdir()
        self.assertTrue(any("Unregistered" in e for e in validate(self.root)))
        register(self.root, "pose", "first", "First")
        pose_registry = self.root / "assets" / "poses" / "registry.yaml"
        data = yaml.safe_load(pose_registry.read_text())
        data["assets"].append(data["assets"][0])
        self.save(pose_registry, data)
        self.assertTrue(any("Duplicate" in e for e in validate(self.root)))

    def test_missing_fields_and_bad_reference_types(self):
        path, profile = self.add_reference("style", "first")
        del profile["linework"]
        profile["references"][0]["priority"] = True
        self.save(path, profile)
        errors = validate(self.root)
        self.assertTrue(any("linework" in e for e in errors))
        self.assertTrue(any("priority" in e for e in errors))

    def test_empty_reference_and_no_source_overwrite(self):
        register(self.root, "pose", "first", "First")
        with self.assertRaises(ValueError):
            prepare(self.root, ["pose:first"], [], self.root / "empty.png")
        path = self.root / "input.png"
        Image.new("RGB", (4, 4)).save(path)
        with self.assertRaises(ValueError):
            prepare(self.root, [], [path], path)
        self.assertTrue(path.exists())

if __name__ == "__main__":
    unittest.main()
