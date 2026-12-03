"""Seeded scene templates made from editable objects and node materials."""
from math import cos, pi, sin, tau
from random import Random

import bpy

from .geometry import make_object
from .materials import make_material
from .rigs import bounds, make_camera, make_lighting
from .staging import new_collection

SOLAR_NOTE = (
    "Учебная схема: 1 единица Blender = 1 условная единица. "
    "Размеры тел и орбиты увеличены независимо, радиусы орбит заданы "
    "условно с шагом 2.6. Наклон, эксцентриситет, спутники и движение опущены."
)
LABELS = {"room": "Комната", "lab": "Лаборатория", "forest": "Лес Low Poly",
          "solar": "Солнечная система"}


def _object(collection, kind, name, size, location, mat, detail=24, rotation=(0, 0, 0)):
    materials = mat if isinstance(mat, tuple) else (mat,)
    return make_object(collection, kind, name, size, location, rotation, detail, materials)


def _interior(root, rng, laboratory):
    shell = new_collection(root, "Помещение")
    furniture = new_collection(root, "Оборудование" if laboratory else "Мебель")
    floor = make_material("concrete" if laboratory else "wood")
    wall = make_material("concrete", (.67, .72, .76, 1))
    main = make_material("metal" if laboratory else "wood")
    accent = make_material("plastic", (rng.uniform(.10, .24), .43, .52, 1))
    _object(shell, "cube", "Пол", (8, 6, .18), (0, 0, -.09), floor)
    _object(shell, "cube", "Задняя стена", (8, .15, 2.75), (0, 2.92, 1.375), wall)
    _object(shell, "cube", "Боковая стена", (.15, 6, 2.75), (-3.92, 0, 1.375), wall)
    _object(furniture, "table", "Рабочий стол" if laboratory else "Стол",
            (2.5, 1.1, .88), (0, .6, .44), main)
    _object(furniture, "cabinet", "Шкаф", (1.3, .52, 1.9), (-2.5, 2.45, .95), main)
    for x in (-.7, .7):
        _object(furniture, "chair", "Стул", (.55, .55, 1), (x, -.55, .5), accent,
                rotation=(0, 0, pi))
    if laboratory:
        glass = make_material("glass")
        liquid = make_material("plastic", (.05, .6, .39, 1))
        for i in range(5):
            x = -.8 + i * .38
            height = rng.uniform(.22, .39)
            _object(furniture, "cylinder", "Пробирка", (.12, .12, height),
                    (x, .73, .88 + height / 2), glass)
            _object(furniture, "cylinder", "Образец", (.094, .094, height * .48),
                    (x, .73, .89 + height * .24), liquid)
            _object(furniture, "cylinder", "Крышка", (.13, .13, .045),
                    (x, .73, .88 + height), main)


def _forest(root, rng):
    terrain = new_collection(root, "Рельеф")
    trees = new_collection(root, "Деревья")
    grass = make_material("plastic", (.16, .32, .13, 1), roughness=.86)
    bark = make_material("wood")
    leaves = [make_material("plastic", c, roughness=.85) for c in
              [(.08, .32, .16, 1), (.19, .40, .12, 1), (.31, .45, .13, 1)]]
    rock = make_material("stone")
    _object(terrain, "cube", "Земля", (16, 16, .35), (0, 0, -.175), grass)
    for x in range(-6, 7, 3):
        for y in range(-6, 7, 3):
            height = rng.uniform(1.7, 3.7)
            _object(trees, "tree", "Ель", (height * .52, height * .52, height),
                    (x + rng.uniform(-.7, .7), y + rng.uniform(-.7, .7), height / 2),
                    (bark, rng.choice(leaves)), 7, (0, 0, rng.random() * tau))
    for _ in range(8):
        x, y = (rng.uniform(-7, 7) for _ in range(2))
        _object(terrain, "sphere", "Камень", (.8, .6, .46), (x, y, .13), rock, 6)


def _solar(root, rng):
    root["scale_note"] = SOLAR_NOTE
    bodies = new_collection(root, "Небесные тела")
    orbits = new_collection(root, "Орбиты")
    sun = make_material("emission", (1, .46, .06, 1))
    orbit = make_material("emission", (.32, .38, .55, 1), strength=.65)
    _object(bodies, "sphere", "Солнце", (3, 3, 3), (0, 0, 0), sun, 48)
    planetary_data = [
        ("Меркурий", .34, (.45, .41, .35, 1)), ("Венера", .58, (.86, .48, .16, 1)),
        ("Земля", .65, (.10, .37, .82, 1)), ("Марс", .49, (.83, .20, .09, 1)),
        ("Юпитер", 1.62, (.78, .51, .28, 1)), ("Сатурн", 1.36, (.84, .71, .39, 1)),
        ("Уран", .92, (.33, .77, .70, 1)), ("Нептун", .88, (.17, .30, .72, 1)),
    ]
    for i, (name, diameter, color) in enumerate(planetary_data, 1):
        radius = i * 2.6
        angle = rng.uniform(0, tau)
        pos = (radius * cos(angle), radius * sin(angle), 0)
        _object(bodies, "sphere", name, (diameter,) * 3, pos, make_material("plastic", color))
        ring = _orbit_ring(name, radius, orbit)
        orbits.objects.link(ring)


def _orbit_ring(name, radius, material):
    data = bpy.data.curves.new(f"Орбита · {name}", "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = .019
    data.bevel_resolution = 1
    spline = data.splines.new("POLY")
    steps = 128
    spline.points.add(steps - 1)
    for i, point in enumerate(spline.points):
        angle = tau * i / steps
        point.co = (radius * cos(angle), radius * sin(angle), -.12, 1)
    spline.use_cyclic_u = True
    data.materials.append(material)
    return bpy.data.objects.new(data.name, data)


def generate(context, template, seed):
    root = new_collection(context.scene.collection, f"AI Studio · {LABELS[template]} [{seed}]")
    root["template"] = template
    root["seed"] = seed
    rng = Random(seed)
    if template in {"room", "lab"}:
        _interior(root, rng, template == "lab")
    elif template == "forest":
        _forest(root, rng)
    else:
        _solar(root, rng)
    context.view_layer.update()
    box = bounds(root.all_objects, context.evaluated_depsgraph_get())
    make_lighting(root, {"room": "studio", "lab": "studio", "forest": "day", "solar": "night"}[template], box)
    cameras = new_collection(root, "Камеры")
    make_camera(context.scene, cameras, box, direction=(.35, -.65, 1.3) if template == "solar" else (1, -1.45, .95))
    return root
