from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image


ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def create_icon(source: str | Path, destination: str | Path) -> Path:
    source_path = Path(source)
    destination_path = Path(destination)

    if not source_path.is_file():
        raise FileNotFoundError(f"source image not found: {source_path}")

    destination_path.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(source_path) as image:
        rgba = image.convert("RGBA")

    canvas_size = max(rgba.size)
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    offset = ((canvas_size - rgba.width) // 2, (canvas_size - rgba.height) // 2)
    canvas.paste(rgba, offset, rgba)

    # Start from the largest size so Pillow can downscale cleanly for each entry.
    master = canvas.resize((256, 256), Image.Resampling.LANCZOS)
    master.save(
        destination_path,
        format="ICO",
        sizes=[(size, size) for size in ICON_SIZES],
    )
    return destination_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create a multi-size Windows ICO from a DaJuZi sprite."
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    create_icon(args.source, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
