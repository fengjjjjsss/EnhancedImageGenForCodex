"""Offline tests for reusable generation anatomy and costume contracts."""
import importlib.util
import json
from pathlib import Path
import unittest

from PIL import Image


PROJECT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "generation_contract",
    PROJECT / "ChatGPTWeb/scripts/generation_contract.py",
)
contracts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contracts)


class GenerationContractTests(unittest.TestCase):
    def test_config_validates_against_registered_heroes(self):
        self.assertEqual(contracts.validate_config(PROJECT), [])

    def test_fatalis_contract_exports_short_forelimb_rule(self):
        contract = contracts.resolve_contract(PROJECT, "fatalis")
        text = contracts.render_prompt_block(
            contract,
            pose_specific=False,
            back_reference_supplied=False,
        )
        self.assertIn("前肢短而低", text)
        self.assertIn("中性检查姿态", text)
        self.assertIn("oversized_long_forelimbs", text)

    def test_humanoid_contract_counts_five_fingers_and_talulah_arm(self):
        mizuki = contracts.resolve_contract(PROJECT, "mizuki")
        self.assertIn("每只完整手恰好五根手指", "\n".join(mizuki["prompt_constraints"]))
        talulah = contracts.resolve_contract(PROJECT, "talulah")
        text = "\n".join(talulah["prompt_constraints"])
        self.assertIn("只有一条完整手臂", text)
        self.assertIn("另一侧必须是空袖", text)

    def test_back_crop_manifest_covers_all_heroes_and_hashes_match(self):
        manifest_path = (
            PROJECT
            / "Shared/outputs/drafts/hero_rig_library/"
            "turnaround_back_crops_20261211/manifest.json"
        )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["assets"]), 17)
        for item in manifest["assets"]:
            path = PROJECT / item["crop"]
            self.assertTrue(path.is_file(), item["subject_id"])
            self.assertEqual(contracts._digest(path), item["crop_sha256"])
            with Image.open(path) as image:
                image.load()
                self.assertEqual(list(image.size), item["crop_size"])

    def test_unknown_subject_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unregistered subject"):
            contracts.resolve_contract(PROJECT, "not_a_hero")


if __name__ == "__main__":
    unittest.main()
