import os
import sys
import json
import struct
from pprint import pprint
from typing import Callable, TextIO

import oozextract_py

from .unreal.structs import *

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
    method: ECompressedBufferMethod,
    total_raw_size: int,
    blocks: list[tuple[int, int, int]]
) -> bytearray:
    src_mv = source_bytes if isinstance(source_bytes, memoryview) else memoryview(source_bytes)

    assembled_comp = assemble_blocks(source_bytes, blocks)

    if method == ECompressedBufferMethod.NONE or len(assembled_comp) == total_raw_size:
        return assembled_comp

    if method == ECompressedBufferMethod.OODLE:
        decompressed = oozextract_py.decompress(bytes(assembled_comp), total_raw_size)
        return bytearray(decompressed)

    if method == ECompressedBufferMethod.LZ4:
        raise NotImplementedError("LZ4 decompression is not implemented")

    raise ValueError(f"Unsupported ECompressedBufferMethod: {method}")

def dump_compressed_assets(raw_assets):
    la_img_num = 0
    la_obj_num = 0

    for m in raw_assets["meshes"]:
        print("decompressing mesh")
        cbuf_header, cbuf_data_blocks = m.extra
        decompressed = decompress_compressed_buffer(uasset_bytes, cbuf_header.method, cbuf_header.total_raw_size, cbuf_data_blocks)
        mesh, end_offset = parse_mesh_description(decompressed)
        verify_mesh_description(mesh)
        try:
            export_mesh_description_to_obj(mesh, f"bordel/meshes/{la_obj_num}.obj")
        except Exception as e:
            print(e)
        la_obj_num += 1
    
    for t in raw_assets["textures"]:
        print("decompressing texture")
        cbuf_header, cbuf_data_blocks = t.extra
        decompressed = decompress_compressed_buffer(uasset_bytes, cbuf_header.method, cbuf_header.total_raw_size, cbuf_data_blocks)
        try:
            with open(f"bordel/textures/{la_img_num}.bin", "wb") as fuck:
                fuck.write(decompressed)
        except Exception as e:
            print(e)
        la_img_num += 1
    
def export_mesh_description_to_obj(mesh: FMeshDescription, obj_path: str) -> None:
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