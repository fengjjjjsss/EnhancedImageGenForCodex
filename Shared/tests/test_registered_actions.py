"""Real registered FK exports, explicit capability limits and bounded noncumulative tuning."""
import math
from pathlib import Path
import shutil
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import registered_actions as actions


class RegisteredActionsTests(unittest.TestCase):
    def test_unrendered_terminal_orientation_cannot_claim_effective_tuning(self):
        for joint in ['head', 'haL', 'haR', 'toL', 'toR']:
            with self.subTest(joint=joint), self.assertRaisesRegex(ValueError, 'not rendered'):
                actions.export_action(ROOT, 'standing_neutral', tuning={'joint_deltas': {joint: [1, 0, 0]}})

    def test_catalog_reports_difficulty_support_and_tuning_without_approval(self):
        listing = actions.list_actions(ROOT)
        self.assertGreaterEqual(sum(i['executable'] for i in listing), 5)
        self.assertTrue(any(not i['executable'] for i in listing))
        for item in listing:
            with self.subTest(action=item['action_id']):
                self.assertIn(item['difficulty'], {'basic', 'intermediate', 'complex'})
                if item['executable']:
                    metadata = actions.resolve_action(ROOT, item['action_id'])
                    self.assertIn('tuning_policy', metadata['execution'])
                    self.assertTrue(metadata['execution'].get('limitations'))
                    self.assertEqual(metadata['profile']['status'], 'pending')
                    self.assertEqual(metadata['profile']['references'], [])
                else:
                    self.assertTrue(item.get('unsupported_reason'))

    def test_known_actions_export_fixed_topology_lengths_and_provenance(self):
        def distance(a, b): return sum((x-y)**2 for x,y in zip(a,b))**.5
        exports = {}
        for entry in actions.list_actions(ROOT):
            if not entry['executable']:
                continue
            action_id = entry['action_id']
            with self.subTest(action=action_id):
                metadata = actions.resolve_action(ROOT, action_id)
                data = actions.export_action(ROOT, action_id)
                exports[action_id] = data
                self.assertEqual(data['rig_type'], 'humanoid_ai_library_v1')
                self.assertEqual(set(data['joints']), set(data['parents']))
                self.assertEqual(data['provenance']['profile_sha256'], metadata['profile_sha256'])
                self.assertEqual(data['binding'],metadata)
                self.assertEqual(metadata['profile_version'],metadata['version'])
                self.assertEqual(metadata['exporter_sha256'], metadata['source_hashes'][actions.EXPORTER])
                self.assertEqual(metadata['profile']['status'], 'pending')
                self.assertEqual(metadata['profile']['references'], [])
                self.assertIn('effective_rotations', data)
                for point in data['joints'].values():
                    self.assertEqual(len(point), 3)
                    self.assertTrue(all(math.isfinite(n) for n in point))
                for key,parent in data['parents'].items():
                    if parent:
                        self.assertAlmostEqual(distance(data['joints'][key],data['joints'][parent]),distance(data['neutral_joints'][key],data['neutral_joints'][parent]),places=9)
        self.assertGreater(exports['running']['joints']['toL'][2], 0)
        self.assertGreater(exports['running']['joints']['toR'][2], 0)
        self.assertLess(exports['crouching']['joints']['root'][2],exports['standing_neutral']['joints']['root'][2])
        support = exports['sitting_neutral']['supports'][0]
        self.assertTrue(all(a < b for a,b in zip(support['min'],support['max'])))
        self.assertAlmostEqual(support['min'][2],0)

    def test_nonhumanoid_and_unadapted_registered_actions_are_rejected(self):
        with self.assertRaisesRegex(ValueError,'non-humanoid'):
            actions.resolve_action(ROOT,'running',{'anatomy':{'human_pose_compatible':False}})
        unsupported = [item['action_id'] for item in actions.list_actions(ROOT) if not item['executable']]
        for action in unsupported + ['not_a_registered_action']:
            with self.subTest(action=action), self.assertRaises(ValueError):
                actions.resolve_action(ROOT, action)

    def test_joint_tuning_changes_fk_and_returns_to_base_without_accumulation(self):
        base = actions.export_action(ROOT, 'standing_neutral')
        tuning = {'joint_deltas': {'shL': [10, 0, 0]}, 'root_lift_delta': .05}
        tuned = actions.export_action(ROOT, 'standing_neutral', tuning=tuning)
        again = actions.export_action(ROOT, 'standing_neutral')
        self.assertEqual(base['joints'], again['joints'])
        self.assertEqual(base['effective_rotations'], again['effective_rotations'])
        self.assertEqual(base['binding'], tuned['binding'])
        self.assertNotEqual(base['joints']['haL'], tuned['joints']['haL'])
        original = base['effective_rotations'].get('shL', [0, 0, 0])
        self.assertAlmostEqual(tuned['effective_rotations']['shL'][0], original[0] + 10)
        self.assertAlmostEqual(tuned['root_lift'], base['root_lift'] + .05)
        self.assertEqual(tuned['tuning']['joint_deltas']['shL'], [10, 0, 0])

    def test_invalid_or_out_of_policy_tuning_is_rejected(self):
        policy = actions.resolve_action(ROOT, 'standing_neutral')['execution']['tuning_policy']
        max_angle = policy['max_joint_delta_degrees']
        max_lift = policy['max_root_lift_delta']
        invalid = [
            {'invented_parameter': 1},
            {'joint_deltas': {'invented_joint': [0, 0, 0]}},
            {'joint_deltas': {'shL': [max_angle + 1, 0, 0]}},
            {'joint_deltas': {'shL': [float('nan'), 0, 0]}},
            {'joint_deltas': {'shL': [float('inf'), 0, 0]}},
            {'joint_deltas': {'shL': [True, 0, 0]}},
            {'joint_deltas': {'shL': [1, 2]}},
            {'root_lift_delta': max_lift + 1},
            {'root_lift_delta': float('nan')},
        ]
        for tuning in invalid:
            with self.subTest(tuning=tuning), self.assertRaises(ValueError):
                actions.export_action(ROOT, 'standing_neutral', tuning=tuning)

    def test_airborne_actions_cannot_be_tuned_below_their_lift_floor(self):
        for action_id, default_floor in [('running', .1), ('jumping', .15)]:
            metadata = actions.resolve_action(ROOT, action_id)
            execution = metadata['execution']
            floor = execution.get('minimum_root_lift', default_floor)
            delta = floor - execution['root_lift'] - .01
            self.assertLessEqual(abs(delta), metadata['tuning_policy']['max_root_lift_delta'])
            with self.subTest(action=action_id), self.assertRaisesRegex(ValueError, 'minimum_root_lift'):
                actions.export_action(ROOT, action_id, tuning={'root_lift_delta': delta})

    def test_profile_byte_drift_changes_metadata_and_source_drift_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            selected = ['assets/poses/registry.yaml','assets/poses/running/profile.yaml',*actions.SOURCE_HASHES,actions.EXPORTER]
            for rel in selected:
                target=root/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,target)
            before = actions.resolve_action(root,'running')
            profile=root/'assets/poses/running/profile.yaml'
            profile.write_bytes(profile.read_bytes()+b'\n# provenance byte drift\n')
            after = actions.resolve_action(root,'running')
            self.assertNotEqual(before['profile_sha256'],after['profile_sha256'])
            engine=root/actions.ENGINE;engine.write_bytes(engine.read_bytes()+b'\n// changed\n')
            with self.assertRaisesRegex(ValueError,'Audited action source changed'):
                actions.resolve_action(root,'running')


if __name__ == '__main__': unittest.main()
