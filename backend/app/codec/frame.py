from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..schemas import Profile
from .bits import bytes_to_symbols, symbols_to_bytes
from .constants import ECC_DATA_BYTES
from .ecc import decode as ecc_decode, encode as ecc_encode
from .fountain import Droplet, FountainMetadata, make_droplet, pack as pack_droplet, unpack as unpack_droplet
from .layout import Cell, GridLayout


@dataclass(frozen=True)
class EncodedFrame:
    droplet: Droplet
    mask_id: int
    grid: list[list[Cell]]


@dataclass(frozen=True)
class DecodedFrame:
    droplet: Droplet
    version: int
    ecc: str
    mask_id: int
    corrected_symbols: int


def encode_frame(
    metadata: FountainMetadata,
    droplet_id: int,
    profile: Profile,
    read_block: Callable[[int], bytes],
) -> EncodedFrame:
    droplet = make_droplet(metadata, droplet_id, read_block)
    capacity = ECC_DATA_BYTES[profile.version][profile.ecc]
    packet = pack_droplet(droplet, capacity)
    codewords = ecc_encode(packet, profile.version, profile.ecc)
    symbols = bytes_to_symbols(codewords, profile.version)
    layout = GridLayout(profile.version)
    mask_id, grid = layout.choose_mask(symbols, profile.ecc, profile.mask, droplet_id)
    return EncodedFrame(droplet=droplet, mask_id=mask_id, grid=grid)


def decode_grid(values: list[list[int]], expected_profile: Profile | None = None) -> DecodedFrame:
    n = len(values)
    if n == 0 or any(len(row) != n for row in values):
        raise ValueError("grid must be a non-empty square")
    version_by_size = {32: 1, 48: 2, 64: 3, 96: 4}
    guessed_version = version_by_size.get(n)
    if guessed_version is None:
        raise ValueError(f"unsupported grid size {n}")
    layout = GridLayout(guessed_version)
    fmt_version, ecc, mask_id = layout.parse_format(values)
    if fmt_version != guessed_version:
        raise ValueError(f"format says V{fmt_version}, geometry says V{guessed_version}")
    if expected_profile is not None:
        # Format information is authoritative for ECC/mask. The profile supplies
        # palette and shape; a version mismatch almost always means bad geometry.
        if expected_profile.version != fmt_version:
            raise ValueError("captured version does not match receiver profile")
    symbols = layout.extract_unmasked(values, mask_id)
    codewords = symbols_to_bytes(symbols, fmt_version)
    packet, corrected = ecc_decode(codewords, fmt_version, ecc)
    droplet = unpack_droplet(packet)
    return DecodedFrame(
        droplet=droplet,
        version=fmt_version,
        ecc=ecc,
        mask_id=mask_id,
        corrected_symbols=corrected,
    )
