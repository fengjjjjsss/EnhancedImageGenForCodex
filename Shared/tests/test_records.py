from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'Shared/scripts'))
import task_record


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(task_record.ROOT / 'templates', self.root / 'templates')

    def test_create_unique_and_validate(self):
        for _ in range(2):
            self.assertEqual(task_record.main(['--root', str(self.root), 'create', '--request', '测试需求']), 0)
        paths = list((self.root / 'outputs/records').glob('*.yaml'))
        self.assertEqual(len(paths), 2)
        for path in paths:
            self.assertEqual(task_record.main(['--root', str(self.root), 'validate', str(path)]), 0)

    def test_saved_requires_original_and_real_paths(self):
        task_record.main(['--root', str(self.root), 'create', '--request', '记录测试'])
        path = next((self.root / 'outputs/records').glob('*.yaml'))
        record = yaml.safe_load(path.read_text(encoding='utf-8'))
        record.update(status='saved', engine='image_gen.imagegen', prompt='实际提示词')
        with self.assertRaises(ValueError):
            task_record.validate(record, self.root)
        record['outputs'] = [{'path': 'raw.png', 'role': 'raw'}]
        with self.assertRaises(FileNotFoundError):
            task_record.validate(record, self.root)
        Image.new('RGBA', (8, 8)).save(self.root / 'raw.png')
        task_record.validate(record, self.root)
        record['status'] = 'approved'
        with self.assertRaises(ValueError):
            task_record.validate(record, self.root)
        record.update(user_confirmed=True, reviewed_at=record['created_at'], approval_note='用户明确确认该结果')
        task_record.validate(record, self.root)

    def test_invalid_and_escape(self):
        with self.assertRaises(ValueError):
            task_record.validate({}, self.root)
        with self.assertRaises(ValueError):
            task_record.local_path(self.root, '../outside.png')

    def test_conversation_reference_preserves_provenance(self):
        task_record.main(['--root', str(self.root), 'create', '--request', '会话参考'])
        path = next((self.root / 'outputs/records').glob('*.yaml'))
        record = yaml.safe_load(path.read_text(encoding='utf-8'))
        record['references'] = [{'source': 'conversation', 'path': None, 'image_number': 1, 'purpose': '身份参考', 'note': '未提供本地路径，无法本地重放'}]
        task_record.validate(record, self.root)
        del record['references'][0]['note']
        with self.assertRaises(ValueError):
            task_record.validate(record, self.root)


if __name__ == '__main__':
    unittest.main()
