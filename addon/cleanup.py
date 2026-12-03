"""Remove empty generated collections after Blender finishes an edit."""
import re

import bpy
from bpy.app.handlers import persistent

from .commands import LIGHTING
from .staging import COLLECTION_OWNER
from .templates import LABELS

LEGACY_CHILDREN = {
    "Помещение", "Мебель", "Оборудование", "Рельеф", "Деревья", "Растительность",
    "Камни", "Вода", "Небесные тела", "Орбиты", "Камеры",
    *(f"Свет · {preset}" for preset in LIGHTING),
}
SUFFIX = re.compile(r"\.\d{3,}$")


def _generated(collection):
    flag = collection.get(COLLECTION_OWNER)
    return type(flag) in (bool, int) and flag == 1


def _legacy_root(collection):
    template, seed = collection.get("template"), collection.get("seed")
    label = LABELS.get(template) if isinstance(template, str) else None
    return (label and type(seed) is int and
            SUFFIX.sub("", collection.name) == f"AI Studio · {label} [{seed}]")


def _editable(collection):
    return (not collection.library and not collection.override_library
            and not collection.use_fake_user and collection.users <= 1
            and not collection.asset_data)


def purge_empty():
    """Prune owned leaves first. Preserve user subtrees, shared IDs and instances."""
    candidates = {}
    protected = set()
    instanced = {obj.instance_collection for obj in bpy.data.objects if obj.instance_collection}
    for collection in bpy.data.collections:
        if not _editable(collection) or collection in instanced:
            protected.add(collection)
            protected.update(collection.children_recursive)
        if _generated(collection) or _legacy_root(collection):
            candidates[collection.name] = collection
        if _legacy_root(collection):
            for child in collection.children:
                if SUFFIX.sub("", child.name) in LEGACY_CHILDREN:
                    candidates[child.name] = child
    removed = 0
    while candidates:
        leaves = [col for col in candidates.values()
                  if col not in protected and not col.objects and not col.children]
        if not leaves:
            break
        for collection in leaves:
            del candidates[collection.name]
            bpy.data.collections.remove(collection)
            removed += 1
    return removed


def _cleanup_timer():
    if bpy.context.mode != "OBJECT" or bpy.app.is_job_running("RENDER"):
        return .5
    purge_empty()
    return None


@persistent
def _schedule(*_args):
    if not bpy.app.background and not bpy.app.timers.is_registered(_cleanup_timer):
        bpy.app.timers.register(_cleanup_timer, first_interval=.2)


def register():
    bpy.app.handlers.depsgraph_update_post.append(_schedule)
    bpy.app.handlers.load_post.append(_schedule)
    _schedule()


def unregister():
    bpy.app.handlers.depsgraph_update_post.remove(_schedule)
    bpy.app.handlers.load_post.remove(_schedule)
    if bpy.app.timers.is_registered(_cleanup_timer):
        bpy.app.timers.unregister(_cleanup_timer)
