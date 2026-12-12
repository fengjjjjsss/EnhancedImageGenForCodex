"""Offline readiness failure cases; these do not test real ComfyUI inference."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ComfyUI/scripts"))
import comfyui_preflight as probe


class PreflightTests(unittest.TestCase):
    def test_refuses_nonlocal_or_nonbase_url(self):
        for url in ("https://example.com", "http://127.0.0.1:8188/prompt", "http://u:p@localhost"):
            with self.assertRaises(ValueError):
                probe.local_url(url)

    def test_connection_failure_is_not_ready(self):
        with patch.object(probe, "read_json", return_value={"ok": False, "error": "offline"}):
            self.assertFalse(probe.inspect_service("http://127.0.0.1:8188")["ready"])

    def test_arbitrary_json_service_is_not_comfyui(self):
        with patch.object(probe, "read_json", return_value={"ok": True, "data": {}}):
            self.assertFalse(probe.inspect_service("http://127.0.0.1:8188")["ready"])

    def test_nodes_do_not_claim_inference(self):
        responses = [{"ok": True, "data": {"system": {}, "devices": []}},
                     {"ok": True, "data": {"CheckpointLoaderSimple": {}}}]
        with patch.object(probe, "read_json", side_effect=responses):
            report = probe.inspect_service("http://localhost:8188/")
        self.assertTrue(report["ready"])
        self.assertFalse(report["object_info"]["core_nodes"]["SetUnionControlNetType"])


if __name__ == "__main__":
    unittest.main()
