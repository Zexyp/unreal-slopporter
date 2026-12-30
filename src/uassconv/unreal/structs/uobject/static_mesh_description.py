import ctypes

from .. import FStripDataFlags, FEditorBulkData, FGuid

# Engine/Source/Runtime/Engine/Classes/Engine/StaticMeshSourceData.h
# Engine/Source/Runtime/MeshDescription/Public/StaticMeshDescription.h

# UObject wrapper for FMeshDescriptionBulkData
class UStaticMeshDescriptionBulkData(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("bulk_data", FEditorBulkData),
    ]
