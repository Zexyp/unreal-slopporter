import ctypes

from . import FGuid

# Engine/Source/Runtime/Core/Public/Serialization/CustomVersion.h

class FCustomVersion(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("key", FGuid),
        ("version", ctypes.c_int32),
    ]

class FCustomVersionContainer(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("format", ctypes.c_int32),
        ("num_versions", ctypes.c_int32),
    ]

    versions: list[FCustomVersion]

def parse_custom_version_container(buffer: bytes | bytearray | memoryview, offset: int = 0) -> tuple[FCustomVersionContainer, int]:

    container = FCustomVersionContainer.from_buffer_copy(buffer, offset)
    if container.format != -3:
        raise ValueError(
            f"Expected Optimized FCustomVersionContainer format (-3), got {container.format}"
        )

    cursor = offset + ctypes.sizeof(FCustomVersionContainer)
    versions_array_type = FCustomVersion * container.num_versions
    versions_array = versions_array_type.from_buffer_copy(buffer, cursor)
    cursor += ctypes.sizeof(versions_array_type)

    container.versions = list(versions_array)
    return container, cursor