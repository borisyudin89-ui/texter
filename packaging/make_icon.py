"""Build the approved shortcut icon: the same quill on a convex rounded square."""

from __future__ import annotations

from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
QUILL = ASSETS / "logos" / "texter-logo-quill.png"
SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
PLATE = np.array([71.0, 72.0, 74.0], dtype=np.float32)


def write_ico(image: Image.Image, path: Path) -> None:
    frames = [image.resize((size, size), Image.Resampling.LANCZOS) for size in SIZES]
    frames[-1].save(
        path,
        format="ICO",
        sizes=[(size, size) for size in SIZES],
        append_images=frames[:-1],
    )


def _quill_layer(source: Image.Image) -> Image.Image:
    """Lift the quill off the flat plate. The drawing itself is not redrawn."""
    src = np.array(source.convert("RGBA"))
    height, width = src.shape[:2]
    rgb = src[:, :, :3].astype(np.float32)
    alpha = src[:, :, 3]
    dist = np.sqrt(((rgb - PLATE) ** 2).sum(axis=2))
    plate = (alpha < 16) | (dist < 26)

    background = np.zeros((height, width), dtype=bool)
    pending = deque()
    for x in range(width):
        pending.append((x, 0))
        pending.append((x, height - 1))
    for y in range(height):
        pending.append((0, y))
        pending.append((width - 1, y))
    while pending:
        x, y = pending.popleft()
        if x < 0 or y < 0 or x >= width or y >= height or background[y, x] or not plate[y, x]:
            continue
        background[y, x] = True
        pending.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))

    blend = np.clip((dist - 26.0) / 46.0, 0.0, 1.0)
    touches = np.zeros_like(background)
    touches[1:] |= background[:-1]
    touches[:-1] |= background[1:]
    touches[:, 1:] |= background[:, :-1]
    touches[:, :-1] |= background[:, 1:]
    fringe = (~background) & touches & (blend < 0.999)
    restored = rgb.copy()
    restored[fringe] = np.clip(PLATE + (rgb - PLATE) / np.maximum(blend, 0.12)[:, :, None], 0, 255)[fringe]
    out_alpha = np.where(background, 0, 255).astype(np.uint8)
    out_alpha[fringe] = (blend[fringe] * alpha[fringe]).astype(np.uint8)
    return Image.fromarray(np.dstack([restored.astype(np.uint8), out_alpha]), "RGBA")


def _convex_plate(size: int = 1024) -> Image.Image:
    """Apple-style squircle: lighter toward the top, darker at the rim."""
    ys, xs = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (xs + 0.5) / size * 2 - 1
    ny = (ys + 0.5) / size * 2 - 1
    power = 4.6
    field = np.abs(nx) ** power + np.abs(ny) ** power
    mask = np.clip((1.0 - field + 0.05) / 0.10, 0, 1)
    radius = np.clip(field, 0, 1.2) ** (1 / power)
    upward = np.clip(0.62 - ny * 0.72, 0, 1)
    bulge = np.clip(1 - radius * 0.98, 0, 1) ** 1.15
    shade = 0.18 + 0.46 * upward + 0.55 * bulge * (0.25 + 0.75 * upward)
    body = np.array([118.0, 124.0, 132.0]) * shade[:, :, None]
    sheen = np.exp(-((nx / 0.78) ** 2 + ((ny + 0.46) / 0.42) ** 2))
    body += (sheen ** 1.15)[:, :, None] * 34
    image = np.zeros((size, size, 4), dtype=np.float32)
    image[:, :, :3] = np.clip(body, 0, 255)
    image[:, :, 3] = mask * 255
    rim = (1 - mask) * np.clip(0.75 - ny, 0, 1) * (mask > 0.15)
    image[:, :, :3] += rim[:, :, None] * 34
    return Image.fromarray(np.clip(image, 0, 255).astype(np.uint8), "RGBA")


def build_icon() -> Image.Image:
    plate = _convex_plate()
    mask = np.array(plate)[:, :, 3].astype(np.float32) / 255.0
    plate.alpha_composite(_quill_layer(Image.open(QUILL)))
    pixels = np.array(plate).astype(np.float32)
    pixels[:, :, 3] *= mask
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGBA")


def main() -> None:
    image = build_icon()
    image.save(ASSETS / "icon.png")
    for path in (
        ASSETS / "icon.ico",
        ASSETS / "Texter.ico",
        ASSETS / "logos" / "texter-quill.ico",
    ):
        write_ico(image, path)


if __name__ == "__main__":
    main()
