import ctypes

# Engine/Source/Runtime/Core/Public/IO/IoHash.h

class FIoHash(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("hash", ctypes.c_uint8 * 20),
    ]
