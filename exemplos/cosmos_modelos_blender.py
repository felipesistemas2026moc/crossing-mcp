"""Bake transparent turntables from operator-supplied NASA GLBs. Blender 4.5 background only."""

import sys
from math import cos, sin, tau
from pathlib import Path
import bpy
from mathutils import Vector

if __name__ != "__main__" or not bpy.app.background or "--factory-startup" not in sys.argv:
    raise SystemExit("Use Blender with -b --factory-startup")
args = sys.argv[sys.argv.index("--") + 1 :]
name = args[0]
if name not in ("juno", "iss"):
    raise ValueError(name)
root = Path(args[1]).resolve(strict=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(root / (name + ".glb")), import_pack_images=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 5
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 1
scene.render.use_persistent_data = True
scene.render.film_transparent = True
scene.render.resolution_x = 720
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.compression = 12
scene.world = bpy.data.worlds.new("Sky")
scene.world.color = (0.16, 0.20, 0.27)
bpy.context.view_layer.update()
points = [o.matrix_world @ Vector(p) for o in scene.objects if o.type == "MESH" for p in o.bound_box]
low = Vector(min(q[j] for q in points) for j in range(3))
high = Vector(max(q[j] for q in points) for j in range(3))
center = (low + high) / 2
dist = max((q - center).length for q in points)
print("bounds", name, low, high, center, dist, flush=True)
for location, energy, color in [
    ((0.5, -0.6, 1), 6, (1, 0.88, 0.67)),
    ((-1, 0, -0.6), 2.6, (0.36, 0.54, 1)),
    ((0.1, 1, 0.3), 3, (0.8, 0.9, 1)),
]:
    bpy.ops.object.light_add(type="SUN", location=center + Vector(location) * dist)
    sun = bpy.context.object
    sun.data.energy = energy
    sun.data.angle = 0.12
    sun.data.color = color
    sun.rotation_euler = (center - sun.location).to_track_quat("-Z", "Y").to_euler()
bpy.ops.object.camera_add()
cam = scene.camera = bpy.context.object
cam.data.lens = 54
cam.data.clip_start = 0.005 * dist
cam.data.clip_end = 20 * dist
for i in map(int, args[2:]):
    a = -0.2 + tau * 0.43 * i / 95
    elev = 0.06 - 0.78 * cos(3.14159265 * i / 95)
    cam.location = center + Vector((cos(a) * cos(elev), sin(a) * cos(elev), sin(elev))) * dist * 3.26
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(root / name / f"{i:03}.png")
    bpy.ops.render.render(write_still=True)
