"""Review local model proposals before applying them in one Blender Undo step."""
from dataclasses import dataclass
import json
from textwrap import wrap

import bpy
from bpy.app.handlers import persistent
from bpy.props import IntProperty, PointerProperty, StringProperty

from .executor import execute
from .inspector import inspect
from .plan_job import PlanJob
from .provider import validate_plan
from .staging import creation_scope
from .ui import StudioPanel, _failure


@dataclass
class Session:
    scene_uid: int | None = None
    job: PlanJob | None = None
    plan: list | None = None
    status: str = ""


_state = Session()


def _scene_summary(context):
    context.view_layer.update()
    snapshot = inspect(context.scene, context.active_object)
    return {
        "scene": snapshot["scene"], "counts": snapshot["counts"],
        "active_object": snapshot["active_object"], "materials": snapshot["materials"][:32],
        "objects": [{key: item[key] for key in ("name", "type", "location", "dimensions")}
                    for item in snapshot["objects"][:48]],
    }


def apply_plan(context, commands):
    plan = validate_plan(commands)
    camera = context.scene.camera
    try:
        with creation_scope():
            for command in plan:
                execute(context, command)
    except Exception:
        context.scene.camera = camera
        raise


def _redraw():
    for manager in bpy.data.window_managers:
        for window in manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()


def _poll_job():
    if _state.job is None:
        return None
    try:
        plan = _state.job.poll()
        if plan is None:
            return .25
        _state.plan = plan
        _state.status = "" if plan else "Нет подходящих команд для этого запроса"
    except (ValueError, OSError, KeyError) as error:
        _state.status = str(error)
    _state.job.close()
    _state.job = None
    _redraw()
    return None


@persistent
def _reset(*_args):
    if bpy.app.timers.is_registered(_poll_job):
        bpy.app.timers.unregister(_poll_job)
    if _state.job is not None:
        _state.job.close()
    _state.job = _state.plan = _state.scene_uid = None
    _state.status = ""


class AssistantSettings(bpy.types.PropertyGroup):
    model: StringProperty(name="Модель Ollama", maxlen=128)
    port: IntProperty(name="Локальный порт", min=1, max=65535, default=11434)
    prompt: StringProperty(name="Запрос", maxlen=1200)


class STUDIO_OT_plan(bpy.types.Operator):
    bl_idname = "blender_ai_studio.plan"
    bl_label = "Подготовить план"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _state.job is None

    def execute(self, context):
        settings = context.window_manager.blender_ai_assistant
        if not settings.model.strip() or not settings.prompt.strip():
            return _failure(self, "Укажите модель и опишите, что нужно создать")
        if not bpy.app.online_access:
            return _failure(self, "Разрешите сетевой доступ в настройках Blender для подключения к Ollama")
        try:
            request = {"model": settings.model, "port": settings.port, "prompt": settings.prompt,
                       "scene": _scene_summary(context)}
            _state.job = PlanJob(request)
        except (OSError, ValueError) as error:
            return _failure(self, error)
        _state.scene_uid = context.scene.session_uid
        _state.plan = None
        _state.status = ""
        bpy.app.timers.register(_poll_job, first_interval=.25)
        return {"FINISHED"}


class STUDIO_OT_discard_plan(bpy.types.Operator):
    bl_idname = "blender_ai_studio.discard_plan"
    bl_label = "Сбросить план"
    bl_options = {"INTERNAL"}

    def execute(self, _context):
        _reset()
        _redraw()
        return {"FINISHED"}


class STUDIO_OT_review_plan(bpy.types.Operator):
    bl_idname = "blender_ai_studio.review_plan"
    bl_label = "Проверить и применить"
    bl_options = {"UNDO", "INTERNAL"}

    @classmethod
    def poll(cls, context):
        return (context.scene and context.mode == "OBJECT" and bool(_state.plan)
                and context.scene.session_uid == _state.scene_uid)

    def invoke(self, context, _event):
        self._reviewed_plan = _state.plan
        return context.window_manager.invoke_props_dialog(
            self, width=650, title="Проверка плана AI Studio", confirm_text="Применить план",
            cancel_default=True, translate=False,
        )

    def draw(self, _context):
        for index, command in enumerate(self._reviewed_plan, 1):
            box = self.layout.box()
            box.label(text=f'{index}. {command["action"]}')
            fields = {key: value for key, value in command.items() if key != "action"}
            if fields:
                details = json.dumps(fields, ensure_ascii=False)
                for line in wrap(details, width=74, subsequent_indent="    "):
                    box.label(text=line)

    def execute(self, context):
        if getattr(self, "_reviewed_plan", None) is not _state.plan or not self.poll(context):
            return _failure(self, "Откройте актуальный план для проверки")
        try:
            apply_plan(context, self._reviewed_plan)
        except Exception as error:
            return _failure(self, error)
        _state.plan = None
        _state.status = "План применён"
        return {"FINISHED"}


class STUDIO_PT_assistant(StudioPanel, bpy.types.Panel):
    bl_label = "Локальный помощник"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        settings = context.window_manager.blender_ai_assistant
        if _state.job is not None:
            layout.label(text="Ожидание ответа Ollama…", icon="TIME")
            layout.operator(STUDIO_OT_discard_plan.bl_idname, text="Отменить запрос")
            return
        layout.prop(settings, "model")
        layout.prop(settings, "port")
        layout.prop(settings, "prompt")
        layout.operator(STUDIO_OT_plan.bl_idname)
        if _state.scene_uid != context.scene.session_uid:
            return
        if _state.plan:
            layout.label(text=f"Команд в плане: {len(_state.plan)}")
            layout.operator_context = "INVOKE_DEFAULT"
            layout.operator(STUDIO_OT_review_plan.bl_idname)
            layout.operator(STUDIO_OT_discard_plan.bl_idname)
        if _state.status:
            for line in wrap(_state.status, width=36):
                layout.label(text=line)


CLASSES = (AssistantSettings, STUDIO_OT_plan, STUDIO_OT_discard_plan, STUDIO_OT_review_plan,
           STUDIO_PT_assistant)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.blender_ai_assistant = PointerProperty(type=AssistantSettings)
    bpy.app.handlers.load_pre.append(_reset)


def unregister():
    _reset()
    bpy.app.handlers.load_pre.remove(_reset)
    del bpy.types.WindowManager.blender_ai_assistant
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
