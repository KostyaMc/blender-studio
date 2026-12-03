"""Native Blender sidebar, asset import, and JSON operators."""
import json
import logging
from pathlib import Path

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import animation, render_review
from .commands import (DESTRUCTIVE, DISTRIBUTIONS, ENVIRONMENT_DEFAULTS, ENVIRONMENTS,
                       LIGHTING, MATERIALS, OBJECTS, parse)
from .executor import LOGGER, execute
from .geometry import DEFAULTS
from .inspector import inspect
from .materials import PRESETS
from .rigs import BOUND_TYPES
from .templates import LABELS

OBJECT_LABELS = dict(zip(OBJECTS, ("Куб", "Сфера", "Цилиндр", "Конус", "Плоскость",
                                 "Тор", "Стол", "Стул", "Шкаф", "Здание", "Дерево")))
MATERIAL_LABELS = dict(zip(MATERIALS, ("Металл", "Дерево", "Стекло", "Пластик",
                                     "Камень", "Бетон", "Свечение")))
LIGHT_LABELS = dict(zip(LIGHTING, ("Студийное", "Дневное", "Ночное",
                                  "Кинематографическое", "Аварийное красное")))
CONFIRM_LABELS = {"modify_object": "Изменить объект", "delete_object": "Удалить объект",
                  "assign_material": "Назначить материал"}
DISTRIBUTION_LABELS = dict(zip(DISTRIBUTIONS, ("Природное", "Равномерное", "Группами")))
MOTION_LABELS = {
    "move": "Перемещение объекта",
    "wave": "Приветствие персонажа",
    "orbit": "Облёт камеры",
    "dolly": "Наезд камеры",
}

MODULES = {
    "objects": "Генератор объектов", "materials": "Материалы", "scenes": "Генератор сцен",
    "rigs": "Свет и камера", "characters": "Персонажи и риггинг", "motion": "Анимация и монтаж",
    "external_assets": "Внешние 3D-ресурсы", "render_review": "Проверка рендера",
    "inspector": "Инспектор сцены", "commands": "JSON-команды", "assistant": "ИИ-помощник",
}
NEUTRAL_SOLID = (.8, .8, .8)


def _items(labels):
    return [(key, label, "") for key, label in labels.items()]


def _object_changed(settings, _context):
    settings.dimensions = DEFAULTS[settings.kind]


def _material_changed(settings, _context):
    color, roughness, metallic = PRESETS[settings.material]
    settings.color, settings.roughness, settings.metallic = color, roughness, metallic


class StudioSettings(bpy.types.PropertyGroup):
    motion: EnumProperty(name="Действие", items=_items(MOTION_LABELS))
    motion_start: IntProperty(name="Начальный кадр", default=1, min=-1048574, max=1048574)
    motion_end: IntProperty(name="Конечный кадр", default=120, min=-1048574, max=1048574)
    motion_offset: FloatVectorProperty(name="Смещение (XYZ)",
                                        size=3, default=(2, 0, 0), min=-10000, max=10000)
    motion_selected: BoolProperty(name="По активному объекту", default=False)
    kind: EnumProperty(name="Тип", items=_items(OBJECT_LABELS), update=_object_changed)
    object_name: StringProperty(name="Имя", maxlen=63)
    dimensions: FloatVectorProperty(name="Размеры", size=3, default=(2, 2, 2),
                                    min=.001, max=10000)
    location: FloatVectorProperty(name="Положение", size=3, min=-10000, max=10000)
    rotation: FloatVectorProperty(name="Вращение (°)", size=3, min=-36000, max=36000)
    detail: IntProperty(name="Детализация", default=24, min=6, max=64)
    material: EnumProperty(name="Пресет", items=_items(MATERIAL_LABELS), default="plastic",
                           update=_material_changed)
    split_tree: BoolProperty(name="Материалы по частям")
    trunk: EnumProperty(name="Ствол", items=_items(MATERIAL_LABELS), default="wood")
    foliage: EnumProperty(name="Хвоя", items=_items(MATERIAL_LABELS), default="plastic")
    assignment_scope: EnumProperty(name="Область назначения", items=_items({
        "all": "Весь объект", "slot": "Активный слот",
    }))
    color: FloatVectorProperty(name="Цвет", size=4, subtype="COLOR", min=0, max=1,
                               default=PRESETS["plastic"][0])
    roughness: FloatProperty(name="Шероховатость", default=.29, min=0, max=1)
    metallic: FloatProperty(name="Металличность", min=0, max=1)
    ior: FloatProperty(name="Показатель преломления", default=1.45, min=1, max=3)
    strength: FloatProperty(name="Яркость", default=3, min=0, max=100)
    template: EnumProperty(name="Шаблон", items=_items(LABELS))
    seed: IntProperty(name="Seed", default=0)
    environment_size: FloatProperty(name="Ширина участка", min=8, max=120,
                                    default=ENVIRONMENT_DEFAULTS["size"])
    environment_relief: FloatProperty(name="Рельеф", min=0, max=2,
                                      default=ENVIRONMENT_DEFAULTS["relief"])
    environment_density: FloatProperty(name="Плотность объектов", min=0, max=2,
                                       default=ENVIRONMENT_DEFAULTS["density"])
    environment_distribution: EnumProperty(name="Распределение",
                                           items=_items(DISTRIBUTION_LABELS),
                                           default=ENVIRONMENT_DEFAULTS["distribution"])
    lighting: EnumProperty(name="Пресет", items=_items(LIGHT_LABELS))
    camera_selected: BoolProperty(name="По активному объекту", default=False)

    def motion_kind(self):
        # Older files may store enum value 4 for the removed camera cut.
        return "move" if self.get("motion") == 4 else self.motion


def _settings_command(context, operation):
    settings = context.scene.blender_ai_studio
    surface = dict(material=settings.material, color=list(settings.color),
                   roughness=settings.roughness, metallic=settings.metallic,
                   ior=settings.ior, strength=settings.strength)
    if operation == "create_object":
        params = dict(dimensions=list(settings.dimensions), location=list(settings.location),
                      rotation=list(settings.rotation), detail=settings.detail)
        if settings.kind == "tree" and settings.split_tree:
            params["part_materials"] = {
                "trunk": {"material": settings.trunk},
                "foliage": {"material": settings.foliage},
            }
        else:
            params.update(surface)
        command = dict(action=operation, object_type=settings.kind, parameters=params)
        if settings.object_name:
            command["name"] = settings.object_name
        return command
    if operation == "assign_material":
        obj = context.active_object
        if settings.assignment_scope == "slot":
            surface["slot"] = obj.active_material_index
        return dict(action=operation, name=obj.name, parameters=surface)
    if operation == "create_light":
        return dict(action=operation, parameters={"preset": settings.lighting})
    if operation == "create_camera":
        params = {"target": context.active_object.name} if settings.camera_selected else {}
        return dict(action=operation, parameters=params)
    params = {"template": settings.template, "seed": settings.seed}
    if settings.template in ENVIRONMENTS:
        params.update({key: getattr(settings, f"environment_{key}") for key in ENVIRONMENT_DEFAULTS})
    return dict(action=operation, parameters=params)


def _failure(operator, error):
    operator.report({"ERROR"}, str(error))
    return {"CANCELLED"}


class STUDIO_OT_command(bpy.types.Operator):
    bl_idname = "blender_ai_studio.command"
    bl_label = "Выполнить команду"
    bl_options = {"UNDO", "INTERNAL"}

    operation: EnumProperty(items=_items({
        "create_object": "Создать объект", "generate_scene": "Создать сцену",
        "assign_material": "Назначить материал", "create_light": "Добавить свет",
        "create_camera": "Кадрировать",
    }), options={"SKIP_SAVE"})
    payload: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.scene is not None

    def _command(self, context):
        return parse(self.payload) if self.payload else _settings_command(context, self.operation)

    def invoke(self, context, _event):
        try:
            command = self._command(context)
            if command["action"] in DESTRUCTIVE:
                target = context.scene.objects.get(command["name"])
                if target is None:
                    raise ValueError(f'В сцене нет объекта «{command["name"]}»')
                if bpy.app.background:
                    raise ValueError("Операция требует подтверждения в интерфейсе Blender")
                self.payload = json.dumps(command, ensure_ascii=False)
                self._pending_target = (context.scene.session_uid, target.session_uid)
                action = CONFIRM_LABELS[command["action"]]
                message = f"Объект «{target.name}»"
                if command["action"] == "assign_material":
                    slot = command.get("parameters", {}).get("slot")
                    message += " · все поверхности" if slot is None else f" · слот {slot + 1}"
                return context.window_manager.invoke_confirm(
                    self, _event, title=action, message=message,
                    confirm_text=action, icon="QUESTION", translate=False,
                )
        except (ValueError, AttributeError) as error:
            return _failure(self, error)
        return self.execute(context)

    def execute(self, context):
        try:
            command = self._command(context)
            confirmed = False
            if command["action"] in DESTRUCTIVE and hasattr(self, "_pending_target"):
                target = context.scene.objects.get(command["name"])
                expected = self._pending_target
                del self._pending_target
                confirmed = bool(target and expected == (context.scene.session_uid,
                                                          target.session_uid))
            result = execute(context, command, confirmed=confirmed)
        except Exception as error:
            return _failure(self, error)
        action = command["action"]
        if action == "inspect_scene":
            counts = result["counts"]
            message = f"Объекты: {counts['objects']}, вершины: {counts['vertices']}, полигоны: {counts['polygons']}"
        elif action == "generate_scene" and result.get("scale_note"):
            message = result["scale_note"]
        else:
            message = f"Выполнено: {action}"
        self.report({"INFO"}, message)
        return {"FINISHED"}


class STUDIO_OT_import(bpy.types.Operator, ImportHelper):
    bl_idname = "blender_ai_studio.import_json"
    bl_label = "Импортировать команду"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return STUDIO_OT_command.poll(context)

    def execute(self, _context):
        try:
            with Path(self.filepath).open("rb") as stream:
                command = parse(stream.read(65537))
            result = bpy.ops.blender_ai_studio.command("INVOKE_DEFAULT",
                                                       payload=json.dumps(command))
        except (OSError, ValueError, RuntimeError) as error:
            return _failure(self, error)
        return {"CANCELLED"} if "CANCELLED" in result else {"FINISHED"}


class STUDIO_OT_export(bpy.types.Operator, ExportHelper):
    bl_idname = "blender_ai_studio.export_json"
    bl_label = "Экспортировать описание сцены"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            snapshot = execute(context, {"action": "inspect_scene"})
            Path(self.filepath).write_text(json.dumps(snapshot, ensure_ascii=False, indent=2,
                                                      allow_nan=False), encoding="utf-8")
        except (OSError, ValueError) as error:
            return _failure(self, error)
        self.report({"INFO"}, "Описание экспортировано")
        return {"FINISHED"}


def _button(layout, operation, label, icon="NONE"):
    layout.operator_context = "INVOKE_DEFAULT"
    layout.operator(STUDIO_OT_command.bl_idname, text=label, icon=icon).operation = operation


class StudioPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AI Studio"

    @classmethod
    def poll(cls, context):
        prefs = _preferences(context)
        return context.mode == "OBJECT" and (
            prefs is None or (prefs.configured and getattr(prefs, cls.__name__[len("STUDIO_PT_"):]))
        )


def _preferences(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def _draw_modules(layout, prefs):
    for module in MODULES:
        layout.prop(prefs, module)


class StudioPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    __annotations__ = {module: BoolProperty(name=title, default=True)
                       for module, title in MODULES.items()}
    configured: BoolProperty(default=False, options={"HIDDEN"})

    def draw(self, _context):
        _draw_modules(self.layout, self)
        if not self.configured:
            self.layout.operator(STUDIO_OT_setup.bl_idname)


class STUDIO_OT_setup(bpy.types.Operator):
    bl_idname = "blender_ai_studio.finish_setup"
    bl_label = "Применить выбор модулей"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return _preferences(context) is not None

    def execute(self, context):
        prefs = _preferences(context)
        prefs.configured = True
        context.preferences.is_dirty = True
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
        return {"FINISHED"}


class STUDIO_PT_setup(StudioPanel, bpy.types.Panel):
    bl_label = "Настройка AI Studio"

    @classmethod
    def poll(cls, context):
        prefs = _preferences(context)
        return context.mode == "OBJECT" and prefs is not None and not prefs.configured

    def draw(self, context):
        _draw_modules(self.layout, _preferences(context))
        self.layout.operator(STUDIO_OT_setup.bl_idname)


def _neutral_solid():
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D" and space.shading.type == "SOLID":
                    shading = space.shading
                    if shading.color_type != "SINGLE":
                        shading.color_type = "SINGLE"
                    if any(abs(actual - desired) > 1e-5
                           for actual, desired in zip(shading.single_color, NEUTRAL_SOLID)):
                        shading.single_color = NEUTRAL_SOLID
    return .5


class STUDIO_OT_import_model(bpy.types.Operator, ImportHelper):
    bl_idname = "blender_ai_studio.import_model"
    bl_label = "Импортировать 3D-модель"
    bl_description = "Добавить модель GLB, glTF, OBJ или STL в текущую сцену"
    bl_options = {"UNDO"}

    filter_glob: StringProperty(default="*.glb;*.gltf;*.obj;*.stl", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return STUDIO_OT_command.poll(context)

    def execute(self, _context):
        path = Path(bpy.path.abspath(self.filepath))
        importers = {
            ".glb": bpy.ops.import_scene.gltf,
            ".gltf": bpy.ops.import_scene.gltf,
            ".obj": bpy.ops.wm.obj_import,
            ".stl": bpy.ops.wm.stl_import,
        }
        importer = importers.get(path.suffix.lower())
        if importer is None:
            return _failure(self, "Выберите файл GLB, glTF, OBJ или STL")
        try:
            if not path.is_file():
                return _failure(self, f"Файл не найден: {path.name}")
            return importer("EXEC_DEFAULT", filepath=str(path))
        except (OSError, RuntimeError) as error:
            return _failure(self, error)


class STUDIO_PT_external_assets(StudioPanel, bpy.types.Panel):
    bl_label = "Внешние 3D-ресурсы"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, _context):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator(STUDIO_OT_import_model.bl_idname, icon="IMPORT")
        layout.operator("wm.append", text="Добавить из .blend", icon="APPEND_BLEND")


class STUDIO_OT_motion(bpy.types.Operator):
    bl_idname = "blender_ai_studio.motion"
    bl_label = "Применить"
    bl_options = {"UNDO", "INTERNAL"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.scene.is_editable

    def execute(self, context):
        scene = context.scene
        settings = scene.blender_ai_studio
        kind = settings.motion_kind()
        start, end = settings.motion_start, settings.motion_end
        try:
            if end <= start:
                raise ValueError("Конечный кадр должен быть после начального")
            if kind == "move":
                animation.move_object(context, start, end, settings.motion_offset)
            elif kind == "wave":
                animation.wave_character(context, start, end)
            else:
                animation.camera_move(context, start, end, orbit=kind == "orbit",
                                      selected=settings.motion_selected)
        except (RuntimeError, ValueError) as error:
            return _failure(self, error)
        scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
        return {"FINISHED"}


class STUDIO_PT_motion(StudioPanel, bpy.types.Panel):
    bl_label = "Анимация и монтаж"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        settings = context.scene.blender_ai_studio
        layout.prop(settings, "motion")
        kind = settings.motion_kind()
        layout.prop(settings, "motion_start")
        layout.prop(settings, "motion_end")
        if kind == "move":
            layout.prop(settings, "motion_offset")
        elif kind in {"orbit", "dolly"}:
            layout.prop(settings, "motion_selected")
        layout.operator(STUDIO_OT_motion.bl_idname, text=MOTION_LABELS[kind])


class STUDIO_OT_character(bpy.types.Operator):
    bl_idname = "blender_ai_studio.character"
    bl_label = "Создать персонажа с ригом"
    bl_options = {"REGISTER", "UNDO"}

    style: EnumProperty(name="Персонаж", items=_items({"fox": "Лисёнок", "robot": "Робот"}))

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        from .characters import create_character
        create_character(context, self.style == "robot")
        return {"FINISHED"}


class STUDIO_PT_characters(StudioPanel, bpy.types.Panel):
    bl_label = "Персонажи и риггинг"

    def draw(self, context):
        for style, label in (("fox", "Создать лисёнка"), ("robot", "Создать робота")):
            self.layout.operator(STUDIO_OT_character.bl_idname, text=label).style = style


class STUDIO_PT_objects(StudioPanel, bpy.types.Panel):
    bl_label = "Генератор объектов"

    def draw(self, context):
        settings = context.scene.blender_ai_studio
        layout = self.layout
        for key in ("kind", "object_name"):
            layout.prop(settings, key)
        if settings.kind == "plane":
            row = layout.row(align=True)
            row.prop(settings, "dimensions", index=0, text="X")
            row.prop(settings, "dimensions", index=1, text="Y")
        else:
            layout.prop(settings, "dimensions")
        for key in ("location", "rotation"):
            layout.prop(settings, key)
        if settings.kind in {"sphere", "cylinder", "cone", "torus", "tree"}:
            layout.prop(settings, "detail")
        if settings.kind == "tree":
            layout.prop(settings, "split_tree")
        if settings.kind == "tree" and settings.split_tree:
            layout.prop(settings, "trunk")
            layout.prop(settings, "foliage")
        else:
            layout.prop(settings, "material", text="Материал")
        _button(layout, "create_object", "Создать объект", "ADD")


class STUDIO_PT_materials(StudioPanel, bpy.types.Panel):
    bl_label = "Материалы"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        settings = context.scene.blender_ai_studio
        layout = self.layout
        for key in ("material", "color", "roughness", "metallic"):
            layout.prop(settings, key)
        if settings.material == "glass":
            layout.prop(settings, "ior")
        if settings.material == "emission":
            layout.prop(settings, "strength")
        layout.prop(settings, "assignment_scope")
        obj = context.active_object
        is_mesh = obj is not None and obj.type == "MESH"
        if is_mesh and settings.assignment_scope == "slot":
            layout.template_list("MATERIAL_UL_matslots", "ai_studio", obj, "material_slots", obj,
                                 "active_material_index", rows=2)
        row = layout.row()
        row.enabled = is_mesh and (settings.assignment_scope == "all" or bool(obj.material_slots))
        _button(row, "assign_material", "Назначить активному объекту", "MATERIAL")


class STUDIO_PT_scenes(StudioPanel, bpy.types.Panel):
    bl_label = "Генератор сцен"

    def draw(self, context):
        settings = context.scene.blender_ai_studio
        layout = self.layout
        layout.prop(settings, "template")
        layout.prop(settings, "seed")
        if settings.template in ENVIRONMENTS:
            for key in ENVIRONMENT_DEFAULTS:
                layout.prop(settings, f"environment_{key}")
        if settings.template == "solar":
            layout.label(text="Условные размеры и орбиты", icon="INFO")
        _button(layout, "generate_scene", "Создать сцену", "OUTLINER_COLLECTION")


class STUDIO_PT_rigs(StudioPanel, bpy.types.Panel):
    bl_label = "Свет и камера"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        settings = context.scene.blender_ai_studio
        layout = self.layout
        layout.prop(settings, "lighting")
        _button(layout, "create_light", "Добавить свет", "LIGHT_AREA")
        layout.separator()
        layout.prop(settings, "camera_selected")
        row = layout.row()
        row.enabled = not settings.camera_selected or bool(
            context.active_object and context.active_object.type in BOUND_TYPES)
        _button(row, "create_camera", "Кадрировать", "CAMERA_DATA")


def _draw_collection(layout, collection, depth=0):
    row = layout.row()
    for _ in range(depth):
        row.separator()
    row.label(text=collection.name, icon="OUTLINER_COLLECTION")
    for child in collection.children:
        _draw_collection(layout, child, depth + 1)


def _show_render_report(operator, context, lines):
    operator.report({"INFO"}, " · ".join(lines))
    if not bpy.app.background:
        def draw(menu, _context):
            for line in lines:
                menu.layout.label(text=line)

        context.window_manager.popup_menu(draw, title="Проверка рендера", icon="RENDER_STILL")


def _brightness_lines(brightness):
    lines = [f"Медианная яркость: {brightness.median:.0%}",
             f"Тёмные пиксели: {brightness.shadows:.0%} · Светлые: {brightness.highlights:.0%}"]
    if brightness.median <= .01:
        lines.append("Кадр почти чёрный. Проверьте освещение и положение камеры.")
    elif brightness.exposure_step:
        lines.append(f"Пробная поправка экспозиции: {brightness.exposure_step:+d} EV.")
    return lines


class STUDIO_OT_render_check(bpy.types.Operator):
    bl_idname = "blender_ai_studio.render_check"
    bl_label = "Проверить рендер"
    bl_description = "Оценить яркость пробного рендера текущего кадра"

    @classmethod
    def poll(cls, context):
        return (context.mode == "OBJECT" and context.scene.camera is not None
                and not bpy.app.is_job_running("RENDER"))

    def execute(self, context):
        try:
            brightness = render_review.preview(context)
        except (OSError, ValueError, RuntimeError) as error:
            return _failure(self, error)
        _show_render_report(self, context, _brightness_lines(brightness))
        return {"FINISHED"}


class STUDIO_OT_render_fix(bpy.types.Operator):
    bl_idname = "blender_ai_studio.render_fix"
    bl_label = "Исправить сцену"
    bl_description = "Добавить недостающую камеру или скорректировать экспозицию по новому рендеру"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and not bpy.app.is_job_running("RENDER")

    def invoke(self, context, event):
        message = ("Добавить камеру и кадрировать сцену?" if context.scene.camera is None
                   else "Проверить текущий кадр и при необходимости изменить экспозицию сцены?")
        return context.window_manager.invoke_confirm(self, event, message=message)

    def execute(self, context):
        try:
            brightness, camera_added, step = render_review.fix_scene(context)
        except (OSError, ValueError, RuntimeError) as error:
            return _failure(self, error)
        if camera_added:
            lines = ["Добавлена активная камера. Теперь можно проверить рендер."]
        else:
            lines = _brightness_lines(brightness)
            lines.append(f"Экспозиция изменена на {step:+g} EV." if step
                         else "Экспозиция оставлена без изменений.")
        _show_render_report(self, context, lines)
        return {"FINISHED"}


class STUDIO_PT_render_review(StudioPanel, bpy.types.Panel):
    bl_label = "Проверка рендера"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        if context.scene.camera is None:
            layout.label(text="Нет активной камеры", icon="ERROR")
        layout.operator(STUDIO_OT_render_check.bl_idname, icon="RENDER_STILL")
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator(STUDIO_OT_render_fix.bl_idname, icon="TOOL_SETTINGS")


class STUDIO_PT_inspector(StudioPanel, bpy.types.Panel):
    bl_label = "Инспектор сцены"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        snapshot = inspect(context.scene, context.active_object, detail="sidebar")
        layout = self.layout
        labels = {"objects": "Объекты", "vertices": "Вершины",
                  "polygons": "Полигоны", "lights": "Источники света"}
        for key, label in labels.items():
            layout.label(text=f"{label}: {snapshot['counts'][key]}")
        for key, title, icon in (("materials", "Материалы", "MATERIAL"),
                                 ("cameras", "Камеры", "CAMERA_DATA")):
            box = layout.box()
            box.label(text=title, icon=icon)
            for name in snapshot[key]:
                box.label(text=name)
        _draw_collection(layout, context.scene.collection)
        if active := snapshot["active_object"]:
            box = layout.box()
            box.label(text=f"{active['name']} · {active['type']}")
            box.label(text="Размеры: " + " × ".join(f"{d:.2f}" for d in active["dimensions"]))
        layout.operator(STUDIO_OT_export.bl_idname, icon="EXPORT")


class STUDIO_PT_commands(StudioPanel, bpy.types.Panel):
    bl_label = "JSON-команды"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, _context):
        self.layout.operator(STUDIO_OT_import.bl_idname, icon="IMPORT")


CLASSES = (StudioPreferences, STUDIO_OT_setup, STUDIO_PT_setup,
           StudioSettings, STUDIO_OT_character, STUDIO_PT_characters,
           STUDIO_OT_import_model, STUDIO_PT_external_assets,
           STUDIO_OT_motion, STUDIO_PT_motion,
           STUDIO_OT_command, STUDIO_OT_import, STUDIO_OT_export,
           STUDIO_PT_objects, STUDIO_PT_materials, STUDIO_PT_scenes, STUDIO_PT_rigs,
           STUDIO_OT_render_check, STUDIO_OT_render_fix, STUDIO_PT_render_review,
           STUDIO_PT_inspector, STUDIO_PT_commands)
LOG_HANDLER = logging.StreamHandler()
LOG_HANDLER.setFormatter(logging.Formatter("[AI Studio] %(levelname)s %(message)s"))


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.blender_ai_studio = PointerProperty(type=StudioSettings)
    LOGGER.addHandler(LOG_HANDLER)
    if not bpy.app.background:
        bpy.app.timers.register(_neutral_solid, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_neutral_solid):
        bpy.app.timers.unregister(_neutral_solid)
    LOGGER.removeHandler(LOG_HANDLER)
    del bpy.types.Scene.blender_ai_studio
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
