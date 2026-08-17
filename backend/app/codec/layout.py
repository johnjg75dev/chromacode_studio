from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable

from .constants import CALIBRATION, DATA_CELLS, ECC_INDEX, FINDER, GRID_SIZES, MASK_XORS


@dataclass(frozen=True)
class Cell:
    value: int
    kind: str


def mask_applies(mask_id: int, row: int, col: int) -> bool:
    if mask_id == 0:
        return (row + col) % 2 == 0
    if mask_id == 1:
        return col % 3 == 0
    if mask_id == 2:
        return (row * col) % 7 < 4
    if mask_id == 3:
        return (row + col * 3) % 5 < 3
    return False


def apply_mask(value: int, mask_id: int, row: int, col: int) -> int:
    return value ^ MASK_XORS[mask_id] if mask_applies(mask_id, row, col) else value


class GridLayout:
    """Normative v1 structural layout and row-major data placement.

    The supplied capacity table reserves a small number of otherwise free cells
    on larger versions.  Those cells are deterministic visual padding and are
    deliberately excluded from the payload.  This preserves the exact
    744/1960/3672/8520 data-cell capacities while retaining all specified
    finder, timing, format and calibration structures.
    """

    def __init__(self, version: int):
        if version not in GRID_SIZES:
            raise ValueError("unsupported CHROMACODE version")
        self.version = version
        self.n = GRID_SIZES[version]
        self.base: list[list[Cell | None]] = [[None for _ in range(self.n)] for _ in range(self.n)]
        self._place_structures()
        free = [(r, c) for r in range(self.n) for c in range(self.n) if self.base[r][c] is None]
        target = DATA_CELLS[version]
        if len(free) < target:
            raise RuntimeError(f"layout has {len(free)} cells but version requires {target}")
        self.data_positions = free[:target]
        self.padding_positions = free[target:]
        self.data_index = {position: i for i, position in enumerate(self.data_positions)}

    @property
    def format_positions(self) -> list[tuple[int, int]]:
        n = self.n
        # Semantic order is version, ECC, mask, then the mirrored duplicate.
        return [(8, 8), (8, 9), (8, 10), (8, n - 9), (8, n - 10), (8, n - 11)]

    def _set(self, row: int, col: int, value: int, kind: str) -> None:
        if 0 <= row < self.n and 0 <= col < self.n:
            self.base[row][col] = Cell(value, kind)

    def _pattern(self, sr: int, sc: int, pattern: list[list[int]], kind: str) -> None:
        for r, row in enumerate(pattern):
            for c, value in enumerate(row):
                self._set(sr + r, sc + c, value, kind)

    def _place_structures(self) -> None:
        n = self.n
        self._pattern(0, 0, FINDER, "finder")
        self._pattern(0, n - 7, FINDER, "finder")
        self._pattern(n - 7, 0, FINDER, "finder")
        self._pattern(n - 7, n - 7, CALIBRATION, "calibration")

        # One-cell Paper White separators on the inner sides of the 3 finders.
        for c in range(0, 8):
            self._set(7, c, 1, "separator")             # below TL
            self._set(n - 8, c, 1, "separator")         # above BL
        for r in range(0, 7):
            self._set(r, 7, 1, "separator")             # right of TL
        for c in range(n - 7, n):
            self._set(7, c, 1, "separator")             # below TR
        for r in range(0, 8):
            self._set(r, n - 8, 1, "separator")         # left of TR
        for r in range(n - 7, n):
            self._set(r, 7, 1, "separator")             # right of BL

        # Timing strips occupy row 7 and column 7 between corner zones.
        for c in range(8, n - 8):
            self._set(7, c, 0 if c % 2 == 0 else 1, "timing")
        for r in range(8, n - 8):
            self._set(r, 7, 0 if r % 2 == 0 else 1, "timing")

        # Values are populated for each frame after auto-mask selection.
        for r, c in self.format_positions:
            self._set(r, c, 0, "format")

    def with_format(self, version: int, ecc: str, mask_id: int) -> list[list[Cell | None]]:
        grid = [[cell for cell in row] for row in self.base]
        values = [version - 1, ECC_INDEX[ecc], mask_id] * 2
        for (r, c), value in zip(self.format_positions, values, strict=True):
            grid[r][c] = Cell(value, "format")
        return grid

    def build(self, symbols: list[int], ecc: str, mask_id: int, seed: int = 0) -> list[list[Cell]]:
        if len(symbols) != len(self.data_positions):
            raise ValueError(f"expected {len(self.data_positions)} symbols, got {len(symbols)}")
        grid = self.with_format(self.version, ecc, mask_id)
        for (r, c), value in zip(self.data_positions, symbols, strict=True):
            grid[r][c] = Cell(apply_mask(value, mask_id, r, c), "data")

        # Fill capacity-reserved cells with deterministic, balanced visual data.
        digest = hashlib.blake2s(seed.to_bytes(8, "big", signed=False), digest_size=32).digest()
        state = int.from_bytes(digest[:8], "big") or 1
        for r, c in self.padding_positions:
            state ^= (state << 13) & ((1 << 64) - 1)
            state ^= state >> 7
            state ^= (state << 17) & ((1 << 64) - 1)
            grid[r][c] = Cell(state & 7, "padding")

        if any(cell is None for row in grid for cell in row):
            raise RuntimeError("unassigned grid cell")
        return grid  # type: ignore[return-value]

    def choose_mask(self, symbols: list[int], ecc: str, requested: int, seed: int = 0) -> tuple[int, list[list[Cell]]]:
        candidates: Iterable[int] = range(4) if requested == -1 else (requested,)
        best: tuple[float, int, list[list[Cell]]] | None = None
        for mask_id in candidates:
            grid = self.build(symbols, ecc, mask_id, seed)
            counts = [0] * 8
            for r, c in self.data_positions:
                counts[grid[r][c].value] += 1
            expected = len(self.data_positions) / 8
            chi = sum((count - expected) ** 2 / expected for count in counts)
            if best is None or chi < best[0]:
                best = (chi, mask_id, grid)
        assert best is not None
        return best[1], best[2]

    def extract_unmasked(self, values: list[list[int]], mask_id: int) -> list[int]:
        return [apply_mask(values[r][c], mask_id, r, c) for r, c in self.data_positions]

    def parse_format(self, values: list[list[int]]) -> tuple[int, str, int]:
        from .constants import INDEX_ECC

        left = [values[r][c] for r, c in self.format_positions[:3]]
        right = [values[r][c] for r, c in self.format_positions[3:]]
        fields = [a if a == b else a for a, b in zip(left, right, strict=True)]
        version = fields[0] + 1
        ecc = INDEX_ECC.get(fields[1])
        mask_id = fields[2]
        if version not in GRID_SIZES or ecc is None or mask_id not in range(4):
            raise ValueError("invalid format information")
        return version, ecc, mask_id
