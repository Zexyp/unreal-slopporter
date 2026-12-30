import os
import sys
import json
import struct
from pprint import pprint
from typing import Callable, TextIO

# #9448FF
import uasset_read
from uasset_read.models.byte_ranges import ByteScope
from uasset_read.models.properties import PropertyBag

import oozextract_py

from .unreal.structs import *
from .verify import *
from .common import *

def log_error(message: str) -> None:
    print(f"\033[31m[err]: {message}\033[0m", file=sys.stderr)

def log_warning(message: str) -> None:
    print(f"\033[33m[wrn]: {message}\033[0m", file=sys.stderr)

def assemble_blocks(
    source: memoryview,
    blocks: list[tuple[int, int, int]]
) -> bytearray:
    total_comp_size = sum(comp_size for _, comp_size, _ in blocks)
    assembled = bytearray(total_comp_size)
    output = memoryview(assembled)

    cursor = 0
    for file_offset, comp_size, _ in blocks:
        output[cursor : cursor + comp_size] = source[file_offset : file_offset + comp_size]
        cursor += comp_size

    return assembled

def decompress_compressed_buffer(
    source_bytes: bytes | bytearray | memoryview,
    header: FCompressedBuffer.FHeader,
    blocks: list[tuple[int, int, int]]
) -> bytearray:
    src_mv = source_bytes if isinstance(source_bytes, memoryview) else memoryview(source_bytes)

    assembled_comp = assemble_blocks(source_bytes, blocks)

    if header.method == ECompressedBufferMethod.NONE or len(assembled_comp) == header.total_raw_size:
        return assembled_comp

    if header.method == ECompressedBufferMethod.OODLE:
        decompressed = oozextract_py.decompress(bytes(assembled_comp), header.total_raw_size)
        return bytearray(decompressed)

    if header.method == ECompressedBufferMethod.LZ4:
        raise NotImplementedError("LZ4 decompression is not implemented")

    raise ValueError(f"Unsupported ECompressedBufferMethod: {header.method}")

def get_prop_byte_range(scope: ByteScope, properties: PropertyBag, prop_name: str) -> tuple[int, int]:
    prop_names = [
        name for name, _ in properties.items()
        if not name.endswith("__skipped")
    ]
    if prop_name not in prop_names:
        raise KeyError(f"Property '{prop_name}' not found in serialized properties: {prop_names}")

    prop_idx = prop_names.index(prop_name)
    value_regions = [
        r for r in scope.leaves
        if r.feature == "property_value"
    ]

    region = value_regions[prop_idx]
    return region.start, region.size

la_img_num = 0
la_obj_num = 0
def uasset_spaghetti(uasset_path):
    global la_img_num, la_obj_num

    document = uasset_read.parse_package_document(uasset_path)
    print("\n### spaghetti ###")
    print(f"working on: {document.package.name}")
    print(f"{f"engine_version":<32}: {document.package.engine_version}\n{f"compatible_engine_version":<32}: {document.package.compatible_engine_version}")
    
    try:
        trailer_header, trailer_payload_start, trailer_footer = parse_package_trailer(uasset_bytes)
    except Exception as e:
        trailer_header, trailer_payload_start, trailer_footer = (None, None, None)
        log_warning(f"trailer: {type(e).__name__}: {e}")
    
    for diag in document.diagnostics:
        if diag.severity == "warning":
            log_warning(f"[{diag.code}] {diag.message}")
        else:
            log_error(f"[{diag.code}] {diag.message}")

    with open(uasset_path, "rb") as f:
        uasset_bytes = f.read()

    print("\n### dependencies ###")
    for d in document.dependencies:
        print(f"import: {d.index:>3} | {f"{d.class_name}":<32} | {d.object_name} ({d.package_name})")

    print("\n### exports ###")
    for o in document.objects:
        print(f"export: {o.table_index:>3} | {f"{o.class_name}":<32} | {o.name}")

    assets = {
        "textures": [],
        "meshes": [],
        "materials": [],
        "material_instances": [],
        "material_nodes": [],
        "models": [],
    }

    # collect definitions
    for obj in document.objects:
        assert obj.class_name == "Texture2D" or not obj.class_name.startswith("Texture")
        #assert obj.class_name == "SkeletalMesh"

        scopes = document.byte_accounting.scopes[obj.id]

        if obj.class_name.startswith("MaterialExpression"):
            expression = parse_material_expression(obj, uasset_bytes, document)

            result = UAssetInfo(uasset_path, document.package, obj.table_index)
            result.extra_data = expression
            assets["material_nodes"].append(result)

        elif obj.class_name == "Material":
            result = UAssetInfo(uasset_path, document.package, obj.table_index)
            result.source_object = obj
            assets["materials"].append(result)

        elif obj.class_name == "MaterialInstanceConstant":
            result = UAssetInfo(uasset_path, document.package, obj.table_index)
            result.source_object = obj
            assets["material_instances"].append(result)
            
        elif obj.class_name == "StaticMesh": # clusterfuck
            names = read_name_map(uasset_bytes)

            source_models_start, source_models_size = get_prop_byte_range(scopes, obj.properties, "SourceModels")
            lods = static_mesh_prop_source_models(uasset_bytes, source_models_start, source_models_size, names)

            result = UAssetInfo(uasset_path, document.package, obj.table_index)
            result.source_object = obj
            result.extra_data = lods
            assets["models"].append(result)
            
        elif obj.class_name == "StaticMeshDescriptionBulkData" and trailer_header != None:
            unconsumed = next(r for r in scopes.leaves if r.status == "opaque")
            tail_start = unconsumed.start

            mesh_description_bulk_data = UStaticMeshDescriptionBulkData.from_buffer_copy(uasset_bytes, tail_start)

            io_hash = mesh_description_bulk_data.bulk_data.payload_content_id
            buffer_entry = next(
                (r for r in trailer_header.lookup_table_array if bytes(r.identifier) == bytes(io_hash)),
                None
            )
            if buffer_entry is None:
                print(f"No suitable buffer entry")
                continue
            
            base = trailer_payload_start + buffer_entry.offset_in_file
            cbuf_header, cbuf_data_blocks = parse_compressed_buffer(uasset_bytes, base)

            cpprint(mesh_description_bulk_data)
            cpprint(cbuf_header)

            result = UAssetInfo(uasset_path, document.package, obj.table_index)
            result.source_object = obj
            result.extra_data = (cbuf_header, cbuf_data_blocks)
            assets["meshes"].append(result)

            """
            print("decompressing")
            decompressed = decompress_compressed_buffer(uasset_bytes, cbuf_header, cbuf_data_blocks)
            mesh, end_offset = parse_mesh_description(decompressed)
            verify_mesh_description(mesh)
            try:
                export_mesh_to_obj(mesh, f"bordel/meshes/{la_obj_num}.obj")
            except Exception as e:
                print(e)
            la_obj_num += 1
            """
            

        if obj.class_name == "Texture2D" and trailer_header != None:
            unconsumed = next(r for r in scopes.leaves if r.status == "opaque")
            tail_start = unconsumed.start

            texture_2d = UTexture2D.from_buffer_copy(uasset_bytes, tail_start)

            io_hash = texture_2d.bulk_data.payload_content_id
            buffer_entry = next(r for r in trailer_header.lookup_table_array if bytes(r.identifier) == bytes(io_hash))

            base = trailer_payload_start + buffer_entry.offset_in_file
            cbuf_header, cbuf_data_blocks = parse_compressed_buffer(uasset_bytes, base)

            cpprint(texture_2d)
            cpprint(cbuf_header)

            result = UAssetInfo(uasset_path, document.package, obj.table_index)
            result.source_object = obj
            result.extra_data = (cbuf_header, cbuf_data_blocks)
            assets["textures"].append(result)

            """
            print("decompressing")
            decompressed = decompress_compressed_buffer(uasset_bytes, cbuf_header, cbuf_data_blocks)
            try:
                with open(f"bordel/textures/{la_img_num}.bin", "wb") as fuck:
                    fuck.write(decompressed)
            except Exception as e:
                print(e)
            la_img_num += 1
            """

    return assets

def export_mesh_to_obj(mesh: FMeshDescription, obj_path: str) -> None:
    vertices = mesh.element_types["Vertices"][0]
    instances = mesh.element_types["VertexInstances"][0]
    triangles = mesh.element_types["Triangles"][0]

    positions = vertices.attributes["Position"].channels[0].cast("f")
    inst_vertex_ids = instances.attributes["VertexIndex"].channels[0].cast("i")
    inst_uvs = instances.attributes["TextureCoordinate"].channels[0].cast("f")
    inst_normals = instances.attributes["Normal"].channels[0].cast("f")
    tri_inst_ids = triangles.attributes["VertexInstanceIndex"].channels[0].cast("i")

    with open(obj_path, "w", encoding="utf-8") as f:
        # 1. Vertex Positions (write 0s for inactive sparse slots to preserve 1-based indexing)
        for i, active in enumerate(vertices.elements):
            if active:
                x, y, z = positions[i * 3 : i * 3 + 3]
                f.write(f"v {x} {-y} {z}\n")
            else:
                f.write("v 0.0 0.0 0.0\n")

        # 2. Per-Instance UVs
        for i, active in enumerate(instances.elements):
            if active:
                u, v = inst_uvs[i * 2 : i * 2 + 2]
                f.write(f"vt {u} {1.0 - v}\n")
            else:
                f.write("vt 0.0 0.0\n")

        # 3. Per-Instance Normals
        for i, active in enumerate(instances.elements):
            if active:
                nx, ny, nz = inst_normals[i * 3 : i * 3 + 3]
                f.write(f"vn {nx} {-ny} {nz}\n")
            else:
                f.write("vn 0.0 0.0 1.0\n")

        # 4. Triangles - Keep i0, i1, i2 order! Flipping Y already converts CW to CCW.
        for t, active in enumerate(triangles.elements):
            if not active:
                continue
            i0, i1, i2 = tri_inst_ids[t * 3 : t * 3 + 3]
            v0, v1, v2 = inst_vertex_ids[i0], inst_vertex_ids[i1], inst_vertex_ids[i2]
            f.write(
                f"f {v0 + 1}/{i0 + 1}/{i0 + 1} "
                f"{v1 + 1}/{i1 + 1}/{i1 + 1} "
                f"{v2 + 1}/{i2 + 1}/{i2 + 1}\n"
            )

def directory_assets(directory, current_file_callback: Callable[[str], None] = None):
    source = directory
    assets = {}
    # sometimes package and name are unusable
    for root, dirs, files in os.walk(source):
        for f in files:
            if not f.endswith(".uasset"):
                continue

            if current_file_callback:
                current_file_callback(f)

            new = uasset_spaghetti(os.path.join(root, f))
            
            for k, v in new.items():
                assets.setdefault(k, []).extend(v)

    print("\nend")

    return assets

def assemble_assets(assets, verify: bool = False):
    result = {
        "meshes": [],
        "textures": [],
        "material_instances": [],
        "material_nodes": [],
        "material_links": [],
        "materials": [],
        "models": [],
    }
    
    for mesh_asset in assets["meshes"]:
        cbuf_header, cbuf_data_blocks = mesh_asset.extra_data

        with open(mesh_asset.uasset_path, "rb") as f:
            uasset_bytes = f.read()
        verify_compressed_buffer(cbuf_header, cbuf_data_blocks)
        decompressed = decompress_compressed_buffer(uasset_bytes, cbuf_header, cbuf_data_blocks)
        mesh, _ = parse_mesh_description(decompressed)
        verify_mesh_description(mesh_asset.source_object, mesh)

    for tex_asset in assets["textures"]:
        cbuf_header, cbuf_data_blocks = tex_asset.extra_data
        
        with open(tex_asset.uasset_path, "rb") as f:
            uasset_bytes = f.read()
        verify_compressed_buffer(cbuf_header, cbuf_data_blocks)
        decompressed = decompress_compressed_buffer(uasset_bytes, cbuf_header, cbuf_data_blocks)
        verify_texture(tex_asset.source_object, decompressed)

    for model in assets["models"]:
        
        verify_static_mesh(model.source_object, model.extra_data)

    assets_by_path: dict[str, dict[int, MaterialExpression]] = {}
    for node_wrapper in assets["material_nodes"]:
        expr = node_wrapper.extra_data
        assets_by_path.setdefault(expr.package_path, {})[expr.export_index] = expr

    links = link_all_materials(assets_by_path)

    parent_by_name = {
        inst.source_object.name: inst.source_object.properties["Parent"]["value"]["object_name"]
        for inst in assets["material_instances"]
    }

    def find_root_material(inst_name: str) -> str:
        visited: set[str] = set()
        curr = inst_name
        while curr in parent_by_name and curr not in visited:
            visited.add(curr)
            curr = parent_by_name[curr]
        return curr

    instances_by_root: dict[str, list] = defaultdict(list)
    for mat_inst in assets["material_instances"]:
        root_name = find_root_material(mat_inst.source_object.name)
        instances_by_root[root_name].append(mat_inst.source_object)

    for mat in assets["materials"]:
        mat_obj = mat.source_object
        verify_material(mat_obj)

        editor_only_ref = mat_obj.properties.get("EditorOnlyData")
        if editor_only_ref is None:
            continue

        root = assets_by_path[mat.package.name][editor_only_ref["value"]]
        for inst_obj in instances_by_root[mat_obj.name]:
            verify_material_instance_constant(inst_obj)

        verify_material_tree(root, links)
    