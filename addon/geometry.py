"""Local editable meshes assembled using BMesh."""
from math import cos, radians, sin, tau

import bmesh
import bpy
from mathutils import Euler, Matrix

from .materials import make_material

DEFAULTS = {
    "cube": (2, 2, 2), "sphere": (2, 2, 2), "cylinder": (2, 2, 2),
    "cone": (2, 2, 2), "plane": (2, 2, 1), "torus": (2, 2, .5),
    "table": (2, 1, .85), "chair": (.55, .55, 1), "cabinet": (1.2, .5, 1.8),
    "building": (4, 3, 5), "tree": (1.7, 1.7, 3),
}


def _box(mesh, position, size, index=0):
    matrix = Matrix.Translation(position) @ Matrix.Diagonal((*size, 1))
    vertices = bmesh.ops.create_cube(mesh, size=1, matrix=matrix)["verts"]
    for vert in vertices:
        for face in vert.link_faces:
            face.material_index = index


def _cone(mesh, position, bottom, top, depth, detail, index=0):
    vertices = bmesh.ops.create_cone(
        mesh, cap_ends=True, cap_tris=False, segments=detail,
        radius1=bottom, radius2=top, depth=depth,
        matrix=Matrix.Translation(position),
    )["verts"]
    for vert in vertices:
        for face in vert.link_faces:
            face.material_index = index


def _torus(mesh, detail):
    minor_steps = max(6, detail // 2)
    rings = []
    for i in range(detail):
        u = tau * i / detail
        ring = []
        for j in range(minor_steps):
            v = tau * j / minor_steps
            radius = .75 + .25 * cos(v)
            ring.append(mesh.verts.new((radius * cos(u), radius * sin(u), .25 * sin(v))))
        rings.append(ring)
    for i, ring in enumerate(rings):
        following = rings[(i + 1) % detail]
        for j in range(minor_steps):
            k = (j + 1) % minor_steps
            mesh.faces.new((ring[j], following[j], following[k], ring[k]))


def _furniture(mesh, kind):
    if kind == "cabinet":
        _box(mesh, (0, .45, 0), (1, .1, 1))
        for x in (-.46, .46):
            _box(mesh, (x, 0, 0), (.08, 1, 1))
        for z in (-.46, 0, .46):
            _box(mesh, (0, 0, z), (.84, 1, .08))
        return
    top = .45 if kind == "table" else 0
    reach = top - .05
    for x in (-.39, .39):
        for y in (-.39, .39):
            _box(mesh, (x, y, (reach - .5) / 2), (.10, .10, reach + .5))
    _box(mesh, (0, 0, top), (1, 1, .10))
    if kind == "chair":
        for x in (-.39, .39):
            _box(mesh, (x, .41, .24), (.10, .12, .48))
        _box(mesh, (0, .41, .42), (1, .18, .16))


def _build(mesh, kind, detail):
    if kind == "cube":
        _box(mesh, (0, 0, 0), (1, 1, 1))
    elif kind == "sphere":
        bmesh.ops.create_uvsphere(mesh, u_segments=detail, v_segments=max(4, detail // 2),
                                 radius=1)
    elif kind in {"cylinder", "cone"}:
        _cone(mesh, (0, 0, 0), 1, 1 if kind == "cylinder" else 0, 2, detail)
    elif kind == "plane":
        mesh.faces.new([mesh.verts.new((x, y, 0)) for x, y in
                        [(-1, -1), (1, -1), (1, 1), (-1, 1)]])
    elif kind == "torus":
        _torus(mesh, detail)
    elif kind in {"table", "chair", "cabinet"}:
        _furniture(mesh, kind)
    elif kind == "building":
        _box(mesh, (0, 0, -.09), (.94, .94, .82))
        _cone(mesh, (0, 0, .40), .68, 0, .28, 4)
        for z in (-.24, .08):
            for x in (-.29, 0, .29):
                _box(mesh, (x, -.478, z), (.14, .035, .14), 1)
    elif kind == "tree":
        _cone(mesh, (0, 0, -.28), .10, .065, .44, detail)
        for z, radius in [(-.04, .50), (.13, .39), (.29, .26)]:
            _cone(mesh, (0, 0, z), radius, 0, .46, detail, 1)


def _part(mesh, kind, dimensions, detail, location=(0, 0, 0), rotation=(0, 0, 0),
          slot=None, slot_count=0):
    dimensions = DEFAULTS[kind] if dimensions is None else dimensions
    before = len(mesh.verts)
    _build(mesh, kind, detail)
    mesh.verts.ensure_lookup_table()
    vertices = [mesh.verts[index] for index in range(before, len(mesh.verts))]
    bounds = [(min(v.co[i] for v in vertices), max(v.co[i] for v in vertices))
              for i in range(3)]
    transform = Matrix.Translation(location) @ Euler(rotation).to_matrix().to_4x4()
    for vertex in vertices:
        for i, (low, high) in enumerate(bounds):
            if high != low:
                vertex.co[i] = (vertex.co[i] - (low + high) / 2) * dimensions[i] / (high - low)
        vertex.co = transform @ vertex.co
    for face in {face for vert in vertices for face in vert.link_faces}:
        face.smooth = kind in {"sphere", "torus"}
        if slot is not None:
            face.material_index = slot
        elif face.material_index >= slot_count:
            face.material_index = 0


def _object(collection, mesh, name, materials, location, rotation):
    bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
    data = bpy.data.meshes.new(name)
    mesh.to_mesh(data)
    for material in materials:
        data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation
    return obj


def make_object(collection, kind, name=None, dimensions=None, location=(0, 0, 0),
                rotation=(0, 0, 0), detail=24, materials=()):
    mesh = bmesh.new()
    try:
        _part(mesh, kind, dimensions, detail, slot_count=len(materials))
        return _object(collection, mesh, name or kind.title(), materials, location, rotation)
    finally:
        mesh.free()


def make_composite(collection, name, parts, location=(0, 0, 0), rotation=(0, 0, 0)):
    mesh = bmesh.new()
    materials = []
    try:
        for index, part in enumerate(parts):
            materials.append(make_material(**part.get("surface", {})))
            _part(mesh, part["shape"], part["dimensions"], 24, part.get("location", (0, 0, 0)),
                  tuple(map(radians, part.get("rotation", (0, 0, 0)))), slot=index)
        return _object(collection, mesh, name, materials, location, rotation)
    finally:
        mesh.free()
