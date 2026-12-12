"""Offline validation of pose-specific Hero structure references."""
import json
from pathlib import Path
import unittest

import yaml


PROJECT = Path(__file__).resolve().parents[2]


class PoseSpecificReferenceTests(unittest.TestCase):
    def test_manifest_has_all_required_pose_references(self):
        path = (
            PROJECT
            / "Shared/outputs/drafts/hero_pose_retarget_20261211/manifest.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(data["all_required_present"])
        self.assertEqual(data["required_missing"], [])
        self.assertEqual(data["pose_specific_count"], 6)
        self.assertEqual(
            [item["ordinal"] for item in data["records"]],
            [6, 14, 20, 22, 23, 27],
        )

    def test_human_retarget_receipts_preserve_target_bone_lengths(self):
        for relative in (
            "lappland_the_decadenza_image14_lunge",
            "mizuki_image27_jumping",
        ):
            receipt = json.loads(
                (
                    PROJECT
                    / "Shared/outputs/drafts/hero_pose_retarget_20261211"
                    / relative
                    / "receipt.json"
                ).read_text(encoding="utf-8")
            )
            self.assertEqual(receipt["target_detail_level"], "fine_v3")
            self.assertLessEqual(receipt["max_angular_error_degrees"], 1.0)
            self.assertTrue(receipt["alignments"])

    def test_corrected_fatalis_is_registered_and_short_forelimbed(self):
        spec = json.loads(
            (
                PROJECT
                / "Shared/assets/rigs/library/dragon_fatalis_v1.rig.json"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(spec["anatomy_signature"]["fore_leg_length_scale"], 0.72)
        self.assertEqual(spec["anatomy_signature"]["fore_thickness_scale"], 0.58)
        lengths = {item["name"]: item["length"] for item in spec["bones"]}
        fore = sum(lengths[name] for name in (
            "upper.fore.L", "lower.fore.L", "paw.fore.L",
        ))
        hind = sum(lengths[name] for name in (
            "upper.hind.L", "lower.hind.L", "paw.hind.L",
        ))
        self.assertLess(fore / hind, 0.60)

    def test_dragon_chain_candidates_cover_full_spine_and_neck(self):
        cases = {
            22: {
                "pose": "fatalis_image22_v3/pose.json",
                "receipt": "fatalis_image22_v3/structure.structure.json",
                "spine_count": 7,
                "neck_count": 9,
            },
            23: {
                "pose": "mizutsune_image23_v3/pose.json",
                "receipt": "mizutsune_image23_v3/structure.structure.json",
                "spine_count": 10,
                "neck_count": 9,
            },
        }
        root = PROJECT / "Shared/outputs/drafts/hero_pose_retarget_20261211"
        for ordinal, item in cases.items():
            pose = json.loads((root / item["pose"]).read_text(encoding="utf-8"))
            receipt = json.loads(
                (root / item["receipt"]).read_text(encoding="utf-8")
            )
            spine = sorted([
                name for name in pose["bones"]
                if name.startswith("spine.")
            ]) + ["chest"]
            neck = sorted([
                name for name in pose["bones"]
                if name.startswith("neck.")
            ]) + ["head"]
            self.assertEqual(len(spine), item["spine_count"], ordinal)
            self.assertEqual(len(neck), item["neck_count"], ordinal)
            self.assertEqual(
                set(pose["chain_validation"]),
                {"spine", "neck"},
                ordinal,
            )
            self.assertTrue(receipt["show_body_envelope"], ordinal)

    def test_mizutsune_registration_template_is_compact(self):
        catalog = yaml.safe_load(
            (
                PROJECT / "Shared/assets/rigs/hero_body_types.yaml"
            ).read_text(encoding="utf-8")
        )
        params = catalog["body_types"]["dragon_mizutsune_v1"]["params"]
        self.assertEqual(params["body_length"], 2.85)
        self.assertEqual(params["neck_length"], 0.88)
        self.assertGreaterEqual(
            params["head_profile"]["skull_width_factor"],
            0.225,
        )


if __name__ == "__main__":
    unittest.main()
