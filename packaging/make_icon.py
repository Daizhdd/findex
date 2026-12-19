"""Generate multi-resolution Findex application icon (.ico) matching the brand SVG."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw


def render_icon(size: int = 512) -> Image.Image:
    # Draw at high resolution (oversampled) for crisp edges
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square background (#b74b28, matching Sidebar.tsx logo)
    radius = round(s * (10 / 36))
    draw.rounded_rectangle([0, 0, s - 1, s - 1], radius=radius, fill=(183, 75, 40, 255))

    def pt(x: float, y: float) -> tuple[float, float]:
        return (x / 36.0 * s, y / 36.0 * s)

    # Top diamond (#fff8ec)
    diamond = [pt(7.7, 13.0), pt(18.0, 7.6), pt(28.3, 13.0), pt(18.0, 18.3)]
    draw.polygon(diamond, fill=(255, 248, 236, 255))

    # Two layered chevrons underneath (#ffeade)
    stroke_w = max(2, round(1.9 / 36.0 * s))
    chevron_color = (255, 234, 222, 255)
    for y_start, y_mid in ((17.5, 22.5), (22.0, 27.0)):
        pts = [pt(8.0, y_start), pt(18.0, y_mid), pt(28.0, y_start)]
        draw.line(pts, fill=chevron_color, width=stroke_w, joint="curve")
        # Round endcaps
        r = stroke_w / 2.0
        for px, py in (pts[0], pts[-1]):
            draw.ellipse([px - r, py - r, px + r, py + r], fill=chevron_color)

    return img


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "findex.ico"
    out.parent.mkdir(parents=True, exist_ok=True)
    base = render_icon(512)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(out, format="ICO", sizes=sizes)
    print(f"Generated {out}")


if __name__ == "__main__":
    main()
