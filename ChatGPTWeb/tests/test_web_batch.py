"""Offline tests for the batch operator."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import web_batch as batch

web = batch.web


class BatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        vendor = Path('ChatGPTWeb/vendor/codex-with-chatimage/scripts/verify_image.py')
        (self.root / vendor).parent.mkdir(parents=True)
        shutil.copyfile(web.ROOT / vendor, self.root / vendor)
        self.url = 'https://chatgpt.com/c/test'
        registry = self.root / 'ChatGPTWeb/outputs/conversations.json'
        registry.parent.mkdir(parents=True)
        web.write_json_exclusive(registry, {'conversations': [
            dict(conversation_url=self.url, created_by_project=True, session_mode='batch')]})
        self.sources, self.downloads = [], {}
        Image.new('RGB', (5, 5), 'red').save(self.root / 'ref.png')
        for turn, color in [('A', 'blue'), ('B', 'green')]:
            source = self.root / turn / 'reference_bundle.json'
            source.parent.mkdir()
            web.write_json_exclusive(source, dict(
                prompt='Image 1 [subject]: identity\r\n' + turn + ' 保持原貌',
                references=[dict(image_number=1, role='subject', purpose='identity')],
                referenced_image_paths=['ref.png']))
            self.sources.append(source)
            target = self.root / (turn + '.png')
            Image.new('RGB', (7, 5), color).save(target)
            self.downloads[turn] = dict(image=str(target), as_prepared=True)
        self.args = (self.root, 'trial')
        self.jobs = ['A=' + self.url, 'B=' + self.url]
        self.assertEqual(batch.prepare(*self.args, self.sources)['ready'], ['A', 'B'])

    def test_reference_cache_keeps_all_uses(self):
        result = batch.status(*self.args, references=True)
        self.assertEqual((result['attachments'], result['unique_files']), (2, 1))
        self.assertEqual(result['references']['rebuilt'], 0)
        pages = web.load_json(self.root / result['references']['map'])
        self.assertEqual(pages['page-001.jpg']['cells'][0]['uses'],
                         [['A', 1, 'subject'], ['B', 1, 'subject']])

    def identity_batch(self, changed=False, verified=False):
        sources = []
        for turn in 'ABC':
            path = self.root / (turn + '.json')
            Image.new('RGB', (9, 7), 'orange').save(self.root / (turn + '_pose.png'))
            web.write_json_exclusive(path, dict(
                prompt='图1为角色，图2为构图。' + turn,
                references=[dict(image_number=1, role='subject', purpose='identity',
                                 asset_id='different' if changed and turn == 'B' else 'hero'),
                            dict(image_number=2, role='composition', purpose='camera')],
                referenced_image_paths=['ref.png', turn + '_pose.png']))
            sources.append(path)
        args = (self.root, 'shots')
        batch.prepare(*args, sources)
        batch.handoff(*args, self.jobs[:1])
        with self.assertRaises(FileNotFoundError):
            batch.handoff(*args, self.jobs[1:], reuse_from='A')
        if verified:
            self.downloads['A'].update(verified_anchor=True, uploaded_numbers=[1, 2])
        batch.collect(*args, {'A': self.downloads['A']})
        return args

    def test_default_reuse_then_force_full(self):
        args = self.identity_batch(verified=True)
        batch.handoff(*args, self.jobs[1:])
        packet = batch.packet(*args, ['B'])
        self.assertEqual(packet['files'], ['B_pose.png'])
        self.assertEqual(packet['jobs'][0]['uploaded_numbers'], [2])
        import html
        packet['suffix'] += '</pre><script>'
        cards = batch.write_cards(*args, packet)
        self.assertEqual(cards, batch.write_cards(*args, packet))
        page = (self.root / cards[0]['path']).read_text(encoding='utf8')
        self.assertNotIn('<script>', page)
        card = json.loads(html.unescape(page.split('<pre>')[1].split('</pre>')[0]))
        self.assertEqual(card['files'], [str(self.root / 'B_pose.png')])
        self.assertEqual(card['prompt'], packet['prefix'] + packet['suffix'])
        self.downloads['B'].update(verified_anchor=True, uploaded_numbers=[2])
        with self.assertRaisesRegex(ValueError, 'full turn'):
            batch.collect(*args, self.downloads)
        batch.handoff(*args, ['C=' + self.url], full=True)
        self.assertEqual(len(batch.packet(*args, ['C'])['files']), 2)

    def test_changed_identity_resets_default(self):
        args = self.identity_batch(changed=True, verified=True)
        for turn in 'BC':
            batch.handoff(*args, [turn + '=' + self.url])
            self.assertEqual(len(batch.packet(*args, [turn])['files']), 2)

    def test_unreviewed_defaults_to_full(self):
        args = self.identity_batch()
        batch.handoff(*args, self.jobs[1:])
        self.assertEqual(len(batch.packet(*args, ['B'])['files']), 2)

    def test_reuse_maps_attachment_and_persists_exact_prompt(self):
        args = self.identity_batch()
        batch.handoff(*args, self.jobs[1:], reuse_from='A')
        packet = batch.packet(*args, ['B'])
        self.assertEqual(packet['files'], ['B_pose.png'])
        job = packet['jobs'][0]
        self.assertEqual(job['reused_numbers'], [1])
        text = packet['prefix'] + job['text'] + packet['suffix']
        self.assertIn('附件1对应图2', text)
        self.assertTrue(text.endswith('图1为角色，图2为构图。B'))
        with self.assertRaises(ValueError):
            batch.collect(*args, self.downloads)
        self.downloads['B']['uploaded_numbers'] = [2]
        result = batch.collect(*args, self.downloads)
        self.assertEqual(result['transfer'], dict(recorded_turns=2, uploaded=3, reused=1))
        self.assertEqual(batch.collect(*args, self.downloads)['gallery']['rebuilt'], 0)
        turns = web.drafts(self.root) / 'shots_B/turns'
        self.assertEqual((turns / 'B.prompt.txt').read_text(encoding='utf8'), text)
        with self.assertRaises(ValueError):
            batch.handoff(*args, ['C=' + self.url], reuse_from='B')
        (web.drafts(self.root) / 'shots_A/handoff.json').write_text('{}')
        with self.assertRaises(ValueError):
            batch.status(*args)

    def test_reject_changed_identity_and_cross_chat(self):
        args = self.identity_batch(changed=True)
        registry = self.root / 'ChatGPTWeb/outputs/conversations.json'
        data = web.load_json(registry)
        data['conversations'].append(dict(conversation_url=self.url + '2',
                                          created_by_project=True, session_mode='batch'))
        registry.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'Identity set'):
            batch.handoff(*args, self.jobs[1:], reuse_from='A')
        with self.assertRaisesRegex(ValueError, 'same chat'):
            batch.handoff(*args, ['C=' + self.url + '2'], reuse_from='A')
        self.assertEqual(batch.status(*args)['ready'], ['B', 'C'])
        batch.handoff(*args, self.jobs[1:])
        self.assertEqual(batch.packet(*args, ['B'])['files'], ['ref.png', 'B_pose.png'])

    def test_resume_exact_packet_and_incremental_gallery(self):
        batch.handoff(*self.args, self.jobs)
        data = batch.packet(*self.args, ['A', 'B'])
        self.assertEqual(data['files'], ['ref.png'])
        for job, path in zip(data['jobs'], self.sources):
            self.assertEqual(data['prefix'] + job['text'] + data['suffix'], web.load_json(path)['prompt'])
            self.assertEqual(job['files'], [0])
        self.assertEqual(batch.prepare(*self.args, self.sources)['check_web'], ['A', 'B'])
        with self.assertRaises(ValueError):
            batch.handoff(*self.args, self.jobs)
        first = batch.collect(*self.args, {'A': self.downloads['A']})
        self.assertEqual(first['check_web'], ['B'])
        self.assertEqual(batch.collect(*self.args, self.downloads)['collected'], ['A', 'B'])
        self.assertEqual(batch.collect(*self.args, self.downloads)['gallery']['rebuilt'], 0)
        with self.assertRaises(ValueError):
            batch.collect(*self.args, {'A': self.downloads['B']})
        archived = batch.adopt(self.root, 'old', ['trial_A=A', 'trial_B=B'])
        self.assertEqual(archived['gallery']['images'], 2)
        (web.drafts(self.root) / 'trial_A/originals/A.png').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            batch.status(*self.args)

    def test_duplicate_download_and_modified_prompt(self):
        batch.handoff(*self.args, self.jobs)
        with self.assertRaises(ValueError):
            batch.collect(*self.args, dict.fromkeys('AB', self.downloads['A']))
        self.assertFalse(batch.status(*self.args)['collected'])
        sent = self.root / 'sent.txt'
        sent.write_text('edited', encoding='utf8')
        batch.collect(*self.args, {'A': dict(image=self.downloads['A']['image'], sent_prompt=str(sent))})
        self.assertEqual((web.drafts(self.root) / 'trial_A/turns/A.prompt.txt').read_bytes(), sent.read_bytes())

    def test_guardrails(self):
        with self.assertRaises(ValueError):
            batch.handoff(*self.args, ['A=' + self.url, 'B=unregistered'])
        self.assertEqual(batch.status(*self.args)['ready'], ['A', 'B'])
        with self.assertRaises(ValueError):
            batch.prepare(self.root, '../outside', self.sources)
        with self.assertRaises(ValueError):
            batch.prepare(self.root, 'duplicate', self.sources * 2)
        with self.assertRaises(ValueError):
            batch.prepare(*self.args, self.sources[::-1])
        (self.root / 'ref.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            batch.handoff(*self.args, self.jobs)
