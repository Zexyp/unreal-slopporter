import ctypes
import pprint
from collections.abc import Sequence
import codecs

"""start slop"""
class CtypesPrettyPrinter(pprint.PrettyPrinter):
    def _format(self, object, stream, indent, allowance, context, level):
        if isinstance(object, (ctypes.Structure, ctypes.Union)):
            self._pprint_ctypes_struct(object, stream, indent, allowance, context, level)
        elif isinstance(object, ctypes.Array):
            self._pprint_ctypes_array(object, stream, indent, allowance, context, level)
        else:
            super()._format(object, stream, indent, allowance, context, level)

    def _pprint_ctypes_struct(self, obj, stream, indent, allowance, context, level):
        cls_name = obj.__class__.__name__
        stream.write(f"{cls_name}(")
        
        fields = getattr(obj, "_fields_", [])
        if fields:
            indent += len(cls_name) + 1
            for i, field_info in enumerate(fields):
                field_name = field_info[0]
                val = getattr(obj, field_name)
                
                if i > 0:
                    stream.write(",\n" + " " * indent)
                
                stream.write(f"{field_name}=")
                self._format(
                    val,
                    stream,
                    indent + len(field_name) + 1,
                    allowance + 1,
                    context,
                    level + 1
                )
        stream.write(")")

    def _pprint_ctypes_array(self, obj, stream, indent, allowance, context, level):
        if obj._type_ is ctypes.c_char:
            stream.write(repr(obj.value))
            return
        elif obj._type_ is ctypes.c_ubyte:
            stream.write(repr(bytes(obj).hex()))
            return
        self._pprint_list(list(obj), stream, indent, allowance, context, level)
"""end slop"""

CtypesPrettyPrinter._dispatch[ctypes.Structure.__repr__] = CtypesPrettyPrinter._pprint_ctypes_struct
CtypesPrettyPrinter._dispatch[ctypes.Union.__repr__] = CtypesPrettyPrinter._pprint_ctypes_struct
CtypesPrettyPrinter._dispatch[ctypes.Array.__repr__] = CtypesPrettyPrinter._pprint_ctypes_array
def cpprint(obj, **kwargs):
    CtypesPrettyPrinter(**kwargs).pprint(obj)



def read_string(mv: bytes | memoryview, offset: int) -> tuple[str, int]:
    (length,) = struct.unpack_from("<i", mv, offset)
    offset += 4

    if length == 0:
        return "", offset

    if length > 0: # utf 8
        end = offset + length
        text, _ = codecs.utf_8_decode(mv[offset : end - 1], "replace", True)
        return text, end

    # utf 16
    byte_len = (-length) * 2
    end = offset + byte_len
    text, _ = codecs.utf_16_le_decode(mv[offset : end - 2], "replace", True)
    return text, end


def read_name(buf: bytes | memoryview, offset: int, names: Sequence[str] | None = None) -> tuple[str | None, int]:
    if names is None:
        return None, offset + 8

    name_idx, number = struct.unpack_from("<ii", buf, offset)
    offset += 8

    base = names[name_idx]
    return (f"{base}_{number - 1}" if number > 0 else base), offset

def read_per_platform_float(buf: bytes | memoryview, offset: int) -> tuple[float, int]:
    """reads FPerPlatformFloat"""
    b_cooked = bool(buf[offset])
    pos = offset + 1

    if b_cooked:
        (val,) = struct.unpack_from("<f", buf, pos)
        return val, pos + 4

    (default_val, num_entries) = struct.unpack_from("<fi", buf, pos)
    pos += 8

    for _ in range(num_entries):
        _, pos = read_name(buf, pos)
        pos += 4

    return default_val, pos

def read_name_map(uasset_bytes: bytes | memoryview) -> list[str]:
    buf = memoryview(uasset_bytes)
    magic, legacy_ver = struct.unpack_from("<Ii", buf, 0)
    if magic != 0x9E2A83C1:
        raise ValueError(f"Unexpected .uasset magic: {hex(magic)}")

    # skip fixed prefix: Tag(4) + LegacyFileVersion(4) + LegacyUE3Version(4) + FileVersionUE4(4)
    pos = 16

    # UE5 adds FileVersionUE5 (4 bytes) when LegacyFileVersion <= -8
    if legacy_ver <= -8:
        pos += 4

    # skip FileVersionLicenseeUE (4 bytes)
    pos += 4

    # step over variable-length CustomVersionContainer (int32 Count + Count * 20 bytes [16B Guid + 4B Version])
    if legacy_ver <= -2:
        (custom_ver_count,) = struct.unpack_from("<i", buf, pos)
        pos += 4 + (custom_ver_count * 20)

    # skip TotalHeaderSize (4 bytes) + FolderName (FString) + PackageFlags (4 bytes)
    pos += 4
    _, pos = read_string(buf, pos)
    pos += 4

    # now aligned at NameCount (int32) and NameOffset (int32)
    name_count, name_offset = struct.unpack_from("<ii", buf, pos)

    # preallocate
    names: list[str] = [""] * name_count
    cur = name_offset
    hash_skip = 4 if legacy_ver <= -7 else 0
    for i in range(name_count):
        name, cur = read_string(buf, cur)
        names[i] = name
        cur += hash_skip

    return names

from .guid              import *
from .io_hash           import *
from .custom_version    import *
from .engine_utils      import *
from .package_trailer   import *
from .editor_bulk_data  import *
from .compressed_buffer import *
from .mesh_description  import *
from .object_resource   import *

from .uobject import *
from .property import *