import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'Shared/scripts'))
from asset_lib import library_errors


class LibraryMetadataTests(unittest.TestCase):
    def test_pending_and_false_completion(self):
        data = {'status': 'pending', 'references': []}
        self.assertEqual(library_errors(Path('.'), 'style', data), [])
        data['status'] = 'ready'
        self.assertTrue(library_errors(Path('.'), 'style', data))

    def test_view_paths_and_angles(self):
        view = dict(view_id='front', azimuth_degrees=0, elevation_degrees=0, roll_degrees=0, status='pending', references=[])
        data = dict(status='pending', references=[], views=[view], default_view_id='front')
        self.assertEqual(library_errors(Path('.'), 'pose', data), [])
        view['references'] = ['missing.png']
        self.assertTrue(library_errors(Path('.'), 'pose', data))
        view.update(references=[], azimuth_degrees=float('nan'))
        self.assertTrue(library_errors(Path('.'), 'pose', data))

    def test_external_rights_and_approval(self):
        data = {'status': 'ready', 'references': [{'path': 'image.png'}]}
        self.assertTrue(library_errors(Path('.'), 'style', data))
        data['references'][0]['provenance'] = dict(source_url='https://example.com/image', author='Example', license='CC0-1.0', license_url='https://creativecommons.org/publicdomain/zero/1.0/', checked_at='2026-12-08', license_status='verified')
        self.assertEqual(library_errors(Path('.'), 'style', data), [])
        data['references'][0]['provenance']['license_status'] = 'unknown'
        self.assertTrue(library_errors(Path('.'), 'style', data))
        data['references'][0]['provenance']['license_status'] = 'verified'
        data['reference_requirements'] = {'minimum_images': 2}
        self.assertTrue(library_errors(Path('.'), 'style', data))


if __name__ == '__main__':
    unittest.main()
