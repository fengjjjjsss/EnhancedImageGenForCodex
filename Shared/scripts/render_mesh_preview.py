"""Render a neutral quick-look for selected mesh objects in a .blend file."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    bpy.ops.wm.open_mainfile(
        filepath=str(config['blend']),
        load_ui=False,
        use_scripts=False,
    )
    scene = bpy.context.scene
    selected = set(config.get('objects', []))
    prefixes = tuple(config.get('prefixes', []))
    meshes = []
    for obj in scene.objects:
        if obj.type != 'MESH':
            continue
        visible = obj.name in selected or any(obj.name.startswith(prefix) for prefix in prefixes)
        obj.hide_render = not visible
        if visible:
            meshes.append(obj)
    if not meshes:
        raise ValueError('No preview meshes selected')
    points = []
    for obj in meshes:
        points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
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
    center = (minimum + maximum) / 2
    extent = maximum - minimum
    scale = max(extent.x, extent.y, extent.z) * 1.25
    material = bpy.data.materials.new('MAT_QUICK_PREVIEW')
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.28, 0.36, 0.44, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.78
    for obj in meshes:
        obj.data.materials.clear()
        obj.data.materials.append(material)
    camera_data = bpy.data.cameras.new('PREVIEW_CAMERA_DATA')
    camera_data.type = 'ORTHO'
    camera_data.ortho_scale = max(scale, 1.0)
    camera = bpy.data.objects.new('PREVIEW_CAMERA', camera_data)
    scene.collection.objects.link(camera)
    direction = Vector((1.0, -1.35, 0.55)).normalized()
    camera.location = center + direction * scale * 2.5
    camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera
    if scene.world is None:
        scene.world = bpy.data.worlds.new('PREVIEW_WORLD')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get('Background')
    if background:
        background.inputs['Color'].default_value = (0.015, 0.02, 0.03, 1.0)
        background.inputs['Strength'].default_value = 0.32
    key_data = bpy.data.lights.new('PREVIEW_KEY_DATA', 'AREA')
    key_data.energy = 700 * max(scale, 1.0) ** 2
    key_data.size = scale * 1.2
    key = bpy.data.objects.new('PREVIEW_KEY', key_data)
    scene.collection.objects.link(key)
    key.location = center + Vector((-scale, -scale * 1.2, scale * 1.1))
    key.rotation_euler = (center - key.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = 900
    scene.render.resolution_y = 700
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(config['output'])
    scene.render.film_transparent = False
    Path(config['output']).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
