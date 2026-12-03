"""Review model proposals before applying them in one Blender Undo step."""
from dataclasses import dataclass
import json
from pathlib import Path
from textwrap import wrap

import bpy
from bpy.app.handlers import persistent
from bpy.props import CollectionProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from .executor import execute
from .inspector import inspect
from .plan_job import PlanJob
from .provider import validate_plan
from .staging import creation_scope
from .ui import StudioPanel, _failure


with Path(__file__).with_name("provider_defaults.json").open(encoding="utf-8") as config:
    OPENAI_MODEL = json.load(config)["openai"]["model"]


@dataclass
class Session:
    scene_uid: int | None = None
    job: PlanJob | None = None
    plan: list | None = None
    status: str = ""


_state = Session()


def _scene_summary(context):
    context.view_layer.update()
    return inspect(context.scene, context.active_object, detail="assistant")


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
    provider: EnumProperty(name="Провайдер", items=[
        ("ollama", "Ollama", "Локальный сервер"), ("openai", "OpenAI", "Облачный API"),
    ])
    model: StringProperty(name="Модель", maxlen=128)
    cloud_model: StringProperty(name="Модель OpenAI", maxlen=128, default=OPENAI_MODEL)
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
        cloud = settings.provider == "openai"
        model = settings.cloud_model if cloud else settings.model
        if not model.strip() or not settings.prompt.strip():
            return _failure(self, "Укажите модель и опишите, что нужно создать")
        if not bpy.app.online_access:
            return _failure(self, "Разрешите сетевой доступ в настройках Blender")
        try:
            request = {"provider": settings.provider, "model": model, "port": settings.port,
                       "prompt": settings.prompt, "scene": {} if cloud else _scene_summary(context)}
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


class PlanLine(bpy.types.PropertyGroup):
    text: StringProperty()


class STUDIO_UL_plan(bpy.types.UIList):
    def draw_item(self, _context, layout, _data, item, _icon, _active_data, _active_propname):
        layout.label(text=item.text, translate=False)


class STUDIO_OT_review_plan(bpy.types.Operator):
    bl_idname = "blender_ai_studio.review_plan"
    bl_label = "Проверить и применить"
    bl_options = {"UNDO", "INTERNAL"}
    lines: CollectionProperty(type=PlanLine, options={"SKIP_SAVE"})
    active_line: IntProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return (context.scene and context.mode == "OBJECT" and bool(_state.plan)
                and context.scene.session_uid == _state.scene_uid)

    def invoke(self, context, _event):
        self._reviewed_plan = _state.plan
        self.lines.clear()
        self.active_line = 0
        for index, command in enumerate(self._reviewed_plan, 1):
            self.lines.add().text = f'{index}. {command["action"]}'
            details = json.dumps({key: value for key, value in command.items() if key != "action"},
                                 ensure_ascii=False, indent=2)
            for line in details.splitlines():
                for fragment in wrap(line, width=76, subsequent_indent="    "):
                    self.lines.add().text = fragment
        return context.window_manager.invoke_props_dialog(
            self, width=650, title="Проверка плана AI Studio", confirm_text="Применить план",
            cancel_default=True, translate=False,
        )

    def draw(self, _context):
        self.layout.template_list("STUDIO_UL_plan", "", self, "lines", self, "active_line",
                                  rows=min(len(self.lines), 14))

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
    bl_label = "ИИ-помощник"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        settings = context.window_manager.blender_ai_assistant
        if _state.job is not None:
            layout.label(text="Ожидание ответа модели…", icon="TIME")
            layout.operator(STUDIO_OT_discard_plan.bl_idname, text="Отменить запрос")
            return
        layout.prop(settings, "provider")
        if settings.provider == "openai":
            layout.prop(settings, "cloud_model")
            layout.label(text="Запрос отправляется в OpenAI", icon="URL")
        else:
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


CLASSES = (AssistantSettings, PlanLine, STUDIO_UL_plan, STUDIO_OT_plan, STUDIO_OT_discard_plan,
           STUDIO_OT_review_plan, STUDIO_PT_assistant)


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
