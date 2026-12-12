"""External dragon sources must be licensed, distinct and structurally usable."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import external_hero_dragons
import subject_rigs


class ExternalHeroDragonTests(unittest.TestCase):
    def test_catalog_and_normalized_bases_validate(self):
        self.assertEqual(external_hero_dragons.validate_catalog(ROOT), [])
        self.assertEqual(external_hero_dragons.validate_built(ROOT), [])

    def test_five_heroes_use_five_distinct_sources(self):
        manifest = json.loads(
            (ROOT / external_hero_dragons.MANIFEST).read_text(encoding='utf-8')
        )
        records = manifest['dragons']
        self.assertEqual(len(records), 5)
        self.assertEqual(len({item['source_id'] for item in records.values()}), 5)
        self.assertEqual(manifest['distinct_source_skeleton_count'], 5)
        self.assertTrue(all(item['locomotor_limb_count'] == 4 for item in records.values()))

    def test_licenses_are_explicit_and_attribution_is_retained(self):
        catalog = external_hero_dragons.load_catalog(ROOT)
        for source in catalog['sources'].values():
            self.assertIn(source['license'], external_hero_dragons.ALLOWED_LICENSES)
            self.assertNotIn('NonCommercial', source['license'])
            self.assertNotIn('NoDerivatives', source['license'])
            if source['license'] != 'CC0-1.0':
                self.assertTrue(source.get('required_attribution'))

    def test_mizutsune_has_no_wing_source(self):
        manifest = json.loads(
            (ROOT / external_hero_dragons.MANIFEST).read_text(encoding='utf-8')
        )
        mizutsune = manifest['dragons']['mizutsune_wilds']
        self.assertEqual(mizutsune['wings'], 0)
        self.assertEqual(mizutsune['source_id'], 'crocodile')

    def test_subject_resolution_exposes_external_dragon(self):
        fatalis = subject_rigs.resolve_subject_rig(ROOT, 'fatalis')
        self.assertEqual(fatalis['external_dragon']['source_id'], 'european_dragon')
        self.assertEqual(fatalis['external_dragon']['license'], 'CC-BY-4.0')
        mizutsune = subject_rigs.resolve_subject_rig(ROOT, 'mizutsune_wilds')
        self.assertEqual(mizutsune['external_dragon']['wings'], 0)


if __name__ == '__main__':
    unittest.main()
