from pathlib import Path

from PIL import Image

from dajuzhi.asset_pipeline import audit_frames, split_sprite_cells, split_sprite_sheet


def _make_sheet(path: Path) -> None:
    image = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
    for index in range(4):
        x0 = (index % 2) * 20
        y0 = (index // 2) * 10
        for x in range(x0 + 2, x0 + 18):
            for y in range(y0 + 2, y0 + 9):
                image.putpixel((x, y), (200, 80 + index, 30, 255))
    image.save(path)


def test_split_sprite_sheet_creates_ordered_128_pixel_rgba_frames(tmp_path):
    source = tmp_path / "sheet.png"
    _make_sheet(source)

    paths = split_sprite_sheet(source, tmp_path / "frames", "idle_stand", 2, 2, 4)

    assert [path.name for path in paths] == [
        "idle_stand_01.png",
        "idle_stand_02.png",
        "idle_stand_03.png",
        "idle_stand_04.png",
    ]
    assert all(Image.open(path).size == (128, 128) for path in paths)
    assert all(Image.open(path).mode == "RGBA" for path in paths)


def test_split_sprite_sheet_can_continue_numbering_for_segmented_animation(tmp_path):
    source = tmp_path / "sheet.png"
    _make_sheet(source)

    paths = split_sprite_sheet(
        source,
        tmp_path / "frames",
        "pounce",
        2,
        1,
        2,
        start_index=5,
    )

    assert [path.name for path in paths] == ["pounce_05.png", "pounce_06.png"]


def test_split_sprite_cells_accepts_per_frame_boundaries(tmp_path):
    source = tmp_path / "sheet.png"
    _make_sheet(source)

    paths = split_sprite_cells(
        source,
        tmp_path / "frames",
        "curious",
        [(0, 0, 18, 10), (18, 0, 40, 10)],
    )

    assert [path.name for path in paths] == ["curious_01.png", "curious_02.png"]
    assert all(Image.open(path).size == (128, 128) for path in paths)


def test_audit_rejects_blank_and_wrong_size_frames(tmp_path):
    good = tmp_path / "good.png"
    blank = tmp_path / "blank.png"
    image = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    for x in range(20, 108):
        for y in range(20, 124):
            image.putpixel((x, y), (255, 100, 50, 255))
    image.save(good)
    Image.new("RGBA", (64, 64), (0, 0, 0, 0)).save(blank)

    report = audit_frames([good, blank])

    assert report[good.name] == []
    assert "expected 128x128" in report[blank.name]
    assert "blank frame" in report[blank.name]


def test_audit_rejects_foreground_touching_crop_boundaries(tmp_path):
    path = tmp_path / "clipped.png"
    image = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    for x in range(0, 40):
        for y in range(20, 100):
            image.putpixel((x, y), (200, 100, 40, 255))
    image.save(path)

    report = audit_frames([path])

    assert "foreground touches crop boundary" in report[path.name]


def test_audit_rejects_foreground_touching_bottom_boundary(tmp_path):
    path = tmp_path / "bottom-clipped.png"
    image = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    for x in range(30, 90):
        for y in range(30, 128):
            image.putpixel((x, y), (200, 100, 40, 255))
    image.save(path)

    report = audit_frames([path])

    assert "foreground touches crop boundary" in report[path.name]
