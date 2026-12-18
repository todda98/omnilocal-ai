"""Genera l'icona multi-risoluzione `omnilocal.ico` e `omnilocal.png` per l'App Desktop."""
from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT_DIR = Path(__file__).parent / "assets"


MASTER_LOGO_PATH = OUT_DIR / "omnilocal_master.png"


def _build_from_master(master_path: Path, size: int = 256) -> Image.Image:
    """Estrae lo stemma circolare stretto ad alta nitidezza da `omnilocal_master.png`."""
    im = Image.open(master_path).convert("RGBA")
    w, h = im.size
    # Lo stemma master 1024x1024 ha il toro centrato a (w/2, h/2) con raggio ~30.2% del lato
    cx, cy = w / 2.0, h / 2.0
    crop_r = min(w, h) * 0.313
    box = (
        max(0, int(round(cx - crop_r))),
        max(0, int(round(cy - crop_r))),
        min(w, int(round(cx + crop_r))),
        min(h, int(round(cy + crop_r))),
    )
    cropped = im.crop(box).resize((size, size), Image.Resampling.LANCZOS)

    ss = size * 4
    mask_hi = Image.new("L", (ss, ss), 0)
    mdraw = ImageDraw.Draw(mask_hi)
    pad = max(4, int(ss * 0.006))
    mdraw.ellipse([pad, pad, ss - pad, ss - pad], fill=255)
    mask = mask_hi.resize((size, size), Image.Resampling.LANCZOS)

    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(cropped, (0, 0), mask)
    return out


def build_logo_image(size: int = 256) -> Image.Image:
    if MASTER_LOGO_PATH.is_file():
        return _build_from_master(MASTER_LOGO_PATH, size=size)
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
