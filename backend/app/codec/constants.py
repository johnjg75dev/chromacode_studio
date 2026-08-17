"""CHROMACODE v1.0 protocol constants.

The capacities are the normative values from the supplied March 2026
specification.  All codec modules import this file so the encoder, decoder,
API and UI report exactly the same limits.
"""
from __future__ import annotations

from typing import Final

PALETTE: Final[list[str]] = [
    "#0D0D0D",  # 000 Ink Black
    "#F0F0F0",  # 001 Paper White
    "#E8281E",  # 010 Signal Red
    "#1EC022",  # 011 Lime Green
    "#1E3DE8",  # 100 Royal Blue
    "#F0D010",  # 101 Solar Yellow
    "#0CD8E0",  # 110 Aqua Cyan
    "#D81CD0",  # 111 Hot Magenta
]

GRID_SIZES: Final[dict[int, int]] = {1: 32, 2: 48, 3: 64, 4: 96}
DATA_CELLS: Final[dict[int, int]] = {1: 744, 2: 1960, 3: 3672, 4: 8520}
RAW_BYTES: Final[dict[int, int]] = {1: 279, 2: 735, 3: 1377, 4: 3195}
ECC_DATA_BYTES: Final[dict[int, dict[str, int]]] = {
    1: {"L": 259, "M": 237, "Q": 209, "H": 187},
    2: {"L": 683, "M": 624, "Q": 551, "H": 492},
    3: {"L": 1280, "M": 1170, "Q": 1033, "H": 923},
    4: {"L": 2971, "M": 2716, "Q": 2396, "H": 2141},
}
ECC_INDEX: Final[dict[str, int]] = {"L": 0, "M": 1, "Q": 2, "H": 3}
INDEX_ECC: Final[dict[int, str]] = {value: key for key, value in ECC_INDEX.items()}

# A finder is always rendered with these palette indices.
FINDER: Final[list[list[int]]] = [
    [2, 2, 2, 2, 2, 2, 2],
    [2, 0, 0, 0, 0, 0, 2],
    [2, 0, 1, 1, 1, 0, 2],
    [2, 0, 1, 4, 1, 0, 2],
    [2, 0, 1, 1, 1, 0, 2],
    [2, 0, 0, 0, 0, 0, 2],
    [2, 2, 2, 2, 2, 2, 2],
]

# Fixed v1 calibration patch from the supplied reference implementation.
CALIBRATION: Final[list[list[int]]] = [
    [0, 1, 0, 1, 0, 1, 0],
    [1, 2, 3, 4, 5, 6, 1],
    [0, 7, 0, 1, 2, 3, 0],
    [1, 6, 7, 0, 1, 2, 1],
    [0, 5, 6, 7, 3, 1, 0],
    [1, 4, 5, 6, 7, 0, 1],
    [0, 1, 0, 1, 0, 1, 0],
]

MASK_XORS: Final[tuple[int, ...]] = (0b111, 0b101, 0b011, 0b110)
SHAPES: Final[tuple[str, ...]] = (
    "solid", "circle", "diamond", "triangle", "cross", "ring", "gradient", "stripes"
)
