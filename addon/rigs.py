"""Lighting presets and orthographic framing from world-space bounds."""
from itertools import product

import bpy
from mathutils import Vector

from .staging import new_collection

LIGHT_PRESETS = {
    # Name, relative position, linear RGB, energy at unit radius, emitter size.
    "studio": [
        ("Key", (1, -1, 1.6), (1, .90, .78), 120, .9),
        ("Fill", (-1, -.4, .8), (.66, .79, 1), 65, 1),
        ("Rim", (.1, 1, 1.2), (1, 1, 1), 100, .7),
    ],
    "day": [
        ("Sunlight", (-1, -1, 2), (1, .89, .73), 240, .7),
        ("Sky fill", (1, 1, 2), (.64, .81, 1), 85, 1.8),
    ],
    "night": [
        ("Moonlight", (-1, 1, 2), (.28, .49, 1), 100, 1.2),
        ("Cool fill", (1, -1, .5), (.14, .3, 1), 30, .7),
    ],
    "cinematic": [
        ("Warm key", (-1, -1, 1), (1, .53, .24), 145, .55),
        ("Blue rim", (1, 1, .9), (.23, .53, 1), 155, .65),
    ],
    "emergency": [
        ("Red alarm", (0, -.7, 1.5), (1, .025, .02), 155, .5),
        ("Red bounce", (1, 1, .5), (1, .10, .035), 55, .8),
    ],
}
BOUND_TYPES = {"MESH", "CURVE", "SURFACE", "META", "FONT", "VOLUME", "CURVES", "POINTCLOUD"}


def bounds(objects, depsgraph):
    lo = Vector((float("inf"),) * 3)
    hi = -lo
    found = False
    for obj in objects:
        if obj.type not in BOUND_TYPES:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        if all(tuple(corner) == (-1, -1, -1) for corner in evaluated.bound_box):
            continue
        for corner in evaluated.bound_box:
            point = evaluated.matrix_world @ Vector(corner)
            found = True
            for i in range(3):
                lo[i] = min(lo[i], point[i])
                hi[i] = max(hi[i], point[i])
    return (lo, hi) if found else (Vector((-1, -1, -1)), Vector((1, 1, 1)))


def make_lighting(parent, preset, box):
    collection = new_collection(parent, f"Свет · {preset}")
    lo, hi = box
    center = (lo + hi) / 2
    radius = max(1, (hi - lo).length / 2)
    for name, position, color, energy, size in LIGHT_PRESETS[preset]:
        data = bpy.data.lights.new(name, "AREA")
        data.color = color
        data.energy = energy * radius ** 2
        data.size = size * radius
        light = bpy.data.objects.new(name, data)
        collection.objects.link(light)
        light.location = center + Vector(position) * radius
        light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
    return collection


def make_camera(scene, collection, box, direction=(1, -1.45, .95)):
    lo, hi = box
    center = (lo + hi) / 2
    radius = max(1, (hi - lo).length / 2)
    offset = Vector(direction).normalized() * radius * 2.7
    orientation = (-offset).to_track_quat("-Z", "Y")
    inverse = orientation.inverted()
    projected = [inverse @ (Vector(corner) - center) for corner in
                 product(*zip(lo, hi))]
    width = max(v.x for v in projected) - min(v.x for v in projected)
    height = max(v.y for v in projected) - min(v.y for v in projected)
    render = scene.render
    aspect = render.resolution_x * render.pixel_aspect_x / (render.resolution_y * render.pixel_aspect_y)
    data = bpy.data.cameras.new("AI Studio Camera")
    data.type = "ORTHO"
    data.ortho_scale = max(width, height * aspect, .1) * 1.15 if aspect >= 1 else max(width / aspect, height, .1) * 1.15
    data.clip_end = max(100, radius * 5)
    obj = bpy.data.objects.new(data.name, data)
    collection.objects.link(obj)
    obj.location = center + offset
    obj.rotation_euler = orientation.to_euler()
    scene.camera = obj
    return obj
