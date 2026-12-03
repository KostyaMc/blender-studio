"""Editable Blender Actions for motion, camera moves, and shot markers."""
from math import hypot, radians, tau

import bpy
from mathutils import Quaternion, Vector

from .rigs import BOUND_TYPES, bounds
from .staging import creation_scope, new_collection


def _animate(obj, label, channels):
    existing = obj.animation_data
    if existing and (existing.action or existing.nla_tracks or existing.drivers):
        raise ValueError("У объекта уже есть анимация или драйверы")

    action = bpy.data.actions.new(f"{obj.name} · {label}")
    try:
        slot = action.slots.new(obj.id_type, obj.name)
        strip = action.layers.new(label).strips.new(type="KEYFRAME")
        curves = strip.channelbag(slot, ensure=True).fcurves
        for path, keys, interpolation in channels:
            for index, values in enumerate(zip(*(value for _, value in keys), strict=True)):
                curve = curves.new(path, index=index)
                curve.keyframe_points.add(len(keys))
                for point, (frame, _), value in zip(curve.keyframe_points, keys, values, strict=True):
                    point.co = frame, value
                    point.interpolation = interpolation
                    point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"
                curve.update()
        animation = obj.animation_data_create()
        animation.action = action
        animation.action_slot = slot
    except Exception:
        bpy.data.actions.remove(action)
        if existing is None:
            obj.animation_data_clear()
        raise


def _local_object(context):
    obj = context.active_object
    if obj is None:
        raise ValueError("Выберите объект")
    if obj.library or obj.override_library or len(obj.users_scene) > 1:
        raise ValueError("Операция недоступна для связанного или общего объекта")
    return obj


def move_object(context, start, end, offset):
    obj = _local_object(context)
    origin = obj.location.copy()
    _animate(obj, "Перемещение", [
        ("location", [(start, origin), (end, origin + Vector(offset))], "BEZIER"),
    ])


def _wave_channel(bone, start, end, angles):
    axis = bone.bone.matrix_local.to_quaternion().inverted() @ Vector((0, -1, 0))
    mode = bone.rotation_mode
    path = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
        mode, "rotation_euler")
    initial = tuple(getattr(bone, path))
    if mode == "AXIS_ANGLE":
        base = Quaternion(initial[1:], initial[0])
    elif mode == "QUATERNION":
        base = Quaternion(initial)
    else:
        base = bone.rotation_euler.to_quaternion()

    keys = [(start, initial)]
    previous = bone.rotation_euler.copy() if path == "rotation_euler" else None
    for step, angle in enumerate(angles, 1):
        rotation = Quaternion(axis, radians(angle)) @ base
        if mode == "AXIS_ANGLE":
            direction, amount = rotation.to_axis_angle()
            value = (amount, *direction)
        elif mode == "QUATERNION":
            value = tuple(rotation)
        else:
            previous = rotation.to_euler(mode, previous)
            value = tuple(previous)
        keys.append((start + (end - start) * step / (len(angles) + 1), value))
    keys.append((end, initial))
    return bone.path_from_id(path), keys, "BEZIER"


def wave_character(context, start, end):
    rig = _local_object(context)
    if rig.type != "ARMATURE":
        raise ValueError("Выберите скелет лисёнка или робота")
    upper = rig.pose.bones.get("UpperArm.L")
    forearm = rig.pose.bones.get("Forearm.L")
    if upper is None or forearm is None or forearm.parent != upper:
        raise ValueError("На скелете отсутствуют кости левой руки AI Studio")
    _animate(rig, "Приветствие", [
        _wave_channel(upper, start, end, (65, 65, 65, 65)),
        _wave_channel(forearm, start, end, (45, 80, 35, 75)),
    ])


def camera_move(context, start, end, *, orbit, selected):
    scene = context.scene
    objects = context.view_layer.objects
    if selected:
        target = context.active_object
        if target is None:
            raise ValueError("Выберите объект для кадрирования")
        objects = (target, *target.children_recursive)
    geometry = [obj for obj in objects if obj.type in BOUND_TYPES]
    if not geometry:
        raise ValueError("Для кадрирования нужен геометрический объект")

    context.view_layer.update()
    lo, hi = bounds(geometry, context.evaluated_depsgraph_get())
    center = (lo + hi) / 2
    radius = max(.1, (hi - lo).length / 2)
    label = "Облёт" if orbit else "Наезд"
    with creation_scope():
        collection = new_collection(scene.collection, f"Кинокамера · {label}")
        data = bpy.data.cameras.new(label)
        camera = bpy.data.objects.new(label, data)
        collection.objects.link(camera)
        corner = data.view_frame(scene=scene)[0]
        # A bounding sphere stays inside the narrower field of view at every angle.
        tangent = min(abs(corner.x), abs(corner.y)) / abs(corner.z)
        near = 1.15 * radius * hypot(1, tangent) / tangent
        far = 1.8 * near
        direction = Vector((1, -1.45, .55)).normalized()
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        data.clip_start = min(.1, (near - radius) / 2)
        data.clip_end = max(100, far + radius * 2)
        if orbit:
            pivot = bpy.data.objects.new("Центр облёта", None)
            collection.objects.link(pivot)
            pivot.location = center
            camera.parent = pivot
            camera.location = direction * near
            _animate(pivot, label, [
                ("rotation_euler", [(start, (0, 0, 0)), (end, (0, 0, tau))], "LINEAR"),
            ])
        else:
            _animate(camera, label, [
                ("location", [(start, center + direction * far), (end, center + direction * near)],
                 "BEZIER"),
            ])

    if not any(marker.camera for marker in scene.timeline_markers):
        scene.camera = camera
    return camera


def add_shot(context, frame):
    scene = context.scene
    camera = context.active_object
    if camera is None or camera.type != "CAMERA":
        raise ValueError("Выберите камеру для монтажного кадра")
    if any(marker.frame == frame and marker.camera for marker in scene.timeline_markers):
        raise ValueError("На этом кадре уже есть переключение камеры")
    marker = scene.timeline_markers.new(camera.name, frame=frame)
    marker.camera = camera
