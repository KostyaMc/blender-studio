"""Verify sidebar operators and actual armature deformation in Blender."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import addon

addon.register()
for style in ("fox", "robot"):
    assert bpy.ops.blender_ai_studio.character(style=style) == {"FINISHED"}
    rig = bpy.context.active_object
    mesh, = rig.children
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
addon.unregister()
