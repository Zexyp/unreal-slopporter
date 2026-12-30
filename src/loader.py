import os
import tempfile
import bpy

from .uassconv.common import *

NON_COLOR_KEYWORDS = (
    "normal", "orm", "arm", "mra", "mro", "rma", "orh",
    "roughness", "metallic", "metalness", "mask", "ao", "occlusion", "opacity", "alpha"
)

def load_texture(tex_data, image_name: str = None) -> bpy.types.Image:
    """Unpacks (if needed), loads, and packs a `Texture` dataclass into `bpy.data.images`."""
    if tex_data.source is None:
        tex_data.unpack()

    name = image_name or tex_data.name
    key = f"{name}_{tex_data.map_type or ''}".lower()
    is_non_color = any(k in key for k in NON_COLOR_KEYWORDS)

    if name in bpy.data.images:
        bl_img = bpy.data.images[name]
        if is_non_color:
            bl_img.colorspace_settings.name = 'Non-Color'
        return bl_img

    fd, tmp_path = tempfile.mkstemp(suffix=".bin")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(tex_data.source)

        bl_image = bpy.data.images.load(tmp_path)
        bl_image.name = name
        bl_image.pack()

        if is_non_color:
            bl_image.colorspace_settings.name = 'Non-Color'
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    return bl_image


def load_material(mat_data, instance_data=None) -> bpy.types.Material:
    """
    Creates or retrieves a Blender Material from a `Material` (and optional `MaterialInstance`).
    Uses Principled BSDF with `Thin Wall` and EEVEE `SLAB` thickness mode for TwoSided / foliage translucency.
    """
    mat_name = instance_data.name if instance_data else mat_data.name
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]

    bl_mat = bpy.data.materials.new(name=mat_name)
    bl_mat.use_nodes = True
    nodes = bl_mat.node_tree.nodes
    links = bl_mat.node_tree.links
    nodes.clear()

    output_node = nodes.new(type='ShaderNodeOutputMaterial')
    output_node.location = (500, 0)

    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (150, 0)
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = 0.5
    links.new(bsdf.outputs['BSDF'], output_node.inputs['Surface'])

    textures = (instance_data.textures or {}) if instance_data else {}
    scalars = (instance_data.scalars or {}) if instance_data else {}
    vectors = (instance_data.vectors or {}) if instance_data else {}
    overrides = (instance_data.overrides or {}) if instance_data else {}

    two_sided = bool(overrides.get("TwoSided", "twosided" in mat_name.lower()))
    blend_mode = overrides.get("BlendMode", "")
    clip_value = float(overrides.get("OpacityMaskClipValue", scalars.get("OpacityMaskClipValue", 0.3333)))

    bl_mat.use_backface_culling = not two_sided

    # Enable Thin Wall + EEVEE Slab thickness mode for TwoSided / Masked / Translucent surfaces
    is_thin_surface = two_sided or blend_mode in ("BLEND_Masked", "BLEND_Translucent")
    if is_thin_surface:
        bsdf.inputs['Thin Wall'].default_value = True
        bsdf.inputs['Subsurface Weight'].default_value = 0.35
        bsdf.inputs['Subsurface Anisotropy'].default_value = 0.5
        bl_mat.thickness_mode = 'SLAB'

    # 1. Wire up Textures
    y_offset = 300
    for param_name, tex_data in textures.items():
        bl_img = load_texture(tex_data)

        tex_node = nodes.new(type='ShaderNodeTexImage')
        tex_node.image = bl_img
        tex_node.label = param_name
        tex_node.location = (-550, y_offset)
        y_offset -= 300

        key = f"{param_name}_{tex_data.name or ''}_{tex_data.map_type or ''}".lower()

        if any(k in key for k in ("albedo", "basecolor", "base_color", "diffuse", "color")) and "mask" not in key:
            links.new(tex_node.outputs['Color'], bsdf.inputs['Base Color'])

            # Fallback: if thin/masked/translucent and no dedicated Mask/Opacity texture has linked Alpha yet
            if is_thin_surface and not bsdf.inputs['Alpha'].is_linked:
                bl_img.alpha_mode = 'CHANNEL_PACKED'
                if blend_mode == "BLEND_Translucent":
                    links.new(tex_node.outputs['Alpha'], bsdf.inputs['Alpha'])
                else:
                    gt_node = nodes.new(type='ShaderNodeMath')
                    gt_node.operation = 'GREATER_THAN'
                    gt_node.inputs[1].default_value = clip_value
                    gt_node.location = (-200, tex_node.location.y - 120)
                    links.new(tex_node.outputs['Alpha'], gt_node.inputs[0])
                    links.new(gt_node.outputs['Value'], bsdf.inputs['Alpha'])

        elif "normal" in key:
            norm_node = nodes.new(type='ShaderNodeNormalMap')
            norm_node.space = 'TANGENT'

            if "trunk" in key:
                # Trunk_01_Normal has Red and Blue channels swapped, and Green is already +Y
                sep_rgb = nodes.new(type='ShaderNodeSeparateColor')
                sep_rgb.location = (-320, tex_node.location.y)

                comb_rgb = nodes.new(type='ShaderNodeCombineColor')
                comb_rgb.location = (-160, tex_node.location.y)

                norm_node.location = (0, tex_node.location.y)

                links.new(tex_node.outputs['Color'], sep_rgb.inputs['Color'])
                links.new(sep_rgb.outputs['Blue'], comb_rgb.inputs['Red'])
                links.new(sep_rgb.outputs['Green'], comb_rgb.inputs['Green'])
                links.new(sep_rgb.outputs['Red'], comb_rgb.inputs['Blue'])
                links.new(comb_rgb.outputs['Color'], norm_node.inputs['Color'])
            else:
                # Standard OpenGL normal map (no 1.0 - G subtraction needed)
                norm_node.location = (-200, tex_node.location.y)
                links.new(tex_node.outputs['Color'], norm_node.inputs['Color'])

            links.new(norm_node.outputs['Normal'], bsdf.inputs['Normal'])

        elif any(k in key for k in ("orm", "arm", "mra", "mro", "rma", "orh")):
            sep_node = nodes.new(type='ShaderNodeSeparateColor')
            sep_node.location = (-200, tex_node.location.y)
            links.new(tex_node.outputs['Color'], sep_node.inputs['Color'])

            if any(k in key for k in ("mra", "mro")):
                links.new(sep_node.outputs['Red'], bsdf.inputs['Metallic'])
                links.new(sep_node.outputs['Green'], bsdf.inputs['Roughness'])
            elif "rma" in key:
                links.new(sep_node.outputs['Red'], bsdf.inputs['Roughness'])
                links.new(sep_node.outputs['Green'], bsdf.inputs['Metallic'])
            elif "orh" in key:
                links.new(sep_node.outputs['Green'], bsdf.inputs['Roughness'])
            else:
                links.new(sep_node.outputs['Green'], bsdf.inputs['Roughness'])
                links.new(sep_node.outputs['Blue'], bsdf.inputs['Metallic'])

        elif "mask" in key:
            # Only connect _Mask Red channel to Alpha on TwoSided / Masked / Translucent materials
            if is_thin_surface:
                sep_node = nodes.new(type='ShaderNodeSeparateColor')
                sep_node.location = (-320, tex_node.location.y)
                links.new(tex_node.outputs['Color'], sep_node.inputs['Color'])

                for existing_link in list(bsdf.inputs['Alpha'].links):
                    links.remove(existing_link)

                gt_node = nodes.new(type='ShaderNodeMath')
                gt_node.operation = 'GREATER_THAN'
                gt_node.inputs[1].default_value = clip_value
                gt_node.location = (-140, tex_node.location.y)
                links.new(sep_node.outputs['Red'], gt_node.inputs[0])
                links.new(gt_node.outputs['Value'], bsdf.inputs['Alpha'])

                bsdf.inputs['Thin Wall'].default_value = True
                bsdf.inputs['Subsurface Anisotropy'].default_value = 0.5
                bl_mat.thickness_mode = 'SLAB'
                if not bsdf.inputs['Subsurface Weight'].is_linked:
                    links.new(sep_node.outputs['Blue'], bsdf.inputs['Subsurface Weight'])

        elif "roughness" in key:
            links.new(tex_node.outputs['Color'], bsdf.inputs['Roughness'])

        elif any(k in key for k in ("metallic", "metalness")):
            links.new(tex_node.outputs['Color'], bsdf.inputs['Metallic'])

        elif any(k in key for k in ("subsurface", "translucency", "sss")):
            bsdf.inputs['Thin Wall'].default_value = True
            bl_mat.thickness_mode = 'SLAB'
            for existing_link in list(bsdf.inputs['Subsurface Weight'].links):
                links.remove(existing_link)
            links.new(tex_node.outputs['Color'], bsdf.inputs['Subsurface Weight'])

        elif "emissive" in key:
            links.new(tex_node.outputs['Color'], bsdf.inputs['Emission Color'])
            bsdf.inputs['Emission Strength'].default_value = 1.0

        elif any(k in key for k in ("opacity", "alpha")):
            if is_thin_surface:
                for existing_link in list(bsdf.inputs['Alpha'].links):
                    links.remove(existing_link)

                if blend_mode == "BLEND_Masked":
                    gt_node = nodes.new(type='ShaderNodeMath')
                    gt_node.operation = 'GREATER_THAN'
                    gt_node.inputs[1].default_value = clip_value
                    gt_node.location = (-200, tex_node.location.y)
                    links.new(tex_node.outputs['Color'], gt_node.inputs[0])
                    links.new(gt_node.outputs['Value'], bsdf.inputs['Alpha'])
                else:
                    links.new(tex_node.outputs['Color'], bsdf.inputs['Alpha'])

    # 2. Apply Scalar Overrides
    for param_name, val in scalars.items():
        key = param_name.lower()
        if "roughness" in key and not bsdf.inputs['Roughness'].is_linked:
            bsdf.inputs['Roughness'].default_value = float(val)
        elif any(k in key for k in ("metallic", "metalness")) and not bsdf.inputs['Metallic'].is_linked:
            bsdf.inputs['Metallic'].default_value = float(val)
        elif any(k in key for k in ("subsurface", "translucency")) and not bsdf.inputs['Subsurface Weight'].is_linked:
            bsdf.inputs['Subsurface Weight'].default_value = min(1.0, max(0.0, float(val)))
        elif "opacity" in key and "clip" not in key and is_thin_surface and not bsdf.inputs['Alpha'].is_linked:
            bsdf.inputs['Alpha'].default_value = float(val)
        elif "emissive" in key:
            bsdf.inputs['Emission Strength'].default_value = float(val)

    # 3. Apply Vector Overrides
    for param_name, vec in vectors.items():
        key = param_name.lower()
        rgba = (vec[0], vec[1], vec[2], vec[3] if len(vec) > 3 else 1.0)
        if any(k in key for k in ("basecolor", "base_color", "albedo", "color", "tint")) and "mask" not in key and not bsdf.inputs['Base Color'].is_linked:
            bsdf.inputs['Base Color'].default_value = rgba
        elif "emissive" in key and not bsdf.inputs['Emission Color'].is_linked:
            bsdf.inputs['Emission Color'].default_value = rgba

    return bl_mat


def load_mesh(
    mesh_data,
    obj_name: str,
    collection: bpy.types.Collection = None,
    material_lookup: dict = None,
) -> bpy.types.Object:
    """
    Unpacks (if needed) and converts a single `Mesh` dataclass into a Blender Mesh Object.
    """
    if not hasattr(mesh_data, "elements") or mesh_data.elements is None:
        mesh_data.unpack()

    els = mesh_data.elements
    vertices = els["Vertices"][0]
    instances = els["VertexInstances"][0]
    triangles = els["Triangles"][0]

    positions = vertices.attributes["Position"][0].cast("f")
    inst_vertex_ids = instances.attributes["VertexIndex"][0].cast("i")
    tri_inst_ids = triangles.attributes["VertexInstanceIndex"][0].cast("i")

    # 1. Vertices (preserve sparse indices)
    verts = [
        (positions[i * 3] * 0.01, -positions[i * 3 + 1] * 0.01, positions[i * 3 + 2] * 0.01)
        if active else (0.0, 0.0, 0.0)
        for i, active in enumerate(vertices.elements)
    ]

    # 2. Active Triangles (forward i0, i1, i2 order — flipping -Y already converts CW -> CCW)
    active_tris = [t for t, active in enumerate(triangles.elements) if active]

    faces = []
    loop_vi_indices = []
    for t in active_tris:
        i0, i1, i2 = tri_inst_ids[t * 3 : t * 3 + 3]
        faces.append((inst_vertex_ids[i0], inst_vertex_ids[i1], inst_vertex_ids[i2]))
        loop_vi_indices.extend((i0, i1, i2))

    # 3. Create Blender Mesh
    bl_mesh = bpy.data.meshes.new(name=obj_name)
    bl_mesh.from_pydata(verts, [], faces)

    # 4. Material Slots & PolygonGroup Assignment
    poly_groups = els["PolygonGroups"][0].attributes["ImportedMaterialSlotName"][0]
    for slot_idx, slot_name in enumerate(poly_groups):
        bl_mat = None
        if material_lookup:
            bl_mat = material_lookup.get(slot_name) or material_lookup.get(slot_idx)
        if bl_mat is None:
            bl_mat = bpy.data.materials.get(slot_name) or bpy.data.materials.new(name=slot_name)
        bl_mesh.materials.append(bl_mat)

    tri_mat_indices = triangles.attributes["PolygonGroupIndex"][0].cast("i")
    active_mat_indices = [tri_mat_indices[t] for t in active_tris]
    bl_mesh.polygons.foreach_set("material_index", active_mat_indices)

    # 5. UV Maps
    for uv_idx, uv_raw in enumerate(instances.attributes["TextureCoordinate"]):
        inst_uvs = uv_raw.cast("f")
        uv_layer = bl_mesh.uv_layers.new(name=f"UVMap_{uv_idx}")
        flat_uvs = [
            coord
            for vi_id in loop_vi_indices
            for coord in (inst_uvs[vi_id * 2], 1.0 - inst_uvs[vi_id * 2 + 1])
        ]
        uv_layer.data.foreach_set("uv", flat_uvs)

    # 6. Custom Split Normals
    if "Normal" in instances.attributes:
        inst_normals = instances.attributes["Normal"][0].cast("f")
        loop_normals = [
            (inst_normals[vi_id * 3], -inst_normals[vi_id * 3 + 1], inst_normals[vi_id * 3 + 2])
            for vi_id in loop_vi_indices
        ]
        bl_mesh.normals_split_custom_set(loop_normals)

    # 7. Vertex Colors
    if "Color" in instances.attributes:
        inst_colors = instances.attributes["Color"][0].cast("f")
        color_attr = bl_mesh.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')
        flat_colors = [
            inst_colors[vi_id * 4 + c]
            for vi_id in loop_vi_indices
            for c in range(4)
        ]
        color_attr.data.foreach_set("color", flat_colors)

    bl_mesh.update()

    # 8. Create Object & link to collection
    bl_obj = bpy.data.objects.new(name=obj_name, object_data=bl_mesh)
    if collection is not None:
        collection.objects.link(bl_obj)

    return bl_obj


def load_model(context, model_data) -> tuple[bpy.types.Collection, list[bpy.types.Object]]:
    """
    Loads a complete `Model` dataclass:
    1. Builds all Materials (and their MaterialInstances + packed Textures) mapped by slot name.
    2. Creates a Collection named `model_data.name`.
    3. Loads all LOD Meshes into that Collection, hiding LOD1+ in viewport and render.
    """
    material_lookup = {}

    # 1. Build Materials and map directly by slot name
    for slot_name, mat_entry in (model_data.materials or {}).items():
        if mat_entry is None:
            continue

        if isinstance(mat_entry, MaterialInstance):
            bl_mat = load_material(None, instance_data=mat_entry)
        else:
            inst = mat_entry.instances[0] if mat_entry.instances else None
            bl_mat = load_material(mat_entry, instance_data=inst)

        material_lookup[slot_name] = bl_mat

    # 2. Create Model Collection
    model_col = bpy.data.collections.new(name=model_data.name)
    context.scene.collection.children.link(model_col)

    # 3. Load all LODs (keep LOD0 visible, hide LOD1+ in viewport and render)
    lod_objects = []
    for lod_idx, lod_mesh in enumerate(model_data.lods or []):
        bl_obj = load_mesh(
            lod_mesh,
            f"{model_data.name}_LOD{lod_idx}",
            collection=model_col,
            material_lookup=material_lookup,
        )
        if lod_idx > 0:
            bl_obj.hide_viewport = True
            bl_obj.hide_render = True
        lod_objects.append(bl_obj)

    return model_col, lod_objects