"""Compatibility audit must not silently reuse an unrelated species skeleton."""
from pathlib import Path
import hashlib
import shutil
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import subject_rigs


class SubjectRigTests(unittest.TestCase):
    def fixture(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        files = [
            subject_rigs.BINDINGS,
            'Shared/assets/rigs/hero_body_types.yaml',
            'Shared/assets/rigs/three_layer/catalog.yaml',
            'assets/characters/registry.yaml',
        ]
        catalog = yaml.safe_load((ROOT / subject_rigs.BINDINGS).read_text(encoding='utf-8'))
        files += [item['profile_path'] for item in catalog['subjects'].values()]
        for rel in files:
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, target)
        # Tiny deterministic stand-in: these tests check binding integrity, not Blender.
        for item in catalog['subjects'].values():
            for key in ['template_path', 'legacy_template_path']:
                if item.get(key):
                    target = root / item[key]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b'pinned-template')
                    item[key.replace('_path', '_sha256')] = hashlib.sha256(target.read_bytes()).hexdigest()
        self.write(root, catalog)
        return root, catalog

    def write(self, root, catalog):
        (root / subject_rigs.BINDINGS).write_text(yaml.safe_dump(catalog), encoding='utf-8')

    def test_all_registered_subjects_have_candidate_bindings_and_limits(self):
        entries = subject_rigs.list_subject_rigs(ROOT)
        self.assertEqual(len(entries), 17)
        self.assertEqual(subject_rigs.validate_subject_bindings(ROOT), [])
        for entry in entries:
            self.assertEqual(entry['status'], 'candidate')
            self.assertTrue(entry['limitations'])
            self.assertTrue(entry['required_adjustments'])
            self.assertTrue(entry['profile_sha256'])
            self.assertIn('body_type_id', entry['detailed_rig'])
            self.assertEqual(entry['detailed_rig']['subject_id'], entry['subject_id'])
            self.assertEqual(entry['three_layer']['subject_id'], entry['subject_id'])

    def test_mizutsune_never_inherits_wings_or_human_actions(self):
        item = subject_rigs.resolve_subject_rig(ROOT, 'mizutsune_wilds')
        self.assertEqual((item['locomotor_legs'], item['wings'], item['tail_count']), (4, 0, 1))
        self.assertEqual(item['rig_type'], 'quadruped_wingless_v1')
        self.assertIsNone(item['legacy_template_path'])
        self.assertIsNone(item['action_adapter'])
        self.assertFalse(item['registered_actions_supported'])
        for name in ['velkhana', 'primordial_malzeno', 'ruiner_nergigante', 'fatalis']:
            winged = subject_rigs.resolve_subject_rig(ROOT, name)
            self.assertEqual(winged['wings'], 2)
            self.assertEqual(winged['rig_type'], 'quadruped_winged_v1')
            self.assertFalse(winged['registered_actions_supported'])

    def test_missing_binding_and_unknown_subject_fail_explicitly(self):
        root, catalog = self.fixture()
        del catalog['subjects']['mizuki']
        self.write(root, catalog)
        self.assertTrue(any('no reviewed rig binding' in error for error in subject_rigs.validate_subject_bindings(root)))
        with self.assertRaisesRegex(ValueError, 'Unregistered'):
            subject_rigs.resolve_subject_rig(root, 'unknown')

    def test_profile_or_template_drift_is_rejected(self):
        root, catalog = self.fixture()
        path = root / catalog['subjects']['mizuki']['profile_path']
        path.write_bytes(path.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'profile changed'):
            subject_rigs.resolve_subject_rig(root, 'mizuki')
        target = root / catalog['subjects']['makoto_yuki']['template_path']
        target.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'template changed'):
            subject_rigs.resolve_subject_rig(root, 'makoto_yuki')

    def test_topology_mismatch_and_nonhuman_action_inheritance_are_rejected(self):
        root, catalog = self.fixture()
        catalog['subjects']['mizutsune_wilds']['wings'] = 2
        self.write(root, catalog)
        with self.assertRaisesRegex(ValueError, 'limb count mismatch'):
            subject_rigs.resolve_subject_rig(root, 'mizutsune_wilds')
        catalog['subjects']['mizutsune_wilds']['wings'] = 0
        catalog['subjects']['mizutsune_wilds']['registered_actions_supported'] = True
        self.write(root, catalog)
        with self.assertRaisesRegex(ValueError, 'cannot inherit'):
            subject_rigs.resolve_subject_rig(root, 'mizutsune_wilds')
        catalog['subjects']['mizutsune_wilds']['registered_actions_supported'] = False
        catalog['subjects']['mizutsune_wilds']['rig_type'] = 'quadruped_winged_v1'
        self.write(root, catalog)
        with self.assertRaisesRegex(ValueError, 'incompatible with reviewed topology'):
            subject_rigs.resolve_subject_rig(root, 'mizutsune_wilds')


if __name__ == '__main__':
    unittest.main()
