# Blender AI Studio 1.0.0

**English** · [Русский](README.ru.md)

A Blender extension for local procedural generation, scene inspection, and running a limited set of JSON commands. Geometry, materials, cameras, and lights remain editable.

## Development status

Version 1.0.0 implements the seven tasks in the [roadmap](ROADMAP.md). The assistant supports local Ollama and optional OpenAI and can assemble new objects and scenes from primitives. Trees can use one material or separate trunk and foliage materials. Existing meshes support slot-specific material replacement.

Solid view uses a neutral color. New characters move with their rigs when you move the mesh. The animation panel offers object moves, character waves, orbit and dolly cameras. First-run setup lets you choose which panels appear.

The installation archive is built locally in `dist`. Installation in a clean Blender profile, module preferences across restarts, integration tests, and offline provider tests pass. A live Ollama plan from `qwen3:4b` was applied in Blender and created a lighthouse from three parts, studio lighting, and a camera. Broader model testing, a live OpenAI API check, and uploading the ZIP to GitHub Releases remain open.

The current source uses `gpt-5.4-mini` as the default OpenAI model.

An open task after 1.0 is to find, evaluate, and integrate a free model specialized in generating new 3D geometry from text, then verify its output in Blender. The current Ollama model generates plans that assemble built-in primitives.

## Installation

Requires Blender 5.1 or later. Tested with Blender 5.1.0 on Windows. No additional packages are required.

1. In Blender, open **Edit → Preferences → Get Extensions**.
2. In the top-right menu, choose **Install from Disk** and select **dist/blender_ai_studio-1.0.0.zip**. Use the [build instructions](#development) to generate the archive from a source checkout. If needed, enable Blender AI Studio under **Add-ons**.
3. In the **3D Viewport**, switch to **Object Mode**, press **N**, and select the **AI Studio** tab.
4. In **Настройка AI Studio** (AI Studio Setup), select the modules you want and apply the selection. Change them later under **Preferences → Add-ons → Blender AI Studio**. If Blender's preference autosave is off, use **Save Preferences** to keep your choices across sessions.

## Features

- **Object generator** creates cubes, spheres, cylinders, cones, planes, tori, tables, chairs, cabinets, buildings, and trees. Set the name, dimensions, position, and rotation. Curved shapes also have a detail setting.
- **Materials** include metal, wood, glass, plastic, stone, concrete, and emission. Trees can use separate trunk and foliage materials. The Materials panel replaces all materials or the selected slot on the active mesh after confirmation. View colors in Material Preview, Rendered mode, or the final render.
- **Scene generator** adds a room, laboratory, forest, mountain plateau, coast, or Solar System model. Using the same seed and settings reproduces geometry, materials, and placement. Blender may add suffixes to names. Existing objects are preserved and the new camera becomes active.
- **Environment templates** let you set terrain width, relief, and object density. Trees and rocks can follow a natural distribution, a jittered grid, or clusters. At zero density, the terrain, coastal water where applicable, lighting, and camera remain.
- **Lighting and cameras** offer five lighting presets. The camera can frame the entire scene or the active geometry object. Press **NumPad 0** to look through the active camera.
- **Scene inspector** reports object, light, vertex, and polygon counts, lists materials, cameras, and collections, and shows the active object's dimensions. The JSON export includes object metadata, transforms, materials, hierarchy, and procedural collection settings.
- **JSON commands** import one JSON object per file. Modifying or deleting an object or replacing its material requires confirmation. With Global Undo enabled, press **Ctrl+Z** to undo changes. Logs appear in Blender's system console.

## Render review

1. In a new Blender file, delete the camera and keep the cube. Open **N → AI Studio → Проверка рендера** (Render Review).
2. Click **Исправить сцену** (Fix Scene) and confirm. A new active camera frames the cube. Press **NumPad 0** to check the framing.
3. Click **Проверить рендер** (Check Render). Blender renders the current frame and reports median brightness and the share of dark and bright pixels.
4. For an exposure test, use **Cycles** or **Eevee**. In the World shader, set the Background color to linear RGB `0.18, 0.18, 0.18` and Strength to `1`. Under **Render Properties → Color Management**, set **View Transform** to **Standard** and **Exposure** to **−6**. Check the render, then click **Fix Scene** and confirm. The report should show **+1 EV**, Exposure should read **−5**, and a new preview should be brighter. Press **Ctrl+Z** to undo the correction.

The preview uses a single camera and caps the long edge at 320 pixels. Cycles and Eevee use at most 16 samples. The render replaces Blender's Render Result. The preview bypasses the compositor, sequencer, and render border, and skips transparent pixels. Exposure correction is a one-stop heuristic based on the visible pixels at the current frame. The tool leaves exposure as-is for scenes with scene-level animation, compositing or sequencer output, and custom output color management.

## External 3D assets

In Object Mode, open **N → AI Studio → Внешние 3D-ресурсы**.

- Choose **Импортировать 3D-модель** (Import 3D Model) to add a GLB, glTF, OBJ, or STL file to the current scene. Keep companion files such as textures, glTF buffers, and OBJ materials in the paths used by the export.
- Choose **Добавить из .blend** (Append from .blend) and open a library file in the Blender file browser. Open **Collection**, **Object**, or **Material**, select the assets, and click **Append** to add editable local copies.

Run external generators separately and import their exported files in this panel.

## Animation and editing

Open **N → AI Studio → Анимация и монтаж** in Object Mode.

- **Move an object**. Select the object, choose **Перемещение объекта**, set the start and end frames, and enter an XYZ offset. For a parented object, the offset uses the parent's coordinate system. For a character, the preset moves the mesh and rig together. To move a new character directly in Object Mode, select its mesh. For characters created before 1.0, select the rig for direct movement.
- **Animate a wave**. Select the fox or robot armature and choose **Приветствие персонажа**. The hand returns to the starting pose on the end frame.
- **Move a camera**. Choose **Облёт камеры** for a full orbit or **Наезд камеры** for a dolly in. Enable **По активному объекту** to frame the active object and its descendants. Framing uses the bounds at the current frame. The new camera becomes active in scenes without camera markers.

Play the sequence in the Timeline or press **NumPad 0** to preview through the active camera. Edit the generated Actions in Blender's Dope Sheet or Graph Editor. Existing camera markers continue to work in Blender's Timeline. Move and wave presets require the animated object to have no existing Action, NLA tracks, or drivers.

## Examples

For a reproducible landscape, choose **Побережье** (Coast), set the seed to 42, width to 36, and relief to 1.2, then choose **Группами** (Clustered) and click **Создать сцену** (Create Scene). Switch to camera view and use **Rendered** shading to preview the lighting. The same settings are available in [presets/coast.json](presets/coast.json).

To create a metal tabletop, import [presets/create_tabletop.json](presets/create_tabletop.json) from the **JSON-команды** (JSON Commands) section.

```json
{
  "action": "create_object",
  "object_type": "cube",
  "name": "Laboratory_Table",
  "parameters": {
    "location": [0, 0, 1],
    "dimensions": [2, 1, 0.1],
    "material": "metal"
  }
}
```

See the [JSON command reference in Russian](docs/commands.md) for all actions and parameters.

## AI assistant and collection cleanup

Open **N → AI Studio → ИИ-помощник**. For **Ollama**, run a local server with an installed model and enter its name from `ollama list` and port (11434 by default). For **OpenAI**, launch Blender with `OPENAI_API_KEY` in its environment and select OpenAI. The model defaults to `gpt-5.4-mini` and can be changed in the panel. OpenAI receives the prompt. Ollama receives the prompt and a local scene summary. Blender must allow online access for either provider.

Try “Create a lighthouse with a cylindrical tower, a ring-shaped balcony and a red lantern, then add studio lights and a camera.” Generate the plan, review the commands and confirm to apply it in one Undo step. Custom meshes are assembled from up to 24 editable primitive parts per object. A plan can contain up to eight commands. See the [Russian guide](README.ru.md#ии-помощник) for local-only Ollama configuration.

Empty generated collections are pruned after object deletion and when opening files. Recognizable scene collections from 0.1 and 0.2 are also eligible. Collections with user branches or objects, linked collections, shared collections and instance targets are preserved.

## Limitations

- Procedural tools and asset imports work without an AI provider. MCP integration is pending.
- The forest template changed in 0.2.0. A seed from 0.1.0 produces a different layout in 0.2.0. Existing Blender scenes retain their geometry.
- Trees are the object generator's preset with configurable part materials. Custom meshes assembled from primitives can use one material per part.
- The Solar System is a teaching model. One Blender unit represents one arbitrary unit. Body sizes and orbital radii are set independently. The model omits moons, inclinations, eccentricity, and orbital motion. The note about scale is included in the collection properties and JSON export.
- The inspector counts source mesh geometry per object. Modifier-generated topology, instances, and curve geometry are excluded.
- Presets add cameras and lights to the current scene. After repeated generation, older lights still affect rendering while their collections are enabled.
- Blender operations run on the main thread. Complex scenes may take longer to measure and export. JSON imports are limited to 64 KiB and one command per file.
- Edit Mode operations, linked objects, and bulk geometry serialization are outside the current scope.

## Development

See the [architecture and development notes in Russian](docs/architecture.md). From the repository root, run these commands in PowerShell.

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.1/blender.exe'
./scripts/verify.ps1 -Blender $blender
./scripts/build.ps1 -Blender $blender
```

The build script uses Blender's extension packaging tools to create and validate the ZIP. Run the standalone tests with Python 3.11 or later using pytest or the standard library test runner.

```powershell
python -m pytest tests/test_commands.py tests/test_provider.py
python -m unittest discover -s tests -p "test_*.py"
```

You can run the second command with Blender's bundled Python from **5.1/python/bin**.
