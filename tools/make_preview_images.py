"""Build README preview images from accepted animation frames."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FRAMES = ROOT / "assets" / "frames"
OUT = ROOT / "docs" / "images"

GRID_STATES = [
    "idle_stand",
    "idle_sit",
    "walk",
    "run",
    "sleep",
    "pet_happy",
    "curious",
    "pounce",
    "stretch",
]


def first_frame(state: str) -> Image.Image | None:
    folder = FRAMES / state
    if not folder.is_dir():
        return None
    images = sorted(folder.glob("*.png"))
    if not images:
        return None
    return Image.open(images[0]).convert("RGBA")


def pad_square(image: Image.Image, size: int) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    scale = min(size / image.width, size / image.height)
    new_size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
    resized = image.resize(new_size, Image.Resampling.LANCZOS)
    offset = ((size - resized.width) // 2, (size - resized.height) // 2)
    canvas.paste(resized, offset, resized)
    return canvas


def make_grid() -> Path:
    frames: list[Image.Image] = []
    for state in GRID_STATES:
        image = first_frame(state)
        if image is not None:
            frames.append(pad_square(image, 160))
    if not frames:
        raise RuntimeError("no frames found for preview grid")

    cols = 3
    rows = (len(frames) + cols - 1) // cols
    gap = 16
    cell = 160
    bg = (28, 30, 36, 255)
    width = cols * cell + (cols + 1) * gap
    height = rows * cell + (rows + 1) * gap
    out = Image.new("RGBA", (width, height), bg)
    for index, image in enumerate(frames):
        row, col = divmod(index, cols)
        x = gap + col * (cell + gap)
        y = gap + row * (cell + gap)
        out.paste(image, (x, y), image)

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "preview-grid.png"
    out.convert("RGB").save(path, optimize=True)
    return path


def make_banner() -> Path:
    walk = FRAMES / "walk"
    paths = sorted(walk.glob("walk_0*.png"))[:4]
    if not paths:
        raise RuntimeError("walk frames missing")

    cell = 120
    gap = 24
    pad = 28
    width = pad * 2 + len(paths) * cell + (len(paths) - 1) * gap
    height = pad * 2 + cell
    banner = Image.new("RGBA", (width, height), (22, 24, 30, 255))
    for index, path in enumerate(paths):
        image = pad_square(Image.open(path).convert("RGBA"), cell)
        x = pad + index * (cell + gap)
        banner.paste(image, (x, pad), image)

    OUT.mkdir(parents=True, exist_ok=True)
    out_path = OUT / "preview-banner.png"
    banner.convert("RGB").save(out_path, optimize=True)
    return out_path


def main() -> int:
    grid = make_grid()
    banner = make_banner()
    print(f"wrote {grid}")
    print(f"wrote {banner}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
