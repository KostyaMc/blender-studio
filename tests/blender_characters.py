"""Verify sidebar operators and actual armature deformation in Blender."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import addon

addon.register()
bpy.context.scene.cursor.location = (1, 2, 3)
for style in ("fox", "robot"):
    assert bpy.ops.blender_ai_studio.character(style=style) == {"FINISHED"}
    rig = bpy.context.active_object
    mesh = rig.parent
    bpy.context.view_layer.update()
    assert (rig.matrix_world.translation - mesh.matrix_world.translation).length < .001
    assert all(len(v.groups) == 1 for v in mesh.data.vertices)
    assert ("Tail" in rig.data.bones) == (style == "fox")
    group = mesh.vertex_groups["Hand.L"].index
    index = next(v.index for v in mesh.data.vertices if v.groups[0].group == group)
    def position():
        evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return evaluated.data.vertices[index].co.copy()
    before = position()
    elbow = rig.pose.bones["Forearm.L"]
    elbow.rotation_mode = "XYZ"
    elbow.rotation_euler.x = .8
    bpy.context.view_layer.update()
    assert (position() - before).length > .05
    offset = mesh.location.copy()
    mesh.location.x += 2
    bpy.context.view_layer.update()
    assert abs(rig.matrix_world.translation.x - offset.x - 2) < .001
    settings = bpy.context.scene.blender_ai_studio
    settings.motion = "move"
    settings.motion_start, settings.motion_end = 10, 20
    settings.motion_offset = (3, 0, 0)
    assert bpy.ops.blender_ai_studio.motion() == {"FINISHED"}
    bpy.context.scene.frame_set(20)
    assert abs(rig.matrix_world.translation.x - offset.x - 5) < .001
    assert abs(mesh.matrix_world.translation.x - offset.x - 5) < .001
    settings.motion = "orbit"
    settings.motion_selected = True
    assert bpy.ops.blender_ai_studio.motion() == {"FINISHED"}
addon.unregister()
