import ctypes

from .. import FStripDataFlags, FEditorBulkData

# Engine/Source/Runtime/Engine/Classes/Engine/Texture.h

class UTexture2D(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("texture_strip_flags", FStripDataFlags),
        ("bulk_data", FEditorBulkData),
        ("platform_strip_flags", FStripDataFlags),
    ]
