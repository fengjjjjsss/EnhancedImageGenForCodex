"""Blender-only export of existing geometry. No modeling, rigging or generation."""
import hashlib
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view
sys.path.insert(0, str(Path(__file__).resolve().parent))
from humanoid_rig_geometry import apply as apply_humanoid

c = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text(encoding='utf-8'))
model = Path(c['template'])
if hashlib.sha256(model.read_bytes()).hexdigest() != c['template_sha256']:
    raise ValueError('Template content changed')
bpy.ops.wm.open_mainfile(filepath=str(model), load_ui=False, use_scripts=False)
s = bpy.context.scene
snapshot = {'version': 1, 'source': 'Pinned neutral template; whole-instance transforms only', 'instances': []}
for original in c['snapshot']['instances']:
    iid = original['instance_id']
    prefix = c['object_prefixes'][iid]
    objects = [o for o in s.objects if o.type == 'MESH' and o.name.startswith(prefix)]
    if not objects: raise ValueError('No template geometry for ' + iid)
    change = c['adjustments'].get('instances', {}).get(iid, {})
    action = c.get('actions', {}).get(iid)
    action_joints = None
    if action:
        rig = c['rigs'][iid]
        if rig['rig_type'] != action['rig_type']: raise ValueError('Action/template rig mismatch')
        action_joints = apply_humanoid(objects, action, Matrix(rig['root_transform']))
    # Rotate/scale about the template instance origin, then translate in world space.
    pivot = Matrix(original['matrix_world']).translation
    scale = change.get('scale', 1)
    delta = (Matrix.Translation(Vector(change.get('translation', [0, 0, 0]))) @ Matrix.Translation(pivot)
             @ Matrix.Rotation(math.radians(change.get('yaw_degrees', 0)), 4, 'Z')
             @ Matrix.Scale(scale, 4) @ Matrix.Translation(-pivot))
    for o in objects: o.matrix_world = delta @ o.matrix_world
    snapshot['instances'].append({'instance_id': iid, 'subject_id': original['subject_id'],
        'matrix_world': [list(row) for row in delta @ Matrix(original['matrix_world'])],
        'objects': {o.name: [list(row) for row in o.matrix_world] for o in objects}})
    if action:
        snapshot['instances'][-1]['action'] = action
        snapshot['instances'][-1]['joints'] = {k: list(delta @ Vector(v)) for k, v in action_joints.items()}
        snapshot['instances'][-1]['parents'] = action['parents']
cam = s.camera
change = c['adjustments'].get('camera', {})
target = Vector(change.get('target', Vector(c['snapshot']['camera']['position']) - cam.matrix_world.to_quaternion() @ Vector((0, 0, 10))))
if 'position' in change: cam.location = Vector(change['position'])
if 'position' in change or 'target' in change:
    if (target - cam.location).length < .001: raise ValueError('Camera target equals position')
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
if 'lens_mm' in change: cam.data.lens = change['lens_mm']
bpy.context.view_layer.update()
for item in snapshot['instances']:
    points = [world_to_camera_view(s, cam, o.matrix_world @ Vector(v)) for o in s.objects if o.name in item['objects'] and not o.hide_render for v in o.bound_box]
    item['bounds'] = [min(p.x for p in points), min(p.y for p in points), max(p.x for p in points), max(p.y for p in points)]
snapshot['camera'] = {'position': list(cam.location), 'matrix_world': [list(r) for r in cam.matrix_world],
    'lens_mm': cam.data.lens, 'sensor_width_mm': cam.data.sensor_width,
    'resolution': [s.render.resolution_x, s.render.resolution_y]}
snapshot['limitations'] = ['Registered FK presets only; no IK, gaze solver, contact or anatomy enforcement']
s.render.engine = 'CYCLES'; s.cycles.device = 'CPU'; s.cycles.samples = 16; s.cycles.seed = 0
out = Path(c['output'])
s.render.filepath = str(out / 'scene.png')
bpy.ops.render.render(write_still=True)
(out / 'snapshot.json').write_text(json.dumps(snapshot, indent=2) + '\n', encoding='utf-8')
