"""Run in Blender with --background --factory-startup --python-exit-code 1."""
import json
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import addon
from addon import executor, render_review
from addon.assistant import _scene_summary, apply_plan
from addon.cleanup import _cleanup_timer, _schedule, purge_empty
from addon.commands import LIGHTING, MATERIALS, OBJECTS, SCENES
from addon.inspector import inspect
from addon.rigs import bounds


def execute(action, **command):
    return executor.execute(bpy.context, {"action": action, **command})


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        addon.register()
        self.addCleanup(addon.unregister)

    def test_registration_and_native_operator(self):
        scene = bpy.context.scene
        self.assertTrue(hasattr(scene, "blender_ai_studio"))
        scene.blender_ai_studio.kind = "torus"
        self.assertEqual(tuple(scene.blender_ai_studio.dimensions), (2, 2, .5))
        self.assertEqual(bpy.ops.blender_ai_studio.command(operation="create_object"),
                         {"FINISHED"})
        self.assertIn("Torus", scene.objects)
        addon.unregister()
        self.assertFalse(hasattr(scene, "blender_ai_studio"))
        self.assertFalse(hasattr(bpy.types, "STUDIO_PT_objects"))
        addon.register()

    def test_import_external_models(self):
        bpy.ops.mesh.primitive_cube_add()
        original = bpy.context.active_object
        exporters = (
            (".glb", bpy.ops.export_scene.gltf, {"export_format": "GLB"}),
            (".gltf", bpy.ops.export_scene.gltf, {"export_format": "GLTF_SEPARATE"}),
            (".obj", bpy.ops.wm.obj_export, {}),
            (".stl", bpy.ops.wm.stl_export, {}),
        )
        with TemporaryDirectory() as directory:
            for suffix, export, settings in exporters:
                with self.subTest(suffix=suffix):
                    path = str(Path(directory) / f"model{suffix}")
                    self.assertEqual(export(filepath=path, **settings), {"FINISHED"})
            for suffix, _, _ in exporters:
                with self.subTest(suffix=suffix):
                    path = str(Path(directory) / f"model{suffix}")
                    before = set(bpy.context.scene.objects)
                    result = bpy.ops.blender_ai_studio.import_model(filepath=path)
                    self.assertEqual(result, {"FINISHED"})
                    after = set(bpy.context.scene.objects)
                    self.assertTrue(before <= after)
                    imported, = after - before
                    self.assertEqual(imported.type, "MESH")
                    self.assertGreaterEqual(len(imported.data.polygons), 6)
            for name in ("model.txt", "missing.glb"):
                with self.assertRaises(RuntimeError):
                    bpy.ops.blender_ai_studio.import_model(
                        filepath=str(Path(directory) / name))
        self.assertIn(original.name, bpy.context.scene.objects)

    def test_append_external_collection(self):
        collection = bpy.data.collections.new("Library collection")
        object_ = bpy.data.objects.new("Library object", None)
        collection.objects.link(object_)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "library.blend"
            bpy.data.libraries.write(str(path), {collection})
            bpy.data.collections.remove(collection)
            bpy.data.objects.remove(object_)
            result = bpy.ops.wm.append(directory=f"{path}/Collection/",
                                       filename="Library collection")
            self.assertEqual(result, {"FINISHED"})
        imported = bpy.context.scene.collection.children["Library collection"]
        self.assertIn("Library object", imported.objects)
        self.assertIsNone(imported.library)

    def test_all_mesh_types_and_transforms(self):
        for kind in OBJECTS:
            with self.subTest(kind=kind):
                obj = execute("create_object", object_type=kind, name=f"Test {kind}",
                              parameters={"dimensions": [3, 2, 1], "detail": 13,
                                          "rotation": [0, 0, 90], "location": [2, 3, 4]})
                self.assertGreater(len(obj.data.polygons), 0)
                self.assertEqual(tuple(obj.location), (2, 3, 4))
                self.assertAlmostEqual(obj.rotation_euler.z, 1.570796, places=5)
                for i, size in enumerate((3, 2, 0 if kind == "plane" else 1)):
                    coords = [vert.co[i] for vert in obj.data.vertices]
                    self.assertAlmostEqual(max(coords) - min(coords), size, places=5)

    def test_materials_and_shared_mesh(self):
        obj = execute("create_object", object_type="cube")
        other = bpy.data.objects.new("Shared Mesh", obj.data)
        bpy.context.collection.objects.link(other)
        original = other.data.materials[0]
        self.assertRaises(ValueError, execute, "assign_material", name=obj.name)
        for material in MATERIALS:
            executor.execute(bpy.context, {"action": "assign_material", "name": obj.name,
                                          "parameters": {"material": material, "roughness": .61}},
                             confirmed=True)
            result = obj.data.materials[0]
            self.assertIsNotNone(result.node_tree)
            shader = next(node for node in result.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
            self.assertAlmostEqual(shader.inputs["Roughness"].default_value, .61, places=5)
        self.assertEqual(other.data.materials[0], original)
        self.assertNotEqual(obj.data, other.data)

    def test_lighting_and_camera_framing(self):
        obj = execute("create_object", object_type="building", parameters={"location": [30, 20, -4]})
        for preset in LIGHTING:
            rig = execute("create_light", parameters={"preset": preset})
            self.assertGreaterEqual(len(rig.objects), 2)
            self.assertTrue(all(o.type == "LIGHT" and o.data.energy > 0 for o in rig.objects))
        scene = bpy.context.scene
        for width, height in [(1920, 1080), (720, 1280)]:
            scene.render.resolution_x, scene.render.resolution_y = width, height
            cam = execute("create_camera", parameters={"target": obj.name})
            bpy.context.view_layer.update()
            box = bounds([obj], bpy.context.evaluated_depsgraph_get())
            self.assertEqual(scene.camera, cam)
            for corner in product(*zip(*box)):
                p = world_to_camera_view(scene, cam, Vector(corner))
                self.assertTrue(0 < p.x < 1 and 0 < p.y < 1 and p.z > 0, p)

    def test_render_fix_creates_camera_for_visible_geometry(self):
        context = bpy.context
        scene = context.scene
        with self.assertRaisesRegex(RuntimeError, "Добавьте геометрию"):
            bpy.ops.blender_ai_studio.render_fix()
        obj = execute("create_object", object_type="cube")
        distant = execute("create_object", object_type="cube", parameters={"location": [500, 0, 0]})
        distant.hide_render = True
        hidden = bpy.data.collections.new("Hidden from render")
        scene.collection.children.link(hidden)
        hidden.hide_render = True
        hidden_obj = distant.copy()
        hidden.objects.link(hidden_obj)
        hidden_obj.hide_render = False
        self.assertEqual(bpy.ops.blender_ai_studio.render_fix(), {"FINISHED"})
        context.view_layer.update()
        self.assertEqual(scene.camera.type, "CAMERA")
        self.assertLess(scene.camera.data.ortho_scale, 10)
        p = world_to_camera_view(scene, scene.camera, obj.location)
        self.assertAlmostEqual(p.x, .5, places=4)
        self.assertAlmostEqual(p.y, .5, places=4)

    def test_render_preview_and_exposure_fix(self):
        context = bpy.context
        scene = context.scene
        camera = execute("create_camera")
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 32
        scene.cycles.use_denoising = False
        world = bpy.data.worlds.new("Calibration world")
        scene.world = world
        world.node_tree.nodes.get("Background").inputs["Color"].default_value = (.18, .18, .18, 1)
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.exposure = -6
        render = scene.render
        render.resolution_x, render.resolution_y, render.resolution_percentage = 640, 480, 73
        render.image_settings.file_format = "JPEG"
        render.image_settings.color_mode = "RGB"
        render.use_border = True
        render.filepath = "//my-render.jpg"
        saved = (640, 480, 73, True, True, True, "//my-render.jpg", "JPEG", "RGB", 32)
        images = set(bpy.data.images)

        before = render_review.preview(context)
        self.assertEqual(before.exposure_step, 1, before)
        self.assertEqual(scene.view_settings.exposure, -6)
        self.assertEqual(bpy.ops.blender_ai_studio.render_fix(), {"FINISHED"})
        self.assertEqual(scene.view_settings.exposure, -5)
        self.assertGreater(render_review.preview(context).median, before.median)
        self.assertEqual(scene.camera, camera)
        self.assertEqual((render.resolution_x, render.resolution_y, render.resolution_percentage,
                          render.use_border, render.use_compositing, render.use_sequencer,
                          render.filepath, render.image_settings.file_format,
                          render.image_settings.color_mode, scene.cycles.samples), saved)
        self.assertFalse(any(image.name == "preview.png" for image in set(bpy.data.images) - images))

        render.image_settings.media_type = "VIDEO"
        with patch("addon.render_review._brightness", side_effect=ValueError("Invalid preview")):
            with self.assertRaisesRegex(ValueError, "Invalid preview"):
                render_review.preview(context)
        self.assertEqual(render.image_settings.media_type, "VIDEO")
        self.assertEqual(render.image_settings.file_format, "FFMPEG")
        self.assertEqual(render.filepath, "//my-render.jpg")
        self.assertEqual(scene.view_settings.exposure, -5)
        self.assertNotIn("preview.png", bpy.data.images)

    def test_render_fix_leaves_animated_exposure_unchanged(self):
        scene = bpy.context.scene
        execute("create_camera")
        scene.view_settings.exposure = -5
        scene.keyframe_insert(data_path="view_settings.exposure")
        with patch("addon.render_review.preview", return_value=render_review.Brightness(.04, 1, 0)):
            self.assertEqual(bpy.ops.blender_ai_studio.render_fix(), {"FINISHED"})
        self.assertEqual(scene.view_settings.exposure, -5)

    def test_compact_inspection_preserves_counts_and_export(self):
        context = bpy.context
        mesh = execute("create_object", object_type="cube")
        for index in range(50):
            context.collection.objects.link(bpy.data.objects.new(f"Empty {index}", None))
        context.view_layer.objects.active = mesh
        exported = inspect(context.scene, mesh)
        with patch("addon.inspector._collection", side_effect=AssertionError("Unexpected serialization")):
            sidebar = inspect(context.scene, mesh, detail="sidebar")
            assistant = _scene_summary(context)
        self.assertEqual(sidebar["counts"], exported["counts"])
        self.assertEqual(assistant["counts"], exported["counts"])
        self.assertEqual(assistant["active_object"], exported["active_object"])
        self.assertEqual(len(assistant["objects"]), 48)
        self.assertEqual(len(exported["objects"]), 51)
        self.assertIn("matrix_world", exported["objects"][0])
        self.assertNotIn("matrix_world", assistant["objects"][0])

    def test_motion_presets_and_existing_action(self):
        context = bpy.context
        scene = context.scene
        settings = scene.blender_ai_studio
        settings.motion_start, settings.motion_end = 10, 50
        obj = execute("create_object", object_type="cube", parameters={"location": [5, 2, 1]})
        context.view_layer.objects.active = obj
        settings.motion_offset = (3, -2, 1)
        self.assertEqual(bpy.ops.blender_ai_studio.motion(), {"FINISHED"})
        action = obj.animation_data.action
        for frame, position in [(10, (5, 2, 1)), (30, (6.5, 1, 1.5)), (50, (8, 0, 2))]:
            scene.frame_set(frame)
            for value, expected in zip(obj.location, position, strict=True):
                self.assertAlmostEqual(value, expected)
        with self.assertRaisesRegex(RuntimeError, "уже есть анимация"):
            bpy.ops.blender_ai_studio.motion()
        self.assertEqual(obj.animation_data.action, action)

        settings.motion = "wave"
        for style in ("fox", "robot"):
            with self.subTest(style=style):
                self.assertEqual(bpy.ops.blender_ai_studio.character(style=style), {"FINISHED"})
                rig = context.active_object
                hand = rig.pose.bones["Hand.L"]
                rest = hand.tail.copy()
                self.assertEqual(bpy.ops.blender_ai_studio.motion(), {"FINISHED"})
                scene.frame_set(26)
                self.assertGreater(hand.tail.z, rest.z + .35)
                scene.frame_set(50)
                self.assertLess((hand.tail - rest).length, .001)

    def test_camera_moves_through_sidebar_operator(self):
        context = bpy.context
        scene = context.scene
        settings = scene.blender_ai_studio
        obj = execute("create_object", object_type="cube", parameters={
            "location": [30, 20, -4], "dimensions": [5, 2, 4],
        })
        context.view_layer.objects.active = obj
        scene.render.resolution_x, scene.render.resolution_y = 720, 1280
        settings.motion_selected = True
        settings.motion_start, settings.motion_end = 10, 50
        box = bounds([obj], context.evaluated_depsgraph_get())
        cameras = []
        for kind in ("orbit", "dolly"):
            settings.motion = kind
            self.assertEqual(bpy.ops.blender_ai_studio.motion(), {"FINISHED"})
            camera = scene.camera
            cameras.append(camera)
            positions = []
            for frame in (10, 20, 35, 50):
                scene.frame_set(frame)
                positions.append(camera.matrix_world.translation.copy())
                for corner in product(*zip(*box)):
                    p = world_to_camera_view(scene, camera, Vector(corner))
                    self.assertTrue(0 < p.x < 1 and 0 < p.y < 1 and p.z > 0, p)
            self.assertGreater((positions[0] - positions[1]).length, .1)
            if kind == "orbit":
                self.assertLess((positions[0] - positions[-1]).length, .001)
            else:
                self.assertGreater((positions[0] - obj.location).length,
                                   (positions[-1] - obj.location).length)

        # Existing Blender markers still bind cameras after removal of the sidebar action.
        for frame, camera in zip((10, 30), cameras, strict=True):
            scene.timeline_markers.new(camera.name, frame=frame).camera = camera
        self.assertEqual(len(scene.timeline_markers), 2)
        for frame, camera in zip((15, 30), cameras, strict=True):
            scene.frame_set(frame)
            self.assertEqual(scene.camera, camera)

    def test_tree_slots_and_composite_geometry(self):
        context = bpy.context
        settings = context.scene.blender_ai_studio
        settings.kind, settings.split_tree = "tree", True
        settings.object_name = "Two-material tree"
        self.assertEqual(bpy.ops.blender_ai_studio.command(operation="create_object"), {"FINISHED"})
        tree = context.scene.objects[settings.object_name]
        self.assertEqual({face.material_index for face in tree.data.polygons}, {0, 1})
        original = [slot.material for slot in tree.material_slots]
        shared = tree.copy()
        context.collection.objects.link(shared)
        executor.execute(context, {"action": "assign_material", "name": tree.name,
                                   "parameters": {"slot": 1, "material": "metal"}}, confirmed=True)
        self.assertEqual(tree.material_slots[0].material, original[0])
        self.assertNotEqual(tree.material_slots[1].material, original[1])
        self.assertEqual(shared.material_slots[1].material, original[1])
        self.assertEqual({face.material_index for face in tree.data.polygons}, {0, 1})
        legacy = execute("create_object", object_type="tree")
        self.assertEqual(len(legacy.material_slots), 1)

        obj = execute("create_composite", name="Custom beacon", parameters={
            "location": [4, 0, 0], "parts": [
                {"shape": "cube", "dimensions": [2, 2, 2], "surface": {"material": "stone"}},
                {"shape": "cylinder", "dimensions": [1, 1, 2], "location": [0, 0, 2],
                 "surface": {"material": "metal"}},
            ],
        })
        self.assertEqual(tuple(obj.location), (4, 0, 0))
        self.assertEqual([round(v) for v in obj.dimensions], [2, 2, 4])
        self.assertEqual({face.material_index for face in obj.data.polygons}, {0, 1})

    def test_scene_templates_preserve_objects_and_seed(self):
        original = execute("create_object", object_type="cube", name="Keep")
        for template in SCENES:
            first = execute("generate_scene", parameters={"template": template, "seed": 42})
            second = execute("generate_scene", parameters={"template": template, "seed": 42})
            self.assertEqual(first["seed"], 42)
            self.assertEqual(len(first.all_objects), len(second.all_objects))
            for a, b in zip(first.all_objects, second.all_objects, strict=True):
                self.assertEqual(a.type, b.type)
                self.assertEqual(tuple(a.location), tuple(b.location))
                if a.type in {"MESH", "CURVE"}:
                    self.assertGreater(len(a.data.materials), 0)
            self.assertGreaterEqual(len(first.children), 4)
            self.assertIn(bpy.context.scene.camera.name, second.all_objects)
            self.assertTrue(any(x.type == "LIGHT" for x in first.all_objects))
            self.assertIn(original.name, bpy.context.scene.objects)
            if template == "solar":
                self.assertIn("условная единица", first["scale_note"])

    def test_inspection_and_file_operators(self):
        with TemporaryDirectory() as folder:
            filename = Path(folder) / "command.json"
            filename.write_text('{"action":"create_object","object_type":"cube","name":"Imported"}')
            self.assertEqual(bpy.ops.blender_ai_studio.import_json(filepath=str(filename)),
                             {"FINISHED"})
            obj = bpy.context.scene.objects["Imported"]
            bpy.context.view_layer.objects.active = obj
            snapshot = execute("inspect_scene")
            self.assertEqual(snapshot["counts"], dict(objects=1, vertices=8, polygons=6, lights=0))
            self.assertEqual(snapshot["active_object"]["name"], "Imported")
            self.assertIn("Imported", snapshot["collections"]["objects"])
            self.assertEqual(len(snapshot["materials"]), 1)
            export = Path(folder) / "scene.json"
            self.assertEqual(bpy.ops.blender_ai_studio.export_json(filepath=str(export)),
                             {"FINISHED"})
            self.assertEqual(json.loads(export.read_text(encoding="utf-8")), snapshot)

    def test_environment_settings_and_material_slots(self):
        settings = bpy.context.scene.blender_ai_studio
        settings.template = "coast"
        settings.environment_size = 40
        settings.environment_density = 0
        self.assertEqual(bpy.ops.blender_ai_studio.command(operation="generate_scene"), {"FINISHED"})
        root = next(c for c in bpy.context.scene.collection.children if c.get("template") == "coast")
        self.assertEqual({obj.name for obj in root.all_objects if obj.type == "MESH"},
                         {"Рельеф Low Poly", "Море"})
        snapshot = execute("inspect_scene")
        entry = next(c for c in snapshot["collections"]["children"] if c["name"] == root.name)
        self.assertEqual(entry["environment"]["size"], 40)
        self.assertEqual(entry["environment"]["density"], 0)
        terrain = root.all_objects["Рельеф Low Poly"]
        self.assertAlmostEqual(terrain.dimensions.x, 40)
        self.assertGreater(len(terrain.data.materials), 2)

        for mode in ("uniform", "clusters"):
            forest = execute("generate_scene", parameters={"template": "forest", "seed": 42,
                                                           "distribution": mode})
            trees = next(c for c in forest.children if c.name.startswith("Растительность"))
            self.assertGreater(len(trees.objects), 5)
            for tree in trees.objects:
                self.assertEqual(len(tree.data.materials), 2)
                self.assertEqual({p.material_index for p in tree.data.polygons}, {0, 1})

    def test_cleanup_after_native_delete_and_legacy_collections(self):
        context = bpy.context
        scene = context.scene
        parent = scene.collection
        user = bpy.data.collections.new("Личная пустая коллекция")
        parent.children.link(user)
        legacy = bpy.data.collections.new("AI Studio · Лес Low Poly [36].001")
        parent.children.link(legacy)
        legacy["template"], legacy["seed"] = "forest", 36
        legacy.children.link(bpy.data.collections.new("Камни.001"))
        tree_root = execute("generate_scene", parameters={"template": "forest", "density": 0})
        tree_root_name = tree_root.name
        for obj in tuple(tree_root.all_objects):
            obj.select_set(True)
        self.assertIn(_schedule, bpy.app.handlers.depsgraph_update_post)
        self.assertEqual(bpy.ops.object.delete(), {"FINISHED"})
        self.assertIsNone(_cleanup_timer())
        self.assertNotIn(tree_root_name, bpy.data.collections)
        self.assertNotIn("AI Studio · Лес Low Poly [36].001", bpy.data.collections)
        self.assertIn(user.name, parent.children)

    def test_cleanup_preserves_user_branches_and_filled_collections(self):
        scene = bpy.context.scene
        root = execute("generate_scene", parameters={"template": "coast", "density": 0})
        water = next(c for c in root.children if c.name.startswith("Вода"))
        user = bpy.data.collections.new("Моя коллекция")
        water.children.link(user)
        sea = water.objects[0]
        execute("create_object", object_type="cube", name="Keep")
        executor.execute(bpy.context, {"action": "delete_object", "name": sea.name}, confirmed=True)
        self.assertIn(user.name, water.children)
        self.assertIn("Keep", scene.objects)
        self.assertEqual(purge_empty(), 0)
        water.children.unlink(user)
        self.assertEqual(purge_empty(), 1)

    def test_ai_plan_apply_and_rollback(self):
        original = execute("create_object", object_type="cube", name="Keep")
        camera = execute("create_camera")
        plan = [{"action": "create_object", "object_type": "cone", "name": "Proposal"},
                {"action": "create_camera", "parameters": {"target": "Proposal"}},
                {"action": "create_camera", "parameters": {"target": "Missing"}}]
        with self.assertRaises(ValueError):
            apply_plan(bpy.context, plan)
        self.assertEqual(set(bpy.context.scene.objects), {original, camera})
        self.assertEqual(bpy.context.scene.camera, camera)
        apply_plan(bpy.context, plan[:2])
        self.assertIn("Proposal", bpy.context.scene.objects)
        self.assertNotEqual(bpy.context.scene.camera, camera)
        self.assertTrue(hasattr(bpy.types.WindowManager, "blender_ai_assistant"))

    def test_modification_and_deletion_require_confirmation(self):
        obj = execute("create_object", object_type="cube")
        change = {"action": "modify_object", "name": obj.name,
                  "parameters": {"location": [7, 0, 0], "new_name": "Modified"}}
        with self.assertRaises(ValueError):
            executor.execute(bpy.context, change)
        executor.execute(bpy.context, change, confirmed=True)
        self.assertEqual(obj.name, "Modified")
        self.assertEqual(obj.location.x, 7)
        with self.assertRaisesRegex(RuntimeError, "подтверждения"):
            bpy.ops.blender_ai_studio.command(payload='{"action":"delete_object","name":"Modified"}')
        self.assertIn("Modified", bpy.context.scene.objects)
        executor.execute(bpy.context, {"action": "delete_object", "name": obj.name}, confirmed=True)
        self.assertNotIn("Modified", bpy.context.scene.objects)

    def test_failed_creation_cleans_up_new_data(self):
        original = execute("create_object", object_type="cube")
        with patch("addon.templates.make_camera", side_effect=RuntimeError("Camera failed")):
            with self.assertRaisesRegex(RuntimeError, "Camera failed"):
                execute("generate_scene", parameters={"template": "solar"})
        self.assertEqual(list(bpy.context.scene.objects), [original])
        self.assertEqual(len(bpy.data.curves), 0)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(IntegrationTests))
    if not result.wasSuccessful():
        raise RuntimeError("Blender integration tests failed")
