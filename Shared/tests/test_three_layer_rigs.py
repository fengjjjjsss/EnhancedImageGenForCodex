"""Three-layer bases keep rig, body and identity responsibilities disjoint."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import three_layer_rigs


class ThreeLayerRigTests(unittest.TestCase):
    def test_all_six_body_types_are_built_and_hashed(self):
        self.assertEqual(three_layer_rigs.validate_library(ROOT), [])
        manifest = json.loads((ROOT / three_layer_rigs.MANIFEST).read_text(encoding='utf-8'))
        self.assertEqual(len(manifest['human_bases']), 3)
        self.assertEqual(len(manifest['dragon_bases']), 3)
        for group in ('human_bases', 'dragon_bases'):
            for item in manifest[group].values():
                self.assertTrue((ROOT / item['output_path']).is_file())
                self.assertEqual(len(item['output_sha256']), 64)
                self.assertTrue(item['layers']['L1_RIG'])
                self.assertTrue(item['layers']['L2_BODY'])
                self.assertTrue(item['layers']['L3_IDENTITY'])

    def test_heroes_resolve_to_shared_layer_bases_and_keep_identity_pending(self):
        hero_catalog = three_layer_rigs.load_yaml(
            ROOT / 'Shared/assets/rigs/hero_body_types.yaml'
        )
        self.assertEqual(len(hero_catalog['subjects']), 17)
        for subject_id in hero_catalog['subjects']:
            item = three_layer_rigs.resolve_subject(ROOT, subject_id)
            self.assertEqual(item['status'], 'candidate_unapproved')
            self.assertEqual(item['identity_layer_status'], 'anchors_ready_cosmetics_pending')
            self.assertTrue(item['contract']['identity_must_not_join_body'])
            self.assertTrue(item['base_blend'].startswith('Shared/assets/rigs/three_layer/'))

    def test_subject_specific_traits_do_not_fork_body_meshes(self):
        dusk = three_layer_rigs.resolve_subject(ROOT, 'dusk')
        talulah = three_layer_rigs.resolve_subject(ROOT, 'talulah')
        self.assertEqual(dusk['body_type_id'], talulah['body_type_id'])
        self.assertEqual(dusk['base_blend'], talulah['base_blend'])
        self.assertEqual(talulah['disabled_limbs'], ['right_arm'])
        self.assertIn('tail', talulah['optional_features'])

    def test_wingless_base_is_derived_from_body_weights_not_hidden_wings(self):
        catalog = three_layer_rigs.load_catalog(ROOT)
        body = catalog['dragon_body_types']['dragon_wingless_leviathan_v1']
        spec = json.loads((ROOT / body['spec_path']).read_text(encoding='utf-8'))
        self.assertTrue(spec['wingless'])
        self.assertGreater(spec['wing_geometry_removal']['removed_vertices'], 0)
        self.assertNotIn('GEO-wing_a_sim', spec['layers']['L2_BODY'])

if __name__ == '__main__':
    unittest.main()
