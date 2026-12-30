import struct
from typing import Sequence

from .. import read_name, read_string, read_per_platform_float
from . import skip_prop_header

def static_mesh_prop_source_models(uasset_bytes: bytes | memoryview, start: int, size: int, names: Sequence[str]) -> list[tuple[int, int]]:
    buf = memoryview(uasset_bytes)[start : start + size]
    if len(buf) < 4:
        raise ValueError(f"Truncated SourceModels payload: {len(buf)} bytes")

    (num_lods,) = struct.unpack_from("<i", buf, 0)
    if num_lods < 0:
        raise ValueError(f"Invalid NumLODs: {num_lods}")
    if num_lods == 0:
        return []

    pos = 4

    # skip the inner StructProperty FPropertyTag written after ElementCount
    _, next_pos = read_name(buf, pos, names)
    inner_type, next_pos = read_name(buf, next_pos, names)
    if inner_type == "StructProperty":
        pos = skip_prop_header(buf, next_pos + 8, inner_type, names)

    lods: list[tuple[int, int | None]] = []

    for lod_index in range(num_lods):
        entry = {
            "static_mesh_description_bulk_data": None,
            "screen_size": None,
            "source_import_filename": None
        }

        while pos + 8 <= len(buf):
            prop_name, pos = read_name(buf, pos, names)
            if prop_name == "None":
                break

            prop_type, pos = read_name(buf, pos, names)
            (prop_size,) = struct.unpack_from("<q", buf, pos)
            pos += 8

            val_start = skip_prop_header(buf, pos, prop_type, names)

            #print(f"  prop '{prop_name}'")

            if prop_name == "StaticMeshDescriptionBulkData" and prop_type == "ObjectProperty":
                (pkg_idx,) = struct.unpack_from("<i", buf, val_start)
                if pkg_idx > 0:
                    entry["static_mesh_description_bulk_data"] = pkg_idx - 1 # unreal index is 1 based, uasset_read is 0 based

            elif prop_name == "ScreenSize" and prop_type == "StructProperty":
                entry["screen_size"], _ = read_per_platform_float(buf, val_start)

            elif prop_name == "SourceImportFilename" and prop_type == "StrProperty":
                entry["source_import_filename"], _ = read_string(buf, val_start)

            pos = val_start + prop_size

        lods.append(entry)

    return lods