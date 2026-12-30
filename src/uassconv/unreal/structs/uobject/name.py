import ctypes

# Engine/Source/Runtime/Core/Public/UObject/NameTypes.h

class FName(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("index", ctypes.c_int32),
        ("number", ctypes.c_int32),
    ]
