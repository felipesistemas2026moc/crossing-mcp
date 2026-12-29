"""Blender 4.5 CPU scene. Run via cosmos_satelite.py, never inside a user's scene."""

import json
import sys
import time
from math import cos, pi, sin
from pathlib import Path

import bpy as b
from mathutils import Vector

if __name__ != "__main__" or not b.app.background or "--factory-startup" not in sys.argv:
    raise SystemExit("Use the offline satellite builder in a fresh background process.")
d = Path(sys.argv[sys.argv.index("--") + 2]).resolve(strict=True)
b.context.scene.render.fps = 24
which = sys.argv[sys.argv.index("--") + 1]
W = 1280
H = 720
s = b.context.scene
b.ops.object.select_all(action="SELECT")
b.ops.object.delete(use_global=False)
s.render.engine = "CYCLES"
s.cycles.device = "CPU"
s.cycles.samples = 8
s.cycles.max_bounces = 4
s.cycles.use_denoising = True
s.cycles.use_animated_seed = False
s.render.use_persistent_data = True
s.render.threads_mode = "FIXED"
s.render.threads = 4
s.render.use_motion_blur = True
s.render.motion_blur_shutter = 0.35
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.image_settings.color_mode = "RGBA"
s.render.image_settings.compression = 15
s.view_settings.view_transform = "AgX"
s.world.use_nodes = True
s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.01, 0.014, 0.029, 1)
s.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
b.ops.object.camera_add(location=(6, -11, 4))
cam = b.context.object
s.camera = cam
cam.data.lens = 39
cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()


def mat(name, col, met=0, rough=0.38, light=0):
    m = b.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Metallic"].default_value = met
    p.inputs["Roughness"].default_value = rough
    if light:
        p.inputs["Emission Color"].default_value = (*col, 1)
        p.inputs["Emission Strength"].default_value = light
    return m


def assign(o, m):
    o.data.materials.append(m)
    return o


def orient(o, v):
    o.rotation_euler = Vector(v).to_track_quat("-Z", "Y").to_euler()


b.ops.object.light_add(type="SUN", location=(6, 2, 5))
sun = b.context.object
sun.data.energy = 5
sun.data.angle = 0.045
sun.data.color = (1, 0.79, 0.60)
orient(sun, (-0.78, -0.35, -0.66))
b.ops.object.light_add(type="AREA", location=(-4, -5, -3))
fill = b.context.object
fill.data.energy = 720
fill.data.size = 5
fill.data.color = (0.32, 0.59, 1.0)
orient(fill, (4, 5, 3))
b.ops.object.light_add(type="AREA", location=(0, 4, 2))
key = b.context.object
key.data.energy = 630
key.data.size = 4
orient(key, (0, -4, -2))
paths = json.loads((d / "maps.json").read_text(encoding="utf-8"))
earth = mat("Ocean", (0.1, 0.22, 0.7), 0.025, 0.52)
nt = earth.node_tree
n = nt.nodes
link = nt.links.new
bs = n["Principled BSDF"]


def tex(k):
    v = n.new("ShaderNodeTexImage")
    v.image = b.data.images.load(paths[k])
    if v.image.size[0] > 4096:
        v.image.scale(4096, 2048)
    return v.outputs[0]


day = tex("terra")
cloud = tex("nuvens")
mix = n.new("ShaderNodeMixRGB")
mix.blend_type = "SCREEN"
mix.inputs[0].default_value = 0.94
link(day, mix.inputs[1])
link(cloud, mix.inputs[2])
link(mix.outputs[0], bs.inputs["Base Color"])
f = n.new("ShaderNodeLayerWeight")
r = n.new("ShaderNodeValToRGB")
r.color_ramp.elements[0].position = 0.65
r.color_ramp.elements[0].color = (0, 0, 0, 1)
r.color_ramp.elements[1].color = (0.17, 0.67, 1, 1)
link(f.outputs["Facing"], r.inputs[0])
link(r.outputs[0], bs.inputs["Emission Color"])
bs.inputs["Emission Strength"].default_value = 2.2
rot = cam.rotation_euler.to_quaternion()


def pos(x, y, z):
    return cam.location + rot @ Vector((x, y, -z))


b.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=20, location=pos(-3, -20.8, 50))
planet = assign(b.context.object, earth)
planet.rotation_euler = (0.22, 1.15, 0.7)
b.ops.object.shade_smooth()
if which == "crop":
    planet.visible_camera = False
    s.render.film_transparent = True
white = mat("frost", (0.68, 0.74, 0.81), 0.42, 0.26)
black = mat("carbon", (0.018, 0.026, 0.038), 0.77, 0.27)
gold = mat("kapton", (0.84, 0.395, 0.065), 0.75, 0.37)
alloy = mat("titanium", (0.28, 0.33, 0.37), 0.83, 0.3)
panel = mat("cells", (0.025, 0.07, 0.23), 0.61, 0.29)
glas = mat("quartz", (0.09, 0.24, 0.33), 0.08, 0.11)
glas.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.75
lamp = mat("led", (0.17, 0.73, 1), 0.06, 0.14, 5)
b.ops.object.empty_add()
g = b.context.object


def shape(o, m, bev=0):
    o.parent = g
    assign(o, m)
    if bev:
        mod = o.modifiers.new("milled", "BEVEL")
        mod.width = bev
        mod.segments = 3
    return o


def box(at, size, m, bev=0):
    b.ops.mesh.primitive_cube_add(size=1, location=at)
    o = b.context.object
    o.dimensions = size
    b.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return shape(o, m, bev)


def ring(x, r, L, m, rt=None):
    b.ops.mesh.primitive_cone_add(
        vertices=48,
        radius1=r,
        radius2=r if rt is None else rt,
        depth=L,
        location=(x, 0, 0),
        rotation=(0, pi / 2, 0),
    )
    return shape(b.context.object, m, 0.015)


if which != "plate":
    ring(0, 0.64, 1.78, white)
    ring(1.27, 0.65, 0.84, white, 0.32)
    ring(1.75, 0.31, 0.14, alloy)
    ring(-1.26, 0.68, 0.72, gold)
    ring(-1.8, 0.51, 0.55, black, 0.28)
    for i in range(8):
        ring(-1.64 + 0.096 * i, 0.692, 0.024, alloy)
    for x in (-0.88, -0.70, 0.61, 0.88):
        ring(x, 0.671, 0.055, alloy)
    ring(1.88, 0.30, 0.12, black)
    ring(1.962, 0.256, 0.055, glas)
    for i in range(10):
        a = 2 * pi * i / 10
        for x in (-0.39, 0.20):
            o = box((x, 0.638 * cos(a), 0.638 * sin(a)), (0.525, 0.041, 0.354), white, 0.018)
            o.rotation_euler.x = a
        o = box((0.52, 0.647 * cos(a), 0.647 * sin(a)), (0.064, 0.03, 0.23), black, 0.006)
        o.rotation_euler.x = a
        o = box((1.13, 0.542 * cos(a), 0.542 * sin(a)), (0.26, 0.037, 0.165), glas, 0.014)
        o.rotation_euler = (a, 0, -0.38) if i == 0 else (a, 0.32 * sin(a), -0.32 * cos(a))
    for e in [-1, 1]:
        box((-0.55, 0.94 * e, 0), (0.16, 0.82, 0.16), alloy, 0.026)
        for j in range(3):
            y = e * (1.74 + 0.92 * j)
            box((-0.55, y, 0), (1.42, 0.90, 0.05), alloy, 0.014)
            box((-0.55, y, 0.033), (1.36, 0.86, 0.017), panel)
            for k in range(9):
                box((-1.21 + 0.165 * k, y, 0.046), (0.009, 0.86, 0.006), alloy)
            for k in range(6):
                box((-0.55, y - 0.42 + 0.168 * k, 0.045), (1.36, 0.006, 0.005), gold)
        box((-0.55, 4.035 * e, 0.04), (0.1, 0.048, 0.064), lamp, 0.007)
    for y in (-0.17, 0.17):
        box((-0.55, y, 0.9), (0.035, 0.035, 0.54), alloy)
    box((-0.55, 0, 1.17), (0.3, 0.62, 0.058), gold, 0.02)
    for j in (-1, 0, 1):
        box((-0.55, 0.21 * j, 1.37), (0.022, 0.022, 0.40), alloy)
    for j in (-1, 0, 1):
        box((-0.55, 0.21 * j, 1.58), (0.04, 0.04, 0.026), lamp)
    for i in range(-1, 98):
        v = i / 96
        g.location = pos((v - 0.5) * 2.95, 1.03 - 0.71 * v, 13.35 + v * 2)
        g.rotation_euler = (0.47 - 0.46 * v, 0.015 + 0.13 * v, -0.11 - 0.28 * v)
        g.scale = (0.62,) * 3
        for k in ("location", "rotation_euler"):
            g.keyframe_insert(data_path=k, frame=i + 2)
for i in range(-1, 98):
    cam.data.shift_x = 0 if which == "plate" else (i - 47.5) / W
    cam.data.keyframe_insert(data_path="shift_x", frame=i + 2)


def run(i):
    overscan = 64 if which == "plate" else 0
    s.render.resolution_x = W + 2 * overscan
    s.render.resolution_y = H
    # Preserve the original pixel focal length on the wider plate.
    cam.data.lens = 39 * W / (W + 2 * overscan)
    s.frame_set(i + 2)
    if which == "crop":
        from bpy_extras.object_utils import world_to_camera_view

        pts = [
            world_to_camera_view(s, cam, o.matrix_world @ Vector(p))
            for o in g.children
            for p in o.bound_box
        ]
        lo = [max(0, int(min(p[j] for p in pts) * sz) - 26) for j, sz in enumerate((W, H))]
        hi = [min(sz, int(max(p[j] for p in pts) * sz) + 27) for j, sz in enumerate((W, H))]
        s.render.use_border = True
        s.render.use_crop_to_border = True
        s.render.border_min_x = lo[0] / W
        s.render.border_max_x = hi[0] / W
        s.render.border_min_y = lo[1] / H
        s.render.border_max_y = hi[1] / H
        (d / ("rect%d.json" % i)).write_text(json.dumps([lo, hi]))
    s.render.filepath = str(d / ("%s%02d.png" % (which, i)))
    t = time.perf_counter()
    b.ops.render.render(write_still=True)
    print("DONE", which, i, round(time.perf_counter() - t, 4), flush=True)


for i in [0] if which == "plate" else [int(k) for k in sys.argv[sys.argv.index("--") + 3 :]]:
    run(i)
