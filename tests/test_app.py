from pathlib import Path
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import sys

from PyQt5.QtCore import QPoint, QRect
from PIL import Image

from dajuzhi.app import bounded_position, configure_logging, main
from dajuzhi.config import ANIMATIONS
from dajuzhi.settings import PetSettings


PROJECT_ROOT = Path(__file__).parents[1]


def test_smoke_mode_loads_all_assets_and_exits(qtbot, capsys):
    result = main(["--smoke-test", "--project-root", str(PROJECT_ROOT)])

    captured = capsys.readouterr()
    assert result == 0
    assert "11 animations" in captured.out
    assert "58 frames" in captured.out


def test_source_smoke_composes_unsupported_startup_without_registry_mutation(
    qtbot, capsys, monkeypatch
):
    observed = {"writes": 0, "deletes": 0}

    class CapturingStartupRegistration:
        def __init__(self, executable, *, frozen):
            observed["executable"] = executable
            observed["frozen"] = frozen
            self.is_supported = frozen

        def enable(self):
            observed["writes"] += 1

        def disable(self):
            observed["deletes"] += 1

    class SmokeWindow:
        def __init__(self, library, machine, startup_registration=None, preferences=None):
            observed["registration"] = startup_registration

        def change_state(self, state):
            pass

        def advance_frame(self):
            pass

        def close(self):
            pass

    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(
        "dajuzhi.app.StartupRegistration", CapturingStartupRegistration
    )
    monkeypatch.setattr("dajuzhi.app.DesktopPetWindow", SmokeWindow)

    result = main(["--smoke-test", "--project-root", str(PROJECT_ROOT)])

    assert result == 0
    assert observed["executable"] == Path(sys.executable)
    assert observed["frozen"] is False
    assert observed["registration"].is_supported is False
    assert observed["writes"] == 0
    assert observed["deletes"] == 0
    assert "11 animations" in capsys.readouterr().out


def test_smoke_mode_reports_missing_assets(qtbot, tmp_path, capsys):
    result = main(["--smoke-test", "--project-root", str(tmp_path)])

    captured = capsys.readouterr()
    assert result == 2
    assert "Asset error" in captured.err


def test_saved_position_is_clamped_within_negative_origin_screen():
    geometry = QRect(-1280, 0, 1280, 984)

    assert bounded_position(PetSettings(x=-1500, y=900), geometry, 200, 200) == QPoint(
        -1280, 784
    )


def test_smoke_mode_rejects_manifest_runtime_drift(qtbot, tmp_path, capsys):
    folder = tmp_path / "assets" / "frames" / "idle_stand"
    folder.mkdir(parents=True)
    image = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    for x in range(20, 100):
        for y in range(20, 126):
            image.putpixel((x, y), (255, 100, 40, 255))
    image.save(folder / "idle_stand_01.png")
    (tmp_path / "assets" / "manifest.json").write_text(
        json.dumps(
            {
                "frame_size": 128,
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

    result = main(["--smoke-test", "--project-root", str(tmp_path)])

    assert result == 2
    assert "manifest does not match runtime animation config" in capsys.readouterr().err


def test_runtime_logging_writes_to_data_directory(tmp_path):
    data_root = tmp_path / "writable-data"
    logger = configure_logging(data_root)

    logger.error("desktop-pet-test-error")
    for handler in logger.handlers:
        handler.flush()

    assert "desktop-pet-test-error" in (data_root / "dajuzhi.log").read_text(
        encoding="utf-8"
    )


def test_runtime_logging_replaces_and_closes_managed_handler_for_old_root(tmp_path):
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    logger = logging.getLogger("dajuzhi")
    unrelated_handler = logging.StreamHandler(io.StringIO())
    logger.addHandler(unrelated_handler)

    try:
        configure_logging(first_root)
        first_log = (first_root / "dajuzhi.log").resolve()
        old_handler = next(
            handler
            for handler in logger.handlers
            if isinstance(handler, RotatingFileHandler)
            and Path(handler.baseFilename).resolve() == first_log
        )

        configure_logging(second_root)
        logger.error("second-root-only-message")
        for handler in logger.handlers:
            handler.flush()

        managed_handlers = [
            handler
            for handler in logger.handlers
            if isinstance(handler, RotatingFileHandler)
        ]
        assert len(managed_handlers) == 1
        assert Path(managed_handlers[0].baseFilename).resolve() == (
            second_root / "dajuzhi.log"
        ).resolve()
        assert old_handler not in logger.handlers
        assert old_handler.stream is None
        assert unrelated_handler in logger.handlers
        assert "second-root-only-message" not in first_log.read_text(encoding="utf-8")
        assert "second-root-only-message" in (
            second_root / "dajuzhi.log"
        ).read_text(encoding="utf-8")
    finally:
        logger.removeHandler(unrelated_handler)
        unrelated_handler.close()


def test_explicit_project_root_preserves_legacy_asset_and_data_paths(
    qtbot, tmp_path, monkeypatch
):
    observed = {}

    class CapturingSettingsStore:
        def __init__(self, path):
            observed["settings"] = path

        def load(self):
            return PetSettings()

    class CapturingAnimationLibrary:
        def __init__(self, frames_root, *, manifest_path):
            observed["frames"] = frames_root
            observed["manifest"] = manifest_path
            self.specs = ANIMATIONS

    class SmokeWindow:
        def __init__(self, library, machine, startup_registration=None, preferences=None):
            pass

        def change_state(self, state):
            pass

        def advance_frame(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr("dajuzhi.app.SettingsStore", CapturingSettingsStore)
    monkeypatch.setattr("dajuzhi.app.AnimationLibrary", CapturingAnimationLibrary)
    monkeypatch.setattr("dajuzhi.app.DesktopPetWindow", SmokeWindow)

    result = main(["--smoke-test", "--project-root", str(tmp_path)])

    assert result == 0
    assert observed == {
        "settings": tmp_path / "data" / "settings.json",
        "frames": tmp_path / "assets" / "frames",
        "manifest": tmp_path / "assets" / "manifest.json",
    }


def test_default_frozen_runtime_uses_bundle_assets_and_local_data(
    qtbot, tmp_path, monkeypatch
):
    bundle_root = tmp_path / "bundle"
    local_app_data = tmp_path / "local"
    observed = {}

    class CapturingSettingsStore:
        def __init__(self, path):
            observed["settings"] = path

        def load(self):
            return PetSettings()

    class CapturingAnimationLibrary:
        def __init__(self, frames_root, *, manifest_path):
            observed["frames"] = frames_root
            observed["manifest"] = manifest_path
            self.specs = ANIMATIONS

    class SmokeWindow:
        def __init__(self, library, machine, startup_registration=None, preferences=None):
            pass

        def change_state(self, state):
            pass

        def advance_frame(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_root), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.setattr("dajuzhi.app.SettingsStore", CapturingSettingsStore)
    monkeypatch.setattr("dajuzhi.app.AnimationLibrary", CapturingAnimationLibrary)
    monkeypatch.setattr("dajuzhi.app.DesktopPetWindow", SmokeWindow)

    result = main(["--smoke-test"])

    assert result == 0
    assert observed == {
        "settings": local_app_data / "MyLittleCat" / "settings.json",
        "frames": bundle_root / "assets" / "frames",
        "manifest": bundle_root / "assets" / "manifest.json",
    }
    assert (local_app_data / "MyLittleCat" / "dajuzhi.log").is_file()
