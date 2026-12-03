"""Explicit dispatch into Blender. No command contains executable code."""
import logging
from math import radians

import bpy

from .commands import DESTRUCTIVE, validate
from .cleanup import purge_empty
from .geometry import make_composite, make_object
from .inspector import inspect
from .materials import make_material
from .rigs import BOUND_TYPES, bounds, make_camera, make_lighting
from .staging import creation_scope
from .templates import generate

LOGGER = logging.getLogger("blender_ai_studio")
LOGGER.setLevel(logging.INFO)


def _find(scene, name):
    obj = scene.objects.get(name)
    if obj is None:
        raise ValueError(f"В текущей сцене нет объекта «{name}»")
    return obj


def _execute(context, command):
    action = command["action"]
    params = dict(command.get("parameters", {}))
    scene = context.scene
    collection = context.collection or scene.collection
    if action == "inspect_scene":
        context.view_layer.update()
        return inspect(scene, context.active_object)
    if action == "create_object":
        kind = command["object_type"]
        geometry = {key: params.pop(key) for key in ("dimensions", "location", "rotation", "detail")
                    if key in params}
        if "rotation" in geometry:
            geometry["rotation"] = tuple(map(radians, geometry["rotation"]))
        parts = params.pop("part_materials", None)
        materials = ((make_material(**parts["trunk"]), make_material(**parts["foliage"]))
                     if parts else (make_material(**params),))
        return make_object(collection, kind, command.get("name"), materials=materials, **geometry)
    if action == "create_composite":
        if "rotation" in params:
            params["rotation"] = tuple(map(radians, params["rotation"]))
        return make_composite(collection, command["name"], **params)
    if action == "generate_scene":
        return generate(context, **params)
    if action in {"create_light", "create_camera"}:
        objects = scene.objects
        if "target" in params:
            target = _find(scene, params["target"])
            if target.type not in BOUND_TYPES:
                raise ValueError("Для кадрирования выберите геометрический объект")
            objects = (target,)
        context.view_layer.update()
        box = bounds(objects, context.evaluated_depsgraph_get())
        if action == "create_light":
            return make_lighting(scene.collection, params.get("preset", "studio"), box)
        return make_camera(scene, collection, box)

    obj = _find(scene, command["name"])
    if obj.library or obj.override_library or len(obj.users_scene) > 1:
        raise ValueError("Операция недоступна для связанного или общего объекта")
    if action == "delete_object":
        bpy.data.objects.remove(obj, do_unlink=True)
        purge_empty()
    elif action == "assign_material":
        if obj.type != "MESH":
            raise ValueError("Материал можно назначить только меш-объекту")
        slot = params.pop("slot", None)
        if slot is not None:
            if slot >= len(obj.material_slots):
                raise ValueError("На объекте нет указанного слота материала")
            with creation_scope():
                mat = make_material(**params)
                target_slot = obj.material_slots[slot]
                target_slot.link = "OBJECT"
                target_slot.material = mat
            return obj
        mat = make_material(**params)
        if obj.data.users > 1 or obj.data.library:
            obj.data = obj.data.copy()
        for slot in obj.material_slots:
            slot.link = "DATA"
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        for polygon in obj.data.polygons:
            polygon.material_index = 0
    elif action == "modify_object":
        if "dimensions" in params and obj.type not in BOUND_TYPES:
            raise ValueError("Невозможно задать габариты этому типу объекта")
        if "new_name" in params:
            obj.name = params["new_name"]
        if "location" in params:
            obj.location = params["location"]
        if "rotation" in params:
            obj.rotation_mode = "XYZ"
            obj.rotation_euler = tuple(map(radians, params["rotation"]))
        if "dimensions" in params:
            context.view_layer.update()
            obj.dimensions = params["dimensions"]
    return obj if action != "delete_object" else None


def execute(context, command, *, confirmed=False):
    validate(command)
    action = command["action"]
    if context.mode != "OBJECT":
        raise ValueError("Переключитесь в режим объекта")
    if action in DESTRUCTIVE and not confirmed:
        raise ValueError("Операция требует подтверждения")
    try:
        if action in {"create_object", "create_composite", "generate_scene", "create_light",
                      "create_camera"}:
            with creation_scope():
                result = _execute(context, command)
        else:
            result = _execute(context, command)
    except Exception:
        LOGGER.exception("Ошибка команды %s", action)
        raise
    LOGGER.info("Выполнена команда %s (%s)", action, command.get("name", ""))
    return result
