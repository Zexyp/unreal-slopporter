import ctypes

# Engine/Source/Runtime/Engine/Public/EngineUtils.h

class FStripDataFlags(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("global_strip_flags", ctypes.c_uint8),
        ("class_strip_flags", ctypes.c_uint8),
    ]