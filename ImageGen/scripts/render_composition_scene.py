"""Blender-only neutral topology renderer; cache outputs, never image synthesis."""
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

c = json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text(encoding='utf-8'))
root, out = Path(c['root']), Path(c['output'])
sys.path.insert(0, str(root / 'ImageGen/scripts'))
# YAML is resolved by the host Python, not installed into Blender.
from humanoid_rig_geometry import build
composition = c['composition']
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
s = bpy.context.scene
snapshot = {'version': 1, 'composition': composition, 'instances': [],
            'limitations': ['Neutral topology blockout, no physical solver or identity-specific mesh',
                            'Creature articulated poses unavailable; only neutral posture and whole-instance transforms']}


def material(name, color):
    m = bpy.data.materials.new(name); m.diffuse_color = (*color, 1)
    return m


def segment(a, b, radius, mat):
    direction = b-a
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=1)
    o = bpy.context.object
    o.matrix_world = Matrix.LocRotScale((a+b)/2, direction.to_track_quat('Z','Y'), Vector((radius,radius,direction.length/2+radius)))
    o.data.materials.append(mat)
    return o


for index, item in enumerate(composition['instances']):
    iid = item['instance_id']
    transform = Matrix.Translation(Vector(item['translation'])) @ Matrix.Rotation(math.radians(item['yaw_degrees']),4,'Z') @ Matrix.Scale(item['scale'],4)
    mat = material(iid, (.28,.52,.7) if index%2 == 0 else (.7,.48,.3))
    if 'action' in item:
        objects = build(iid+'_', item['action'], transform, mat)
        joints = {k:list(transform @ Vector(v)) for k,v in item['action']['joints'].items()}
        parents = item['action']['parents']
    else:
        rig = c['topologies']['rigs'][item['binding']['rig_type']]
        joints = {k:list(transform @ Vector(v)) for k,v in rig['joints'].items()}
        parents = rig['parents']; objects=[]
        for joint, parent in parents.items():
            if parent:
                radius = .17 if joint in {'spine','chest','neck','head','muzzle'} else .07
                obj = segment(Vector(joints[parent]),Vector(joints[joint]),radius*item['scale'],mat)
                obj.name = iid+'_'+joint; objects.append(obj)
    record = {'instance_id': iid, 'subject_id': item['subject_id'], 'rig_type': item['binding']['rig_type'],
              'joints': joints, 'parents': parents, 'objects': {o.name:[list(row) for row in o.matrix_world] for o in objects},
              'matrix_world': [list(row) for row in transform], 'executed': item['executed']}
    if 'action' in item: record['action'] = item['action']
    snapshot['instances'].append(record)

cam_config = composition['plan']['camera']
bpy.ops.object.camera_add(location=cam_config['position'])
cam = bpy.context.object; s.camera = cam
cam.rotation_euler = (Vector(cam_config['target'])-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.lens = cam_config.get('lens_mm',50)
s.render.resolution_x=1200; s.render.resolution_y=800; s.render.resolution_percentage=100
bpy.ops.mesh.primitive_plane_add(size=200, location=(0,0,-.04))
bpy.context.object.data.materials.append(material('floor',(.34,.35,.37)))
bpy.ops.object.light_add(type='AREA', location=(0,-3,8))
bpy.context.object.data.energy=1800; bpy.context.object.data.shape='DISK'; bpy.context.object.data.size=8
s.world.color=(.3,.3,.3)
s.render.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=12; s.cycles.seed=0
bpy.context.view_layer.update()
for item in snapshot['instances']:
    points=[world_to_camera_view(s,cam,o.matrix_world @ Vector(v)) for o in s.objects if o.name in item['objects'] and not o.hide_render for v in o.bound_box]
    item['bounds']=[min(p.x for p in points),min(p.y for p in points),max(p.x for p in points),max(p.y for p in points)]
    item['inside_frame']=all(0<=p.x<=1 and 0<=p.y<=1 and p.z>0 for p in points)
snapshot['camera']={**cam_config, 'matrix_world':[list(row) for row in cam.matrix_world], 'resolution':[1200,800]}
bpy.ops.wm.save_as_mainfile(filepath=str(out/'neutral_scene.blend'))
s.render.filepath=str(out/'scene.png'); bpy.ops.render.render(write_still=True)
(out/'snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
