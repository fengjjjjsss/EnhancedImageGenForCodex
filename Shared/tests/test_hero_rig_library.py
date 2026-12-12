"""Shared detailed Hero rigs keep one template per body type, not per identity."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import hero_rig_library


class HeroRigLibraryTests(unittest.TestCase):
    def test_all_registered_heroes_resolve_to_built_body_types(self):
        self.assertEqual(hero_rig_library.validate_catalog(ROOT, require_templates=True), [])
        catalog = hero_rig_library.load_catalog(ROOT)
        self.assertEqual(catalog['version'], '3.2.0')
        self.assertEqual(len(catalog['body_types']), 8)
        self.assertEqual(len(catalog['subjects']), 17)
        counts = Counter(item['body_type'] for item in catalog['subjects'].values())
        self.assertEqual(counts['humanoid_adult_slim_feminine_v1'], 8)
        self.assertEqual(counts['humanoid_young_slim_masculine_v1'], 1)
        self.assertEqual(counts['humanoid_makoto_yuki_v1'], 1)
        self.assertEqual(catalog['subjects']['makoto_yuki']['body_type'], 'humanoid_makoto_yuki_v1')
        self.assertLess(
            catalog['body_types']['humanoid_makoto_yuki_v1']['params']['pelvis_z'],
            catalog['body_types']['humanoid_young_slim_masculine_v1']['params']['pelvis_z'],
        )
        self.assertEqual(counts['humanoid_petite_youth_v1'], 2)
        self.assertEqual(counts['dragon_velkhana_malzeno_v1'], 2)
        self.assertEqual(counts['dragon_fatalis_v1'], 1)
        self.assertEqual(counts['dragon_nergigante_v1'], 1)
        self.assertEqual(counts['dragon_mizutsune_v1'], 1)
        for body_id, body in catalog['body_types'].items():
            self.assertTrue((ROOT / body['template_path']).is_file(), body_id)
            self.assertTrue((ROOT / body['spec_path']).is_file(), body_id)
        mizutsune = catalog['body_types']['dragon_mizutsune_v1']['params']
        self.assertEqual(mizutsune['body_length'], 2.85)
        self.assertEqual(mizutsune['neck_length'], 0.88)

    def test_human_rigs_expose_joint_markers_digits_and_spherical_head(self):
        entries = {item['body_type_id']: item for item in hero_rig_library.list_library(ROOT)}
        for body_id in (
            'humanoid_adult_slim_feminine_v1',
            'humanoid_young_slim_masculine_v1',
            'humanoid_makoto_yuki_v1',
            'humanoid_petite_youth_v1',
        ):
            item = entries[body_id]
            self.assertEqual(item['detail_level'], 'fine_v3')
            self.assertEqual(item['bone_count'], 151)
            self.assertEqual(item['deform_bone_count'], 115)
            self.assertEqual(item['control_bone_count'], 36)
            self.assertIn('PROXY_head_sphere', item['proxy_objects'])
        self.assertEqual(entries['dragon_velkhana_malzeno_v1']['bone_count'], 214)
        self.assertEqual(entries['dragon_fatalis_v1']['bone_count'], 230)
        self.assertEqual(entries['dragon_nergigante_v1']['bone_count'], 214)
        self.assertEqual(entries['dragon_mizutsune_v1']['bone_count'], 179)

    def test_fine_chains_are_present(self):
        catalog = hero_rig_library.load_catalog(ROOT)
        human = json.loads(
            (ROOT / catalog['body_types']['humanoid_adult_slim_feminine_v1']['spec_path']).read_text(
                encoding='utf-8'
            )
        )
        human_bones = set(human['required_bones'])
        for name in (
            'pelvis', 'spine.04', 'palm.L', 'neck.03', 'brow.L',
            'eyelid.upper.L', 'joint.hip.L', 'joint.shoulder.L',
            'joint.elbow.L', 'joint.wrist.L', 'joint.knee.L',
            'joint.ankle.L',
            'mouth.corner.L', 'tail.10', 'ear.03.L', 'horn.03.L',
            'head_fin.03.L',
        ):
            self.assertIn(name, human_bones)
        dragon = json.loads(
            (ROOT / catalog['body_types']['dragon_velkhana_malzeno_v1']['spec_path']).read_text(
                encoding='utf-8'
            )
        )
        dragon_bones = set(dragon['required_bones'])
        for name in (
            'neck.07', 'tail.20', 'snout', 'jaw.tip',
            'wing_palm.L', 'wing_thumb.02.L', 'wing_digit01.01.L',
            'wing_digit04.05.L', 'joint.wing_shoulder.L',
            'toe.01.01.fore.L', 'claw.03.fore.L',
            'joint.shoulder.fore.L', 'IK_paw.fore.L', 'dorsal.08',
        ):
            self.assertIn(name, dragon_bones)

    def test_dragon_species_have_intentional_shared_or_distinct_skeletons(self):
        dusk = hero_rig_library.resolve_subject(ROOT, 'dusk')
        self.assertEqual(dusk['body_type_id'], 'humanoid_adult_slim_feminine_v1')
        self.assertEqual(set(dusk['optional_features']), {'tail', 'ears', 'horns'})
        talulah = hero_rig_library.resolve_subject(ROOT, 'talulah')
        self.assertEqual(talulah['body_type_id'], 'humanoid_adult_slim_feminine_v1')
        self.assertEqual(talulah['disabled_limbs'], ['right_arm'])
        exusiai = hero_rig_library.resolve_subject(ROOT, 'exusiai_the_new_covenant')
        self.assertEqual(exusiai['optional_features'], ['halo'])
        velkhana = hero_rig_library.resolve_subject(ROOT, 'velkhana')
        malzeno = hero_rig_library.resolve_subject(ROOT, 'primordial_malzeno')
        fatalis = hero_rig_library.resolve_subject(ROOT, 'fatalis')
        nergigante = hero_rig_library.resolve_subject(ROOT, 'ruiner_nergigante')
        mizutsune = hero_rig_library.resolve_subject(ROOT, 'mizutsune_wilds')
        self.assertEqual(velkhana['body_type_id'], malzeno['body_type_id'])
        self.assertEqual(
            velkhana['body_type']['template_path'],
            malzeno['body_type']['template_path'],
        )
        self.assertEqual(
            len({
                velkhana['body_type_id'],
                fatalis['body_type_id'],
                nergigante['body_type_id'],
                mizutsune['body_type_id'],
            }),
            4,
        )
        catalog = hero_rig_library.load_catalog(ROOT)
        fatalis_params = catalog['body_types'][fatalis['body_type_id']]['params']
        self.assertLess(fatalis_params['fore_attach_z_offset'], -0.4)
        self.assertGreater(fatalis_params['hind_attach_z_offset'], 0.0)
        self.assertLess(fatalis_params['fore_leg_length_scale'], 0.8)
        self.assertEqual(fatalis_params['hind_leg_length_scale'], 1.0)
        self.assertLess(fatalis_params['fore_thickness_scale'], 0.7)
        fatalis_spec = json.loads(
            (ROOT / catalog['body_types'][fatalis['body_type_id']]['spec_path']).read_text(
                encoding='utf-8'
            )
        )
        lengths = {item['name']: item['length'] for item in fatalis_spec['bones']}
        fore_chain = sum(
            lengths[name]
            for name in ('upper.fore.L', 'lower.fore.L', 'paw.fore.L')
        )
        hind_chain = sum(
            lengths[name]
            for name in ('upper.hind.L', 'lower.hind.L', 'paw.hind.L')
        )
        self.assertLess(fore_chain / hind_chain, 0.60)
        nergigante_params = catalog['body_types'][nergigante['body_type_id']]['params']
        self.assertGreater(nergigante_params['fore_thickness_scale'], 1.2)
        self.assertGreater(nergigante_params['hind_thickness_scale'], 1.2)
        mizutsune_params = catalog['body_types'][mizutsune['body_type_id']]['params']
        self.assertEqual(mizutsune_params['spine_segments'], 10)
        self.assertNotIn('wing_span', mizutsune_params)


if __name__ == '__main__':
    unittest.main()
