from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Mapping

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap, QTransform

from . import asset_pipeline
from .config import ANIMATIONS, AnimationSpec, SPRITE_SIZE


class AssetValidationError(RuntimeError):
    pass


class AnimationLibrary:
    def __init__(
        self,
        root: str | Path,
        specs: Mapping[str, AnimationSpec] = ANIMATIONS,
        display_size: int = SPRITE_SIZE,
        manifest_path: str | Path | None = None,
    ) -> None:
        self.root = Path(root)
        self.specs = specs
        self.display_size = display_size
        self._paths: dict[str, tuple[Path, ...]] = {}
        self._cache: dict[tuple[str, int, int], QPixmap] = {}
        if manifest_path is None:
            self._discover()
        else:
            self._discover_from_manifest(Path(manifest_path))

    def _discover(self) -> None:
        errors: list[str] = []
        for state, spec in self.specs.items():
            paths = tuple(sorted((self.root / state).glob(f"{state}_*.png")))
            if len(paths) != spec.frame_count:
                errors.append(
                    f"{state}: expected {spec.frame_count} frames, found {len(paths)}"
                )
            self._paths[state] = paths
        if errors:
            raise AssetValidationError("; ".join(errors))

    def _discover_from_manifest(self, manifest_path: Path) -> None:
        manifest = _load_manifest(manifest_path)
        frame_size = _positive_integer(manifest.get("frame_size"), "frame_size")
        state_entries = manifest.get("states")
        if not isinstance(state_entries, dict) or not state_entries:
            raise AssetValidationError("manifest states must be a non-empty object")

        manifest_specs: dict[str, AnimationSpec] = {}
        expected_paths: list[Path] = []
        expected_names: set[str] = set()
        for state, entry in state_entries.items():
            if (
                not isinstance(state, str)
                or not state
                or Path(state).name != state
                or state in {".", ".."}
                or not state.replace("_", "").replace("-", "").isalnum()
            ):
                raise AssetValidationError(f"invalid animation state name: {state!r}")
            if not isinstance(entry, dict):
                raise AssetValidationError(f"{state}: manifest entry must be an object")

            frame_count = _positive_integer(entry.get("frames"), f"{state}.frames")
            interval_ms = _positive_integer(
                entry.get("interval_ms", 100), f"{state}.interval_ms"
            )
            loop = entry.get("loop", True)
            if not isinstance(loop, bool):
                raise AssetValidationError(f"{state}.loop must be a boolean")
            max_loops_value = entry.get("max_loops")
            max_loops = (
                None
                if max_loops_value is None
                else _positive_integer(max_loops_value, f"{state}.max_loops")
            )
            manifest_specs[state] = AnimationSpec(
                frame_count=frame_count,
                frame_interval_ms=interval_ms,
                loop=loop,
                max_loops=max_loops,
            )

            paths = tuple(
                self.root / state / f"{state}_{index:02d}.png"
                for index in range(1, frame_count + 1)
            )
            self._paths[state] = paths
            expected_paths.extend(paths)
            expected_names.update(
                path.relative_to(self.root).as_posix() for path in paths
            )

        self.specs = manifest_specs
        actual_names = {
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if path.is_file()
        }
        errors: list[str] = []
        missing = sorted(expected_names - actual_names)
        unexpected = sorted(actual_names - expected_names)
        if missing:
            errors.append(f"missing expected frames: {', '.join(missing)}")
        if unexpected:
            errors.append(f"unexpected frame files: {', '.join(unexpected)}")

        audit = asset_pipeline.audit_frames(expected_paths, expected_size=frame_size)
        for path in expected_paths:
            for issue in audit.get(path.name, []):
                errors.append(
                    f"{path.relative_to(self.root).as_posix()}: {issue}"
                )
        for state, paths in self._paths.items():
            existing = [path for path in paths if path.is_file()]
            hashes = [hashlib.sha256(path.read_bytes()).digest() for path in existing]
            if len(hashes) != len(set(hashes)):
                errors.append(f"{state}: duplicate animation frames")
        if errors:
            raise AssetValidationError("; ".join(errors))

    def paths(self, state: str) -> tuple[Path, ...]:
        try:
            return self._paths[state]
        except KeyError as exc:
            raise AssetValidationError(f"Unknown animation state: {state}") from exc

    def frame(self, state: str, index: int, facing: int = 1) -> QPixmap:
        paths = self.paths(state)
        frame_index = index % len(paths)
        direction = 1 if facing >= 0 else -1
        key = (state, frame_index, direction)
        if key in self._cache:
            return self._cache[key]

        pixmap = QPixmap(str(paths[frame_index]))
        if pixmap.isNull():
            raise AssetValidationError(f"Unreadable frame: {paths[frame_index]}")
        pixmap = pixmap.scaled(
            self.display_size,
            self.display_size,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        if direction < 0:
            pixmap = pixmap.transformed(
                QTransform().scale(-1, 1), Qt.SmoothTransformation
            )
        self._cache[key] = pixmap
        return pixmap


def _load_manifest(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as exc:
        raise AssetValidationError(f"unable to read manifest {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise AssetValidationError(f"invalid manifest JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise AssetValidationError("manifest must contain a JSON object")
    return value


def _positive_integer(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise AssetValidationError(f"manifest {field} must be a positive integer")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate DaJuZi animation assets")
    parser.add_argument("--audit", metavar="MANIFEST", required=True)
    try:
        arguments = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)

    manifest_path = Path(arguments.audit)
    frames_root = manifest_path.parent / "frames"
    try:
        library = AnimationLibrary(frames_root, manifest_path=manifest_path)
    except AssetValidationError as exc:
        print(f"Asset audit failed: {exc}", file=sys.stderr)
        return 1

    frame_count = sum(len(library.paths(state)) for state in library.specs)
    print(f"{len(library.specs)} states, {frame_count} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
