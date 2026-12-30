import ctypes
from enum import IntFlag

from . import FIoHash, FGuid

# Engine/Source/Runtime/CoreUObject/Public/Serialization/EditorBulkData.h

class FEditorBulkData(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("flags", ctypes.c_uint32),
        ("bulk_data_id", FGuid),
        ("payload_content_id", FIoHash),
        ("payload_size", ctypes.c_int64),
    ]

class EEditorBulkDataFlags(IntFlag):
    NONE = 0
    IS_COOKED = 1 << 0
    HAS_PAYLOAD_INLINE = 1 << 1
    IS_REFERENCING_OLD_BULK_DATA = 1 << 2
    IS_REFERENCING_BY_PACKAGE_PATH = 1 << 3
    IS_STORED_IN_PACKAGE_TRAILER = 1 << 4
    IS_DATA_VIRTUALIZED = 1 << 5
    HAS_CUSTOM_RELOAD_METHOD = 1 << 6
    IS_MEMORY_ONLY = 1 << 7
