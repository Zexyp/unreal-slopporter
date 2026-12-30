from typing import Sequence

from .. import read_name

def skip_prop_header(
    buf: bytes | memoryview,
    pos: int,
    prop_type: str,
    names: Sequence[str],
) -> int:
    """
    Advances `pos` past type-specific FPropertyTag header fields, bHasPropertyGuid,
    and the `prop_size` payload bytes, returning the offset of the next property.
    """
    if prop_type == "StructProperty":
        _, pos = read_name(buf, pos, names)
        pos += 16  # StructGuid
    elif prop_type in ("ArrayProperty", "SetProperty"):
        _, pos = read_name(buf, pos, names)
    elif prop_type in ("ByteProperty", "EnumProperty"):
        _, pos = read_name(buf, pos, names)
    elif prop_type == "MapProperty":
        _, pos = read_name(buf, pos, names)
        _, pos = read_name(buf, pos, names)
    elif prop_type == "BoolProperty":
        pos += 1

    has_guid = buf[pos]
    pos += 1 + (16 if has_guid else 0)

    return pos

from .static_mesh import *
