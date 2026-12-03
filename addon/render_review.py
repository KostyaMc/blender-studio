"""Inspect a small still render and apply bounded, local corrections."""
from array import array
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import bpy

from .rigs import BOUND_TYPES, bounds, make_camera
from .staging import creation_scope

PREVIEW_EDGE = 320
PREVIEW_SAMPLES = 16


def _render_collections(layer):
    if not layer.exclude and not layer.collection.hide_render:
        yield layer.collection
        for child in layer.children:
            yield from _render_collections(child)


@dataclass(frozen=True)
class Brightness:
    median: float
    shadows: float
    highlights: float

    @property
    def exposure_step(self):
        if self.shadows >= .75 and .01 < self.median < .10:
            return 1
        if self.highlights >= .75 and self.median > .92:
            return -1
        return 0


def _brightness(image):
    width, height = image.size
    channels = image.channels
    if not width or not height or channels < 3:
        raise ValueError("Не удалось прочитать пробный рендер")
    pixels = array("f", [0]) * len(image.pixels)
    image.pixels.foreach_get(pixels)
    stride = max(1, max(width, height) // 80)
    luminance = []
    for y in range(stride // 2, height, stride):
        for x in range(stride // 2, width, stride):
            i = (y * width + x) * channels
            if channels == 4 and pixels[i + 3] < .95:
                continue
            luminance.append(.2126 * pixels[i] + .7152 * pixels[i + 1] + .0722 * pixels[i + 2])
    if not luminance:
        raise ValueError("В пробном рендере нет непрозрачных пикселей для анализа")
    count = len(luminance)
    return Brightness(median(luminance),
                      sum(value < .12 for value in luminance) / count,
                      sum(value > .90 for value in luminance) / count)


def preview(context):
    scene = context.scene
    render = scene.render
    if scene.camera is None:
        raise ValueError("Нет активной камеры. Нажмите «Исправить сцену» или назначьте камеру вручную")
    if render.use_multiview:
        raise ValueError("Для проверки переключите рендер в монорежим")

    scale = min(render.resolution_percentage / 100,
                PREVIEW_EDGE / max(render.resolution_x, render.resolution_y))
    with TemporaryDirectory(prefix="blender-ai-preview-") as directory:
        path = str(Path(directory) / "preview.png")
        changes = [
            (render, "resolution_x", max(4, round(render.resolution_x * scale))),
            (render, "resolution_y", max(4, round(render.resolution_y * scale))),
            (render, "resolution_percentage", 100),
            (render, "use_border", False),
            (render, "use_compositing", False),
            (render, "use_sequencer", False),
            (render.image_settings, "media_type", "IMAGE"),
            (render.image_settings, "file_format", "PNG"),
            (render.image_settings, "color_mode", "RGBA"),
            (render.image_settings, "color_depth", "8"),
            (render.image_settings, "color_management", "FOLLOW_SCENE"),
        ]
        if render.engine == "CYCLES":
            changes.append((scene.cycles, "samples", min(scene.cycles.samples, PREVIEW_SAMPLES)))
        elif render.engine == "BLENDER_EEVEE":
            samples = scene.eevee.taa_render_samples
            changes.append((scene.eevee, "taa_render_samples", min(samples, PREVIEW_SAMPLES)))
        original = [(owner, name, getattr(owner, name)) for owner, name, _ in changes]
        camera = scene.camera
        try:
            for owner, name, value in changes:
                setattr(owner, name, value)
            if bpy.ops.render.render() != {"FINISHED"}:
                raise RuntimeError("Пробный рендер не завершён")
            bpy.data.images["Render Result"].save_render(path, scene=scene)
            image = bpy.data.images.load(path, check_existing=False)
            try:
                return _brightness(image)
            finally:
                bpy.data.images.remove(image)
        finally:
            # Restore the media type and format before their dependent color settings.
            for owner, name, value in original:
                setattr(owner, name, value)
            scene.camera = camera


def fix_scene(context):
    scene = context.scene
    if scene.library or scene.override_library:
        raise ValueError("Исправление доступно только для локальной сцены")
    if scene.camera is None:
        collections = set(_render_collections(context.view_layer.layer_collection))
        objects = [obj for obj in context.view_layer.objects
                   if obj.type in BOUND_TYPES and not obj.hide_render
                   and any(col in collections for col in obj.users_collection)]
        if not objects:
            raise ValueError("Добавьте геометрию, которую можно кадрировать")
        context.view_layer.update()
        box = bounds(objects, context.evaluated_depsgraph_get())
        with creation_scope():
            make_camera(scene, scene.collection, box)
        return None, True, 0

    brightness = preview(context)
    render = scene.render
    editor = scene.sequence_editor
    old_exposure = scene.view_settings.exposure
    step = 0
    if (scene.animation_data is None and render.engine in {"CYCLES", "BLENDER_EEVEE"}
            and render.image_settings.color_management == "FOLLOW_SCENE"
            and not (render.use_compositing and scene.compositing_node_group)
            and not (render.use_sequencer and editor and editor.strips)):
        limits = scene.view_settings.bl_rna.properties["exposure"]
        exposure = min(limits.hard_max, max(limits.hard_min, old_exposure + brightness.exposure_step))
        if exposure != old_exposure:
            scene.view_settings.exposure = exposure
            step = exposure - old_exposure
    return brightness, False, step
