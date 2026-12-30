import ctypes

from . import FIoHash

# Engine/Source/Runtime/CoreUObject/Public/UObject/PackageTrailer.h

HEADER_TAG = 0xD1C43B2E80A5F697
FOOTER_TAG = 0x29BFCA045138DE76
PACKAGE_FILE_TAG = 0x9E2A83C1

class FLookupTableEntry(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("identifier", FIoHash),
        ("offset_in_file", ctypes.c_int64),
        ("compressed_size", ctypes.c_uint64),
        ("raw_size", ctypes.c_uint64),
        # ("flags", ctypes.c_uint32), newer EPayloadFlags
        # ("access_mode", ctypes.c_uint8),
    ]

class FPackageTrailer:
    class FHeader(ctypes.LittleEndianStructure):
        _pack_ = 1
        _fields_ = [
            ("tag", ctypes.c_uint64),
            ("version", ctypes.c_uint32),
            ("header_length", ctypes.c_uint32),
            ("payloads_data_length", ctypes.c_uint64),
            ("num_payloads", ctypes.c_int32),
        ]

        lookup_table_array: list[FLookupTableEntry]

    class FFooter(ctypes.LittleEndianStructure):
        _pack_ = 1
        _fields_ = [
            ("tag", ctypes.c_uint64),
            ("trailer_length", ctypes.c_uint64),
            ("package_tag", ctypes.c_uint32),
        ]

def parse_package_trailer(uasset_bytes: bytes) -> tuple[FPackageTrailer.FHeader, int, FPackageTrailer.FFooter]:
    """
    Parses the FPackageTrailer at the end of a UE5 .uasset files
    """
    
    # https://github.com/UnrealEngine/UnrealEngine/blob/release/Engine/Source/Runtime/CoreUObject/Public/UObject/PackageTrailer.h
    
    file_len = len(uasset_bytes)
    if file_len < 20:
        raise ValueError("File too small to contain an FPackageTrailer")

    footer = FPackageTrailer.FFooter.from_buffer_copy(uasset_bytes, file_len - 20)
    if footer.tag != FOOTER_TAG or footer.package_tag != PACKAGE_FILE_TAG:
        raise ValueError(f"Invalid FPackageTrailer footer tags: {hex(footer.tag)}, {hex(footer.package_tag)}")

    trailer_start = file_len - footer.trailer_length
    if trailer_start < 0 or trailer_start >= file_len:
        raise ValueError(f"Invalid FPackageTrailer start offset: {trailer_start}")

    header = FPackageTrailer.FHeader.from_buffer_copy(uasset_bytes, trailer_start)
    if header.tag != HEADER_TAG:
        raise ValueError(f"Invalid FPackageTrailer header tag: {hex(header.tag)}")
    
    if header.num_payloads <= 0:
        raise ValueError("FPackageTrailer contains no payloads")

    table_start = trailer_start + 28
    payloads_data_start = trailer_start + header.header_length
    entry_stride = (header.header_length - 28) // header.num_payloads # handles both 49B and 53B entries across UE 5.0–5.6

    header.lookup_table_array = []
    for i in range(header.num_payloads):
        entry_offset = table_start + (i * entry_stride)

        entry = FLookupTableEntry.from_buffer_copy(uasset_bytes, entry_offset)
        header.lookup_table_array.append(entry)

    return (header, payloads_data_start, footer)