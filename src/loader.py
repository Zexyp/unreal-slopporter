import bpy
import logging

log = logging.getLogger(__name__)

def load_model_lods(context, model_name: str, lods: list):
    model_col = bpy.data.collections.new(name=model_name)
    context.scene.collection.children.link(model_col)

    created_objects = []

    for lod_idx, lod_mesh in enumerate(lods):
        lod_obj_name = f"{model_name}_LOD{lod_idx}"

        # Direct attribute/dict access — will raise AttributeError/KeyError immediately if wrong
        vert_containers = lod_mesh.elements["Vertex"]
        raw_positions = vert_containers[0].attributes["Position"][0]

        if isinstance(raw_positions[0], (int, float)):
            verts = [
                (raw_positions[i] * 0.01, -raw_positions[i + 1] * 0.01, raw_positions[i + 2] * 0.01)
                for i in range(0, len(raw_positions), 3)
            ]
        else:
            verts = [(p[0] * 0.01, -p[1] * 0.01, p[2] * 0.01) for p in raw_positions]

        vi_to_vert = lod_mesh.elements["VertexInstance"][0].elements
        poly_containers = lod_mesh.elements["Polygon"]

        faces = []
        for poly_container in poly_containers:
            for poly_vis in poly_container.elements:
                face_verts = [vi_to_vert[vi_id] for vi_id in poly_vis]
                faces.append(face_verts[::-1])

        bl_mesh = bpy.data.meshes.new(name=lod_obj_name)
        bl_mesh.from_pydata(verts, [], faces)
        bl_mesh.update()

        bl_obj = bpy.data.objects.new(name=lod_obj_name, object_data=bl_mesh)
        model_col.objects.link(bl_obj)
        created_objects.append(bl_obj)

    return model_col, created_objects