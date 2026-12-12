"""One-time setup: replace human proxy with reusable named FK mesh parts."""
import hashlib
import json
from pathlib import Path
import sys
import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from humanoid_rig_geometry import build

config = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text(encoding='utf-8'))
source = Path(config['source'])
if hashlib.sha256(source.read_bytes()).hexdigest() != config['sha256']: raise ValueError('Template changed')
output = Path(config['output'])
if output.exists(): raise FileExistsError('Refusing to overwrite a prebuilt template')
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
old = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith(config['prefix'])]
material = old[0].data.materials[0]
for obj in old: bpy.data.objects.remove(obj, do_unlink=True)
build(config['prefix'], config['neutral'], Matrix(config['root_transform']), material)
bpy.ops.wm.save_as_mainfile(filepath=str(output))
