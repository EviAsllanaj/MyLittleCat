from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
from os import PathLike
from pathlib import Path
import sys
from typing import Any


_UNSET = object()
PathValue = str | PathLike[str]


def _as_path(value: Any, name: str) -> Path:
    try:
        raw_value = os.fspath(value)
        path = Path(raw_value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be path-like") from exc
    if not raw_value:
        raise ValueError(f"{name} must not be empty")
    return path


def _optional_path(value: Any, name: str) -> Path | None:
    return None if value is None else _as_path(value, name)


def _absolute_path(value: Any, name: str) -> Path:
    path = _as_path(value, name)
    if not path.is_absolute():
        raise ValueError(f"{name} must be absolute")
    return path


@dataclass(frozen=True, slots=True)
class RuntimePaths:
    asset_root: Path
    data_root: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "asset_root", _as_path(self.asset_root, "asset_root"))
        object.__setattr__(self, "data_root", _as_path(self.data_root, "data_root"))

    @classmethod
    def resolve(
        cls,
        source_project_root: PathValue,
        frozen: bool,
        bundle_root: PathValue | None,
        local_app_data: PathValue | None,
        project_override: PathValue | None = None,
    ) -> RuntimePaths:
        source_root = _as_path(source_project_root, "source_project_root")
        bundle = _optional_path(bundle_root, "bundle_root")
        local = _optional_path(local_app_data, "local_app_data")
        override = _optional_path(project_override, "project_override")
        if not isinstance(frozen, bool):
            raise TypeError("frozen must be a bool")

        if override is not None:
            return cls(override, override / "data")
        if not frozen:
            return cls(source_root, source_root / "data")
        if bundle is None:
            raise RuntimeError("frozen runtime bundle root is unavailable")
        if local is None:
            raise RuntimeError("frozen runtime local app data root is unavailable")
        return cls(bundle, local / "MyLittleCat")

    @classmethod
    def resolve_current(
        cls,
        source_project_root: PathValue,
        project_override: PathValue | None = None,
        *,
        frozen: bool | None = None,
        bundle_root: PathValue | None | object = _UNSET,
        environ: Mapping[str, str] | None = None,
        home: PathValue | object = _UNSET,
    ) -> RuntimePaths:
        is_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
        bundle = (
            getattr(sys, "_MEIPASS", None)
            if bundle_root is _UNSET
            else bundle_root
        )

        if project_override is None and is_frozen:
            bundle = _optional_path(bundle, "bundle_root")
            if bundle is None:
                raise RuntimeError("frozen runtime bundle root is unavailable")

        if project_override is not None or not is_frozen:
            return cls.resolve(
                source_project_root=source_project_root,
                frozen=is_frozen,
                bundle_root=bundle,
                local_app_data=None,
                project_override=project_override,
            )

        environment = os.environ if environ is None else environ
        configured_local_app_data = environment.get("LOCALAPPDATA")
        try:
            local_app_data = (
                _absolute_path(configured_local_app_data, "LOCALAPPDATA")
                if configured_local_app_data
                else None
            )
        except (TypeError, ValueError):
            local_app_data = None
        if local_app_data is None:
            try:
                home_value = Path.home() if home is _UNSET else home
                home_root = _absolute_path(home_value, "home")
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                raise RuntimeError(
                    "frozen runtime writable root is unavailable: "
                    "LOCALAPPDATA and a valid home directory are missing"
                ) from exc
            local_app_data = home_root / "AppData" / "Local"

        return cls.resolve(
            source_project_root=source_project_root,
            frozen=is_frozen,
            bundle_root=bundle,
            local_app_data=local_app_data,
        )
