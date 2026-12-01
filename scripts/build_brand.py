"""Render brand PNGs for Home Assistant from the vector source.

Home Assistant serves only PNG files from ``custom_components/<domain>/brand/``
(``icon.png``, ``icon@2x.png``, ...), so the SVG stays the source of truth in
``assets/brand/`` and this script produces the PNGs.

Usage: make brand   (needs ``resvg-py`` from the ``test`` dependency group)
"""

from __future__ import annotations

from pathlib import Path
import re

import resvg_py

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "assets" / "brand" / "mark.svg"
TARGET = ROOT / "custom_components" / "vents_a21_modbus" / "brand"

# (file name, pixel size) for the square icon.
ICONS = (("icon.png", 256), ("icon@2x.png", 512))


def square_svg(svg: str) -> str:
    """Return the SVG with a square viewBox, the drawing centred inside it."""
    match = re.search(r'viewBox="([\d.\s-]+)"', svg)
    if match is None:
        raise ValueError("source SVG has no viewBox")
    x, y, width, height = (float(v) for v in match.group(1).split())
    side = max(width, height)
    box = f"{x - (side - width) / 2:g} {y - (side - height) / 2:g} {side:g} {side:g}"
    svg = svg.replace(match.group(0), f'viewBox="{box}"', 1)
    # Drop the fixed size so the renderer scales to the requested output size.
    return re.sub(r'\s(width|height)="[^"]*"', "", svg, count=2)


def render(svg: str, size: int) -> bytes:
    """Render the SVG to a square PNG of the given size."""
    return bytes(
        resvg_py.svg_to_bytes(
            svg_string=svg, width=size, height=size, skip_system_fonts=True
        )
    )


def main() -> None:
    svg = square_svg(SOURCE.read_text(encoding="utf-8"))
    TARGET.mkdir(exist_ok=True)
    for name, size in ICONS:
        (TARGET / name).write_bytes(render(svg, size))
        print(f"wrote {TARGET.relative_to(ROOT) / name} ({size}x{size})")


if __name__ == "__main__":
    main()
