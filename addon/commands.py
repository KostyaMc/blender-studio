"""Validation of the public JSON command format without Blender dependencies."""
import json
import math

OBJECTS = ("cube", "sphere", "cylinder", "cone", "plane", "torus",
           "table", "chair", "cabinet", "building", "tree")
MATERIALS = ("metal", "wood", "glass", "plastic", "stone", "concrete", "emission")
LIGHTING = ("studio", "day", "night", "cinematic", "emergency")
ENVIRONMENTS = ("forest", "mountains", "coast")
SCENES = ("room", "lab", "forest", "solar", "mountains", "coast")
DISTRIBUTIONS = ("natural", "uniform", "clusters")
ENVIRONMENT_DEFAULTS = {"size": 28, "relief": 1, "density": 1, "distribution": "natural"}
DESTRUCTIVE = frozenset({"delete_object", "modify_object", "assign_material"})


def number(low, high):
    return lambda v: type(v) in (float, int) and low <= v <= high and math.isfinite(v)


def vector(length, low, high):
    valid = number(low, high)
    return lambda v: isinstance(v, (list, tuple)) and len(v) == length and all(map(valid, v))


def name(value):
    return (isinstance(value, str) and bool(value.strip()) and len(value) <= 63
            and all(c.isprintable() for c in value) and len(value.encode("utf-8")) <= 63)


SURFACE = {
    "material": lambda v: v in MATERIALS,
    "color": vector(4, 0, 1),
    "roughness": number(0, 1),
    "metallic": number(0, 1),
    "ior": number(1, 3),
    "strength": number(0, 100),
}
TRANSFORM = {
    "location": vector(3, -10000, 10000),
    "rotation": vector(3, -36000, 36000),
    "dimensions": vector(3, .001, 10000),
}
PARAMETERS = {
    "create_object": {**SURFACE, **TRANSFORM, "detail": lambda v: type(v) is int and 6 <= v <= 64},
    "modify_object": {**TRANSFORM, "new_name": name},
    "delete_object": {},
    "assign_material": SURFACE,
    "create_light": {"preset": lambda v: v in LIGHTING},
    "create_camera": {"target": name},
    "generate_scene": {
        "template": lambda v: v in SCENES,
        "seed": lambda v: type(v) is int and -2147483648 <= v <= 2147483647,
        "size": number(8, 120), "relief": number(0, 2), "density": number(0, 2),
        "distribution": lambda v: v in DISTRIBUTIONS,
    },
    "inspect_scene": {},
}
REQUIRED = {
    "create_object": {"object_type": lambda v: v in OBJECTS},
    **{action: {"name": name} for action in DESTRUCTIVE},
}


def validate(command):
    if not isinstance(command, dict):
        raise ValueError("Команда должна быть объектом JSON")
    action = command.get("action")
    if not isinstance(action, str) or action not in PARAMETERS:
        raise ValueError("Неизвестное действие")
    fields = REQUIRED.get(action, {})
    allowed = {"action", "parameters", *fields}
    if action == "create_object":
        allowed.add("name")
        if "name" in command and not name(command["name"]):
            raise ValueError("Недопустимое имя объекта")
    if command.keys() - allowed:
        raise ValueError("Неизвестные поля команды")
    for key, check in fields.items():
        if not check(command.get(key)):
            raise ValueError(f"Недопустимое или отсутствующее поле: {key}")
    params = command.get("parameters", {})
    if not isinstance(params, dict):
        raise ValueError("parameters должен быть объектом JSON")
    for key, value in params.items():
        check = PARAMETERS[action].get(key)
        if check is None or not check(value):
            raise ValueError(f"Недопустимый параметр: {key}")
    if action == "modify_object" and not params:
        raise ValueError("Укажите хотя бы один изменяемый параметр")
    if (action == "generate_scene" and params.get("template", "room") not in ENVIRONMENTS
            and params.keys() & ENVIRONMENT_DEFAULTS.keys()):
        raise ValueError("Параметры рельефа и распределения доступны для шаблонов окружения")
    return command


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Повторяющееся поле JSON: {key}")
        result[key] = value
    return result


def parse(payload):
    if len(payload) > 65536:
        raise ValueError("Размер файла команд превышает 64 КиБ")
    try:
        return validate(json.loads(payload, object_pairs_hook=_unique_pairs))
    except (RecursionError, UnicodeError) as error:
        raise ValueError("Некорректный JSON") from error
