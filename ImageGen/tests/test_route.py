"""Engine boundaries and real record destination; no model calls."""
from pathlib import Path
import ast, json, subprocess, sys, tempfile, unittest, shutil
ROOT = Path(__file__).resolve().parents[2]

class RouteTests(unittest.TestCase):
    def test_shared_imports_no_generation_backend(self):
        for path in (ROOT / 'Shared/scripts').glob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ''] if isinstance(node, ast.ImportFrom) else []
                self.assertFalse(any(name.split('.')[0].lower() in {'comfyui_client', 'comfyui_preflight', 'imagegen', 'image_gen', 'torch', 'diffusers'} for name in names), str(path))

    def test_imagegen_record_goes_to_own_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / 'templates', root / 'templates')
            result = subprocess.run([sys.executable, str(ROOT / 'ImageGen/scripts/task_record.py'), '--root', str(root), 'create', '--request', 'independent ImageGen record'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(list((root / 'ImageGen/outputs/records').glob('*.yaml'))), 1)
            self.assertFalse((root / 'ComfyUI').exists())

    def test_no_runtime_route_crossing(self):
        script = (ROOT / 'ComfyUI/scripts/comfyui_client.py').read_text(encoding='utf-8')
        self.assertNotIn('image_gen', script)
        self.assertNotIn('ImageGen/', script)
        image_record = (ROOT / 'ImageGen/scripts/task_record.py').read_text(encoding='utf-8')
        self.assertNotIn('comfyui', image_record.lower())

if __name__ == '__main__':
    unittest.main()
