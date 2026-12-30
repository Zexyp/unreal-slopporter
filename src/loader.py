import bpy

def load_model_lods(context, model_name: str, lods: list):
    model_col = bpy.data.collections.new(name=model_name)
    context.scene.collection.children.link(model_col)

    created_objects = []

    for lod_idx, lod_mesh in enumerate(lods):
        lod_obj_name = f"{model_name}_LOD{lod_idx}"
        els = lod_mesh.elements

        vertices = els["Vertices"][0]
        instances = els["VertexInstances"][0]
        triangles = els["Triangles"][0]

        # Cast raw byte memoryviews to typed float/int views
        positions = vertices.attributes["Position"][0].cast("f")
        inst_vertex_ids = instances.attributes["VertexIndex"][0].cast("i")
        tri_inst_ids = triangles.attributes["VertexInstanceIndex"][0].cast("i")

        # 1. Vertices (keep inactive sparse slots as (0,0,0) so vertex indices match directly)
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
        bl_mesh = bpy.data.meshes.new(name=lod_obj_name)
        bl_mesh.from_pydata(verts, [], faces)

        # 4. Material Slots & PolygonGroup Assignment
        poly_groups = els["PolygonGroups"][0].attributes["ImportedMaterialSlotName"][0]
        for mat_name in poly_groups:
            mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
            bl_mesh.materials.append(mat)

        tri_mat_indices = triangles.attributes["PolygonGroupIndex"][0].cast("i")
        active_mat_indices = [tri_mat_indices[t] for t in active_tris]
        bl_mesh.polygons.foreach_set("material_index", active_mat_indices)

        # 5. UV Maps (all TextureCoordinate channels)
        for uv_idx, uv_raw in enumerate(instances.attributes["TextureCoordinate"]):
            inst_uvs = uv_raw.cast("f")
            uv_layer = bl_mesh.uv_layers.new(name=f"UVMap_{uv_idx}")
            flat_uvs = [
                coord
                for vi_id in loop_vi_indices
                for coord in (inst_uvs[vi_id * 2], 1.0 - inst_uvs[vi_id * 2 + 1])
            ]
            uv_layer.data.foreach_set("uv", flat_uvs)

        # 6. Custom Split Normals (per-loop from VertexInstances -> Normal)
        if "Normal" in instances.attributes:
            inst_normals = instances.attributes["Normal"][0].cast("f")
            loop_normals = [
                (inst_normals[vi_id * 3], -inst_normals[vi_id * 3 + 1], inst_normals[vi_id * 3 + 2])
                for vi_id in loop_vi_indices
            ]
            bl_mesh.normals_split_custom_set(loop_normals)

        # 7. Vertex Colors (per-loop from VertexInstances -> Color)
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

        # 8. Link Object to Collection
        bl_obj = bpy.data.objects.new(name=lod_obj_name, object_data=bl_mesh)
        model_col.objects.link(bl_obj)
        created_objects.append(bl_obj)

    return model_col, created_objects
