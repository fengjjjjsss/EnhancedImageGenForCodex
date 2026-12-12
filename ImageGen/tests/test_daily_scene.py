"""Daily preparation reuses registered identity and checks cache provenance."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import test_scene_inputs as fixtures
import daily_scene


class DailySceneTests(unittest.TestCase):
    save_profile = fixtures.SceneInputTests.save_profile
    profile = fixtures.SceneInputTests.profile
    set_reference = fixtures.SceneInputTests.set_reference

    def setUp(self):
        fixtures.SceneInputTests.setUp(self)
        self.model = self.root / 'neutral.blend'; self.model.write_bytes(b'synthetic template')
        renderer = self.root / 'ImageGen/scripts/render_daily_scene.py'
        renderer.parent.mkdir(parents=True, exist_ok=True); renderer.write_text('synthetic renderer')
        self.preset = {'schema_version': 1, 'scene_task': self.task, 'template': {
            'path': 'neutral.blend', 'sha256': daily_scene.digest(self.model),
            'object_prefixes': {'first': 'first_', 'second': 'second_'}}}

    def test_unchanged_scene_never_invokes_blender_or_changes_approval(self):
        with patch.object(daily_scene.subprocess, 'run') as run:
            task, receipt = daily_scene.prepare_daily(self.root, self.preset, 'new request')
            run.assert_not_called()
        self.assertFalse(receipt['rendered']); self.assertEqual(task['request'], 'new request')
        self.assertFalse(task['scene_reference']['approved'])
        self.assertEqual(task['subject_instances'], self.task['subject_instances'])

    def test_invalid_transforms_unknown_instances_and_changed_template_rejected(self):
        for adjustment in [{'instances': {'unknown': {}}}, {'instances': {'first': {'scale': 0}}},
                           {'instances': {'first': {'joint_angles': {}}}}, {'camera': {'lens_mm': float('nan')}},
                           {'camera': {'position': [1, 2]}}, {'invented': True}]:
            with self.subTest(adjustment=adjustment), self.assertRaises(ValueError):
                daily_scene.prepare_daily(self.root, self.preset, 'request', adjustment)
        self.model.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'template changed'):
            daily_scene.prepare_daily(self.root, self.preset, 'request', {'camera': {'lens_mm': 48}})

    def test_cache_reuses_render_across_requests_and_rejects_changed_output(self):
        calls = []
        def fake_run(args, **kwargs):
            calls.append(args)
            config = json.loads(Path(args[-1]).read_text())
            out = Path(config['output'])
            (out / 'scene.png').write_bytes((self.root / 'scene.png').read_bytes())
            (out / 'snapshot.json').write_text(json.dumps(config['snapshot']))
            return type('Result', (), {'returncode': 0})()
        adjustment = {'camera': {'lens_mm': 48}}
        with patch.object(daily_scene.subprocess, 'run', side_effect=fake_run):
            task, first = daily_scene.prepare_daily(self.root, self.preset, 'first', adjustment, blender=self.model)
            _, second = daily_scene.prepare_daily(self.root, self.preset, 'second', adjustment)
        self.assertTrue(first['rendered']); self.assertFalse(second['rendered']); self.assertEqual(len(calls), 1)
        self.assertIn('--disable-autoexec', calls[0])
        (self.root / task['scene_reference']['path']).write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError, 'Cached render changed'):
            daily_scene.prepare_daily(self.root, self.preset, 'third', adjustment)


if __name__ == '__main__': unittest.main()
