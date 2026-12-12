"""Production Blender regression, isolated from the asset library and existing drafts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import hero_rig_library as library
import pose_retarget as retarget


class IntentTests(unittest.TestCase):
    def test_geometry_is_not_an_intent(self):
        for key in ('joints', 'locations', 'scale', 'length', 'parent', 'limits'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                retarget.compile_intent({'schema_version': 2, key: {}}, {})

    def test_legacy_pose_is_not_reinterpreted(self):
        pose = {'schema_version': 1, 'bones': {'root': [0, 1, 2]}}
        self.assertEqual(retarget.compile_intent(pose, {}), (pose, {}))


@unittest.skipUnless(library.find_blender(), 'Requires Blender')
class HeroIntegration(unittest.TestCase):
    def setUp(self):
        (ROOT / 'Shared/outputs/drafts').mkdir(parents=True, exist_ok=True)
        directory = tempfile.TemporaryDirectory(dir=ROOT / 'Shared/outputs/drafts')
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)

    def instantiate(self, hero, pose, error=None):
        subject = library.resolve_subject(ROOT, hero)
        dest = self.base / (hero + '.blend')
        cfg = self.base / 'input.json'
        cfg.write_text(json.dumps(dict(subject=subject, pose=pose, output=str(dest),
                       input_template=str(ROOT / subject['built']['template_path']))))
        result = library._run_blender(library.find_blender(), ROOT / library.INSTANTIATE_SCRIPT, cfg)
        log = (result.stdout + result.stderr).decode(errors='replace')
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, log)
            self.assertFalse(dest.exists())
            return
        self.assertEqual(result.returncode, 0, log)
        return retarget.verify_instance(dest, subject)

    def test_four_plans_unreachable_contact(self):
        for hero, count, wings, tail in [('makoto_yuki', 4, 0, False), ('talulah', 3, 0, True),
                                         ('mizutsune_wilds', 4, 0, True), ('fatalis', 4, 2, True)]:
            with self.subTest(hero=hero):
                audit = self.instantiate(hero, dict(schema_version=2,
                    rotations={'anterior.upper.L': [24, 0, 0]},
                    contacts={'anterior.lower.L': [50, -20, 30]}))
                parents = audit['attachments']
                self.assertEqual(len(parents), count + wings + int(tail))
                self.assertEqual(sum(n.startswith('wing_root.') for n in parents), wings)
                self.assertEqual('tail.01' in parents, tail)
                self.assertEqual(audit['residuals']['contacts'], audit['unresolved_endpoints'])
                self.assertGreater(max(audit['residuals']['endpoint_m'].values()), 40)
                self.assertLess(audit['max_length_error_m'], 1e-5)
                self.assertLess(audit['max_joint_error_m'], 1e-5)

    def test_reachable_contact(self):
        audit = self.instantiate('makoto_yuki', dict(schema_version=2,
            contacts={'anterior.lower.L': [0.35, -0.25, 1.15]}))
        self.assertLess(audit['residuals']['endpoint_m']['forearm.L'], 1e-4)
        self.assertEqual(audit['unresolved_endpoints'], [])

    def test_wing_and_tail_follow_independent_goals(self):
        audit = self.instantiate('fatalis', dict(schema_version=2,
            targets={'wing.end.L': [3.2, -.28, 2.4], 'tail.tip': [.1, 4.65, .7]}))
        errors = audit['residuals']['endpoint_m']
        self.assertEqual(set(errors), {'tail.21', 'wing_palm.L'})
        self.assertLess(max(errors.values()), 1e-4)
        self.assertEqual(audit['collision_pairs'], [])

    def test_support_moves_root_without_stretch(self):
        audit = self.instantiate('makoto_yuki', dict(schema_version=2,
            contacts={'posterior.end.L': [.308, -.121, .048],
                      'posterior.end.R': [.092, -.121, .048]}))
        residuals = audit['residuals']
        self.assertLess(residuals['balance']['pelvis_outside_m'], 1e-4)
        self.assertAlmostEqual(residuals['balance']['root_delta_m'][0], .2, places=3)
        self.assertLess(max(residuals['endpoint_m'].values()), 1e-4)

    def test_limit_and_collision(self):
        self.instantiate('makoto_yuki', dict(schema_version=2,
            rotations={'hand.R': [170, 0, 0]}), 'local rotation')
        audit = self.instantiate('makoto_yuki', dict(schema_version=2,
            targets={'anterior.lower.L': [-.2, 0, 1.3]}))
        self.assertLess(audit['residuals']['collision_free_step'], 1)
        self.assertFalse(audit['collision_pairs'])
        self.assertTrue(audit['unresolved_endpoints'])

    def test_reject_incompatible_motion(self):
        self.instantiate('talulah', dict(schema_version=2, directions={'anterior.upper.R': [0, 0, 1]}),
                         'disabled Hero channel')
        self.instantiate('mizutsune_wilds', dict(schema_version=2, rotations={'wing_root.L': [1, 0, 0]}),
                         'disabled Hero channel')
        self.instantiate('makoto_yuki', dict(schema_version=1, locations={'upper_arm.L': [.18, 0, 0]}),
                         'Only root and IK')
        self.instantiate('fatalis', dict(schema_version=2, rotations={'neck.01': [1, 0, 0]}),
                         'requires explicit pose')
        self.instantiate('fatalis', dict(schema_version=2, rotations={'spine.01': [30, 0, 0]}),
                         'local rotation')

    def test_render_roundtrip_and_stale_source(self):
        pose = dict(schema_version=2, directions={'anterior.upper.L': [1, 2, 3]})
        audit = self.instantiate('talulah', pose)
        self.assertLess(audit['residuals']['direction_deg']['upper_arm.L'], 0.1)
        base = self.base.relative_to(ROOT)
        subprocess.run([sys.executable, 'Shared/scripts/render_pose_structure.py',
                        '--id', 'test', '--blend', str(base / 'talulah.blend'),
                        '--output', str(base / 'test.png'), '--resolution', '192',
                        '--camera-position', '1', '-2', '1', '--target', '0', '0', '0',
                        '--continuous-envelope'], check=True, cwd=ROOT, capture_output=True)
        receipt = json.loads((self.base / 'test.structure.json').read_text(encoding='utf-8'))
        surfaces = receipt['render_result']['items'][0]['envelope_surfaces']
        self.assertIn('PREVIEW_LIMB_upper_arm.L', surfaces)
        self.assertNotIn('PREVIEW_LIMB_upper_arm.R', surfaces)
        source = (base / 'pose.json').as_posix()
        (ROOT / source).write_text(json.dumps(pose))
        self.assertEqual(retarget.verify_render(ROOT, receipt, 'talulah', source), audit)
        (ROOT / source).write_text('{}')
        with self.assertRaises(ValueError):
            retarget.verify_render(ROOT, receipt, 'talulah', source)
        with self.assertRaises(ValueError):
            retarget.verify_render(ROOT, receipt, 'makoto_yuki')
        (self.base / 'talulah.blend').write_bytes(b'stale')
        with self.assertRaises(ValueError):
            retarget.verify_render(ROOT, receipt, 'talulah')
