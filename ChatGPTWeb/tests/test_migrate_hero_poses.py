import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import migrate_hero_poses as migration


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.pose = {"schema_version": 1, "bones": {"neck.01": [1, 2, 3]}, "use_limb_ik": False}

    def test_fk_preserves_exact_channels_and_chain_limits_without_filling_missing_bones(self):
        source = dict(self.pose, locations={"root": [0, 0.25, 0]},
                      chain_validation={"neck": {"max_joint_delta_deg": 8}}, note="turn")
        self.assertEqual(migration.motion_intent(source), {
            "schema_version": 2, "rotations": {"neck.01": [1, 2, 3]},
            "root_translation": [0, 0.25, 0], "chain_validation": source["chain_validation"],
            "semantic": "turn",
        })
        self.assertEqual(source["schema_version"], 1)

    def test_explicit_resampling_preserves_integrated_angles_and_rejects_holes(self):
        keys = [f'neck.{i:02}' for i in range(1, 8)]
        rotations = {k: [i, 0, -i] for i, k in enumerate(keys[:4], 1)}
        rotations['head'] = [1, 0, 0]
        info = migration.resample_chain(rotations, keys, 'head')
        self.assertEqual(len(info['source']), 4)
        self.assertAlmostEqual(sum(rotations[k][0] for k in keys), 10)
        self.assertTrue(all(rotations[k][0] > 0 for k in keys))
        del rotations[keys[1]]
        with self.assertRaises(ValueError):
            migration.resample_chain(rotations, keys, 'head')

    def test_no_lossy_conversion(self):
        for changes in ({"use_limb_ik": True}, {"use_limb_ik": None}, {"bones": {}},
                        {"locations": {"hand.L": [0, 1, 0]}}, {"geometry": "replacement"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                migration.motion_intent(dict(self.pose, **changes))

    def test_existing_intent_keeps_contact_goals(self):
        intent = {"schema_version": 2, "contacts": {"foot.L": [0, 1, 0]}}
        self.assertEqual(migration.motion_intent(intent), intent)

    def test_invalid_source_blocks_whole_plan_and_preserves_history(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(migration, "ROOT", Path(tmp).resolve()):
            root = migration.ROOT
            plan = root / "old.yaml"
            history = {"schema_version": 1, "shots": [{"ordinal": 1, "pose_specific_required": True}]}
            plan.write_text(yaml.safe_dump(history), encoding="utf-8")
            out = root / "ChatGPTWeb/outputs/drafts/test"
            report = migration.migrate(plan, out)
            self.assertEqual(report["errors"][0]["ordinal"], 1)
            self.assertEqual(report["validated"], 0)
            self.assertFalse((out / "showcase.yaml").exists())
            self.assertEqual(yaml.safe_load(plan.read_text(encoding="utf-8")), history)
            self.assertEqual(json.loads((out / "manifest.json").read_text(encoding="utf-8")), report)
            with self.assertRaises(FileExistsError):
                migration.migrate(plan, out)
            with self.assertRaises(ValueError):
                migration.migrate(plan, root / "other")

    def test_receipt_camera_and_neutral_shots_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(migration, "ROOT", Path(tmp).resolve()):
            root = migration.ROOT
            image = root / "old.png"
            image.write_bytes(b"legacy")
            migration.write_json(root / "pose.json", self.pose)
            migration.write_json(root / "old.structure.json", {
                "output": "old.png", "output_sha256": migration.digest(image),
                "camera_position": [4, 5, 6], "target": [0, 0, 1], "resolution": 1024,
            })
            shot = {"ordinal": 1, "subject_id": "demo", "run": "demo_20261211", "camera": [1, 2, 3],
                    "target": [0, 0, 0], "pose_source": "pose.json", "pose_reference": "old.png",
                    "pose_receipt": "old.structure.json"}
            neutral = {"ordinal": 2, "subject_id": "demo"}
            plan = root / "old.yaml"
            plan.write_text(yaml.safe_dump({"schema_version": 1, "shots": [shot, neutral]}), encoding="utf-8")
            out = root / "ChatGPTWeb/outputs/drafts/test"
            with patch.object(migration.hero_rig_library, "instantiate_subject", return_value={"output": "a.blend"}), \
                 patch.object(migration, "invoke", side_effect=[
                     {"output": "new.png", "receipt": "new.structure.json"}, {"validated": 2}]) as invoke:
                report = migration.migrate(plan, out)
            self.assertIn("--validate-only", invoke.call_args.args)
            self.assertEqual(report["validated"], 2)
            self.assertTrue(report["records"][0]["camera_changed"])
            rebuilt, unchanged = yaml.safe_load((out / "showcase.yaml").read_text(encoding="utf-8"))["shots"]
            self.assertEqual(unchanged, neutral)
            self.assertEqual(rebuilt["camera"], [4, 5, 6])
            self.assertEqual(rebuilt["target"], [0, 0, 1])
            self.assertTrue(rebuilt["continuous_envelope_required"])
            self.assertEqual(rebuilt["pose_reference"], "new.png")
            self.assertEqual(image.read_bytes(), b"legacy")


if __name__ == "__main__":
    unittest.main()
