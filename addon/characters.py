"""Segmented low-poly characters with rigid vertex weights for posing."""
from math import cos, pi, sin

import bpy
from mathutils import Vector

from .materials import make_material


def motion_root(obj):
    if obj.type == "MESH":
        rig = obj.parent
        if rig and rig.type == "ARMATURE" and rig.pose.bones.get("Hips"):
            if any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers):
                return rig
    elif obj.type == "ARMATURE":
        mesh = obj.parent
        if mesh and mesh.type == "MESH" and mesh.get("ai_studio_character"):
            return mesh
    return obj


def create_character(context, robot):
    name = "Робот" if robot else "Лисёнок"
    bones = []
    vertices, faces, colors, groups = [], [], [], {}

    def bone(label, start, end, parent=None):
        bones.append((label, start, end, parent))

    def part(label, center, radii, color, direction=(0, 0, 1)):
        # Six latitude bands keep the silhouette faceted. Each piece moves
        # rigidly with one bone, including disconnected eyes and accessories.
        first = len(vertices)
        rotation = Vector(direction).to_track_quat("Z", "Y")
        for ring in range(7):
            latitude = pi * (ring / 6 - .5)
            count = 1 if ring in (0, 6) else 12
            for step in range(count):
                angle = 2 * pi * step / 12
                point = Vector((radii[0] * cos(latitude) * cos(angle),
                                radii[1] * cos(latitude) * sin(angle),
                                radii[2] * sin(latitude)))
                vertices.append(Vector(center) + rotation @ point)
        groups.setdefault(label, []).extend(range(first, len(vertices)))
        for step in range(12):
            a, b = first + 1 + step, first + 1 + (step + 1) % 12
            polygons = [(first, b, a), (a + 48, b + 48, first + 61)]
            for offset in range(0, 48, 12):
                polygons.append((a + offset, b + offset, b + offset + 12, a + offset + 12))
            faces.extend(polygons)
            colors.extend([color] * len(polygons))

    bone("Hips", (0, 0, .85), (0, 0, 1.1))
    bone("Spine", (0, 0, 1.1), (0, 0, 1.68), "Hips")
    bone("Head", (0, 0, 1.68), (0, 0, 2.4), "Spine")
    part("Hips", (0, 0, 1), (.31, .23, .23), 1)
    part("Spine", (0, 0, 1.38), (.38, .25, .4), 0)
    part("Head", (0, 0, 2.02), (.47, .35, .39), 0)
    if robot:
        part("Head", (0, -.26, 2.05), (.41, .15, .19), 1)
        part("Head", (0, 0, 2.42), (.045, .045, .15), 1)
        part("Head", (0, 0, 2.56), (.09, .09, .09), 2)
    else:
        part("Head", (0, -.30, 1.93), (.27, .23, .16), 2)
        part("Head", (0, -.51, 1.97), (.09, .06, .06), 1)
        bone("Tail", (0, .14, .98), (0, .83, 1.44), "Hips")
        part("Tail", (0, .5, 1.21), (.18, .19, .48), 0, (0, .69, .46))
    for sign, suffix in ((1, ".L"), (-1, ".R")):
        part("Head", (sign * .18, -.35, 2.09), (.072, .065, .085), 2 if robot else 1)
        if not robot:
            part("Head", (sign * .30, 0, 2.37), (.14, .11, .26), 0, (sign * .4, 0, 1))
        for chain, parent, points, widths in (
            (("UpperArm", "Forearm", "Hand"), "Spine",
             ((.31, 0, 1.56), (.59, 0, 1.34), (.81, -.04, 1.13), (.92, -.06, 1.03)), (.13, .11, .12)),
            (("Thigh", "Shin", "Foot"), "Hips",
             ((.17, 0, .97), (.2, -.03, .57), (.2, 0, .18), (.2, -.23, .13)), (.16, .13, .14)),
        ):
            for index, (segment, radius) in enumerate(zip(chain, widths)):
                a, b = [Vector((sign * x, y, z)) for x, y, z in points[index:index + 2]]
                label = segment + suffix
                bone(label, a, b, parent)
                part(label, (a + b) / 2, (radius, radius, (b - a).length / 2 + .055),
                     int(index == 2), b - a)
                parent = label

    armature = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name + " · Риг", armature)
    context.collection.objects.link(rig)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for label, start, end, parent in bones:
        edit = armature.edit_bones.new(label)
        edit.head, edit.tail = start, end
        if parent:
            edit.parent = armature.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    context.collection.objects.link(obj)
    obj["ai_studio_character"] = True
    obj.location = context.scene.cursor.location
    rig.parent = obj
    rig.lock_location = rig.lock_rotation = rig.lock_scale = (True, True, True)
    palette = ((.06, .43, .52), (.025, .04, .07), (.95, .7, .12)) if robot else (
        (.85, .21, .045), (.055, .029, .024), (.96, .79, .58))
    for slot, rgb in enumerate(palette):
        mat = make_material(color=(*rgb, 1))
        mat.name = f"{name} · {slot + 1}"
        mesh.materials.append(mat)
    for face, color in zip(mesh.polygons, colors):
        face.material_index = color
    for label, indices in groups.items():
        obj.vertex_groups.new(name=label).add(indices, 1, "REPLACE")
    obj.modifiers.new("Character rig", "ARMATURE").object = rig
    rig.show_in_front = True
