import ctypes

# Engine/Source/Runtime/Core/Public/Misc/Guid.h

class FGuid(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("a", ctypes.c_uint32),
        ("b", ctypes.c_uint32),
        ("c", ctypes.c_uint32),
        ("d", ctypes.c_uint32),
    ]