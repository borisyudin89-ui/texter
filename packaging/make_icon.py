"""Draw the Texter icon as PNG and ICO. macOS builds an ICNS from the PNG."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZE = 1024


def _font(size: int) -> ImageFont.ImageFont:
    candidates = [
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/System/Library/Fonts/SFNS.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = int(size * 0.06)
    radius = int(size * 0.22)
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=radius,
        fill=(22, 24, 29, 255),
    )
    accent = (76, 141, 255, 255)
    mid = int(size * 0.62)
    bar_w = max(8, int(size * 0.035))
    gap = int(size * 0.055)
    heights = (0.16, 0.34, 0.22, 0.40, 0.18)
    count = len(heights)
    total = count * bar_w + (count - 1) * gap
    start = (size - total) // 2
    for index, ratio in enumerate(heights):
        height = int(size * ratio)
        x = start + index * (bar_w + gap)
        y = mid - height // 2
        draw.rounded_rectangle((x, y, x + bar_w, y + height), radius=bar_w // 2, fill=accent)
    font = _font(int(size * 0.34))
    letter = "T"
    box = draw.textbbox((0, 0), letter, font=font)
    text_w = box[2] - box[0]
    draw.text(
        ((size - text_w) / 2 - box[0], int(size * 0.18) - box[1]),
        letter,
        font=font,
        fill=(244, 246, 248, 255),
    )
    return image


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    image = draw(SIZE)
    image.save(ASSETS / "icon.png")
    sizes = [16, 24, 32, 48, 64, 128, 256]
    image.save(ASSETS / "icon.ico", sizes=[(size, size) for size in sizes])


if __name__ == "__main__":
    main()
