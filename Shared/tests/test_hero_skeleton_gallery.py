"""The active Hero preview route is skeleton-only."""
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'Shared/outputs/drafts/hero_rig_library/preview/hero_skeletons/manifest.json'


class HeroSkeletonGalleryTests(unittest.TestCase):
    def test_all_seventeen_heroes_have_skeleton_previews(self):
        manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
        self.assertEqual(manifest['mode'], 'skeleton_only')
        self.assertEqual(manifest['hero_count'], 17)
        self.assertEqual(len(manifest['heroes']), 17)
        self.assertEqual(len(manifest['sheets']), 4)
        self.assertTrue((ROOT / manifest['detail_sheet']).is_file())
        self.assertTrue((ROOT / manifest['detail_manifest']).is_file())
        for relative in manifest['sheets']:
            self.assertTrue((ROOT / relative).is_file())
        for subject_id, item in manifest['heroes'].items():
            self.assertTrue((ROOT / item['individual_preview']).is_file(), subject_id)
            self.assertTrue((ROOT / item['skeleton_render']).is_file(), subject_id)
            self.assertGreater(item['bone_count'], 0)
        detail = json.loads((ROOT / manifest['detail_manifest']).read_text(encoding='utf-8'))
        self.assertEqual(detail['detail_level'], 'fine_v3')
        self.assertEqual(len(detail['items']), 12)

    def test_special_anatomy_flags_are_preserved(self):
        manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
        talulah = manifest['heroes']['talulah']
        self.assertIn('right_arm', talulah['disabled_limbs'])
        mizutsune = manifest['heroes']['mizutsune_wilds']
        self.assertEqual(mizutsune['body_type_id'], 'dragon_mizutsune_v1')
        exusiai = manifest['heroes']['exusiai_the_new_covenant']
        self.assertIn('halo', exusiai['optional_features'])


if __name__ == '__main__':
    unittest.main()
