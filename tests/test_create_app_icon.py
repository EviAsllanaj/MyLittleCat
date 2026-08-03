from pathlib import Path

from PIL import Image

from tools.create_app_icon import ICON_SIZES, create_icon


def test_create_icon_writes_multisize_windows_icon(tmp_path):
    source = Path("assets/frames/idle_sit/idle_sit_01.png")
    destination = tmp_path / "dajuzhi.ico"

    create_icon(source, destination)

    assert destination.is_file()
    with Image.open(destination) as icon:
        assert icon.format == "ICO"
        sizes = set(icon.info["sizes"])
        assert (256, 256) in sizes
        assert (32, 32) in sizes
        for size in ICON_SIZES:
            assert (size, size) in sizes


def test_create_icon_rejects_missing_source(tmp_path):
    missing = tmp_path / "missing.png"
    destination = tmp_path / "out.ico"

    try:
        create_icon(missing, destination)
        raise AssertionError("expected FileNotFoundError")
    except FileNotFoundError as exc:
        assert "source image not found" in str(exc)
