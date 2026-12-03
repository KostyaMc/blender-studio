"""Seeded low-poly terrain and prop distribution."""
from math import ceil, cos, exp, sin, sqrt, tau

import bpy

from .commands import ENVIRONMENT_DEFAULTS
from .geometry import make_object
from .materials import make_material
from .staging import new_collection

GRID = 36
PALETTES = {
    "forest": ((.14, .26, .075), (.22, .34, .12), (.30, .39, .16)),
    "mountains": ((.18, .24, .12), (.31, .29, .25), (.76, .83, .87)),
    "coast": ((.08, .20, .20), (.64, .48, .26), (.22, .35, .13)),
}
POPULATIONS = {"forest": (52, 16), "mountains": (19, 34), "coast": (17, 24)}


def _height_field(template, phase, relief):
    def height(x, y):
        waves = sin(6 * x + phase) * cos(7 * y - phase) + .36 * sin(18 * x + 13 * y)
        if template == "coast":
            return .28 * (y - .11 * sin(8 * x + phase)) + .015 * relief * waves
        if template == "mountains":
            peak = exp(-12 * ((x + .14) ** 2 + (y - .19) ** 2))
            ridge = exp(-24 * ((x - .24) ** 2 + (y - .27) ** 2))
            return relief * (.29 * peak + .14 * ridge + .025 * waves)
        return relief * (.065 * waves + .06 * y)

    return [[height(i / GRID - .5, j / GRID - .5) for i in range(GRID + 1)]
            for j in range(GRID + 1)]


def _sample(field, x, y):
    """Interpolate on the same triangles used by the terrain mesh."""
    gx, gy = (x + .5) * GRID, (y + .5) * GRID
    i, j = min(int(gx), GRID - 1), min(int(gy), GRID - 1)
    u, v = gx - i, gy - j
    a, b = field[j][i:i + 2]
    c, d = field[j + 1][i:i + 2]
    if u >= v:
        return a + u * (b - a) + v * (d - b)
    return a + v * (c - a) + u * (d - c)


def _surface(collection, template, field, size, relief):
    stride = GRID + 1
    vertices = [((i / GRID - .5) * size, (j / GRID - .5) * size, z * size)
                for j, row in enumerate(field) for i, z in enumerate(row)]
    faces = []
    for j in range(GRID):
        for i in range(GRID):
            a = j * stride + i
            b, c, d = a + 1, a + stride, a + stride + 1
            faces.extend(((a, b, d), (a, d, c)))
    top_count = len(faces)
    boundary = ([i for i in range(GRID)]
                + [j * stride + GRID for j in range(GRID)]
                + [GRID * stride + i for i in range(GRID, 0, -1)]
                + [j * stride for j in range(GRID, 0, -1)])
    offset = len(vertices)
    base = min(vertex[2] for vertex in vertices) - size * .028
    vertices.extend((vertices[index][0], vertices[index][1], base) for index in boundary)
    for i, a in enumerate(boundary):
        k = (i + 1) % len(boundary)
        faces.append((a, offset + i, offset + k, boundary[k]))
    faces.append(tuple(reversed(range(offset, len(vertices)))))

    mesh = bpy.data.meshes.new("Рельеф Low Poly")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    colors = PALETTES[template]
    for index, color in enumerate((*colors, (.12, .09, .064))):
        material = make_material("plastic", (*color, 1), roughness=.95)
        material.name = ("Тёмный грунт", "Средний грунт", "Верхний слой", "Срез грунта")[index]
        mesh.materials.append(material)
    for polygon in mesh.polygons:
        if polygon.index >= top_count:
            polygon.material_index = 3
            continue
        z = sum(vertices[i][2] for i in polygon.vertices) / (3 * size)
        if template == "mountains":
            polygon.material_index = 2 if z > .19 * relief else int(z > .075 * relief)
        elif template == "coast":
            polygon.material_index = 0 if z < -.009 else 1 if z < .027 else 2
        else:
            polygon.material_index = 0 if z < -.025 * relief else 1 if z < .04 * relief else 2
    terrain = bpy.data.objects.new(mesh.name, mesh)
    collection.objects.link(terrain)


def _candidates(rng, count, distribution):
    if distribution == "uniform":
        grid = ceil(sqrt(count))
        for j in range(grid):
            for i in range(grid):
                yield ((i + rng.uniform(.25, .75)) * .9 / grid - .45,
                       (j + rng.uniform(.25, .75)) * .9 / grid - .45)
    elif distribution == "clusters":
        centers = [(rng.uniform(-.31, .31), rng.uniform(-.31, .31)) for _ in range(5)]
        for _ in range(count * 4):
            x, y = rng.choice(centers)
            yield rng.gauss(x, .075), rng.gauss(y, .075)
    else:
        for _ in range(count * 4):
            yield rng.uniform(-.45, .45), rng.uniform(-.45, .45)


def _scatter(root, template, field, rng, size, density, distribution, relief):
    tree_count, rock_count = (round(value * density) for value in POPULATIONS[template])
    if not (tree_count or rock_count):
        return
    trees = new_collection(root, "Растительность") if tree_count else None
    rocks = new_collection(root, "Камни") if rock_count else None
    occupied = []
    bark = make_material("wood") if trees else None
    needles = [make_material("plastic", (*color, 1), roughness=.85) for color in
               ((.08, .25, .13), (.19, .34, .095), (.27, .38, .13))] if trees else ()
    stone = make_material("stone") if rocks else None

    for kind, collection, count in (("tree", trees, tree_count), ("sphere", rocks, rock_count)):
        if not count:
            continue
        placed = 0
        is_tree = kind == "tree"
        # Include extra cells in even distribution where water or high peaks exclude props.
        samples = count * 2 if template != "forest" and distribution == "uniform" else count
        points = list(_candidates(rng, samples, distribution))
        if distribution == "uniform":
            rng.shuffle(points)
        for x, y in points:
            if abs(x) > .45 or abs(y) > .45:
                continue
            z = _sample(field, x, y)
            if template == "coast" and z < (.028 if is_tree else .006):
                continue
            if is_tree and template == "mountains" and z > max(.016, .12 * relief):
                continue
            radius = rng.uniform(.017, .026) if is_tree else rng.uniform(.009, .019)
            if any((x - px) ** 2 + (y - py) ** 2 < (radius + pr) ** 2
                   for px, py, pr in occupied):
                continue
            h = size * (radius * 4 if is_tree else radius * 1.15)
            width = size * radius * 2
            obj = make_object(collection, kind, "Ель" if is_tree else "Камень",
                              (width, width if is_tree else width * .74, h),
                              (size * x, size * y, size * z + h * (.48 if is_tree else .25)),
                              (0, 0, rng.random() * tau), 7 if is_tree else 6,
                              (bark, rng.choice(needles)) if is_tree else (stone,))
            if not is_tree:
                for polygon in obj.data.polygons:
                    polygon.use_smooth = False
            occupied.append((x, y, radius))
            placed += 1
            if placed == count:
                break


def generate_environment(root, template, rng, **options):
    settings = ENVIRONMENT_DEFAULTS | options
    root["environment"] = settings
    size, relief = settings["size"], settings["relief"]
    field = _height_field(template, rng.random() * tau, relief)
    terrain = new_collection(root, "Рельеф")
    _surface(terrain, template, field, size, relief)
    if template == "coast":
        water = new_collection(root, "Вода")
        material = make_material("plastic", (.035, .27, .34, 1), roughness=.18, metallic=.18)
        material.name = "Морская вода"
        # The northern edge of this plane stays under the terrain.
        make_object(water, "plane", "Море", (size, size * .76, 1),
                    (0, -size * .12, 0), materials=(material,))
    _scatter(root, template, field, rng, **settings)
