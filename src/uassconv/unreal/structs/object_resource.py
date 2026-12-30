import ctypes

# Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectResource.h

class FPackageIndex(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("index", ctypes.c_int32),
    ]