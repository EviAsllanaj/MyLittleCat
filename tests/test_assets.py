from pathlib import Path
import json

import pytest
from PIL import Image

from dajuzhi.assets import AnimationLibrary, AssetValidationError, main
from dajuzhi.config import AnimationSpec


def _write_frame(path: Path, left, right) -> None:
    image = Image.new("RGBA", (2, 1), left)
    image.putpixel((1, 0), right)
    image.save(path)


def test_library_orders_frames_and_caches_pixmaps(tmp_path, qtbot):
    folder = tmp_path / "idle_stand"
    folder.mkdir()
    _write_frame(folder / "idle_stand_02.png", (0, 0, 255, 255), (255, 255, 0, 255))
    _write_frame(folder / "idle_stand_01.png", (255, 0, 0, 255), (0, 255, 0, 255))
    library = AnimationLibrary(
        tmp_path, specs={"idle_stand": AnimationSpec(2)}, display_size=2
    )

    first = library.frame("idle_stand", 0, facing=1)

    assert library.paths("idle_stand")[0].name == "idle_stand_01.png"
    assert first.cacheKey() == library.frame("idle_stand", 0, facing=1).cacheKey()


def test_library_mirrors_frames_for_left_facing(tmp_path, qtbot):
    folder = tmp_path / "walk"
    folder.mkdir()
    _write_frame(folder / "walk_01.png", (255, 0, 0, 255), (0, 255, 0, 255))
    library = AnimationLibrary(tmp_path, specs={"walk": AnimationSpec(1)}, display_size=2)

    mirrored = library.frame("walk", 0, facing=-1).toImage()

    assert mirrored.pixelColor(0, 0).green() == 255
    assert mirrored.pixelColor(1, 0).red() == 255


def test_library_reports_missing_frames(tmp_path):
    (tmp_path / "sleep").mkdir()
    with pytest.raises(AssetValidationError, match="sleep: expected 2 frames, found 0"):
        AnimationLibrary(tmp_path, specs={"sleep": AnimationSpec(2)})


def test_library_rejects_corrupt_frame_when_manifest_is_present(tmp_path):
    frames = tmp_path / "frames"
    folder = frames / "walk"
    folder.mkdir(parents=True)
    (folder / "walk_01.png").write_bytes(b"not-a-png")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "frame_size": 8,
                "states": {
                    "walk": {"frames": 1, "interval_ms": 100, "loop": True}
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(AssetValidationError, match="unreadable frame"):
        AnimationLibrary(frames, manifest_path=manifest)


def test_asset_audit_cli_prints_state_and_frame_summary(tmp_path, capsys):
    frames = tmp_path / "frames" / "idle_stand"
    frames.mkdir(parents=True)
    image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for x in range(2, 6):
        for y in range(2, 6):
            image.putpixel((x, y), (255, 100, 40, 255))
    image.save(frames / "idle_stand_01.png")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "frame_size": 8,
                "states": {
                    "idle_stand": {
                        "frames": 1,
                        "interval_ms": 100,
                        "loop": True,
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    result = main(["--audit", str(manifest)])

    assert result == 0
    assert "1 states, 1 frames" in capsys.readouterr().out


def test_manifest_validation_rejects_duplicate_animation_frames(tmp_path):
    frames = tmp_path / "frames" / "walk"
    frames.mkdir(parents=True)
    image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for x in range(2, 6):
        for y in range(2, 6):
            image.putpixel((x, y), (255, 100, 40, 255))
    image.save(frames / "walk_01.png")
    image.save(frames / "walk_02.png")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "frame_size": 8,
                "states": {
                    "walk": {"frames": 2, "interval_ms": 100, "loop": True}
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(AssetValidationError, match="duplicate animation frames"):
        AnimationLibrary(tmp_path / "frames", manifest_path=manifest)
