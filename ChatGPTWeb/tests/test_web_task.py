"""Offline boundary tests; no browser, generator, API or network calls."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

PROJECT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('web_task', PROJECT / 'ChatGPTWeb/scripts/web_task.py')
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)


class WebTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        vendor = self.root / 'ChatGPTWeb/vendor/codex-with-chatimage/scripts/verify_image.py'
        vendor.parent.mkdir(parents=True)
        shutil.copyfile(PROJECT / 'ChatGPTWeb/vendor/codex-with-chatimage/scripts/verify_image.py', vendor)
        self.ref = self.root / 'Shared/assets/reference.png'
        self.ref.parent.mkdir(parents=True)
        Image.new('RGB', (8, 5), 'red').save(self.ref)
        self.download = self.root / 'download.png'
        Image.new('RGB', (12, 9), 'blue').save(self.download)
        self.sent = self.root / 'sent.txt'
        self.sent.write_bytes('实际发送的提示词\r\n'.encode('utf-8'))
        self.source = self.root / 'prepared.json'
        self.prompt = '任务\nImage 1 [subject]：仅用于主体身份\n'
        self.args = {'prompt': self.prompt, 'referenced_image_paths': [str(self.ref)], 'transparent_background': False}
        self.bundle = {'schema_version': 3, 'tool_arguments': self.args, 'references': [
            {'path': 'Shared/assets/reference.png', 'sha256': web.sha(self.ref),
             'image_number': 1, 'role': 'subject', 'purpose': '仅用于主体身份'}]}
        self.save_source()

    def save_source(self, data=None):
        self.source.write_text(json.dumps(data or self.bundle, ensure_ascii=False), encoding='utf-8')

    def prepare(self, run='trial'):
        return web.prepare(self.source, run, root=self.root)

    def collect(self, task, turn='turn_1', parent=None):
        return web.collect(task, self.download, turn, self.sent, parent, root=self.root)

    def test_prepare_bundle_preserves_prompt_and_shared_references(self):
        task = self.prepare()
        data = web.load_json(task)
        self.assertEqual((task.parent / 'prompt.txt').read_bytes(), self.prompt.encode('utf-8'))
        self.assertEqual(data['inputs'][0]['path'], 'Shared/assets/reference.png')
        self.assertEqual(sorted(p.name for p in task.parent.iterdir()), ['prompt.txt', 'web_task.json'])
        self.assertEqual(data['execution_status'], 'prepared_not_generated')

    def test_bare_arguments_preserve_explicit_roles(self):
        self.save_source(self.args)
        task = web.load_json(self.prepare())
        self.assertEqual(task['inputs'][0]['role'], 'subject')
        self.assertEqual(task['inputs'][0]['purpose'], '仅用于主体身份')

    def test_workflow_snapshot_survives_later_default_changes(self):
        config = self.root / 'ChatGPTWeb/workflow.json'
        contract = {'schema_version': 1, 'default_route': 'chatgpt_web',
                    'requested_renderer_label': 'ImageGen2.6'}
        config.write_text(json.dumps(contract), encoding='utf-8')
        task = self.prepare()
        prepared = web.load_json(task)
        self.assertEqual(prepared['workflow']['snapshot'], contract)
        self.assertEqual(prepared['workflow']['sha256'], web.sha(config))
        config.write_text('{}', encoding='utf-8')
        receipt = web.load_json(self.collect(task))
        self.assertEqual(receipt['workflow'], prepared['workflow'])
        self.assertNotIn('actual_model', receipt['workflow']['snapshot'])

    def test_scene_quality_contract_is_preserved_in_web_metadata(self):
        contract = {
            'schema_version': 1,
            'subject_id': 'fatalis',
            'prompt_constraints': ['short forelimbs'],
            'review_regions': ['forelimb length'],
        }
        self.bundle['scene_task'] = {'quality_contract': contract}
        self.save_source()
        prepared = web.load_json(self.prepare())
        self.assertEqual(prepared['source_metadata']['quality_contract'], contract)

    def test_four_image_scene_keeps_instance_bindings_and_responsibilities(self):
        roles = ['subject', 'subject', 'structure', 'structure']
        refs = []
        paths = []
        for i, role in enumerate(roles, 1):
            path = self.ref.parent / f'reference_{i}.png'
            Image.new('RGB', (8 + i, 5), (i * 40, 0, 0)).save(path)
            paths.append(str(path))
            refs.append({'path': path.relative_to(self.root).as_posix(), 'sha256': web.sha(path),
                         'image_number': i, 'role': role, 'purpose': f'责任 {i}',
                         'instance_id': f'instance_{i}'})
        self.bundle['references'] = refs
        self.bundle['tool_arguments']['referenced_image_paths'] = paths
        self.bundle['subject_instances'] = [{'instance_id': 'left', 'reference_image_numbers': [1]},
                                            {'instance_id': 'right', 'reference_image_numbers': [2]}]
        self.save_source()
        data = web.load_json(self.prepare())
        self.assertEqual(data['inputs'], refs)
        self.assertEqual(data['source_metadata']['subject_instances'], self.bundle['subject_instances'])

    def test_missing_or_ambiguous_bare_map_rejected(self):
        for prompt in ['generic prompt', self.prompt + self.prompt]:
            with self.subTest(prompt=prompt):
                self.save_source({**self.args, 'prompt': prompt})
                with self.assertRaises(ValueError):
                    self.prepare()

    def hero_bundle(self):
        catalog = self.root / 'Shared/assets/rigs/hero_body_types.yaml'
        catalog.parent.mkdir()
        catalog.write_text('schema_version: 1\nbody_types: {demo: {}}\nsubjects: {hero: {}, other: {}}\n')
        identity = self.root / 'assets/characters/hero/references/demo.png'
        identity.parent.mkdir(parents=True)
        identity.write_bytes(self.ref.read_bytes())
        self.bundle['references'][0]['path'] = web.relative(self.root, identity)
        self.bundle['subject_id'] = 'hero'
        self.args['referenced_image_paths'] = [str(identity), str(self.download)]
        self.args['prompt'] += 'Image 2 [structure]：动作\n'
        self.bundle['references'].append({
            'image_number': 2, 'role': 'structure', 'purpose': '动作', 'path': 'download.png',
        })
        self.save_source()
        return self.download.with_suffix('.structure.json')

    def test_generic_hero_pose_and_bare_arguments_cannot_bypass_receipt(self):
        path = self.hero_bundle()
        for data in (self.bundle, self.args):
            self.save_source(data)
            with self.assertRaisesRegex(ValueError, 'retarget render receipt'):
                self.prepare()
        self.assertFalse(web.drafts(self.root).exists())
        path.write_text(json.dumps({'output': 'download.png', 'output_sha256': web.sha(self.download)}))
        with self.assertRaisesRegex(ValueError, 'retarget audit'):
            self.prepare()

    def test_declared_hero_action_without_structure_is_rejected(self):
        self.bundle.update(subject_id='hero', pose_control='pose_specific_reference')
        self.save_source()
        with patch.object(web.hero_rig_library, 'load_catalog', return_value={'subjects': {'hero': {}}}):
            with self.assertRaisesRegex(ValueError, 'Each Hero'):
                self.prepare()

    def test_unlabelled_bare_pose_cannot_bypass_hero_gate(self):
        self.hero_bundle()
        self.args['referenced_image_paths'][0] = str(self.ref)
        self.save_source(self.args)
        with self.assertRaisesRegex(ValueError, 'subject_id'):
            self.prepare()

    def test_hero_collection_retains_visual_review_and_rejects_failed_contacts(self):
        path = self.hero_bundle()
        receipt = {'output': 'download.png', 'output_sha256': web.sha(self.download)}
        path.write_text(json.dumps(receipt))
        with patch.object(web, 'verify_render') as verify:
            verify.return_value = {'neutral': False, 'unresolved_endpoints': ['foot.L'],
                                   'residuals': {'contacts': ['foot.L']}}
            with self.assertRaisesRegex(ValueError, 'contact'):
                self.prepare()
            verify.return_value = {'neutral': False, 'collision_pairs': [{'pair': ['a', 'b']}]}
            with self.assertRaisesRegex(ValueError, 'collision'):
                self.prepare()
            verify.return_value = {'neutral': False}
            task = self.prepare()
            review = web.load_json(self.collect(task))['hero_review']
            self.assertEqual(review['status'], 'pending_visual_review')
            preview = self.root / review['comparison']['path']
            self.assertEqual(web.sha(preview), review['comparison']['sha256'])
            self.assertLessEqual(preview.stat().st_size, 350000)

    def test_non_hero_structure_keeps_existing_workflow(self):
        self.hero_bundle()
        self.bundle['subject_id'] = 'unregistered'
        self.bundle['references'][0]['path'] = web.relative(self.root, self.ref)
        self.args['referenced_image_paths'][0] = str(self.ref)
        self.save_source()
        _, task = web.verify_task(self.prepare(), self.root)
        self.assertNotIn('hero_structure_audits', task['source_metadata'])

    def test_hero_check_repeated_at_verification_even_if_task_metadata_removed(self):
        path = self.hero_bundle()
        receipt = {'output': 'download.png', 'output_sha256': web.sha(self.download),
                   'retarget_audit': {'neutral': False}}
        path.write_text(json.dumps(receipt))
        with patch.object(web, 'verify_render', return_value=receipt['retarget_audit']) as verify:
            task = self.prepare()
            verify.assert_called_once_with(self.root, receipt, subject_id='hero', pose_source=None)
            web.verify_task(task, self.root)
            self.assertEqual(verify.call_count, 2)
            path.write_text(json.dumps(receipt, indent=2))
            with self.assertRaisesRegex(ValueError, 'audit changed'):
                web.verify_task(task, self.root)
            altered = web.load_json(task)
            altered['source_metadata'] = {}
            task.write_text(json.dumps(altered))
            verify.side_effect = ValueError('stale rig')
            with self.assertRaisesRegex(ValueError, 'stale rig'):
                web.verify_task(task, self.root)

    def test_neutral_hero_requires_explicit_neutral_control(self):
        path = self.hero_bundle()
        receipt = {'output': 'download.png', 'output_sha256': web.sha(self.download),
                   'retarget_audit': {'neutral': True}}
        path.write_text(json.dumps(receipt))
        with patch.object(web, 'verify_render', return_value=receipt['retarget_audit']):
            with self.assertRaisesRegex(ValueError, 'not interchangeable'):
                self.prepare()
            self.bundle['pose_control'] = 'text_only_neutral_skeleton'
            self.save_source()
            web.verify_task(self.prepare(), self.root)

    def test_crop_label_alone_cannot_exempt_a_hero_pose(self):
        self.hero_bundle()
        self.bundle['references'][1]['provenance'] = {
            'source_kind': 'front_crop_from_latest_registration_turnaround'}
        self.save_source()
        with self.assertRaisesRegex(ValueError, 'registration manifest'):
            self.prepare()

    def test_multi_hero_requires_audits_for_all_subjects(self):
        path = self.hero_bundle()
        self.bundle['subject_instances'] = [{'instance_id': s, 'subject_id': s} for s in ('hero', 'other')]
        self.bundle['references'][1]['instance_id'] = 'hero'
        self.save_source()
        path.write_text(json.dumps({'output': 'download.png', 'output_sha256': web.sha(self.download)}))
        with patch.object(web, 'verify_render', return_value={'neutral': False}):
            with self.assertRaisesRegex(ValueError, 'Each Hero'):
                self.prepare()

    def test_prepare_rejects_changed_hash_and_order(self):
        self.bundle['references'][0]['sha256'] = '0' * 64
        self.save_source()
        with self.assertRaisesRegex(ValueError, 'hash'):
            self.prepare()
        self.bundle['references'][0]['sha256'] = web.sha(self.ref)
        self.bundle['references'][0]['image_number'] = 2
        self.save_source()
        with self.assertRaisesRegex(ValueError, 'ordered'):
            self.prepare()

    def test_run_and_turn_traversal_rejected(self):
        for run in ['../escape', 'a/b', 'a\\b', 'CON', 'a.txt', '']:
            with self.subTest(run=run), self.assertRaises(ValueError):
                self.prepare(run)
        task = self.prepare()
        with self.assertRaises(ValueError):
            self.collect(task, '../bad')

    def test_reference_outside_project_rejected(self):
        self.bundle['tool_arguments']['referenced_image_paths'] = [str(self.root.parent / 'outside.png')]
        self.save_source()
        with self.assertRaisesRegex(ValueError, 'escapes'):
            self.prepare()

    def test_duplicate_prepare_never_overwrites(self):
        task = self.prepare()
        initial = task.read_bytes()
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(task.read_bytes(), initial)

    def test_collect_validates_and_records_exact_prompt_and_parent(self):
        task = self.prepare()
        relative_task = task.relative_to(self.root)
        record = self.collect(relative_task)
        data = web.load_json(record)
        self.assertEqual((data['original']['width'], data['original']['height']), (12, 9))
        self.assertEqual(data['original']['sha256'], web.sha(self.download))
        self.assertEqual(data['review_status'], 'Needs Review')
        self.assertTrue(data['candidate'])
        self.assertEqual((self.root / data['sent_prompt']['path']).read_bytes(), self.sent.read_bytes())
        second = web.load_json(self.collect(task, 'turn_2', 'turn_1'))
        self.assertEqual(second['parent_turn_id'], 'turn_1')
        self.assertEqual(second['inputs'], data['inputs'])

    def test_duplicate_turn_does_not_change_files(self):
        task = self.prepare()
        record = self.collect(task)
        original_record = record.read_bytes()
        original_hash = web.sha(self.root / web.load_json(record)['original']['path'])
        Image.new('RGB', (4, 4), 'green').save(self.download)
        with self.assertRaises(FileExistsError):
            self.collect(task)
        self.assertEqual(record.read_bytes(), original_record)
        self.assertEqual(web.sha(self.root / web.load_json(record)['original']['path']), original_hash)

    def test_changed_inputs_source_or_prompt_prevent_collection(self):
        for target in ['input', 'source', 'prompt']:
            with self.subTest(target=target):
                task = self.prepare(target)
                changed = {'input': self.ref, 'source': self.source, 'prompt': task.parent / 'prompt.txt'}[target]
                original = changed.read_bytes()
                changed.write_bytes(original + b' ')
                with self.assertRaisesRegex(ValueError, 'changed'):
                    self.collect(task)
                self.assertFalse((task.parent / 'turns').exists())
                changed.write_bytes(original)

    def test_invalid_download_and_missing_parent_rejected(self):
        task = self.prepare()
        self.download.write_bytes(b'not an image')
        with self.assertRaises(ValueError):
            self.collect(task)
        with self.assertRaisesRegex(ValueError, 'Parent'):
            self.collect(task, parent='missing')
        self.assertFalse((task.parent / 'originals').exists())

    def test_copy_collision_preserves_preexisting_image_and_releases_receipt(self):
        task = self.prepare()
        originals = task.parent / 'originals'
        originals.mkdir()
        occupied = originals / 'turn_1.png'
        occupied.write_bytes(b'preserve')
        with self.assertRaises(FileExistsError):
            self.collect(task)
        self.assertEqual(occupied.read_bytes(), b'preserve')
        self.assertFalse((task.parent / 'turns/turn_1.json').exists())

    def test_failed_commit_removes_only_owned_files(self):
        task = self.prepare()
        real_verify = web.verify_task
        calls = 0
        def fail_on_commit(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ValueError('input changed at commit')
            return real_verify(*args)
        with patch.object(web, 'verify_task', side_effect=fail_on_commit):
            with self.assertRaisesRegex(ValueError, 'commit'):
                self.collect(task)
        self.assertFalse((task.parent / 'turns/turn_1.json').exists())
        self.assertEqual(list((task.parent / 'originals').iterdir()), [])
        self.assertTrue(task.exists())
        self.assertTrue(self.collect(task).exists())

    def test_existing_sent_prompt_is_preserved_and_new_copy_rolled_back(self):
        task = self.prepare()
        turns = task.parent / 'turns'
        turns.mkdir()
        occupied = turns / 'turn_1.prompt.txt'
        occupied.write_bytes(b'existing evidence')
        with self.assertRaises(FileExistsError):
            self.collect(task)
        self.assertEqual(occupied.read_bytes(), b'existing evidence')
        self.assertFalse((turns / 'turn_1.json').exists())
        self.assertEqual(list((task.parent / 'originals').iterdir()), [])

    def test_task_outside_route_rejected(self):
        task = self.prepare()
        displaced = self.root / 'web_task.json'
        shutil.copyfile(task, displaced)
        with self.assertRaisesRegex(ValueError, 'escapes'):
            self.collect(displaced)

    def test_symlink_output_escape_rejected(self):
        output = self.root / 'ChatGPTWeb/outputs'
        output.mkdir()
        elsewhere = self.root / 'elsewhere'
        elsewhere.mkdir()
        try:
            (output / 'drafts').symlink_to(elsewhere, target_is_directory=True)
        except OSError:
            self.skipTest('Host does not permit symlinks')
        with self.assertRaisesRegex(ValueError, 'redirected'):
            self.prepare()
        self.assertEqual(list(elsewhere.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
