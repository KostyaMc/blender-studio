"""Read the current scene without changing Blender data."""


def _collection(collection):
    result = {
        "name": collection.name,
        "objects": sorted(obj.name for obj in collection.objects),
        "children": [_collection(child) for child in collection.children],
    }
    for key in ("template", "seed", "scale_note"):
        if key in collection:
            result[key] = collection[key]
    if "environment" in collection:
        result["environment"] = collection["environment"].to_dict()
    return result


def inspect(scene, active=None):
    counts = {"objects": len(scene.objects), "vertices": 0, "polygons": 0, "lights": 0}
    materials = set()
    cameras = []
    objects = []
    selected = None
    for obj in scene.objects:
        slots = [slot.material.name for slot in obj.material_slots if slot.material]
        materials.update(slots)
        details = {
            "name": obj.name, "type": obj.type, "location": list(obj.location),
            "rotation_degrees": [value * 57.29577951308232 for value in obj.rotation_euler],
            "dimensions": list(obj.dimensions), "materials": slots,
            "parent": obj.parent.name if obj.parent else None,
            "matrix_world": [list(row) for row in obj.matrix_world],
        }
        if obj.type == "MESH":
            details.update(vertices=len(obj.data.vertices), polygons=len(obj.data.polygons))
            counts["vertices"] += details["vertices"]
            counts["polygons"] += details["polygons"]
        elif obj.type == "LIGHT":
            counts["lights"] += 1
        elif obj.type == "CAMERA":
            cameras.append(obj.name)
        if obj == active:
            selected = details
        objects.append(details)
    return {
        "schema_version": 1, "scene": scene.name, "counts": counts,
        "materials": sorted(materials), "cameras": sorted(cameras),
        "active_camera": scene.camera.name if scene.camera else None,
        "collections": _collection(scene.collection), "active_object": selected,
        "objects": objects,
    }
