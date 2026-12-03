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


def _object_summary(obj):
    return {"name": obj.name, "type": obj.type, "location": list(obj.location),
            "dimensions": list(obj.dimensions)}


def _object_details(obj, slots):
    details = _object_summary(obj)
    details.update(
        rotation_degrees=[value * 57.29577951308232 for value in obj.rotation_euler],
        materials=slots, parent=obj.parent.name if obj.parent else None,
        matrix_world=[list(row) for row in obj.matrix_world],
    )
    if obj.type == "MESH":
        details.update(vertices=len(obj.data.vertices), polygons=len(obj.data.polygons))
    return details


def inspect(scene, active=None, *, detail="full"):
    """Keep live UI and assistant snapshots independent of full JSON serialization."""
    counts = {"objects": len(scene.objects), "vertices": 0, "polygons": 0, "lights": 0}
    materials = set()
    cameras = []
    objects = []
    selected = None
    for obj in scene.objects:
        slots = [slot.material.name for slot in obj.material_slots if slot.material]
        materials.update(slots)
        if obj.type == "MESH":
            counts["vertices"] += len(obj.data.vertices)
            counts["polygons"] += len(obj.data.polygons)
        elif obj.type == "LIGHT":
            counts["lights"] += 1
        elif obj.type == "CAMERA":
            cameras.append(obj.name)
        if detail == "full":
            details = _object_details(obj, slots)
            objects.append(details)
            if obj == active:
                selected = details
        elif obj == active:
            selected = _object_details(obj, slots)
        if detail == "assistant" and len(objects) < 48:
            objects.append(_object_summary(obj))

    snapshot = {"scene": scene.name, "counts": counts, "active_object": selected,
                "materials": sorted(materials)}
    if detail == "assistant":
        snapshot.update(objects=objects, materials=snapshot["materials"][:32])
    else:
        snapshot["cameras"] = sorted(cameras)
        if detail == "full":
            snapshot.update(schema_version=1, active_camera=scene.camera.name if scene.camera else None,
                            collections=_collection(scene.collection), objects=objects)
    return snapshot
