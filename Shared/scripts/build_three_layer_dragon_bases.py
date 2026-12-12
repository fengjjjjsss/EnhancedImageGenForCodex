"""Derive three-layer dragon bases from Blender Studio Scales (CC-BY 4.0)."""
import json
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector


CORE_BODY_OBJECTS = [
    'GEO-dragonA_body',
    'GEO-dragonA_body.001',
    'GEO-d_a_eyes',
    'GEO-d_a_cornea',
    'GEO-dragonA_teeth_bm',
    'GEO-dragonA_teeth_tp',
    'GEO-wing_a_sim',
    'tail',
    'tail.001',
    'tail.002',
    'tail.003',
    'tail.004',
    'tail.005',
]


def move_to_collection(obj, collection):
    for current in list(obj.users_collection):
        current.objects.unlink(obj)
    collection.objects.link(obj)


def neutral_material():
    mat = bpy.data.materials.get('MAT_DRAGON_NEUTRAL')
    if mat:
        return mat
    mat = bpy.data.materials.new('MAT_DRAGON_NEUTRAL')
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.24, 0.32, 0.38, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.80
    return mat


def remove_broken_external_modifiers(obj):
    for modifier in list(obj.modifiers):
        if modifier.type in {'MULTIRES', 'MESH_DEFORM', 'DISPLACE'}:
            obj.modifiers.remove(modifier)


def remove_wing_geometry(obj):
    wing_group_indices = {
        group.index for group in obj.vertex_groups
        if 'wing' in group.name.lower() and not group.name.lower().startswith('wings_uv')
    }
    if not wing_group_indices:
        raise ValueError(obj.name + ': no wing vertex groups found')
    mesh = obj.data
    delete_indices = {
        vertex.index for vertex in mesh.vertices
        if sum(
            membership.weight
            for membership in vertex.groups
            if membership.group in wing_group_indices
        ) > 0.15
    }
    if not delete_indices:
        raise ValueError(obj.name + ': wing weights removed no vertices')
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    delete_vertices = [bm.verts[index] for index in sorted(delete_indices)]
    removed_vertices = len(delete_vertices)
    bmesh.ops.delete(bm, geom=delete_vertices, context='VERTS')
    boundary_edges = [edge for edge in bm.edges if edge.is_boundary]
    if boundary_edges:
        bmesh.ops.holes_fill(bm, edges=boundary_edges, sides=0)
    remaining_vertices = len(bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for group in list(obj.vertex_groups):
        if group.index in wing_group_indices or 'wing' in group.name.lower():
            obj.vertex_groups.remove(group)
    return {
        'removed_vertices': removed_vertices,
        'result_vertices': remaining_vertices,
        'filled_boundary_edges': len(boundary_edges),
    }


def add_anchor(collection, name, location, part_role, rig, anchor_bone_hint=None):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = 'PLAIN_AXES'
    empty.empty_display_size = 0.22
    empty.location = location
    empty['layer_role'] = 'L3_IDENTITY_ANCHOR'
    empty['part_role'] = part_role
    if anchor_bone_hint:
        empty['anchor_bone_hint'] = anchor_bone_hint
    empty.hide_render = True
    collection.objects.link(empty)
    return empty


def build_dragon(source_blend, output, body_type_id, label, scale, wingless=False):
    bpy.ops.wm.open_mainfile(
        filepath=str(source_blend),
        load_ui=False,
        use_scripts=False,
    )
    scene = bpy.context.scene
    rig = bpy.data.objects.get('rig')
    tail_rig = bpy.data.objects.get('tail_rig')
    meta_rig = bpy.data.objects.get('meta_rig')
    if rig is None or tail_rig is None:
        raise ValueError('Scales source is missing rig/tail_rig')
    rig.name = 'RIG_' + body_type_id
    rig.data.name = rig.name + '_armature'
    tail_rig.name = 'RIG_TAIL_' + body_type_id
    tail_rig.data.name = tail_rig.name + '_armature'
    if meta_rig:
        meta_rig.name = 'RIG_META_' + body_type_id
        meta_rig.hide_viewport = True
        meta_rig.hide_render = True
        meta_rig['layer_role'] = 'L1_RIG'
        meta_rig['body_type_id'] = body_type_id
    rig.scale = scale
    tail_rig.scale = scale
    rig['layer_role'] = 'L1_RIG'
    rig['body_type_id'] = body_type_id
    rig['source'] = 'Blender Studio Scales (adult dragon) v2'
    rig['source_license'] = 'CC-BY-4.0'
    rig['attribution'] = 'Scales adult dragon © Blender Foundation | studio.blender.org'
    tail_rig['layer_role'] = 'L1_RIG'
    tail_rig['body_type_id'] = body_type_id
    rig['wingless'] = bool(wingless)

    l1 = bpy.data.collections.new('L1_RIG')
    l2 = bpy.data.collections.new('L2_BODY')
    l3 = bpy.data.collections.new('L3_IDENTITY')
    scene.collection.children.link(l1)
    scene.collection.children.link(l2)
    scene.collection.children.link(l3)

    body_objects = []
    wing_removal = None
    for name in CORE_BODY_OBJECTS:
        obj = bpy.data.objects.get(name)
        if obj is None:
            continue
        if wingless and name == 'GEO-wing_a_sim':
            continue
        remove_broken_external_modifiers(obj)
        obj.hide_render = False
        obj.hide_viewport = False
        obj.data.materials.clear()
        obj.data.materials.append(neutral_material())
        obj['layer_role'] = 'L2_BODY'
        obj['body_type_id'] = body_type_id
        move_to_collection(obj, l2)
        body_objects.append(obj)
        if wingless and name == 'GEO-dragonA_body':
            wing_removal = remove_wing_geometry(obj)
    if not body_objects:
        raise ValueError('No dragon body meshes selected')

    helper_objects = []
    for obj in list(bpy.data.objects):
        if obj in body_objects or obj in {rig, tail_rig, meta_rig}:
            continue
        if obj.name.startswith('ID_'):
            continue
        obj['layer_role'] = 'L1_RIG_HELPER'
        obj.hide_render = True
        move_to_collection(obj, l1)
        helper_objects.append(obj)
    for obj in (rig, tail_rig):
        move_to_collection(obj, l1)
    if meta_rig:
        move_to_collection(meta_rig, l1)
    if wingless:
        for bone in rig.data.bones:
            if bone.name.startswith('DEF-wing'):
                bone.use_deform = False
                bone.hide = True
        rig['wing_geometry_removed'] = True

    bounds = []
    for obj in body_objects:
        bounds.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    minimum = Vector((
        min(point.x for point in bounds),
        min(point.y for point in bounds),
        min(point.z for point in bounds),
    ))
    maximum = Vector((
        max(point.x for point in bounds),
        max(point.y for point in bounds),
        max(point.z for point in bounds),
    ))
    center = (minimum + maximum) / 2
    extent = maximum - minimum
    anchors = {
        'dorsal_identity': Vector((center.x, center.y, maximum.z - extent.z * 0.08)),
        'head_crown': Vector((center.x, minimum.y + extent.y * 0.22, maximum.z - extent.z * 0.10)),
        'wing_pattern': Vector((center.x, center.y, center.z + extent.z * 0.10)),
        'tail_fins': Vector((center.x, maximum.y - extent.y * 0.10, center.z)),
        'chest_scar': Vector((center.x, minimum.y + extent.y * 0.35, center.z)),
        'aura': Vector((center.x, center.y, maximum.z + extent.z * 0.08)),
        'rider_mount': Vector((center.x, center.y, maximum.z - extent.z * 0.18)),
    }
    anchor_records = {}
    for role, point in anchors.items():
        anchor = add_anchor(
            l3, f'ID_{role.upper()}_{body_type_id}', point, role,
            rig, anchor_bone_hint='spine' if role in {'dorsal_identity', 'rider_mount'} else None,
        )
        anchor_records[role] = {'object': anchor.name, 'anchor_bone_hint': anchor.get('anchor_bone_hint')}

    for collection in list(bpy.data.collections):
        if collection in {l1, l2, l3}:
            continue
        if len(collection.objects) == 0:
            bpy.data.collections.remove(collection)

    text = bpy.data.texts.get('THREE_LAYER_CONTRACT') or bpy.data.texts.new('THREE_LAYER_CONTRACT')
    text.clear()
    text.write(
        'THREE LAYER CONTRACT\n'
        'L1_RIG: Scales main rig, tail rig, meta rig and rig helper widgets.\n'
        + (
            'L2_BODY: continuous neutral dragon body with wing geometry removed, plus eyes, teeth '
            'and tail strips.\n'
            if wingless else
            'L2_BODY: continuous neutral dragon body, eyes, teeth, tail strips and visible wing membrane.\n'
        )
        + 'L3_IDENTITY: species color, dorsal spines, head crown, scars, wing markings, aura and rider mount '
          'must remain separate objects or materials, never joined to L2_BODY.\n'
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    try:
        output_record = output.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        output_record = str(output)
    return {
        'schema_version': 1,
        'body_type_id': body_type_id,
        'label': label,
        'status': 'candidate_unapproved',
        'blender_version': bpy.app.version_string,
        'source': {
            'name': 'Blender Studio Scales (adult dragon) v2',
            'license': 'CC-BY-4.0',
            'attribution': 'Scales adult dragon © Blender Foundation | studio.blender.org',
            'source_blend': str(source_blend),
        },
        'rig_bones': len(rig.data.bones) + len(tail_rig.data.bones),
        'main_rig_bones': len(rig.data.bones),
        'tail_rig_bones': len(tail_rig.data.bones),
        'layers': {
            'L1_RIG': [obj.name for obj in l1.objects],
            'L2_BODY': [obj.name for obj in l2.objects],
            'L3_IDENTITY': [obj.name for obj in l3.objects],
        },
        'identity_anchors': anchor_records,
        'contract': {
            'identity_objects_must_remain_separate': True,
            'identity_must_not_join_body': True,
            'identity_must_not_join_each_other': True,
        },
        'scale': scale,
        'wingless': bool(wingless),
        'wing_geometry_removal': wing_removal,
        'output': output_record,
    }


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    results = []
    for item in config['body_types']:
        output = Path(item['output'])
        spec = build_dragon(
            Path(config['source_blend']),
            output,
            item['id'],
            item['label'],
            item.get('scale', [1.0, 1.0, 1.0]),
            wingless=bool(item.get('wingless')),
        )
        spec_path = Path(item['spec'])
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')
        results.append(spec)
    result = Path(config['result'])
    result.parent.mkdir(parents=True, exist_ok=True)
    result.write_text(json.dumps({'schema_version': 1, 'body_types': results}, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
