import ctypes
import struct
from enum import IntEnum

# Engine/Source/Runtime/Core/Public/Compression/CompressedBuffer.h

EXPECTED_MAGIC = 0xb7756362

class ECompressedBufferMethod(IntEnum):
    NONE = 0
    OODLE = 3
    LZ4 = 4

class ECompressedBufferCompressor(IntEnum):
    NOT_SET = 0
    SELKIE = 1
    MERMAID = 2
    KRAKEN = 3
    LEVIATHAN = 4

class ECompressedBufferCompressionLevel(IntEnum):
    NONE = 0
    FASTEST = 1
    FASTER = 2
    NORMAL = 3
    BETTER = 4
    BEST = 5

class FCompressedBuffer:
    class FHeader(ctypes.BigEndianStructure):
        _pack_ = 1
        _fields_ = [
            ("magic", ctypes.c_uint32),
            ("crc32", ctypes.c_uint32),
            ("method", ctypes.c_uint8),
            ("compression_level", ctypes.c_uint8),
            ("block_size_exponent", ctypes.c_uint8),
            ("reserved", ctypes.c_uint8),
            ("block_count", ctypes.c_uint32),
            ("total_raw_size", ctypes.c_uint64),
            ("total_compressed_size", ctypes.c_uint64),
            ("raw_hash", ctypes.c_ubyte * 32),
        ]

        compressed_block_sizes: list[int]

def parse_compressed_buffer(buffer: bytes, offset = 0) -> tuple[FCompressedBuffer.FHeader, tuple[int, int, int]]:
    header_size = ctypes.sizeof(FCompressedBuffer.FHeader)
    if len(buffer) - offset < header_size:
        raise ValueError(f"Buffer too small at offset {offset} for 64B CompressedBufferHeader")

    header = FCompressedBuffer.FHeader.from_buffer_copy(buffer, offset)
    if header.magic != EXPECTED_MAGIC:
        raise ValueError(f"Invalid FCompressedBuffer magic: {hex(header.magic)}")

    if header.method == ECompressedBufferMethod.NONE:
        return header, [(offset + header_size, header.total_raw_size, header.total_raw_size)]

    # FCompressedBuffer is big endian
    table_offset = offset + header_size
    table_size = header.block_count * 4

    if len(buffer) - table_offset < table_size:
        raise ValueError("Buffer too small for FCompressedBuffer block size table")

    header.compressed_block_sizes = list(struct.unpack_from(f">{header.block_count}I", buffer, table_offset))
    cursor = table_offset + table_size
    max_block_size = 1 << header.block_size_exponent
    remaining_raw = header.total_raw_size

    blocks: list[tuple[int, int, int]] = []
    for comp_size in header.compressed_block_sizes:
        raw_size = min(max_block_size, remaining_raw)
        blocks.append((cursor, comp_size, raw_size))
        cursor += comp_size
        remaining_raw -= raw_size

    return header, blocks