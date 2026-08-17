from __future__ import annotations

import math
from functools import lru_cache

from .constants import ECC_DATA_BYTES, RAW_BYTES

try:
    from reedsolo import ReedSolomonError, RSCodec
except ImportError:  # pragma: no cover - gives a useful startup error before install
    RSCodec = None  # type: ignore[assignment]

    class ReedSolomonError(Exception):
        pass


class ECCDecodeError(ValueError):
    pass


def _balanced(total: int, count: int) -> list[int]:
    q, r = divmod(total, count)
    return [q + (1 if i < r else 0) for i in range(count)]


@lru_cache(maxsize=16)
def block_plan(version: int, ecc: str) -> tuple[tuple[int, int], ...]:
    raw = RAW_BYTES[version]
    data = ECC_DATA_BYTES[version][ecc]
    block_count = math.ceil(raw / 255)
    code_lengths = _balanced(raw, block_count)
    data_lengths = _balanced(data, block_count)
    plan = tuple(zip(data_lengths, code_lengths, strict=True))
    if any(d <= 0 or c > 255 or d >= c for d, c in plan):
        raise RuntimeError(f"invalid RS block plan for V{version}-{ecc}: {plan}")
    return plan


def _codec(nsym: int):
    if RSCodec is None:
        raise RuntimeError("reedsolo is required; install backend/requirements.txt")
    return RSCodec(nsym=nsym, nsize=255, fcr=0, prim=0x11D, generator=2, c_exp=8)


def _interleave(blocks: list[bytes]) -> bytes:
    out = bytearray()
    for column in range(max(map(len, blocks))):
        for block in blocks:
            if column < len(block):
                out.append(block[column])
    return bytes(out)


def _deinterleave(data: bytes, lengths: list[int]) -> list[bytes]:
    blocks = [bytearray() for _ in lengths]
    offset = 0
    for column in range(max(lengths)):
        for i, length in enumerate(lengths):
            if column < length:
                if offset >= len(data):
                    raise ECCDecodeError("truncated interleaved RS stream")
                blocks[i].append(data[offset])
                offset += 1
    if offset != len(data):
        raise ECCDecodeError("unexpected trailing RS bytes")
    return [bytes(block) for block in blocks]


def encode(data: bytes, version: int, ecc: str) -> bytes:
    capacity = ECC_DATA_BYTES[version][ecc]
    if len(data) > capacity:
        raise ValueError(f"frame packet is {len(data)} bytes; V{version}-{ecc} holds {capacity}")
    padded = data.ljust(capacity, b"\0")
    encoded: list[bytes] = []
    offset = 0
    for data_len, code_len in block_plan(version, ecc):
        chunk = padded[offset : offset + data_len]
        offset += data_len
        block = bytes(_codec(code_len - data_len).encode(chunk))
        if len(block) != code_len:
            raise RuntimeError("Reed-Solomon encoder produced an unexpected block size")
        encoded.append(block)
    result = _interleave(encoded)
    if len(result) != RAW_BYTES[version]:
        raise RuntimeError("interleaving produced an unexpected frame size")
    return result


def decode(codewords: bytes, version: int, ecc: str) -> tuple[bytes, int]:
    expected = RAW_BYTES[version]
    if len(codewords) != expected:
        raise ECCDecodeError(f"expected {expected} RS bytes, got {len(codewords)}")
    plan = block_plan(version, ecc)
    blocks = _deinterleave(codewords, [code_len for _, code_len in plan])
    decoded = bytearray()
    corrected = 0
    for block, (data_len, code_len) in zip(blocks, plan, strict=True):
        try:
            result = _codec(code_len - data_len).decode(block)
        except ReedSolomonError as exc:
            raise ECCDecodeError(f"uncorrectable Reed-Solomon block: {exc}") from exc
        message = bytes(result[0])
        decoded.extend(message[:data_len])
        if len(result) >= 3:
            try:
                corrected += len(result[2])
            except TypeError:
                pass
    return bytes(decoded), corrected
