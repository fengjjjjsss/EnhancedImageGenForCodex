"""Regression tests for cache invalidation, batching and output ownership."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("batch", ROOT / "Shared/scripts/export_blender_batch.py")
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


class BatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        roots = patch.multiple(batch, ROOT=self.root, DRAFTS=self.root / "drafts")
        roots.start()
        self.addCleanup(roots.stop)
        self.blender = self.root / "blender.exe"
        self.blender.touch()
        self.shots = []
        for name in ("A", "B"):
            (self.root / f"{name}.blend").write_bytes(b"scene")
            self.shots.append(dict(id=name, blend=f"{name}.blend", frame=1, resolution=[32, 18]))
        self.config = dict(output="drafts/check", shots=self.shots)
        mock = patch.object(batch.subprocess, "run", side_effect=self.fake_blender)
        self.spawn = mock.start()
        self.addCleanup(mock.stop)

    @staticmethod
    def fake_blender(cmd, **kwargs):
        for job in json.loads(Path(cmd[-1]).read_text("utf-8")):
            Image.new("RGB", tuple(job["spec"]["shot"]["resolution"])).save(job["target"])

    def export(self):
        return batch.run(self.config, self.blender)

    def test_batch_and_hit(self):
        self.assertEqual(self.export()["rendered"], 2)
        self.shots.reverse()
        self.assertEqual(self.export()["cached"], 2)
        self.spawn.assert_called_once()

    def test_source_dependency_and_settings(self):
        texture = self.root / "texture.png"
        texture.touch()
        self.shots[0]["dependencies"] = [texture.name]
        initial = self.export()
        texture.write_bytes(b"new")
        self.assertEqual(self.export()["rendered"], 1)
        (self.root / "B.blend").write_bytes(b"other")
        self.assertEqual(self.export()["rendered"], 1)
        for key, value in dict(frame=2, camera="other", scene="S", resolution=[64, 36], xray=True).items():
            self.shots[0][key] = value
            self.assertEqual(self.export()["rendered"], 1)
        self.assertTrue((self.root / initial["shots"][0]["png"]).exists())

    def test_preserve_manual_edits(self):
        target = self.root / self.export()["shots"][0]["png"]
        target.write_bytes(b"manual")
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(target.read_bytes(), b"manual")

    def test_source_changed_during_render(self):
        def change_source(cmd, **kwargs):
            self.fake_blender(cmd, **kwargs)
            (self.root / "B.blend").write_bytes(b"changed")
        self.spawn.side_effect = change_source
        with self.assertRaisesRegex(RuntimeError, "Source changed"):
            self.export()
        self.assertFalse(list(self.root.rglob("manifest.json")))

    def test_redirected_drafts(self):
        original = Path.resolve
        with patch.object(Path, "resolve", lambda path: self.root.parent if path == batch.DRAFTS else original(path)):
            with self.assertRaisesRegex(ValueError, "Redirected"):
                self.export()
        self.spawn.assert_not_called()

    def test_reject_unsafe_config(self):
        for path in ("drafts/../outside", "../drafts", str(self.root / "drafts/check")):
            with self.assertRaises(ValueError):
                batch.plan(dict(self.config, output=path), self.blender)
        for name in ("a", "../outside"):
            self.shots[1]["id"] = name
            with self.assertRaises(ValueError):
                self.export()
        self.spawn.assert_not_called()


if __name__ == "__main__":
    unittest.main()
