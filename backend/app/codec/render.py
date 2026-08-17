from __future__ import annotations

import io
from html import escape

from PIL import Image, ImageDraw

from .layout import Cell


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _draw_data_cell(
    image: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    fg: tuple[int, int, int],
    bg: tuple[int, int, int],
    shape: str,
) -> None:
    x0, y0, x1, y1 = box
    width, height = x1 - x0, y1 - y0
    draw.rectangle(box, fill=bg)
    pad = max(1, round(min(width, height) * 0.10))
    if shape == "solid":
        draw.rectangle(box, fill=fg)
    elif shape == "circle":
        draw.ellipse((x0 + pad, y0 + pad, x1 - pad, y1 - pad), fill=fg)
    elif shape == "diamond":
        draw.polygon([(x0 + width // 2, y0 + pad), (x1 - pad, y0 + height // 2),
                      (x0 + width // 2, y1 - pad), (x0 + pad, y0 + height // 2)], fill=fg)
    elif shape == "triangle":
        draw.polygon([(x0 + width // 2, y0 + pad), (x1 - pad, y1 - pad), (x0 + pad, y1 - pad)], fill=fg)
    elif shape == "cross":
        t = max(2, round(min(width, height) * 0.28))
        cx, cy = x0 + width // 2, y0 + height // 2
        draw.rectangle((cx - t // 2, y0 + pad, cx + (t + 1) // 2, y1 - pad), fill=fg)
        draw.rectangle((x0 + pad, cy - t // 2, x1 - pad, cy + (t + 1) // 2), fill=fg)
    elif shape == "ring":
        stroke = max(2, round(min(width, height) * 0.20))
        draw.ellipse((x0 + pad, y0 + pad, x1 - pad, y1 - pad), outline=fg, width=stroke)
    elif shape == "gradient":
        for offset in range(height):
            # Keep a pure-color shoulder so the symbol remains camera-decodable,
            # then blend toward Paper White in the lower half.
            t = max(0.0, (offset / max(1, height - 1) - 0.45) / 0.55)
            color = tuple(round(f * (1 - t * 0.72) + b * (t * 0.72)) for f, b in zip(fg, bg, strict=True))
            draw.line((x0, y0 + offset, x1, y0 + offset), fill=color)
    elif shape == "stripes":
        stripe = max(1, width // 5)
        for offset in range(0, width, stripe * 2):
            draw.rectangle((x0 + offset, y0, min(x1, x0 + offset + stripe - 1), y1), fill=fg)
    else:
        draw.rectangle(box, fill=fg)


def render_image(
    grid: list[list[Cell]],
    palette: list[str],
    cell_px: int,
    quiet_zone: int,
    shape: str = "solid",
) -> Image.Image:
    n = len(grid)
    size = (n + quiet_zone * 2) * cell_px
    colors = [hex_rgb(color) for color in palette]
    image = Image.new("RGB", (size, size), colors[1])
    draw = ImageDraw.Draw(image)
    for row in range(n):
        for col in range(n):
            cell = grid[row][col]
            x0 = (col + quiet_zone) * cell_px
            y0 = (row + quiet_zone) * cell_px
            box = (x0, y0, x0 + cell_px - 1, y0 + cell_px - 1)
            cell_shape = shape if cell.kind == "data" else "solid"
            _draw_data_cell(image, draw, box, colors[cell.value], colors[1], cell_shape)
    return image


def render_png(
    grid: list[list[Cell]], palette: list[str], cell_px: int, quiet_zone: int, shape: str = "solid"
) -> bytes:
    image = render_image(grid, palette, cell_px, quiet_zone, shape)
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=False)
    return out.getvalue()


def render_svg(
    grid: list[list[Cell]], palette: list[str], cell_px: int, quiet_zone: int, shape: str = "solid"
) -> str:
    # SVG export intentionally renders non-solid styles as solid cells. This is
    # the lossless/spec-compatible archival representation.
    n = len(grid)
    total = (n + quiet_zone * 2) * cell_px
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="{total}" viewBox="0 0 {total} {total}" shape-rendering="crispEdges">',
        f'<rect width="100%" height="100%" fill="{escape(palette[1])}"/>',
    ]
    for row in range(n):
        for col in range(n):
            cell = grid[row][col]
            parts.append(
                f'<rect x="{(col + quiet_zone) * cell_px}" y="{(row + quiet_zone) * cell_px}" '
                f'width="{cell_px}" height="{cell_px}" fill="{escape(palette[cell.value])}"/>'
            )
    parts.append("</svg>")
    return "".join(parts)
