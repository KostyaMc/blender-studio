"""Collection helpers and datablock cleanup for failed creation operations."""
from contextlib import contextmanager

import bpy

DATASETS = ("objects", "collections", "meshes", "curves", "cameras", "lights", "materials")
COLLECTION_OWNER = "blender_ai_studio_generated"


@contextmanager
def creation_scope():
    before = {key: set(getattr(bpy.data, key)) for key in DATASETS}
    try:
        yield
    except Exception:
        for key in DATASETS:
            dataset = getattr(bpy.data, key)
            for block in set(dataset) - before[key]:
                dataset.remove(block, do_unlink=True)
        raise


def new_collection(parent, name):
    collection = bpy.data.collections.new(name)
    collection[COLLECTION_OWNER] = True
    parent.children.link(collection)
    return collection
