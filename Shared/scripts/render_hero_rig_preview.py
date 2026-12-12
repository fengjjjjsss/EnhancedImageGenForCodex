"""Render color-coded skeleton previews from saved Hero rig .blend files."""
import json
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pose_retarget as retarget
from mathutils import Vector


COLORS = {
    'body': (0.96, 0.31, 0.14, 1.0),
    'joint': (0.96, 0.96, 0.92, 1.0),
    'arm': (0.10, 0.72, 1.00, 1.0),
    'leg': (0.22, 0.88, 0.46, 1.0),
    'digit': (1.00, 0.78, 0.10, 1.0),
    'tail': (0.70, 0.42, 1.00, 1.0),
    'wing': (0.12, 0.92, 0.86, 1.0),
    'head': (1.00, 0.54, 0.82, 1.0),
}


def visible_bone(armature, bone):
    collections = [
        collection for collection in armature.data.collections
        if bone.name in collection.bones
    ]
    return retarget.active(bone) and (not collections or any(collection.is_visible for collection in collections))


def category_for_bone(name):
    lowered = name.lower()
    if lowered.startswith('joint.'):
        return 'joint'
    if 'finger' in lowered or 'thumb' in lowered or lowered.startswith('toe.'):
        return 'digit'
    if lowered.startswith(('wing_', 'wing.', 'wing-')):
        return 'wing'
    if lowered.startswith('tail.'):
        return 'tail'
    if lowered.startswith((
        'ear.', 'horn.', 'crest.', 'head_fin', 'eye.', 'eyelid.',
        'brow.', 'cheek.', 'lip.', 'mouth.', 'nose', 'tongue', 'jaw',
    )):
        return 'head'
    if lowered.startswith((
        'clavicle.', 'upper_arm', 'forearm.', 'hand.', 'palm.',
    )):
        return 'arm'
    if lowered.startswith((
        'thigh.', 'shin.', 'foot.', 'toe.platform.', 'upper.fore', 'lower.fore',
        'paw.fore', 'claw.', 'upper.hind', 'lower.hind', 'paw.hind',
    )):
        return 'leg'
    if lowered.startswith(('head', 'neck.', 'chest', 'spine.', 'pelvis')):
        return 'body'
    return 'body'


def append_cylinder(vertices, faces, material_indices, material_index, start, end, radius):
    direction = end - start
    if direction.length < 1e-6:
        return
    direction.normalize()
    reference = Vector((0, 0, 1))
    if abs(direction.dot(reference)) > 0.92:
        reference = Vector((0, -1, 0))
    axis_u = direction.cross(reference).normalized()
    axis_v = direction.cross(axis_u).normalized()
    vertex_start = len(vertices)
    sides = 7
    for center in (start, end):
        for index in range(sides):
            angle = 2 * math.pi * index / sides
            point = center + axis_u * math.cos(angle) * radius + axis_v * math.sin(angle) * radius
            vertices.append(tuple(point))
    for index in range(sides):
        next_index = (index + 1) % sides
        faces.append((vertex_start + index, vertex_start + next_index,
                      vertex_start + sides + next_index, vertex_start + sides + index))
        material_indices.append(material_index)


def append_joint(vertices, faces, material_indices, material_index, center, radius):
    vertex_start = len(vertices)
    points = [
        (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
    ]
    for point in points:
        vertices.append(tuple(center + Vector(point) * radius))
    octahedron_faces = [
        (0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
        (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5),
    ]
    for face in octahedron_faces:
        faces.append(tuple(vertex_start + index for index in face))
        material_indices.append(material_index)


def make_material(name, color):
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new('ShaderNodeOutputMaterial')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = color
    emission.inputs['Strength'].default_value = 1.45
    material.node_tree.links.new(emission.outputs['Emission'], output.inputs['Surface'])
    return material


def make_envelope_material(name, color, opacity):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color[:3], opacity)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()
    output = nodes.new('ShaderNodeOutputMaterial')
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = (*color[:3], 1.0)
    emission.inputs['Strength'].default_value = 0.72
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs['Fac'].default_value = opacity
    links.new(transparent.outputs['BSDF'], mix.inputs[1])
    links.new(emission.outputs['Emission'], mix.inputs[2])
    links.new(mix.outputs['Shader'], output.inputs['Surface'])
    if hasattr(material, 'surface_render_method'):
        material.surface_render_method = 'DITHERED'
    return material


def bone_collection_names(armature, data_bone):
    return {
        collection.name
        for collection in armature.data.collections
        if data_bone.name in collection.bones
    }


def build_skeleton_mesh(armature, item):
    vertices, faces, material_indices = [], [], []
    material_names = list(COLORS)
    scale = max(
        max(armature.dimensions), 1.0,
    )
    base_radius = max(scale * 0.0045, 0.004)
    prefixes = tuple(item.get('bone_prefixes', []))
    extra_control_collections = set(item.get('include_control_collections', []))
    for data_bone in armature.data.bones:
        if prefixes and not any(data_bone.name.startswith(prefix) for prefix in prefixes):
            continue
        collection_names = bone_collection_names(armature, data_bone)
        include_control_joint = 'CONTROL_JOINTS' in collection_names
        include_extra_control = bool(collection_names & extra_control_collections)
        if (
            (
                not data_bone.use_deform
                and data_bone.name != 'halo'
                and not include_control_joint
                and not include_extra_control
            )
            or not visible_bone(armature, data_bone)
        ):
            continue
        pose_bone = armature.pose.bones[data_bone.name]
        start = armature.matrix_world @ pose_bone.head
        end = armature.matrix_world @ pose_bone.tail
        category = category_for_bone(data_bone.name)
        material_index = material_names.index(category)
        radius = base_radius
        if category == 'digit':
            radius *= 0.75
        elif category in {'tail', 'wing'}:
            radius *= 0.92
        elif category == 'joint':
            radius *= 1.08
        append_cylinder(vertices, faces, material_indices, material_index, start, end, radius)
        joint_scale = 2.05 if category == 'joint' else 1.65
        append_joint(
            vertices, faces, material_indices, material_index,
            start, radius * joint_scale,
        )
    if item.get('show_head_sphere'):
        signature = json.loads(armature.get('anatomy_signature') or '{}')
        center = signature.get('head_center')
        radius = signature.get('head_radius')
        if signature.get('head_proxy') == 'sphere' and center and radius:
            material_index = material_names.index('head')
            head = armature.pose.bones['head']
            center = armature.matrix_world @ head.matrix @ head.bone.matrix_local.inverted() @ Vector(center)
            radius = float(radius)
            segments = 20
            for axis_a, axis_b in (
                (Vector((1, 0, 0)), Vector((0, 1, 0))),
                (Vector((1, 0, 0)), Vector((0, 0, 1))),
                (Vector((0, 1, 0)), Vector((0, 0, 1))),
            ):
                ring = [
                    center
                    + axis_a * math.cos(2 * math.pi * index / segments) * radius
                    + axis_b * math.sin(2 * math.pi * index / segments) * radius
                    for index in range(segments + 1)
                ]
                for start, end in zip(ring, ring[1:]):
                    append_cylinder(
                        vertices, faces, material_indices, material_index,
                        start, end, base_radius * 1.15,
                    )
    mesh = bpy.data.meshes.new('PREVIEW_SKELETON_MESH')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new('PREVIEW_SKELETON', mesh)
    bpy.context.scene.collection.objects.link(obj)
    for category in material_names:
        mesh.materials.append(make_material('MAT_PREVIEW_' + category.upper(), COLORS[category]))
    for polygon, material_index in zip(mesh.polygons, material_indices):
        polygon.material_index = material_index
    return obj


def envelope_mesh(name, vertices, faces, color, opacity):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.materials.append(make_envelope_material('MAT_' + name, color, opacity))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def proxy_radii(objects, bones):
    radii = {}
    frames = {
        bone.name: bone.matrix_local.inverted()
        for bone in bones
    }
    for obj in objects:
        names = {group.index: group.name for group in obj.vertex_groups if group.name in frames}
        for vertex in obj.data.vertices:
            for weight in vertex.groups:
                name = names.get(weight.group)
                if name is not None:
                    local = frames[name] @ vertex.co
                    radius = math.hypot(local.x, local.z)
                    radii[name] = max(radii.get(name, 0.0), radius)
    return radii


def swept_surface(armature, name, points, color, opacity, depth_ratio):
    rings = []
    sides = 16
    for index, (center, bone, radius) in enumerate(points):
        before = points[max(0, index - 1)][0]
        after = points[min(len(points) - 1, index + 1)][0]
        tangent = (after - before).normalized()
        if tangent.length < 1e-6:
            tangent = (bone.tail - bone.head).normalized()
        across = bone.matrix.to_3x3().col[0].copy()
        across = (across - tangent * across.dot(tangent)).normalized()
        if across.length < 1e-6:
            across = tangent.orthogonal().normalized()
        depth = tangent.cross(across).normalized()
        if rings and across.dot(rings[-1][0]) < 0:
            across.negate()
            depth.negate()
        rings.append((across, [
            armature.matrix_world @ (
                center + across * math.cos(angle) * radius
                + depth * math.sin(angle) * radius * depth_ratio
            )
            for angle in (2 * math.pi * j / sides for j in range(sides))
        ]))
    vertices = [point for _, ring in rings for point in ring]
    faces = [
        (start + j, start + (j + 1) % sides, start + sides + (j + 1) % sides, start + sides + j)
        for start in range(0, len(vertices) - sides, sides) for j in range(sides)
    ]
    faces.extend((tuple(reversed(range(sides))), tuple(range(len(vertices) - sides, len(vertices)))))
    return envelope_mesh(name, vertices, faces, color, opacity)


def add_body_surface(armature, radii):
    bones = armature.pose.bones
    creature = bool(armature.get('species_id'))
    spine = sorted(b.name for b in bones if b.name.startswith('spine.'))
    neck = sorted(b.name for b in bones if b.name.startswith('neck.'))
    torso = [bones[name] for name in ['pelvis', *spine, 'chest']]
    if creature:
        width = (bones['upper.hind.L'].bone.head_local - bones['upper.hind.R'].bone.head_local).length
    else:
        width = (bones['thigh.L'].bone.head_local - bones['thigh.R'].bone.head_local).length
    body_radius = radii.get('pelvis', width * 0.66)
    points = []
    tail = sorted((b for b in bones if b.name.startswith('tail.') and visible_bone(armature, b.bone)),
                  key=lambda b: b.name)
    if tail:
        # Continue down the registered tail instead of truncating at the third joint.
        points.append((tail[-1].tail.copy(), tail[-1], radii.get(tail[-1].name, body_radius * 0.05)))
        for bone in reversed(tail):
            points.append((bone.head.copy(), bone, radii.get(bone.name, body_radius * 0.12)))
        # Tail and pelvis begin at overlapping points. The next ring is at the
        # spine attachment, after the tail's radius has expanded into the hips.
        if creature:
            torso = torso[1:]
    for index, bone in enumerate(torso):
        fraction = index / max(1, len(torso) - 1)
        radius = body_radius * (0.92 + 0.12 * fraction - 0.2 * math.sin(math.pi * fraction))
        points.append((bone.head.copy(), bone, radii.get(bone.name, radius)))
    for index, name in enumerate(neck):
        bone = bones[name]
        fraction = index / max(1, len(neck) - 1)
        radius = body_radius * ((0.67 if creature else 0.45) - 0.14 * fraction)
        points.append((bone.head.copy(), bone, radii.get(name, radius)))
    points.append((bone.tail.copy(), bone, points[-1][2] * 0.82))
    return swept_surface(armature, 'PREVIEW_CONTINUOUS_BODY', points,
                         (0.28, 0.58, 0.75), 0.69, 0.92 if creature else 0.72)


def add_limb_surface(armature, radii, names, anchor_name, min_radius):
    bones = armature.pose.bones
    if not all(name in bones and visible_bone(armature, bones[name].bone) for name in names):
        return None
    chain = [bones[name] for name in names]
    first, middle, last = chain
    radius = radii.get(first.name, max(first.bone.length * 0.24, min_radius))
    anchor = bones[anchor_name]
    points = [(bone.head.copy(), bone, radii.get(bone.name, radius * factor))
              for bone, factor in zip(chain, (1.0, 0.8, 0.58))]
    if (first.head - anchor.head).length > radius * 0.8:
        points.insert(0, (anchor.head.lerp(first.head, 0.25), anchor, radius * 0.84))
    points.append((last.tail.copy(), last, radius * 0.39))
    return swept_surface(armature, 'PREVIEW_LIMB_' + first.name, points, (0.30, 0.55, 0.48), 0.44, 0.88)


def add_head_surface(armature, proxies):
    bone = armature.pose.bones['head']
    parts = [obj for obj in proxies if obj.get('proxy_group') in {'head', 'head_sphere'}]
    if not parts:
        return None
    # A compact head silhouette uses the head transform alone. Jaw and small
    # independent facial controls remain visible in the bone overlay.
    transform = armature.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted()
    vertices, faces = [], []
    for obj in parts:
        offset = len(vertices)
        vertices.extend(transform @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset + i for i in poly.vertices) for poly in obj.data.polygons)
    return envelope_mesh('PREVIEW_HEAD_ENVELOPE', vertices, faces, (0.49, 0.40, 0.62), 0.55)


def add_wing_surface(armature, side):
    bones = armature.pose.bones
    digits = {}
    for bone in bones:
        if bone.name.startswith('wing_digit') and bone.name.endswith('.' + side):
            digits.setdefault(bone.name.split('.')[0], []).append(bone)
    if not digits:
        return None
    rows = []
    for name in sorted(digits):
        chain = sorted(digits[name], key=lambda bone: bone.name)
        rows.append([chain[0].head, *(bone.tail for bone in chain)])
    width = len(rows[0])
    vertices = [armature.matrix_world @ point for row in rows for point in row]
    faces = []
    for row in range(len(rows) - 1):
        faces.append((row * width, row * width + 1, (row + 1) * width + 1))
        for col in range(1, width - 1):
            start = row * width + col
            faces.append((start, start + 1, start + width + 1, start + width))
    # The inner web joins the innermost digit to the flank behind the wing root.
    anchor = len(vertices)
    vertices.append(armature.matrix_world @ bones['wing_root.' + side].head)
    inner = (len(rows) - 1) * width
    faces.extend((anchor, inner + c, inner + c + 1) for c in range(width - 1))
    return envelope_mesh('PREVIEW_WING_MEMBRANE_' + side, vertices, faces, (0.14, 0.42, 0.47), 0.32)


def add_camera_and_render(scene, skeleton, output, item):
    coordinates = [vertex.co.copy() for vertex in skeleton.data.vertices]
    if item.get('continuous_envelope'):
        for obj in scene.objects:
            if obj.type == 'MESH' and obj != skeleton and not obj.hide_render:
                coordinates.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
    minimum = Vector((
        min(point.x for point in coordinates),
        min(point.y for point in coordinates),
        min(point.z for point in coordinates),
    ))
    maximum = Vector((
        max(point.x for point in coordinates),
        max(point.y for point in coordinates),
        max(point.z for point in coordinates),
    ))
    center = (minimum + maximum) / 2
    extent = maximum - minimum
    ortho_scale = max(extent.x, extent.y * 1.05, extent.z) * 1.28
    direction = Vector(item.get('camera_direction', (1.15, -1.35, 0.58))).normalized()
    camera_data = bpy.data.cameras.new('PREVIEW_CAMERA_DATA')
    camera_data.type = 'ORTHO'
    resolution = int(item.get('resolution', 720))
    resolution_y = int(item.get('resolution_y', resolution))
    minimum_scale = float(item.get('minimum_ortho_scale', 1.0))
    if item.get('projected_framing'):
        rotation = (-direction).to_track_quat('-Z', 'Y')
        view_points = [rotation.inverted() @ point for point in coordinates]
        if item.get('envelope_framing') == 'torso':
            # The focused export intentionally crops distal anatomy.
            body = scene.objects['PREVIEW_CONTINUOUS_BODY']
            view_points = [rotation.inverted() @ v.co for v in body.data.vertices]
        lo = Vector(tuple(min(point[i] for point in view_points) for i in range(3)))
        hi = Vector(tuple(max(point[i] for point in view_points) for i in range(3)))
        center = rotation @ ((lo + hi) / 2)
        width, height, _ = hi - lo
        ratio = resolution / resolution_y
        ortho_scale = max(width / min(1.0, ratio), height * max(1.0, ratio)) * 1.14
    camera_data.ortho_scale = max(ortho_scale, minimum_scale)
    camera_data.lens = 55
    camera = bpy.data.objects.new('PREVIEW_CAMERA', camera_data)
    scene.collection.objects.link(camera)
    camera.location = center + direction * max(ortho_scale * 2.5, 4.0)
    camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera

    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False
    scene.render.filepath = str(output)
    scene.render.image_settings.color_mode = 'RGBA'
    if scene.world is None:
        scene.world = bpy.data.worlds.new('PREVIEW_WORLD')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get('Background')
    if background:
        background.inputs['Color'].default_value = (0.012, 0.018, 0.028, 1.0)
        background.inputs['Strength'].default_value = 0.28
    bpy.ops.render.render(write_still=True)


def render_item(item):
    bpy.ops.wm.open_mainfile(
        filepath=str(item['blend']),
        load_ui=False,
        use_scripts=False,
    )
    scene = bpy.context.scene
    show_body_envelope = bool(item.get('show_body_envelope'))
    continuous = bool(item.get('continuous_envelope'))
    envelope_groups = {'body', 'head'}
    proxies = []
    for obj in list(scene.objects):
        group = obj.get('proxy_group', '')
        if obj.type == 'MESH' and group:
            proxies.append(obj)
        use_envelope = group in envelope_groups
        if continuous:
            use_envelope = False
        if (
            show_body_envelope
            and obj.type == 'MESH'
            and use_envelope
            and not obj.hide_viewport
        ):
            obj.hide_render = False
            opacity = 0.34 if obj.get('proxy_group') == 'body' else 0.28
            color = (0.18, 0.33, 0.44) if obj.get('proxy_group') == 'body' else (0.38, 0.46, 0.56)
            obj.data.materials.clear()
            obj.data.materials.append(
                make_envelope_material(
                    f'MAT_ENVELOPE_{obj.name}',
                    color,
                    opacity,
                )
            )
        elif obj.type in {'MESH', 'CURVE', 'LIGHT', 'CAMERA'}:
            obj.hide_render = True
    armatures = [obj for obj in scene.objects if obj.type == 'ARMATURE']
    if len(armatures) != 1:
        raise ValueError(item['id'] + ': expected exactly one armature')
    armature = armatures[0]
    audit = None
    if armature.get('subject_id') or item.get('require_hero'):
        audit = retarget.verify_instance(item['blend'])
        metrics = retarget.measure(armature)
        if (armature.get('subject_id') != audit['subject_id']
                or metrics['topology_sha256'] != audit['topology_sha256']):
            raise ValueError('Loaded armature differs from solved Hero')
    skeleton = build_skeleton_mesh(armature, item)
    surfaces = []
    if continuous:
        radii = proxy_radii(proxies, armature.data.bones)
        surfaces.append(add_body_surface(armature, radii))
        if head := add_head_surface(armature, proxies):
            surfaces.append(head)
        for side in ('L', 'R'):
            if wing := add_wing_surface(armature, side):
                surfaces.append(wing)
            if armature.get('species_id'):
                limb_specs = [
                    (tuple(f'{part}.{limb}.{side}' for part in ('upper', 'lower', 'paw')), anchor)
                    for limb, anchor in (('fore', 'scapula.' + side), ('hind', 'pelvis'))
                ]
            else:
                limb_specs = [
                    (tuple(part + '.' + side for part in parts), anchor)
                    for parts, anchor in ((('upper_arm', 'forearm', 'hand'), 'clavicle.' + side),
                                          (('thigh', 'shin', 'foot'), 'pelvis'))
                ]
            for names, anchor in limb_specs:
                if limb := add_limb_surface(armature, radii, names, anchor, 0.012):
                    surfaces.append(limb)
    output = Path(item['output'])
    output.parent.mkdir(parents=True, exist_ok=True)
    add_camera_and_render(scene, skeleton, output, item)
    if not output.is_file():
        raise ValueError(item['id'] + ': preview render missing')
    return {
        'id': item['id'],
        'output': str(output),
        'retarget_audit': audit,
        'camera': {'location': list(scene.camera.location), 'ortho_scale': scene.camera.data.ortho_scale,
                   'rotation_xyz': list(scene.camera.rotation_euler)},
        'bone_vertices': len(skeleton.data.vertices),
        'envelope_surfaces': {obj.name: len(obj.data.polygons) for obj in surfaces},
    }


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    results = [render_item(item) for item in config['items']]
    result_path = Path(config['result'])
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps({
        'schema_version': 1,
        'blender_version': bpy.app.version_string,
        'items': results,
    }, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
