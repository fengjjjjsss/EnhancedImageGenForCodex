import base64
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'ComfyUI/scripts'))
from comfyui_client import ComfyClient, ComfyError, bind_parameters, run_task, follow_task, image_extension

# Real one-pixel PNG, generated once rather than fabricated by an HTTP response header.
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
GRAPH = {'1': {'class_type': 'SaveImage', 'inputs': {'filename_prefix': 'original'}}}


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.mode = 'completed'
        self.posts = []
        self.gets = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, value, code=200, raw=False):
                self.send_response(code)
                self.send_header('Content-Type', 'image/png' if raw else 'application/json')
                self.end_headers()
                self.wfile.write(value if raw else json.dumps(value).encode())

            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                owner.posts.append((self.path, body))
                if self.path == '/upload/image':
                    self.send({'name': 'server-renamed.png', 'subfolder': 'inputs', 'type': 'input'})
                elif owner.mode == 'reject':
                    self.send({'error': {'type': 'prompt_outputs_failed_validation'}, 'node_errors': {'1': 'bad'}}, 400)
                else:
                    self.send({'prompt_id': 'test-prompt', 'number': 1, 'node_errors': {}})

            def do_GET(self):
                owner.gets.append(self.path)
                if self.path == '/system_stats':
                    self.send({'system': {'python_version': 'test'}, 'devices': []})
                elif self.path == '/object_info':
                    self.send({'SaveImage': {'input': {}}})
                elif self.path.startswith('/history/'):
                    if owner.mode in {'timeout', 'queued', 'unknown'}:
                        self.send({})
                    elif owner.mode == 'execution_error':
                        self.send({'test-prompt': {'status': {'completed': False, 'status_str': 'error',
                                   'messages': [['execution_error', {'exception_message': 'OOM'}]]}, 'outputs': {}}})
                    else:
                        self.send({'test-prompt': {'status': {'completed': True, 'status_str': 'success'},
                                   'outputs': {'1': {'images': [{'filename': '../../remote.png', 'subfolder': '', 'type': 'output'}]}}}})
                elif self.path == '/queue':
                    key = 'queue_pending' if owner.mode == 'queued' else 'queue_running'
                    self.send({key: [] if owner.mode == 'unknown' else [[0, 'test-prompt']]})
                elif self.path.startswith('/view?'):
                    self.send(b'<html>error</html>' if owner.mode == 'bad_image' else PNG, raw=True)
                else:
                    self.send({'error': 'unexpected path'}, 404)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = ComfyClient(f'http://127.0.0.1:{self.server.server_port}', timeout=2)

    def run_graph(self, graph=GRAPH, **kwargs):
        return run_task(self.client, graph, root=self.root, wait_timeout=0, **kwargs)

    def test_binding_is_targeted_and_copy_preserved(self):
        graph = {'1': GRAPH['1'], '2': {'class_type': 'SaveImage', 'inputs': {'filename_prefix': 'original'}}}
        bound = bind_parameters(graph, {'prefix': {'node_id': '1', 'input': 'filename_prefix'}}, {'prefix': 'changed'})
        self.assertEqual(bound['1']['inputs']['filename_prefix'], 'changed')
        self.assertEqual(bound['2']['inputs']['filename_prefix'], 'original')
        self.assertEqual(graph['1']['inputs']['filename_prefix'], 'original')
        with self.assertRaises(ValueError):
            bind_parameters(graph, {}, {'unknown': 1})

    def test_ui_graph_rejected_before_submission_and_recorded(self):
        record = self.run_graph({'nodes': [], 'links': []})
        self.assertEqual(record['status'], 'failed')
        self.assertIn('UI workflow', record['error']['message'])
        self.assertFalse(self.posts)
        self.assertTrue((Path(record['task_directory']) / 'request.json').is_file())

    def test_validation_http_failure_preserves_server_error(self):
        self.mode = 'reject'
        record = self.run_graph()
        self.assertEqual(record['status'], 'failed')
        self.assertIsNone(record['prompt_id'])
        self.assertEqual(record['error']['detail']['node_errors'], {'1': 'bad'})
        self.assertTrue((Path(record['task_directory']) / 'graph.json').is_file())
        self.assertEqual(len(self.posts), 1)

    def test_timeout_then_resume_never_resubmits(self):
        self.mode = 'timeout'
        record = self.run_graph()
        self.assertEqual(record['status'], 'blocked')
        self.assertEqual(record['prompt_id'], 'test-prompt')
        self.assertEqual(record['execution_state'], 'timeout')
        self.mode = 'completed'
        resumed = follow_task(self.client, record['task_directory'], wait_timeout=0, root=self.root)
        self.assertEqual(resumed['status'], 'saved')
        self.assertEqual([path for path, _ in self.posts], ['/prompt'])

    def test_download_verified_raw_bytes_and_project_record(self):
        record = self.run_graph()
        self.assertEqual(record['status'], 'saved')
        output = self.root / record['outputs'][0]['path']
        self.assertEqual(output.read_bytes(), PNG)
        self.assertTrue(output.is_relative_to(self.root / 'ComfyUI/outputs/drafts'))
        self.assertEqual(record['outputs'][0]['role'], 'raw')
        directory = Path(record['task_directory'])
        for name in ['submission.json', 'submission_response.json', 'history.json', 'status.json']:
            self.assertTrue((directory / name).is_file(), name)

    def test_html_with_image_content_type_is_not_saved(self):
        self.mode = 'bad_image'
        record = self.run_graph()
        self.assertEqual(record['status'], 'failed')
        self.assertFalse(list((Path(record['task_directory']) / 'raw').glob('*')))

    def test_execution_failure_is_not_timeout(self):
        self.mode = 'execution_error'
        record = self.run_graph()
        self.assertEqual(record['status'], 'failed')
        self.assertIn('OOM', json.dumps(record['error']))

    def test_health_upload_and_queue_status(self):
        self.assertIn('SaveImage', self.client.health()['object_info'])
        path = self.root / 'reference.png'
        path.write_bytes(PNG)
        uploaded = self.client.upload_image(path)
        self.assertEqual(uploaded['load_image_name'], 'inputs/server-renamed.png')
        self.assertIn(PNG, self.posts[0][1])
        self.assertIn(b'name="image"', self.posts[0][1])
        self.mode = 'queued'
        self.assertEqual(self.client.status('test-prompt')['state'], 'queued')
        self.mode = 'unknown'
        self.assertEqual(self.client.status('test-prompt')['state'], 'unknown')

    def test_invalid_poll_options_do_not_submit(self):
        record = run_task(self.client, GRAPH, root=self.root, poll_interval=0)
        self.assertEqual(record['status'], 'failed')
        self.assertFalse(self.posts)

    def test_standard_library_png_validation(self):
        with patch.dict(sys.modules, {'PIL': None}):
            self.assertEqual(image_extension(PNG), '.png')
            corrupted = bytearray(PNG)
            corrupted[-1] ^= 1
            with self.assertRaises(ComfyError):
                image_extension(corrupted)

    def test_submission_connection_failure_is_ambiguous_not_retried(self):
        with patch('comfyui_client.urlopen', side_effect=URLError('connection lost')) as transport:
            record = self.run_graph()
        self.assertEqual(transport.call_count, 1)
        self.assertEqual(record['status'], 'failed')
        self.assertIsNone(record['prompt_id'])
        self.assertTrue(record['error']['detail']['submission_may_have_succeeded'])
        with self.assertRaises(ValueError):
            follow_task(self.client, record['task_directory'])

    def test_project_record_passes_existing_validator(self):
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'Shared/scripts'))
            import task_record
        except ImportError:
            self.skipTest('Optional project YAML/Pillow dependencies unavailable')
        import shutil
        shutil.copytree(task_record.ROOT / 'templates', self.root / 'templates')
        record = self.run_graph()
        task_record.validate(record, self.root)


if __name__ == '__main__':
    unittest.main()
