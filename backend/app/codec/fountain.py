from __future__ import annotations

import hashlib
import math
import os
import random
import struct
import uuid
import zlib
from dataclasses import dataclass
from math import gcd
from typing import Callable

MAGIC = b"CCF1"
# magic, flags, stream UUID, droplet id, file size, block size, K,
# filename length, MIME length, SHA-256
HEADER = struct.Struct(">4sB16sQQHQHH32s")
CRC = struct.Struct(">I")
MAX_FILENAME_BYTES = 80
MAX_MIME_BYTES = 48


@dataclass(frozen=True)
class FountainMetadata:
    stream_id: uuid.UUID
    filename: str
    mime_type: str
    file_size: int
    sha256: bytes
    block_size: int
    source_blocks: int
    flags: int = 0


@dataclass(frozen=True)
class Droplet:
    metadata: FountainMetadata
    droplet_id: int
    indices: tuple[int, ...]
    data: bytes


def safe_metadata_text(value: str, limit: int, fallback: str) -> tuple[str, bytes]:
    """Sanitize a filename and truncate it on a UTF-8 boundary."""
    cleaned = os.path.basename(value.strip()) or fallback
    raw = cleaned.encode("utf-8", errors="replace")
    while len(raw) > limit:
        cleaned = cleaned[:-1]
        raw = cleaned.encode("utf-8", errors="replace")
    return cleaned, raw


def safe_field_text(value: str, limit: int, fallback: str) -> tuple[str, bytes]:
    """Truncate non-path metadata (for example, a MIME type)."""
    cleaned = value.strip() or fallback
    raw = cleaned.encode("utf-8", errors="replace")
    while len(raw) > limit:
        cleaned = cleaned[:-1]
        raw = cleaned.encode("utf-8", errors="replace")
    return cleaned, raw


def packet_overhead(filename: str, mime_type: str) -> int:
    _, name = safe_metadata_text(filename, MAX_FILENAME_BYTES, "payload.bin")
    _, mime = safe_field_text(mime_type, MAX_MIME_BYTES, "application/octet-stream")
    return HEADER.size + len(name) + len(mime) + CRC.size


def affine_permutation(k: int, epoch: int, stream_id: uuid.UUID) -> tuple[int, int]:
    if k <= 1:
        return 1, 0
    digest = hashlib.blake2b(stream_id.bytes + epoch.to_bytes(8, "big"), digest_size=16).digest()
    a = int.from_bytes(digest[:8], "big") % k
    a = a or 1
    while gcd(a, k) != 1:
        a = (a + 1) % k or 1
    b = int.from_bytes(digest[8:], "big") % k
    return a, b


def droplet_indices(k: int, droplet_id: int, stream_id: uuid.UUID) -> tuple[int, ...]:
    """Return deterministic systematic-LT neighbors for an infinite stream.

    Each epoch contains a complete, affine-permuted systematic pass followed by
    25% repair droplets.  A receiver can therefore begin at any point and is
    guaranteed to encounter every source block, while LT repair equations let
    it recover dropped frames before waiting for the next complete pass.
    """
    if k <= 0:
        raise ValueError("source block count must be positive")
    repair_count = max(1, math.ceil(k * 0.25))
    cycle = k + repair_count
    epoch, position = divmod(droplet_id, cycle)
    if position < k:
        a, b = affine_permutation(k, epoch, stream_id)
        return ((a * position + b) % k,)

    seed = hashlib.blake2b(
        stream_id.bytes + droplet_id.to_bytes(8, "big"), digest_size=16
    ).digest()
    rng = random.Random(int.from_bytes(seed, "big"))
    u = rng.random()
    # A practical capped robust distribution for repair packets. Systematic
    # packets provide the degree-1 mass, so repairs emphasize degrees 2-8.
    if u < 0.43:
        degree = 2
    elif u < 0.68:
        degree = 3
    elif u < 0.81:
        degree = 4
    elif u < 0.89:
        degree = 5
    elif u < 0.95:
        degree = 8
    elif u < 0.98:
        degree = 12
    elif u < 0.995:
        degree = 20
    else:
        degree = 32
    degree = min(k, degree)
    return tuple(sorted(rng.sample(range(k), degree)))


def xor_chunks(chunks: list[bytes], block_size: int) -> bytes:
    result = bytearray(block_size)
    for chunk in chunks:
        for i, value in enumerate(chunk):
            result[i] ^= value
    return bytes(result)


def make_droplet(
    metadata: FountainMetadata,
    droplet_id: int,
    read_block: Callable[[int], bytes],
) -> Droplet:
    indices = droplet_indices(metadata.source_blocks, droplet_id, metadata.stream_id)
    chunks = [read_block(index).ljust(metadata.block_size, b"\0") for index in indices]
    return Droplet(metadata, droplet_id, indices, xor_chunks(chunks, metadata.block_size))


def pack(droplet: Droplet, capacity: int) -> bytes:
    meta = droplet.metadata
    filename, filename_raw = safe_metadata_text(meta.filename, MAX_FILENAME_BYTES, "payload.bin")
    mime_type, mime_raw = safe_field_text(meta.mime_type, MAX_MIME_BYTES, "application/octet-stream")
    if len(droplet.data) != meta.block_size:
        raise ValueError("droplet data does not match block size")
    body = HEADER.pack(
        MAGIC,
        meta.flags,
        meta.stream_id.bytes,
        droplet.droplet_id,
        meta.file_size,
        meta.block_size,
        meta.source_blocks,
        len(filename_raw),
        len(mime_raw),
        meta.sha256,
    ) + filename_raw + mime_raw + droplet.data
    packet = body + CRC.pack(zlib.crc32(body) & 0xFFFFFFFF)
    if len(packet) > capacity:
        raise ValueError(f"fountain packet is {len(packet)} bytes; frame holds {capacity}")
    return packet.ljust(capacity, b"\0")


def unpack(data: bytes) -> Droplet:
    if len(data) < HEADER.size + CRC.size:
        raise ValueError("truncated fountain packet")
    (
        magic,
        flags,
        stream_raw,
        droplet_id,
        file_size,
        block_size,
        source_blocks,
        filename_len,
        mime_len,
        sha256,
    ) = HEADER.unpack_from(data)
    if magic != MAGIC:
        raise ValueError("fountain magic not found")
    if source_blocks == 0 or block_size == 0:
        raise ValueError("invalid fountain dimensions")
    body_len = HEADER.size + filename_len + mime_len + block_size
    if body_len + CRC.size > len(data):
        raise ValueError("truncated fountain body")
    body = data[:body_len]
    expected_crc = CRC.unpack_from(data, body_len)[0]
    if zlib.crc32(body) & 0xFFFFFFFF != expected_crc:
        raise ValueError("fountain packet CRC mismatch")
    cursor = HEADER.size
    filename = data[cursor : cursor + filename_len].decode("utf-8", errors="replace")
    cursor += filename_len
    mime_type = data[cursor : cursor + mime_len].decode("utf-8", errors="replace")
    cursor += mime_len
    payload = data[cursor : cursor + block_size]
    stream_id = uuid.UUID(bytes=stream_raw)
    metadata = FountainMetadata(
        stream_id=stream_id,
        filename=filename,
        mime_type=mime_type,
        file_size=file_size,
        sha256=sha256,
        block_size=block_size,
        source_blocks=source_blocks,
        flags=flags,
    )
    indices = droplet_indices(source_blocks, droplet_id, stream_id)
    return Droplet(metadata, droplet_id, indices, payload)
