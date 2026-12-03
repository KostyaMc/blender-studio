# Blender AI Studio 0.4.1

**English** · [Русский](README.ru.md)

A Blender extension for local procedural generation, scene inspection, and running a limited set of JSON commands. Geometry, materials, cameras, and lights remain editable.

## Development status

In Object Mode, open the 3D Viewport sidebar (N) → AI Studio → Персонажи и риггинг. Create a fox or robot at the 3D cursor, then switch the selected armature to Pose Mode and rotate a limb. The local Ollama assistant can generate a plan, validate its commands, and apply the reviewed plan in a single Undo step. The extension also removes empty generated collections after object deletion and when opening a file.

The assistant currently uses the same built-in generators and presets available without an AI prompt. The open task is to support creating objects and scenes from a text prompt when no preset covers the request. See the [roadmap](ROADMAP.md).

## Installation

Requires Blender 5.1 or later. Tested with Blender 5.1.0 on Windows. No additional packages are required.

1. In Blender, open **Edit → Preferences → Get Extensions**.
2. In the top-right menu, choose **Install from Disk** and select **dist/blender_ai_studio-0.4.1.zip**. If needed, enable Blender AI Studio under **Add-ons**. To create the ZIP from source, follow the [build instructions](#development) below.
3. In the **3D Viewport**, switch to **Object Mode**, press **N**, and select the **AI Studio** tab.

## Features

- **Object generator** creates cubes, spheres, cylinders, cones, planes, tori, tables, chairs, cabinets, buildings, and trees. Set the name, dimensions, position, and rotation. Curved shapes also have a detail setting.
- **Materials** include metal, wood, glass, plastic, stone, concrete, and emission. Apply settings to new objects or, after confirmation, to the entire surface of the active mesh. You can edit material nodes in the Shader Editor.
- **Scene generator** adds a room, laboratory, forest, mountain plateau, coast, or Solar System model. Using the same seed and settings reproduces geometry, materials, and placement. Blender may add suffixes to names. Existing objects are preserved and the new camera becomes active.
- **Environment templates** let you set terrain width, relief, and object density. Trees and rocks can follow a natural distribution, a jittered grid, or clusters. At zero density, the terrain, coastal water where applicable, lighting, and camera remain.
- **Lighting and cameras** offer five lighting presets. The camera can frame the entire scene or the active geometry object. Press **NumPad 0** to look through the active camera.
- **Scene inspector** reports object, light, vertex, and polygon counts, lists materials, cameras, and collections, and shows the active object's dimensions. The JSON export includes object metadata, transforms, materials, hierarchy, and procedural collection settings.
- **JSON commands** import one JSON object per file. Modifying or deleting an object or replacing its material requires confirmation. With Global Undo enabled, press **Ctrl+Z** to undo changes. Logs appear in Blender's system console.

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

## Local assistant and collection cleanup

Start Ollama with a locally installed model, then open **N → AI Studio → Локальный помощник**. Enter the model name from `ollama list`, the local server port (11434 by default) and a prompt. Blender must allow online access for the local connection. Generate a plan, review its commands, and confirm to apply it in one Undo step. The assistant can add objects, scene templates, lighting and cameras. See the [Russian guide](README.ru.md#локальный-помощник) for examples and local-only Ollama configuration.

Empty generated collections are pruned after object deletion and when opening files. Recognizable scene collections from 0.1 and 0.2 are also eligible. Collections with user branches or objects, linked collections, shared collections and instance targets are preserved.

## Limitations

- Procedural tools work without Ollama. Cloud providers, MCP and external generator integrations are pending.
- The forest template changed in 0.2.0. A seed from 0.1.0 produces a different layout in 0.2.0. Existing Blender scenes retain their geometry.
- Individual objects from the object generator receive one material. Trees in environment templates use separate material slots for trunks and needles.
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
