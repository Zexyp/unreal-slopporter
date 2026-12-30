import struct
from enum import IntEnum
import ctypes
from pprint import pprint

from . import read_string

# Engine/Source/Runtime/Engine/Classes/Engine/MeshDescription.h

class EAttributeType(IntEnum):
    VECTOR4F = 0
    VECTOR3F = 1
    VECTOR2F = 2
    FLOAT = 3
    INT32 = 4
    BOOL = 5
    NAME = 6

class TAttributeArray(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("attribute_type", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("array_num", ctypes.c_int32),
        ("num_channels", ctypes.c_int32),
    ]

    channels: list

class TMeshElementContainer:
    elements: list
    attributes: dict[str, TAttributeArray]

class FMeshDescription(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("num_element_types", ctypes.c_int32),
    ]
    element_types: dict[str, list[TMeshElementContainer]]

def read_attribute_array(
    mv: memoryview, offset: int, attr_name: str
) -> tuple[TAttributeArray, int]:
    """Reads a single UE5.1+ attribute entry from FAttributesSetBase."""
    clean_name = attr_name.strip()

    attr_array = TAttributeArray.from_buffer_copy(mv, offset)
    offset += ctypes.sizeof(TAttributeArray)
    attr_array.channels = []

    elem_size = 0
    for _ in range(attr_array.num_channels):
        (is_bulk,) = struct.unpack_from("<i", mv, offset)
        offset += 4

        if attr_array.attribute_type == EAttributeType.NAME:
            # Skip elem_size (int32 = 1), then read array_num inline FStrings
            offset += 4
            names = []
            for _ in range(attr_array.array_num):
                val, offset = read_string(mv, offset)
                names.append(val)
            attr_array.channels.append(names)

        elif is_bulk != 0:
            elem_size, bulk_count = struct.unpack_from("<ii", mv, offset)
            offset += 8
            byte_len = elem_size * bulk_count
            attr_array.channels.append(mv[offset : offset + byte_len])
            offset += byte_len

        elif clean_name == "PerimeterVertexInstanceIDs":
            items = []
            for _ in range(attr_array.array_num):
                (cnt,) = struct.unpack_from("<i", mv, offset)
                offset += 4
                items.append(mv[offset : offset + cnt * 4].cast("i"))
                offset += cnt * 4
            attr_array.channels.append(items)

        else:
            raise NotImplementedError(
                f"Non-bulk attribute '{clean_name}' (type={attr_array.attribute_type}, array_num={attr_array.array_num}) at offset 0x{offset:X}"
            )

    # Trailing DefaultValue + 4-byte Flags after all channels
    if attr_array.attribute_type == EAttributeType.NAME:
        _, offset = read_string(mv, offset)
    elif clean_name == "PerimeterVertexInstanceIDs":
        (def_cnt,) = struct.unpack_from("<i", mv, offset)
        offset += 4 + (def_cnt * 4)
    else:
        offset += max(elem_size, 4)

    offset += 4  # Trailing uint32 flags

    return attr_array, offset

def read_mesh_element_container(
    mv: memoryview, offset: int
) -> tuple[TMeshElementContainer, int]:
    """Zero-copy parser for a single UE5.1+ FMeshElementContainer."""
    # 1. TSparseArray allocation flags (TBitArray: uint32 word-aligned)
    (num_bits,) = struct.unpack_from("<i", mv, offset)
    offset += 4
    num_words = (num_bits + 31) // 32
    words = struct.unpack_from(f"<{num_words}I", mv, offset) if num_words > 0 else ()
    offset += num_words * 4

    # 2. TSparseArray trailing metadata: FirstFreeIndex (int32), NumElements (int32)
    _first_free_index, _num_elements = struct.unpack_from("<ii", mv, offset)
    offset += 8

    container = TMeshElementContainer()
    container.elements = [
        bool((words[i // 32] >> (i % 32)) & 1) for i in range(num_bits)
    ]
    container.attributes = {}

    # 3. FAttributesSetBase map
    (num_attributes,) = struct.unpack_from("<i", mv, offset)
    offset += 4

    for _ in range(num_attributes):
        attr_name, offset = read_string(mv, offset)
        attr_array, offset = read_attribute_array(mv, offset, attr_name)
        container.attributes[attr_name.strip()] = attr_array

    return container, offset

def parse_mesh_description(mesh_bytes: bytes | bytearray | memoryview, offset: int = 0) -> tuple[FMeshDescription, int]:
    mv = mesh_bytes if isinstance(mesh_bytes, memoryview) else memoryview(mesh_bytes)
    
    mesh = FMeshDescription.from_buffer_copy(mv, offset)
    offset += ctypes.sizeof(FMeshDescription)
    mesh.element_types = {}

    for _ in range(mesh.num_element_types):
        element_type_name, offset = read_string(mv, offset)

        (num_channels,) = struct.unpack_from("<i", mv, offset)
        offset += 4

        containers = []
        for _ in range(num_channels):
            container, offset = read_mesh_element_container(mv, offset)
            containers.append(container)

        mesh.element_types[element_type_name] = containers

    return mesh, offset
