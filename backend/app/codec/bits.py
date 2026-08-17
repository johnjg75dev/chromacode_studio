from __future__ import annotations

from .constants import DATA_CELLS, RAW_BYTES


def bytes_to_symbols(data: bytes, version: int) -> list[int]:
    """Pack bytes LSB-first into consecutive 3-bit palette indices."""
    if len(data) != RAW_BYTES[version]:
        raise ValueError(f"V{version} requires exactly {RAW_BYTES[version]} encoded bytes")
    symbols: list[int] = []
    accumulator = 0
    available = 0
    for byte in data:
        accumulator |= byte << available
        available += 8
        while available >= 3:
            symbols.append(accumulator & 0b111)
            accumulator >>= 3
            available -= 3
    if available:
        symbols.append(accumulator & 0b111)
    target = DATA_CELLS[version]
    if len(symbols) > target:
        raise RuntimeError("byte stream exceeds normative symbol capacity")
    symbols.extend([0] * (target - len(symbols)))
    return symbols


def symbols_to_bytes(symbols: list[int], version: int) -> bytes:
    if len(symbols) != DATA_CELLS[version]:
        raise ValueError(f"V{version} requires exactly {DATA_CELLS[version]} symbols")
    out = bytearray()
    accumulator = 0
    available = 0
    for symbol in symbols:
        accumulator |= (symbol & 0b111) << available
        available += 3
        while available >= 8:
            out.append(accumulator & 0xFF)
            accumulator >>= 8
            available -= 8
            if len(out) == RAW_BYTES[version]:
                return bytes(out)
    if len(out) != RAW_BYTES[version]:
        raise RuntimeError("symbol stream did not contain enough bytes")
    return bytes(out)
