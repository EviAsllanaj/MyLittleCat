from __future__ import annotations

import argparse
from dataclasses import replace
import logging
from logging.handlers import RotatingFileHandler
import sys
from pathlib import Path

from PyQt5.QtCore import QPoint, QRect
from PyQt5.QtWidgets import QApplication, QMessageBox

from .assets import AnimationLibrary, AssetValidationError
from .autostart import StartupRegistration
from .config import ANIMATIONS
from .runtime_paths import RuntimePaths
from .settings import PetSettings, SettingsStore
from .state_machine import PetStateMachine
from .window import DesktopPetWindow


def default_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MyLittleCat Windows desktop pet")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--project-root", type=Path, default=None)
    return parser


def configure_logging(data_root: Path) -> logging.Logger:
    log_path = (data_root / "dajuzhi.log").resolve()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("dajuzhi")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    current_handler = None
    for handler in tuple(logger.handlers):
        if not isinstance(handler, RotatingFileHandler):
            continue
        handler_path = Path(handler.baseFilename).resolve()
        if handler_path == log_path and current_handler is None:
            current_handler = handler
            continue
        logger.removeHandler(handler)
        handler.close()

    if current_handler is None:
        handler = RotatingFileHandler(
            log_path,
            maxBytes=1_000_000,
            backupCount=2,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        logger.addHandler(handler)
    return logger


def bounded_position(
    settings: PetSettings, geometry: QRect, width: int, height: int
) -> QPoint:
    x_value = settings.x if settings.x is not None else geometry.left()
    y_value = settings.y if settings.y is not None else geometry.top()
    x = min(
        geometry.left() + geometry.width() - width,
        max(geometry.left(), x_value),
    )
    y = min(
        geometry.top() + geometry.height() - height,
        max(geometry.top(), y_value),
    )
    return QPoint(x, y)


def _restore_position(window: DesktopPetWindow, settings: PetSettings) -> None:
    if settings.x is None or settings.y is None:
        return
    saved_point = QPoint(settings.x, settings.y)
    screen = QApplication.screenAt(saved_point)
    geometry = screen.availableGeometry() if screen else window._geometry_provider()
    window.move(bounded_position(settings, geometry, window.width(), window.height()))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    app = QApplication.instance() or QApplication(["MyLittleCat"])
    app.setApplicationName("MyLittleCat")
    app.setQuitOnLastWindowClosed(True)

    project_override = args.project_root.resolve() if args.project_root else None
    paths = RuntimePaths.resolve_current(
        source_project_root=default_project_root(),
        project_override=project_override,
    )
    logger = configure_logging(paths.data_root)
    if not args.smoke_test:
        def log_uncaught(exc_type, exc_value, traceback) -> None:
            logger.critical(
                "Unhandled exception",
                exc_info=(exc_type, exc_value, traceback),
            )

        sys.excepthook = log_uncaught
    store = SettingsStore(paths.data_root / "settings.json")
    settings = store.load()
    try:
        library = AnimationLibrary(
            paths.asset_root / "assets" / "frames",
            manifest_path=paths.asset_root / "assets" / "manifest.json",
        )
        if dict(library.specs) != dict(ANIMATIONS):
            raise AssetValidationError(
                "manifest does not match runtime animation config"
            )
    except AssetValidationError as exc:
        message = f"Asset error: {exc}"
        if args.smoke_test:
            print(message, file=sys.stderr)
        else:
            QMessageBox.critical(None, "MyLittleCat", message)
        return 2

    machine = PetStateMachine(mood=settings.mood)
    startup_registration = StartupRegistration(
        Path(sys.executable),
        frozen=bool(getattr(sys, "frozen", False)),
    )
    window = DesktopPetWindow(
        library,
        machine,
        startup_registration=startup_registration,
        preferences=settings,
    )
    _restore_position(window, settings)

    if args.smoke_test:
        for state in ANIMATIONS:
            window.change_state(state)
            window.advance_frame()
        frame_count = sum(spec.frame_count for spec in ANIMATIONS.values())
        print(f"Loaded {len(ANIMATIONS)} animations and {frame_count} frames")
        window.close()
        return 0

    def save_settings() -> None:
        store.save(replace(window.preferences, mood=machine.mood, x=window.x(), y=window.y()))

    app.aboutToQuit.connect(save_settings)
    window.show()
    return app.exec_()
