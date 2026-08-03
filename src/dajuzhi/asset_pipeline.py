from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image


def split_sprite_cells(
    source: str | Path,
    output_dir: str | Path,
    state: str,
    cells: Iterable[tuple[int, int, int, int]],
    frame_size: int = 128,
    start_index: int = 1,
) -> list[Path]:
    if start_index <= 0:
        raise ValueError("Start index must be positive")
    cell_list = list(cells)
    if not cell_list:
        raise ValueError("At least one cell is required")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as opened:
        sheet = opened.convert("RGBA")
        subjects: list[Image.Image] = []
        for cell in cell_list:
            left, top, right, bottom = cell
            if not (0 <= left < right <= sheet.width and 0 <= top < bottom <= sheet.height):
                raise ValueError(f"Cell is outside sprite sheet: {cell}")
            crop = sheet.crop(cell)
            bounds = crop.getchannel("A").getbbox()
            if bounds is None:
                raise ValueError(f"Cell contains no visible subject: {cell}")
            subjects.append(crop.crop(bounds))

        margin = max(2, round(frame_size * 0.04))
        max_width = max(subject.width for subject in subjects)
        max_height = max(subject.height for subject in subjects)
        scale = min(
            (frame_size - 2 * margin) / max_width,
            (frame_size - 2 * margin) / max_height,
        )
        paths: list[Path] = []
        for index, subject in enumerate(subjects):
            resized = subject.resize(
                (
                    max(1, round(subject.width * scale)),
                    max(1, round(subject.height * scale)),
                ),
                Image.Resampling.LANCZOS,
            )
            frame = Image.new("RGBA", (frame_size, frame_size), (0, 0, 0, 0))
            x = (frame_size - resized.width) // 2
            y = frame_size - margin - resized.height
            frame.alpha_composite(resized, (x, y))
            path = destination / f"{state}_{start_index + index:02d}.png"
            frame.save(path, format="PNG", optimize=True)
            paths.append(path)
    return paths


def split_sprite_sheet(
    source: str | Path,
    output_dir: str | Path,
    state: str,
    columns: int,
    rows: int,
    frame_count: int,
    frame_size: int = 128,
    start_index: int = 1,
) -> list[Path]:
    if columns <= 0 or rows <= 0 or frame_count <= 0:
        raise ValueError("Grid dimensions and frame count must be positive")
    if frame_count > columns * rows:
        raise ValueError("Frame count exceeds available grid cells")
    if start_index <= 0:
        raise ValueError("Start index must be positive")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as opened:
        sheet = opened.convert("RGBA")
        paths: list[Path] = []
        for index in range(frame_count):
            column = index % columns
            row = index // columns
            left = round(column * sheet.width / columns)
            right = round((column + 1) * sheet.width / columns)
            top = round(row * sheet.height / rows)
            bottom = round((row + 1) * sheet.height / rows)
            frame = sheet.crop((left, top, right, bottom))
            frame = frame.resize((frame_size, frame_size), Image.Resampling.LANCZOS)
            path = destination / f"{state}_{start_index + index:02d}.png"
            frame.save(path, format="PNG", optimize=True)
            paths.append(path)
    return paths


def audit_frames(
    paths: Iterable[str | Path], expected_size: int = 128, boundary_margin: int = 2
) -> dict[str, list[str]]:
    report: dict[str, list[str]] = {}
    for item in paths:
        path = Path(item)
        errors: list[str] = []
        try:
            with Image.open(path) as image:
                rgba = image.convert("RGBA")
                if rgba.size != (expected_size, expected_size):
                    errors.append(f"expected {expected_size}x{expected_size}")
                if image.mode != "RGBA":
                    errors.append("expected RGBA")
                alpha = rgba.getchannel("A")
                if alpha.getbbox() is None:
                    errors.append("blank frame")
                else:
                    width, height = alpha.size
                    boundary_regions = (
                        alpha.crop((0, 0, boundary_margin, height)),
                        alpha.crop((width - boundary_margin, 0, width, height)),
                        alpha.crop((0, 0, width, boundary_margin)),
                        alpha.crop((0, height - boundary_margin, width, height)),
                    )
                    if any(region.getextrema()[1] > 8 for region in boundary_regions):
                        errors.append("foreground touches crop boundary")
        except (FileNotFoundError, OSError) as exc:
            errors.append(f"unreadable frame: {exc}")
        report[path.name] = errors
    return report
