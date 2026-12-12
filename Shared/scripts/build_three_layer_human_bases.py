"""Create MPFB/Rigify human bases with strict RIG/BODY/IDENTITY separation."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


EXTENSION_MODULE = 'bl_ext.blender_org.mpfb'


def enable_dependencies():
    if 'rigify' not in bpy.context.preferences.addons:
        result = bpy.ops.preferences.addon_enable(module='rigify')
        if 'FINISHED' not in result:
            raise RuntimeError('Could not enable Rigify')
    if EXTENSION_MODULE not in bpy.context.preferences.addons:
        result = bpy.ops.preferences.addon_enable(module=EXTENSION_MODULE)
        if 'FINISHED' not in result:
            raise RuntimeError('Could not enable MPFB')


def import_services():
    from bl_ext.blender_org.mpfb.services import HumanService
    from bl_ext.blender_org.mpfb.services import RigService
    from bl_ext.blender_org.mpfb.services import TargetService
    return HumanService, RigService, TargetService


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name, color, roughness=0.82):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = color
        bsdf.inputs['Roughness'].default_value = roughness
    return mat


def move_to_collection(obj, collection):
    for current in list(obj.users_collection):
        current.objects.unlink(obj)
    collection.objects.link(obj)


def body_extent(body):
    points = [body.matrix_world @ vertex.co for vertex in body.data.vertices]
    minimum = Vector((
        min(point.x for point in points),
        min(point.y for point in points),
        min(point.z for point in points),
    ))
    maximum = Vector((
        max(point.x for point in points),
        max(point.y for point in points),
        max(point.z for point in points),
    ))
    return minimum, maximum


def nearest_bone(rig, target, prefixes):
    candidates = []
    for pose_bone in rig.pose.bones:
        if prefixes and not any(pose_bone.name.startswith(prefix) for prefix in prefixes):
            continue
        point = rig.matrix_world @ pose_bone.head
        candidates.append(((point - target).length, pose_bone.name))
    return min(candidates)[1] if candidates else None


def create_anchor(collection, rig, body_id, part_role, target, bone_prefixes):
    empty = bpy.data.objects.new(f'ID_{part_role.upper()}_{body_id}', None)
    empty.empty_display_type = 'PLAIN_AXES'
    empty.empty_display_size = 0.07
    collection.objects.link(empty)
    empty.location = target
    empty['layer_role'] = 'L3_IDENTITY_ANCHOR'
    empty['part_role'] = part_role
    empty['body_type_id'] = body_id
    bone_name = nearest_bone(rig, target, bone_prefixes)
    if bone_name:
        empty['anchor_bone_hint'] = bone_name
        world_matrix = empty.matrix_world.copy()
        empty.parent = rig
        empty.parent_type = 'BONE'
        empty.parent_bone = bone_name
        empty.matrix_world = world_matrix
    empty.hide_render = True
    return empty


def build_body(body_spec, output_path):
    clear_scene()
    enable_dependencies()
    HumanService, RigService, TargetService = import_services()
    body_id = body_spec['id']
    macro = TargetService.get_default_macro_info_dict()
    macro['race'] = {'african': 1.0 / 3.0, 'asian': 1.0 / 3.0, 'caucasian': 1.0 / 3.0}
    for key, value in body_spec['macros'].items():
        macro[key] = value

    body = HumanService.create_human(
        mask_helpers=True,
        detailed_helpers=True,
        extra_vertex_groups=True,
        feet_on_ground=True,
        scale=0.1,
        macro_detail_dict=macro,
    )
    body.name = 'BODY_' + body_id
    body.data.name = body.name + '_mesh'
    body['layer_role'] = 'L2_BODY'
    body['body_type_id'] = body_id
    body['source'] = 'MakeHuman MPFB2 system base mesh'
    body['source_license'] = 'CC0-1.0'
    body.data.materials.clear()
    body.data.materials.append(material('MAT_BODY_NEUTRAL', (0.32, 0.38, 0.45, 1.0)))

    meta_rig = HumanService.add_builtin_rig(
        body,
        'rigify.human_toes',
        import_weights=True,
    )
    if meta_rig is None:
        raise RuntimeError(body_id + ': MPFB could not create Rigify meta rig')
    rig = RigService.generate_rigify_rig(
        meta_rig,
        name='RIG_' + body_id,
        meta_rig_action='hide',
    )
    if rig is None:
        raise RuntimeError(body_id + ': Rigify generation failed')
    rig.name = 'RIG_' + body_id
    rig.data.name = rig.name + '_armature'
    rig['layer_role'] = 'L1_RIG'
    rig['body_type_id'] = body_id
    rig['source'] = 'MPFB2 Rigify human_toes'
    rig['source_license'] = 'MPFB GPL add-on; MakeHuman body assets CC0-1.0'
    rig['identity_layer_rule'] = 'Never join L2_BODY or L3_IDENTITY objects into the rig/body mesh'

    l1 = bpy.data.collections.new('L1_RIG')
    l2 = bpy.data.collections.new('L2_BODY')
    l3 = bpy.data.collections.new('L3_IDENTITY')
    bpy.context.scene.collection.children.link(l1)
    bpy.context.scene.collection.children.link(l2)
    bpy.context.scene.collection.children.link(l3)
    move_to_collection(rig, l1)
    move_to_collection(meta_rig, l1)
    move_to_collection(body, l2)

    minimum, maximum = body_extent(body)
    center = (minimum + maximum) / 2
    height = maximum.z - minimum.z
    anchors = {
        'hair': Vector((center.x, center.y, maximum.z - height * 0.06)),
        'outfit_top': Vector((center.x, center.y, minimum.z + height * 0.68)),
        'outfit_lower': Vector((center.x, center.y, minimum.z + height * 0.48)),
        'tail': Vector((center.x, maximum.y, minimum.z + height * 0.48)),
        'ears': Vector((center.x, center.y, maximum.z - height * 0.12)),
        'horns': Vector((center.x, center.y, maximum.z - height * 0.08)),
        'head_fin': Vector((center.x, maximum.y, maximum.z - height * 0.16)),
        'halo': Vector((center.x, center.y, maximum.z + height * 0.08)),
        'weapon_hand_R': Vector((minimum.x, center.y, minimum.z + height * 0.48)),
    }
    prefixes = {
        'hair': ('DEF-head', 'head', 'DEF-forehead'),
        'outfit_top': ('DEF-spine', 'DEF-chest'),
        'outfit_lower': ('DEF-spine', 'DEF-pelvis'),
        'tail': ('DEF-spine', 'DEF-pelvis'),
        'ears': ('DEF-head', 'head', 'DEF-forehead'),
        'horns': ('DEF-head', 'head', 'DEF-forehead'),
        'head_fin': ('DEF-head', 'head', 'DEF-forehead'),
        'halo': ('DEF-head', 'head', 'DEF-forehead'),
        'weapon_hand_R': ('DEF-hand.R', 'DEF-forearm.R'),
    }
    anchor_records = {}
    for role, point in anchors.items():
        anchor = create_anchor(l3, rig, body_id, role, point, prefixes[role])
        anchor_records[role] = {
            'object': anchor.name,
            'anchor_bone_hint': anchor.get('anchor_bone_hint'),
        }

    anchor_objects = {bpy.data.objects[item['object']] for item in anchor_records.values()}
    for obj in list(bpy.data.objects):
        if obj in {rig, meta_rig, body} or obj in anchor_objects:
            continue
        obj['layer_role'] = 'L1_RIG_HELPER'
        obj.hide_render = True
        move_to_collection(obj, l1)
    rig['layer_role'] = 'L1_RIG'
    meta_rig['layer_role'] = 'L1_RIG'
    for obj in l2.objects:
        obj['layer_role'] = 'L2_BODY'
    for obj in l3.objects:
        obj['layer_role'] = 'L3_IDENTITY_ANCHOR'

    text = bpy.data.texts.new('THREE_LAYER_CONTRACT')
    text.write(
        'THREE LAYER CONTRACT\n'
        'L1_RIG: armature and controls. Never join identity objects into it.\n'
        'L2_BODY: one continuous neutral body mesh. No clothes, hair, horns, tail or weapon.\n'
        'L3_IDENTITY: every hair, clothing, horn, ear, tail, wing, weapon or accessory stays '
        'as a separate object with layer_role=L3_IDENTITY.\n'
        'Identity layers may use Armature modifiers or bone parenting, but must not be joined '
        'to L2_BODY or merged with each other before export.\n'
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    try:
        output_record = output_path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        output_record = str(output_path)
    spec = {
        'schema_version': 1,
        'body_type_id': body_id,
        'label': body_spec['label'],
        'status': 'candidate_unapproved',
        'blender_version': bpy.app.version_string,
        'extensions': {'mpfb': EXTENSION_MODULE, 'rigify': 'rigify'},
        'licenses': {
            'mpfb_addon': 'GPL-compatible open source',
            'makehuman_core_assets': 'CC0-1.0',
            'rigify': 'GPL Blender add-on',
        },
        'body_object': body.name,
        'body_vertices': len(body.data.vertices),
        'body_polygons': len(body.data.polygons),
        'body_dimensions': list(body.dimensions),
        'rig_object': rig.name,
        'rig_bones': len(rig.data.bones),
        'layers': {
            'L1_RIG': [rig.name],
            'L2_BODY': [body.name],
            'L3_IDENTITY': [anchor.name for anchor in l3.objects],
        },
        'identity_anchors': anchor_records,
        'contract': {
            'identity_objects_must_remain_separate': True,
            'identity_must_not_join_body': True,
            'identity_must_not_join_each_other': True,
        },
        'output': output_record,
    }
    return spec


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    results = []
    for body_spec in config['body_types']:
        output = Path(body_spec['output'])
        spec = build_body(body_spec, output)
        spec_path = Path(body_spec['spec'])
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')
        results.append(spec)
    result_path = Path(config['result'])
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps({
        'schema_version': 1,
        'body_types': results,
    }, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
