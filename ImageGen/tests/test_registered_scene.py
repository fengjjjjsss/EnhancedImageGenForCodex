"""Registered action -> daily scene -> revalidation, with a synthetic renderer."""
import copy
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

import test_daily_scene as fixtures
import daily_scene
from registered_actions import SOURCE_HASHES, EXPORTER
from reference_inputs import build_scene_bundle, validate_bundle

ROOT = Path(__file__).resolve().parents[2]


class RegisteredSceneTests(unittest.TestCase):
    save_profile = fixtures.DailySceneTests.save_profile
    profile = fixtures.DailySceneTests.profile
    set_reference = fixtures.DailySceneTests.set_reference

    def setUp(self):
        fixtures.DailySceneTests.setUp(self)
        for name in ['assets/poses/registry.yaml', 'assets/poses/running/profile.yaml',
                     'assets/poses/crouching/profile.yaml', *SOURCE_HASHES, EXPORTER,
                     'ImageGen/scripts/humanoid_rig_geometry.py']:
            out = self.root / name; out.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT / name, out)
        self.preset['template']['rigs'] = {iid: {'rig_type': 'humanoid_ai_library_v1'} for iid in ('first', 'second')}

    def fake_render(self, args, **kwargs):
        config = json.loads(Path(args[-1]).read_text())
        output = Path(config['output'])
        snapshot = config['snapshot']
        for instance in snapshot['instances']:
            if instance['instance_id'] in config['actions']:
                instance['action'] = config['actions'][instance['instance_id']]
        (output / 'scene.png').write_bytes((self.root / 'scene.png').read_bytes())
        (output / 'snapshot.json').write_text(json.dumps(snapshot), encoding='utf-8')
        return type('Result', (), {'returncode': 0})()

    def prepare(self):
        # Node itself runs for real; only Blender subprocess is replaced.
        original = daily_scene.subprocess.run
        def run(args, **kwargs):
            return original(args, **kwargs) if args[0] == 'node' else self.fake_render(args, **kwargs)
        with patch.object(daily_scene.subprocess, 'run', side_effect=run):
            return daily_scene.prepare_daily(self.root, self.preset, 'Two instances, independent actions',
                {'instances': {'first': {'action': 'running'}, 'second': {'action': 'crouching'}}}, blender=self.model)[0]

    def test_independent_actions_bind_to_snapshot_prompt_and_asset_versions(self):
        task = self.prepare()
        b = build_scene_bundle(self.root, task, allow_candidates=True)
        self.assertEqual(b['asset_versions']['pose:running'], '1.1.0')
        self.assertEqual(set(task['action_bindings']), {'first', 'second'})
        self.assertIn('running', b['tool_arguments']['prompt'])
        self.assertIn('crouching', b['tool_arguments']['prompt'])
        self.assertTrue(validate_bundle(self.root, b))
        changed = copy.deepcopy(b)
        changed['scene_task']['action_bindings']['first']['joints']['head'][0] += 1
        with self.assertRaisesRegex(ValueError, 'rendered snapshot'): validate_bundle(self.root, changed)
        path = self.root / 'assets/poses/running/profile.yaml'
        path.write_bytes(path.read_bytes() + b'\n# registration changed\n')
        with self.assertRaisesRegex(ValueError, 'profile changed'): validate_bundle(self.root, b)

    def test_old_geometry_template_cannot_claim_to_execute_actions(self):
        self.preset['template'].pop('rigs')
        with self.assertRaisesRegex(ValueError, 'compatible prebuilt rig'):
            daily_scene.prepare_daily(self.root, self.preset, 'Run', {'instances': {'first': {'action': 'running'}}})

    def test_camera_only_adjustment_keeps_registered_template_actions(self):
        self.preset['scene_task'] = self.prepare()
        with patch.object(daily_scene.subprocess, 'run', side_effect=self.fake_render):
            task, _ = daily_scene.prepare_daily(self.root, self.preset, 'Change camera only',
                {'camera': {'lens_mm': 48}}, blender=self.model)
        b = build_scene_bundle(self.root, task, allow_candidates=True)
        self.assertEqual(set(task['action_bindings']), {'first', 'second'})
        self.assertIn('pose:running', b['asset_versions'])
        self.assertIn('pose:crouching', b['asset_versions'])

    def test_tuning_inherited_action_restarts_recipe_and_is_snapshot_bound(self):
        self.preset['scene_task'] = self.prepare()
        original = daily_scene.subprocess.run
        def run(args, **kwargs):
            return original(args, **kwargs) if args[0] == 'node' else self.fake_render(args, **kwargs)
        adjustment = {'instances': {'first': {'tuning': {'joint_deltas': {'shL': [10, 0, 0]}}}}}
        with patch.object(daily_scene.subprocess, 'run', side_effect=run):
            task, first = daily_scene.prepare_daily(self.root, self.preset, 'Production arm adjustment', adjustment, blender=self.model)
            again, second = daily_scene.prepare_daily(self.root, self.preset, 'Same adjustment, different words', adjustment)
        self.assertTrue(first['rendered']); self.assertFalse(second['rendered'])
        self.assertEqual(task['action_bindings'], again['action_bindings'])
        action = task['action_bindings']['first']
        self.assertEqual(action['tuning']['joint_deltas']['shL'], [10, 0, 0])
        b = build_scene_bundle(self.root, task, allow_candidates=True)
        changed = copy.deepcopy(b)
        changed['scene_task']['action_bindings']['first']['tuning']['joint_deltas']['shL'][0] = 1000
        with self.assertRaisesRegex(ValueError, 'limit'): validate_bundle(self.root, changed)

    def test_tuning_without_any_registered_base_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'explicit or inherited'):
            daily_scene.prepare_daily(self.root, self.preset, 'Adjust arm', {'instances': {'first': {'tuning': {}}}})


if __name__ == '__main__': unittest.main()
