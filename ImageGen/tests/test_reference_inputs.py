"""Three-role preparation tested with isolated fixtures, not generated artwork."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
sys.path.insert(0, str(ROOT / 'ImageGen/scripts'))
from register_asset import register
from asset_lib import load_yaml, resolve_subject
from subject_assets import export_subject
from structure_assets import register as register_structure, DIRECTORY
from reference_inputs import build_bundle, validate_bundle, save_bundle
import task_record


class ReferenceInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'templates', self.root / 'templates')
        (self.root / 'ImageGen').mkdir()
        shutil.copy2(ROOT / 'ImageGen/prompt_template.md', self.root / 'ImageGen/prompt_template.md')
        from init_library import initialize
        initialize(self.root)
        self.paths = {
            'subject': register(self.root, 'character', 'subject', 'Generic monster'),
            'style': register(self.root, 'style', 'style', 'Style'),
            'structure': register_structure(self.root, 'structure', 'creature', 'Creature structure'),
        }
        for role, color in [('subject', 'red'), ('style', 'blue'), ('structure', 'green')]:
            directory = self.paths[role]
            image = directory / 'references/test.png'
            Image.new('RGB', (12, 8), color).save(image)
            self.set_reference(role, image)

    def save_profile(self, role, profile):
        (self.paths[role] / 'profile.yaml').write_text(yaml.safe_dump(profile, allow_unicode=True, sort_keys=False), encoding='utf-8')

    def profile(self, role):
        return load_yaml(self.paths[role] / 'profile.yaml')

    def set_reference(self, role, image):
        profile = self.profile(role)
        profile['reference_images' if role == 'structure' else 'references'] = [{'path': image.relative_to(self.root).as_posix(), 'purpose': role + ' only', 'priority': 0, 'approved': True, 'provenance': {'source_url': 'test:fixture', 'author': 'test', 'license': 'test fixture only', 'license_url': 'test:fixture', 'checked_at': '2026-12-08', 'license_status': 'verified'}}]
        if role == 'subject':
            profile['appearance'] = 'Four-legged creature, two wings; preserve identity limb count'
        self.save_profile(role, profile)

    def build(self, **options):
        return build_bundle(self.root, 'subject', 'style', 'structure', 'Test request', **options)

    def test_fresh_library_to_web_receipt(self):
        from ChatGPTWeb.scripts import web_task
        from init_library import initialize
        initialize(self.root)
        directory, _ = save_bundle(self.root, self.build())
        vendor = Path('ChatGPTWeb/vendor/codex-with-chatimage/scripts/verify_image.py')
        (self.root / vendor).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / vendor, self.root / vendor)
        task = web_task.prepare(directory / 'reference_bundle.json', 'first', root=self.root)
        web_task.verify_task(task, self.root)
        image = self.root / 'test.png'
        Image.new('RGB', (12, 12), 'yellow').save(image)
        web_task.collect(task, image, '01', task.parent / 'prompt.txt', root=self.root)
        self.assertTrue((task.parent / 'turns/01.json').is_file())
        catalog = self.root / 'Shared/assets/rigs/hero_body_types.yaml'
        catalog.unlink()
        initialize(self.root)
        self.assertFalse(catalog.exists())
        with self.assertRaises(ValueError):
            web_task.verify_task(task, self.root)

    def test_three_roles_order_and_dimension_priority(self):
        bundle = self.build()
        self.assertTrue(bundle['full_three_image_roles'])
        self.assertFalse(bundle['experimental'])
        self.assertEqual([x['role'] for x in bundle['references']], ['subject', 'style', 'structure'])
        self.assertEqual([x['image_number'] for x in bundle['references']], [1, 2, 3])
        self.assertIn('解剖拓扑以主体为准', bundle['tool_arguments']['prompt'])
        self.assertIn('Four-legged creature', bundle['tool_arguments']['prompt'])
        self.assertNotIn('num_last_images_to_include', bundle['tool_arguments'])
        self.assertEqual(bundle['execution_status'], 'not_called')

    def test_explicit_reference_set_overlays_clothes_without_changing_identity(self):
        profile = self.profile('subject')
        profile['reference_sets'] = {'combat': {'name': 'Combat outfit', 'description': 'Chosen combat outfit, identity unchanged', 'references': profile['references'], 'visual_overrides': {'clothing': ['chosen jacket'], 'accessories': []}}}
        self.save_profile('subject', profile)
        bundle = self.build(subject_reference_set='combat')
        self.assertEqual(bundle['subject_reference_set'], 'combat')
        self.assertIn('chosen jacket', bundle['tool_arguments']['prompt'])
        self.assertEqual(self.profile('subject')['clothing'], profile['clothing'])
        self.assertEqual(resolve_subject(self.root, 'subject', 'combat')['immutable_traits'], profile['immutable_traits'])
        exported = export_subject(self.root, 'subject', 'combat')
        self.assertEqual(exported['profile']['clothing'], ['chosen jacket'])
        self.assertFalse(exported['generation_invoked'])
        self.assertEqual(exported['references'][0]['absolute_path'], bundle['tool_arguments']['referenced_image_paths'][0])
        directory, path = save_bundle(self.root, bundle)
        self.assertEqual(load_yaml(path)['subject_reference_set'], 'combat')

    def test_reference_set_cannot_replace_immutable_identity_and_missing_set_fails(self):
        profile = self.profile('subject')
        profile['reference_sets'] = {'bad': {'name': 'Bad set', 'description': 'Bad override', 'references': profile['references'], 'visual_overrides': {'hair': {'color': 'other identity'}}}}
        self.save_profile('subject', profile)
        with self.assertRaises(ValueError):
            self.build(subject_reference_set='bad')
        profile.pop('reference_sets')
        self.save_profile('subject', profile)
        with self.assertRaises(ValueError):
            self.build(subject_reference_set='missing')

    def test_hexapodal_subject_rejects_human_and_wyvern_structures(self):
        profile = self.profile('subject')
        profile['anatomy'] = {'human_pose_compatible': False, 'locomotor_legs': 4, 'wings': 2}
        self.save_profile('subject', profile)
        register_structure(self.root, 'human', 'humanoid', 'Human structure')
        with self.assertRaisesRegex(ValueError, 'human skeleton'):
            build_bundle(self.root, 'subject', 'style', 'human', 'Test request')
        structure = self.profile('structure')
        structure['tags'] = ['wyvern']
        self.save_profile('structure', structure)
        with self.assertRaisesRegex(ValueError, 'forelimb-wing'):
            self.build()

    def test_legacy_reference_purpose_does_not_override_current_role(self):
        profile = self.profile('subject')
        profile['references'][0]['purpose'] = 'OLD MIXED USE: identity and style and action'
        self.save_profile('subject', profile)
        bundle = self.build()
        self.assertIn('OLD MIXED USE', bundle['references'][0]['source_purpose'])
        self.assertNotIn('OLD MIXED USE', bundle['tool_arguments']['prompt'])

    def test_missing_style_requires_explicit_text_mode(self):
        profile = self.profile('style')
        profile['references'] = []
        self.save_profile('style', profile)
        with self.assertRaises(ValueError):
            self.build()
        bundle = self.build(allow_text_style=True)
        self.assertFalse(bundle['full_three_image_roles'])
        self.assertEqual(bundle['role_counts']['style'], 0)
        self.assertTrue(bundle['warnings'])

    def test_text_structure_baseline_is_not_full_three_image_acceptance(self):
        baseline = self.build(structure_text_only=True)
        controlled = self.build()
        self.assertFalse(baseline['full_three_image_roles'])
        self.assertEqual(baseline['structure_mode'], 'text_only_baseline')
        self.assertEqual(baseline['role_counts']['structure'], 0)
        self.assertEqual(baseline['tool_arguments']['referenced_image_paths'], controlled['tool_arguments']['referenced_image_paths'][:-1])
        self.assertTrue(validate_bundle(self.root, baseline))

    def test_candidate_structure_is_opt_in_and_never_approved(self):
        profile = self.profile('structure')
        ref = profile['reference_images'].pop()
        ref.update(approved=False)
        profile['candidates'] = [ref]
        self.save_profile('structure', profile)
        with self.assertRaises(ValueError):
            self.build()
        bundle = self.build(allow_candidates=True)
        self.assertTrue(bundle['experimental'])
        self.assertFalse(bundle['references'][-1]['approved'])
        self.assertFalse(self.profile('structure')['reference_images'])

    def test_unknown_candidate_license_is_not_used(self):
        profile = self.profile('structure')
        ref = profile['reference_images'].pop()
        ref.update(approved=False)
        ref['provenance']['license_status'] = 'unknown'
        profile['candidates'] = [ref]
        self.save_profile('structure', profile)
        with self.assertRaises(ValueError):
            self.build(allow_candidates=True)

    def test_bundle_cannot_promote_candidate_or_hide_changed_registration(self):
        profile = self.profile('structure')
        ref = profile['reference_images'].pop()
        ref['approved'] = False
        profile['candidates'] = [ref]
        self.save_profile('structure', profile)
        bundle = self.build(allow_candidates=True)
        bundle['references'][-1].update(approved=True, selection_status='approved')
        bundle['experimental'] = False
        with self.assertRaisesRegex(ValueError, 'approval collection'):
            validate_bundle(self.root, bundle)
        bundle = self.build(allow_candidates=True)
        profile['version'] = '1.0.1'
        self.save_profile('structure', profile)
        with self.assertRaisesRegex(ValueError, 'versions changed'):
            validate_bundle(self.root, bundle)

    def test_duplicate_pixels_across_roles_rejected(self):
        shutil.copy2(self.paths['subject'] / 'references/test.png', self.paths['style'] / 'references/test.png')
        with self.assertRaisesRegex(ValueError, 'Duplicate image content'):
            self.build()

    def test_changed_image_after_prepare_rejected(self):
        bundle = self.build()
        Image.new('RGB', (12, 8), 'yellow').save(self.paths['subject'] / 'references/test.png')
        with self.assertRaises(ValueError):
            validate_bundle(self.root, bundle)

    def test_bad_order_and_role_count_rejected(self):
        bundle = self.build()
        bundle['tool_arguments']['referenced_image_paths'].reverse()
        with self.assertRaises(ValueError):
            validate_bundle(self.root, bundle)
        bundle = self.build()
        bundle['role_counts']['style'] = 0
        with self.assertRaises(ValueError):
            validate_bundle(self.root, bundle)

    def test_subject_cannot_be_silently_replaced_with_candidate(self):
        profile = self.profile('subject')
        profile['candidates'] = profile.pop('references')
        profile['references'] = []
        self.save_profile('subject', profile)
        with self.assertRaises(ValueError):
            self.build(allow_candidates=True)

    def test_saved_preparation_has_no_claimed_generation(self):
        directory, path = save_bundle(self.root, self.build())
        record = load_yaml(path)
        self.assertEqual(record['status'], 'prepared')
        self.assertIsNone(record['engine'])
        self.assertEqual(record['outputs'], [])
        self.assertEqual(record['structure_id'], 'structure')
        self.assertFalse(record['user_confirmed'])
        task_record.validate(record, self.root)
        persisted = json.loads((directory / 'reference_bundle.json').read_text(encoding='utf-8'))
        self.assertTrue(validate_bundle(self.root, persisted))
        self.assertEqual(list((directory / 'raw').iterdir()), [])

    def test_failed_record_publish_leaves_no_partial_record_or_draft(self):
        with patch.object(Path, 'replace', side_effect=OSError('simulated publish failure')):
            with self.assertRaises(OSError):
                save_bundle(self.root, self.build())
        self.assertEqual(list((self.root / 'ImageGen/outputs/records').glob('*.yaml')), [])
        self.assertEqual(list((self.root / 'ImageGen/outputs/drafts').iterdir()), [])


if __name__ == '__main__':
    unittest.main()
