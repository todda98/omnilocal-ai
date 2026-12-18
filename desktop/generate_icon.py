"""Genera l'icona multi-risoluzione `omnilocal.ico` e `omnilocal.png` per l'App Desktop."""
from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT_DIR = Path(__file__).parent / "assets"


def build_logo_image(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Sfondo arrotondato con gradiente caldo Foresta -> Smeraldo scuro
    pad = int(size * 0.06)
    radius = int(size * 0.24)
    # Disegna gradiente verticale su maschera rounded-rect
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    c1 = (20, 94, 80)     # --ol-primary Foresta
    c2 = (16, 62, 54)     # deep pine
    for y in range(pad, size - pad):
        t = (y - pad) / max(1, (size - 2 * pad))
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        gdraw.line([(pad, y), (size - pad, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)

    # Anello esterno sottile chiaro
    cx, cy = size / 2.0, size / 2.0
    ring_r = size * 0.27
    stroke = max(3, int(size * 0.045))
    draw.ellipse(
        [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
        outline=(239, 247, 241, 235),
        width=stroke,
    )

    # Tre nodi orbitali (mesh / agenti locali) + nodo centrale caldo
    node_r = max(4, int(size * 0.072))
    for deg in (-90, 30, 150):
        rad = math.radians(deg)
        nx = cx + math.cos(rad) * ring_r
        ny = cy + math.sin(rad) * ring_r
        draw.line([(cx, cy), (nx, ny)], fill=(220, 236, 227, 200), width=max(2, int(size * 0.03)))
        draw.ellipse(
            [nx - node_r, ny - node_r, nx + node_r, ny + node_r],
            fill=(251, 250, 247, 255),
        )

    center_r = max(5, int(size * 0.095))
    draw.ellipse(
        [cx - center_r, cy - center_r, cx + center_r, cy + center_r],
        fill=(226, 157, 87, 255),  # accento ambra/terracotta caldo
        outline=(251, 250, 247, 255),
        width=max(2, int(size * 0.022)),
    )
    return img


def ensure_assets() -> tuple[Path, Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    png_path = OUT_DIR / "omnilocal.png"
    ico_path = OUT_DIR / "omnilocal.ico"
    img = build_logo_image(256)
    img.save(png_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return ico_path, png_path


if __name__ == "__main__":
    ico, png = ensure_assets()
    print(f"Generated: {ico} and {png}")
