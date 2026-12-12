import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_hero_showcase as showcase


class ShowcaseAssetSelectionTests(unittest.TestCase):
    def test_revised_crop_wins_and_stale_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "hero_registration_turnaround_demo_20261210_r2/originals/pic.png"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"turnaround")

            def manifest(revision):
                directory = root / f"turnaround_front_crops_20261211_v{revision}"
                directory.mkdir()
                crop = directory / "demo.png"
                crop.write_bytes(f"crop-{revision}".encode())
                path = directory / "manifest.json"
                path.write_text(json.dumps({
                    "schema_version": 1,
                    "assets": [{
                        "subject_id": "demo",
                        "reference_set": "base",
                        "role": "front_view_crop_from_latest_clean_turnaround",
                        "source": source.relative_to(root).as_posix(),
                        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                        "crop": crop.relative_to(root).as_posix(),
                        "crop_sha256": hashlib.sha256(crop.read_bytes()).hexdigest(),
                    }],
                }), encoding="utf-8")
                return path.relative_to(root).as_posix()

            plans = {"registration_crop_manifests": [manifest(2), manifest(1)]}
            with patch.object(showcase, "ROOT", root):
                candidates = showcase.registration_crops(plans)
                chosen = showcase.select_crop(candidates, "demo", "front", {"reference_set": "base"})
                self.assertEqual(chosen["manifest"], plans["registration_crop_manifests"][0])
                with self.assertRaisesRegex(ValueError, "no registered front"):
                    showcase.select_crop(candidates, "demo", "front", {"reference_set": "alternate"})
                source.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError, "hash mismatch"):
                    showcase.select_crop(candidates, "demo", "front", {"reference_set": "base"})
