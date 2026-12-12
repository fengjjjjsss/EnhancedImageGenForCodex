"""Structure registry rejection, registration and approval gates."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import structure_assets as structures
from asset_lib import library_errors, profile_errors, load_yaml


class StructureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / structures.DIRECTORY
        self.base.mkdir(parents=True)
        self.registry = self.base / 'registry.yaml'
        self.registry.write_text('schema_version: 1\nassets: []\n', encoding='utf-8')

    def test_register_pending_and_duplicate(self):
        directory = structures.register(self.root, 'test_pose', 'humanoid', 'Test pose')
        self.assertEqual(structures.resolve(self.root, 'test_pose')['status'], 'pending')
        self.assertEqual(structures.validate(self.root), [])
        self.assertTrue((directory / 'references').is_dir())
        self.assertFalse((self.base / '.registry.lock').exists())
        with self.assertRaises(ValueError):
            structures.register(self.root, 'test_pose', 'dragon', 'duplicate')

    def test_failed_registry_update_rolls_back_and_unlocks(self):
        with patch.object(structures.os, 'replace', side_effect=OSError('simulated disk failure')):
            with self.assertRaises(OSError):
                structures.register(self.root, 'test_pose', 'humanoid', 'Test pose')
        self.assertFalse((self.base / 'humanoid/test_pose').exists())
        self.assertFalse((self.base / '.registry.lock').exists())
        self.assertEqual(load_yaml(self.registry)['assets'], [])

    def test_pid_write_failure_unlocks(self):
        real_open = Path.open

        class BrokenWrite:
            def __init__(self, stream):
                self.stream = stream
            def __enter__(self):
                return self
            def write(self, value):
                raise OSError('simulated PID write failure')
            def __exit__(self, *args):
                self.stream.close()

        def open_file(path, *args, **kwargs):
            stream = real_open(path, *args, **kwargs)
            return BrokenWrite(stream) if path.name == '.registry.lock' else stream

        with patch.object(Path, 'open', open_file):
            with self.assertRaises(OSError):
                structures.register(self.root, 'test_pose', 'humanoid', 'Test pose')
        self.assertFalse((self.base / '.registry.lock').exists())
        structures.register(self.root, 'test_pose', 'humanoid', 'Test pose')

    def test_invalid_id_type_and_registry_path(self):
        for value in ['../outside', 'con', '']:
            with self.assertRaises(ValueError):
                structures.register(self.root, value, 'humanoid', 'Test pose')
        with self.assertRaises(ValueError):
            structures.register(self.root, 'test_pose', 'unknown', 'Test pose')
        self.registry.write_text('schema_version: 1\nassets:\n- id: escape\n  path: ../escape.yaml\n', encoding='utf-8')
        self.assertTrue(structures.validate(self.root))

    def test_ready_requires_approval_and_verified_source(self):
        directory = structures.register(self.root, 'test_pose', 'humanoid', 'Test pose')
        path = directory / 'profile.yaml'
        profile = load_yaml(path)
        profile['status'] = 'ready'
        self.assertTrue(structures.profile_errors(self.root, profile))
        image = directory / 'references/test.png'
        Image.new('RGB', (8, 8), 'green').save(image)
        ref = {'path': image.relative_to(self.root).as_posix(), 'purpose': 'structure only', 'priority': 0, 'approved': False, 'provenance': {'source_url': 'test:fixture', 'author': 'test', 'license': 'test fixture', 'license_url': 'test:fixture', 'checked_at': '2026-12-08', 'license_status': 'verified'}}
        profile['reference_images'] = [ref]
        self.assertTrue(structures.profile_errors(self.root, profile))
        ref['approved'] = True
        self.assertEqual(structures.profile_errors(self.root, profile), [])
        ref['provenance']['license_status'] = 'unknown'
        self.assertTrue(structures.profile_errors(self.root, profile))

    def test_style_analysis_is_opt_in_and_has_ten_fields(self):
        profile = load_yaml(ROOT / 'assets/styles/_template/profile.yaml')
        profile['id'] = 'test_style'
        profile['name'] = 'Test style'
        self.assertEqual(profile_errors(ROOT, 'style', profile), [])
        profile['analysis_version'] = 2
        self.assertTrue(profile_errors(ROOT, 'style', profile))
        from asset_lib import STYLE_ANALYSIS_FIELDS
        for field in STYLE_ANALYSIS_FIELDS:
            profile[field] = ['test'] if field in {'palette', 'negative_features'} else 'test'
        self.assertEqual(profile_errors(ROOT, 'style', profile), [])
        profile['negative_features'] = 'not a list'
        self.assertTrue(profile_errors(ROOT, 'style', profile))


if __name__ == '__main__':
    unittest.main()
