"""Normalize one licensed downloadable dragon source into the three-layer contract."""
import json
import math
from pathlib import Path
import re
import sys

import bpy
from mathutils import Matrix, Vector


LAYER_NAMES = ('L1_RIG', 'L2_BODY', 'L3_IDENTITY')


def safe_token(value):
    return re.sub(r'[^0-9A-Za-z]+', '_', value).strip('_') or 'SOURCE'


def world_mesh_bounds(meshes):
    points = [
        obj.matrix_world @ Vector(corner)
        for obj in meshes
        for corner in obj.bound_box
    ]
    if not points:
        raise ValueError('No visible mesh bounds')
    return (
        Vector((
            min(point.x for point in points),
            min(point.y for point in points),
            min(point.z for point in points),
        )),
        Vector((
            max(point.x for point in points),
            max(point.y for point in points),
            max(point.z for point in points),
        )),
    )


def import_source(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.suffix.lower() in {'.gltf', '.glb'}:
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    bpy.context.scene.frame_set(0)


def remove_scene_helpers():
    removed = []
    for obj in list(bpy.context.scene.objects):
        if obj.type in {'CAMERA', 'LIGHT'}:
            removed.append(obj.name)
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        if obj.type == 'MESH' and (
            obj.name == 'Icosphere'
            or obj.name.startswith('Chao')
            or (obj.name == 'Plane' and max(obj.dimensions) > 20.0)
            or 'proxy' in obj.name.lower()
            or obj.name.startswith('WGT')
            or obj.name.endswith('_col')
        ):
            removed.append(obj.name)
            bpy.data.objects.remove(obj, do_unlink=True)
    return removed


def clear_animation_state(rig):
    for obj in bpy.context.scene.objects:
        obj.animation_data_clear()
    for pose_bone in rig.pose.bones:
        pose_bone.location = (0.0, 0.0, 0.0)
        pose_bone.rotation_mode = 'XYZ'
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
        pose_bone.scale = (1.0, 1.0, 1.0)
    rig.data.pose_position = 'POSE'
    rig.update_tag()
    bpy.context.view_layer.update()


def choose_rig():
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
    if not armatures:
        raise ValueError('Imported source contains no armature')
    return max(armatures, key=lambda obj: len(obj.data.bones))


def body_meshes(rig):
    meshes = []
    auto_bound = []
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        modifiers = [modifier for modifier in obj.modifiers if modifier.type == 'ARMATURE']
        bound_to_rig = any(modifier.object == rig for modifier in modifiers)
        descendant = obj.parent == rig
        if not bound_to_rig and not descendant:
            # Some low-poly source files keep rigid wing/mouth meshes parented to
            # bones instead of using an Armature modifier.
            ancestor = obj.parent
            while ancestor is not None and ancestor != rig:
                ancestor = ancestor.parent
            descendant = ancestor == rig
        if not bound_to_rig and not descendant:
            wing_bones = [bone for bone in rig.data.bones if 'wing' in bone.name.lower()]
            if not wing_bones:
                raise ValueError(obj.name + ': detached mesh has no suitable wing bones')
            groups = {bone.name: obj.vertex_groups.new(name=bone.name) for bone in wing_bones}
            for vertex in obj.data.vertices:
                point = obj.matrix_world @ vertex.co
                nearest = min(
                    wing_bones,
                    key=lambda bone: distance_to_segment(
                        point,
                        rig.matrix_world @ bone.head_local,
                        rig.matrix_world @ bone.tail_local,
                    ),
                )
                groups[nearest.name].add([vertex.index], 1.0, 'REPLACE')
            modifier = obj.modifiers.new('EXTERNAL_AUTO_BIND', 'ARMATURE')
            modifier.object = rig
            modifier.use_vertex_groups = True
            obj.parent = rig
            auto_bound.append(obj.name)
        obj.hide_render = False
        meshes.append(obj)
    if not meshes:
        raise ValueError('Imported source contains no visible body meshes')
    return meshes, auto_bound


def distance_to_segment(point, start, end):
    direction = end - start
    if direction.length_squared < 1e-12:
        return (point - start).length
    factor = max(0.0, min(1.0, (point - start).dot(direction) / direction.length_squared))
    return (point - (start + direction * factor)).length


def bone_anchor(rig, predicate, axis='center'):
    matches = []
    for bone in rig.data.bones:
        if predicate(bone.name):
            point = bone.head_local.lerp(bone.tail_local, 0.5)
            matches.append((bone.name, point, bone))
    if not matches:
        return None

    def suffix_number(item):
        values = re.findall(r'(\d+)', item[0])
        return int(values[-1]) if values else -1

    _, point, bone = max(matches, key=suffix_number if axis == 'last' else lambda item: item[1].z)
    return bone.name, point


def create_anchor(collection, rig, subject_id, role, bone_name, local_point):
    empty = bpy.data.objects.new(f'ID_{role.upper()}_{subject_id}', None)
    empty.empty_display_type = 'PLAIN_AXES'
    empty.empty_display_size = 0.12
    empty.hide_render = True
    empty['layer_role'] = 'L3_IDENTITY_ANCHOR'
    empty['part_role'] = role
    empty['subject_id'] = subject_id
    collection.objects.link(empty)
    world = rig.matrix_world @ local_point
    empty.matrix_world = Matrix.Translation(world)
    world_matrix = empty.matrix_world.copy()
    empty.parent = rig
    empty.parent_type = 'BONE'
    empty.parent_bone = bone_name
    empty.matrix_world = world_matrix
    empty['anchor_bone_hint'] = bone_name
    return empty


def make_root(scene):
    root = bpy.data.objects.new('SOURCE_ROOT', None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.25
    scene.collection.objects.link(root)
    return root


def reparent_top_level(root):
    for obj in list(bpy.context.scene.objects):
        if obj == root or obj.parent is not None:
            continue
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_world = world


def normalize_scale(root, meshes, target_extent):
    minimum, maximum = world_mesh_bounds(meshes)
    extent = maximum - minimum
    longest = max(extent.x, extent.y, extent.z)
    if longest <= 1e-6:
        raise ValueError('Degenerate source bounds')
    root.scale = (target_extent / longest,) * 3
    bpy.context.view_layer.update()
    return {
        'original_min': list(minimum),
        'original_max': list(maximum),
        'original_longest_extent': longest,
        'target_longest_extent': target_extent,
        'uniform_scale': target_extent / longest,
    }


def bone_group(name):
    lowered = name.lower()
    if 'wing' in lowered:
        return 'WINGS'
    if any(token in lowered for token in ('front_leg', 'back_leg', 'upper_arm', 'forearm', 'thigh', 'shin', 'foot', 'toe', 'claw')):
        return 'LIMBS'
    if 'tail' in lowered:
        return 'TAIL'
    if any(token in lowered for token in ('head', 'jaw', 'eye', 'lid', 'lip', 'nose', 'neck', 'horn')):
        return 'HEAD_NECK'
    if any(token in lowered for token in ('spine', 'chest', 'hips', 'root', 'pelvis', 'back')):
        return 'BODY'
    return 'OTHER'


def add_bone_collections(rig):
    groups = {}
    for bone in rig.data.bones:
        group_name = bone_group(bone.name)
        collection = rig.data.collections.get(group_name)
        if collection is None:
            collection = rig.data.collections.new(group_name)
        collection.assign(bone)
        groups.setdefault(group_name, []).append(bone.name)
    return groups


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    source = Path(config['source_path'])
    output = Path(config['output'])
    spec_path = Path(config['spec'])
    subject_id = config['subject_id']
    import_source(source)
    removed_helpers = remove_scene_helpers()
    rig = choose_rig()
    clear_animation_state(rig)
    meshes, auto_bound_meshes = body_meshes(rig)
    scene = bpy.context.scene
    l1 = bpy.data.collections.new('L1_RIG')
    l2 = bpy.data.collections.new('L2_BODY')
    l3 = bpy.data.collections.new('L3_IDENTITY')
    scene.collection.children.link(l1)
    scene.collection.children.link(l2)
    scene.collection.children.link(l3)
    root = make_root(scene)
    reparent_top_level(root)
    normalization = normalize_scale(root, meshes, float(config.get('target_extent', 8.0)))

    for collection in list(scene.collection.children):
        if collection not in {l1, l2, l3} and len(collection.objects) == 0:
            bpy.data.collections.remove(collection)

    for current in list(root.users_collection):
        current.objects.unlink(root)
    l1.objects.link(root)
    for current in list(rig.users_collection):
        current.objects.unlink(rig)
    l1.objects.link(rig)
    rig['layer_role'] = 'L1_RIG'
    rig['subject_id'] = subject_id
    rig['source_id'] = config['source_id']
    rig['license'] = config['license']
    rig['dedicated_source_structure'] = True
    rig['wing_count'] = int(config['wings'])
    rig['locomotor_limb_count'] = 4
    rig['status'] = 'candidate_unapproved'
    root['layer_role'] = 'L1_RIG_HELPER'
    root['subject_id'] = subject_id

    source_actions = sorted(action.name for action in bpy.data.actions)
    bone_groups = add_bone_collections(rig)
    body_records = []
    for index, obj in enumerate(sorted(meshes, key=lambda item: item.name), 1):
        original_name = obj.name
        for current in list(obj.users_collection):
            current.objects.unlink(obj)
        l2.objects.link(obj)
        obj.name = f'BODY_{safe_token(subject_id)}_{index:02d}_{safe_token(original_name)}'
        obj['layer_role'] = 'L2_BODY'
        obj['subject_id'] = subject_id
        obj['source_object_name'] = original_name
        body_records.append(obj.name)

    head_anchor = bone_anchor(
        rig,
        lambda name: 'head' in name.lower() and not any(
            token in name.lower() for token in ('eye', 'lid', 'horn', 'mouth')
        ),
    )
    if head_anchor is None:
        head_anchor = bone_anchor(rig, lambda name: 'neck' in name.lower(), axis='last')
    tail_anchor = bone_anchor(rig, lambda name: 'tail' in name.lower(), axis='last')
    wing_candidates = [bone for bone in rig.data.bones if 'wing' in bone.name.lower()]
    dorsal_anchor = bone_anchor(
        rig,
        lambda name: any(token in name.lower() for token in ('spine', 'chest', 'back')),
    )
    anchors = []
    for role, record in (
        ('head_crown', head_anchor),
        ('dorsal_identity', dorsal_anchor),
        ('tail_fin', tail_anchor),
    ):
        if record:
            anchors.append(create_anchor(l3, rig, subject_id, role, record[0], record[1]))
    if wing_candidates:
        for side in ('L', 'R'):
            side_bones = [bone for bone in wing_candidates if side.lower() in bone.name.lower()]
            if side_bones:
                bone = side_bones[0]
                anchors.append(create_anchor(
                    l3, rig, subject_id, 'wing_structure_' + side.lower(),
                    bone.name, bone.head_local,
                ))
    for role, record in (
        ('limb_armor_front', bone_anchor(rig, lambda name: any(
            token in name.lower() for token in (
                'upper_arm', 'front_leg', 'forearm', 'leg_front',
                'arm1_', 'arm2_', 'shoulder_',
            )
        ))),
        ('limb_armor_hind', bone_anchor(rig, lambda name: any(
            token in name.lower() for token in (
                'thigh', 'back_leg', 'hind', 'leg_back',
                'leg1_', 'leg2_', 'hip_',
            )
        ))),
    ):
        if record:
            anchors.append(create_anchor(l3, rig, subject_id, role, record[0], record[1]))

    # Every remaining non-body, non-rig object is a helper. This covers source
    # empties used for transforms and keeps all objects inside exactly one layer.
    linked_objects = set(l1.objects) | set(l2.objects) | set(l3.objects)
    for obj in list(scene.objects):
        if obj in linked_objects:
            continue
        if obj == rig or obj == root:
            continue
        for current in list(obj.users_collection):
            current.objects.unlink(obj)
        l1.objects.link(obj)
        obj['layer_role'] = 'L1_RIG_HELPER'
        obj.hide_render = True

    text = bpy.data.texts.new('EXTERNAL_DRAGON_SOURCE_CONTRACT')
    text.write(
        f'{config["label"]} / {subject_id}\n'
        f'Source: {config["source_url"]}\n'
        f'Author: {config["author"]}\n'
        f'License: {config["license"]}\n'
        + (f'Attribution: {config["required_attribution"]}\n' if config.get('required_attribution') else '')
        + '\nL1_RIG: imported armature and transform helpers only.\n'
        'L2_BODY: imported neutral body/anatomy meshes; no post-import join performed.\n'
        'L3_IDENTITY: hidden anchors only at this stage; Hero cosmetic meshes remain separate.\n'
        'This normalized source is a structural candidate, not a finished Hero model.\n'
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    layer_objects = {
        name: [obj.name for obj in collection.objects]
        for name, collection in (('L1_RIG', l1), ('L2_BODY', l2), ('L3_IDENTITY', l3))
    }
    all_layer_objects = [name for values in layer_objects.values() for name in values]
    if len(all_layer_objects) != len(set(all_layer_objects)):
        raise ValueError('Layer object overlap after normalization')
    spec = {
        'schema_version': 1,
        'subject_id': subject_id,
        'label': config['label'],
        'source_id': config['source_id'],
        'source_path': config['source_path'],
        'source_url': config['source_url'],
        'author': config['author'],
        'license': config['license'],
        'license_url': config['license_url'],
        'required_attribution': config.get('required_attribution'),
        'status': 'candidate_unapproved',
        'blender_version': bpy.app.version_string,
        'rig_object': rig.name,
        'original_bone_count': len(rig.data.bones),
        'bone_groups': {key: value for key, value in bone_groups.items()},
        'body_meshes': body_records,
        'identity_anchors': [obj.name for obj in anchors],
        'actions': source_actions,
        'normalization': normalization,
        'locomotor_limb_count': 4,
        'wings': int(config['wings']),
        'removed_scene_helpers': removed_helpers,
        'auto_bound_meshes': auto_bound_meshes,
        'layers': layer_objects,
        'contract': {
            'three_layers_disjoint': True,
            'no_post_import_join': True,
            'hero_specific_l3_pending': True,
        },
        'limitations': [
            'Imported source normalized as a structural candidate; no final Hero identity approval',
            'Original source topology and animation quality retained; no production retopology claimed',
            'L3 cosmetics remain separate and are not authored in this normalization step',
        ],
    }
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')
    print('EXTERNAL_DRAGON_BASE_OK', json.dumps({
        'subject_id': subject_id,
        'source_id': config['source_id'],
        'bone_count': len(rig.data.bones),
        'body_mesh_count': len(body_records),
        'output': str(output),
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
