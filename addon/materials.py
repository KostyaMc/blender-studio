"""Editable procedural shader presets."""
import bpy

PRESETS = {
    "metal": ((.46, .52, .60, 1), .25, 1),
    "wood": ((.40, .19, .075, 1), .42, 0),
    "glass": ((.82, .93, 1, 1), .11, 0),
    "plastic": ((.15, .41, .67, 1), .29, 0),
    "stone": ((.37, .39, .41, 1), .8, 0),
    "concrete": ((.48, .46, .43, 1), .72, 0),
    "emission": ((1, .47, .12, 1), .35, 0),
}


def make_material(material="plastic", color=None, roughness=None, metallic=None,
                  ior=1.45, strength=3):
    tint, default_roughness, default_metallic = PRESETS[material]
    tint = tint if color is None else color
    mat = bpy.data.materials.new(f"AI Studio · {material}")
    mat.diffuse_color = tint
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = tint
    shader.inputs["Alpha"].default_value = tint[3]
    shader.inputs["Roughness"].default_value = default_roughness if roughness is None else roughness
    shader.inputs["Metallic"].default_value = default_metallic if metallic is None else metallic
    shader.inputs["IOR"].default_value = ior
    if material == "glass":
        shader.inputs["Transmission Weight"].default_value = 1
    if material == "emission":
        shader.inputs["Emission Color"].default_value = tint
        shader.inputs["Emission Strength"].default_value = strength
    if material in {"wood", "stone", "concrete"}:
        coordinates = nodes.new("ShaderNodeTexCoord")
        coordinates.location = (-880, 60)
        texture = nodes.new("ShaderNodeTexWave" if material == "wood" else "ShaderNodeTexNoise")
        texture.location = (-650, 60)
        link(coordinates.outputs["Generated"], texture.inputs["Vector"])
        texture.inputs["Scale"].default_value = {"wood": 8, "stone": 9, "concrete": 40}[material]
        if material == "wood":
            texture.inputs["Distortion"].default_value = 6
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.location = (-400, 160)
        ramp.color_ramp.elements[0].color = (*(value * .4 for value in tint[:3]), tint[3])
        ramp.color_ramp.elements[1].color = tint
        link(texture.outputs["Fac"], ramp.inputs["Fac"])
        link(ramp.outputs["Color"], shader.inputs["Base Color"])
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-220, -100)
        bump.inputs["Strength"].default_value = .18
        bump.inputs["Distance"].default_value = .035
        link(texture.outputs["Fac"], bump.inputs["Height"])
        link(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat
