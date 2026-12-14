"""Offline gallery tests using temporary image fixtures."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

spec = importlib.util.spec_from_file_location(
    'batch_gallery', Path(__file__).resolve().parents[1] / 'scripts/batch_gallery.py')
gallery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gallery)


class BatchGalleryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.directory = self.root / 'drafts' / 'a & b'
        self.directory.mkdir(parents=True)
        self.index = self.directory / 'index.html'
        self.previews = self.directory / 'previews'

    def receipt(self, i):
        run = self.root / 'drafts' / 'run #1'
        path = run / 'originals' / f'v{i}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (12, 16), (i, 0, 100)).save(path)
        return {'run': 'run1', 'turn_id': f'v{i}',
                'task': {'path': 'drafts/run #1/task.json'},
                'original': {'path': path.relative_to(self.root).as_posix(),
                             'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}}

    def build(self, receipts):
        return gallery.build_gallery(self.root, self.directory, receipts)

    def test_pagination_order_and_links(self):
        result = self.build([self.receipt(i) for i in (5, 4, 3, 2, 1)])
        self.assertEqual(result, {'index': 'drafts/a & b/index.html', 'images': 5,
                                  'pages': 2, 'rebuilt': 2})
        html = self.index.read_text(encoding='utf-8')
        self.assertIn('待人工审核', html)
        self.assertIn('a &amp; b', html)
        self.assertIn('../run%20%231/turns/v5.json', html)
        self.assertIn('../run%20%231/originals/v5.png', html)
        self.assertLess(html.index('v5.png'), html.index('v4.png'))
        for page in (1, 2):
            path = self.previews / f'page-{page:03d}.jpg'
            self.assertLessEqual(path.stat().st_size, 350_000)
            with Image.open(path) as image:
                self.assertEqual(image.format, 'JPEG')
                image.verify()

    def test_incremental_and_corrupt_preview(self):
        receipts = [self.receipt(i) for i in range(6)]
        self.build(receipts[:5])
        before = self.index.stat().st_mtime_ns
        with patch.object(gallery, 'build_model_review', side_effect=AssertionError):
            self.assertEqual(self.build(receipts[:5])['rebuilt'], 0)
        self.assertEqual(before, self.index.stat().st_mtime_ns)
        self.assertEqual(self.build(receipts)['rebuilt'], 1)
        first = self.previews / 'page-001.jpg'
        first.write_bytes(b'bad')
        self.assertEqual(self.build(receipts)['rebuilt'], 1)
        self.assertNotEqual(first.read_bytes(), b'bad')
        receipts[0], receipts[1] = receipts[1], receipts[0]
        self.assertEqual(self.build(receipts)['rebuilt'], 1)
        self.assertEqual(self.build([])['pages'], 0)
        self.assertNotIn('<img', self.index.read_text(encoding='utf-8'))

    def test_reject_changed_original_before_install(self):
        receipt = self.receipt(1)
        receipt['original']['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'Original changed'):
            self.build([receipt])
        self.assertFalse(self.index.exists())
        self.assertFalse(list(self.previews.glob('*.jpg')))
