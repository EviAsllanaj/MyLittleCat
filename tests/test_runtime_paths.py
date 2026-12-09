from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from dajuzhi.runtime_paths import RuntimePaths


def test_source_mode_uses_project_assets_and_project_data(tmp_path):
    paths = RuntimePaths.resolve(
        source_project_root=tmp_path,
        frozen=False,
        bundle_root=None,
        local_app_data=tmp_path / "local",
    )

    assert paths.asset_root == tmp_path
    assert paths.data_root == tmp_path / "data"


def test_frozen_mode_reads_bundle_and_writes_local_app_data(tmp_path):
    bundle = tmp_path / "bundle"
    local = tmp_path / "local"

    paths = RuntimePaths.resolve(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=bundle,
        local_app_data=local,
    )

    assert paths.asset_root == bundle
    assert paths.data_root == local / "MyLittleCat"


@pytest.mark.parametrize("frozen", [False, True])
def test_explicit_project_override_keeps_legacy_combined_roots(tmp_path, frozen):
    override = tmp_path / "override"

    paths = RuntimePaths.resolve(
        source_project_root=tmp_path / "source",
        frozen=frozen,
        bundle_root=tmp_path / "bundle" if frozen else None,
        local_app_data=tmp_path / "local" if frozen else None,
        project_override=override,
    )

    assert paths.asset_root == override
    assert paths.data_root == override / "data"


def test_override_does_not_require_frozen_runtime_roots(tmp_path):
    override = tmp_path / "override"

    paths = RuntimePaths.resolve(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=None,
        local_app_data=None,
        project_override=override,
    )

    assert paths == RuntimePaths(override, override / "data")


def test_frozen_mode_requires_bundle_root(tmp_path):
    with pytest.raises(RuntimeError, match="bundle root"):
        RuntimePaths.resolve(
            source_project_root=tmp_path,
            frozen=True,
            bundle_root=None,
            local_app_data=tmp_path / "local",
        )


def test_frozen_mode_requires_local_app_data(tmp_path):
    with pytest.raises(RuntimeError, match="local app data"):
        RuntimePaths.resolve(
            source_project_root=tmp_path,
            frozen=True,
            bundle_root=tmp_path / "bundle",
            local_app_data=None,
        )


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        ("source_project_root", object()),
        ("bundle_root", object()),
        ("local_app_data", object()),
        ("project_override", object()),
    ],
)
def test_resolve_rejects_non_path_like_roots(tmp_path, argument, value):
    arguments = {
        "source_project_root": tmp_path / "source",
        "frozen": True,
        "bundle_root": tmp_path / "bundle",
        "local_app_data": tmp_path / "local",
        "project_override": None,
    }
    arguments[argument] = value

    with pytest.raises(TypeError, match=argument):
        RuntimePaths.resolve(**arguments)


def test_current_runtime_uses_configured_local_app_data(tmp_path):
    paths = RuntimePaths.resolve_current(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=tmp_path / "bundle",
        environ={"LOCALAPPDATA": str(tmp_path / "configured-local")},
        home=tmp_path / "unused-home",
    )

    assert paths.data_root == tmp_path / "configured-local" / "MyLittleCat"


def test_current_runtime_falls_back_to_home_when_local_app_data_is_missing(tmp_path):
    paths = RuntimePaths.resolve_current(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=tmp_path / "bundle",
        environ={},
        home=tmp_path / "home",
    )

    assert paths.data_root == tmp_path / "home" / "AppData" / "Local" / "MyLittleCat"


def test_current_runtime_falls_back_when_local_app_data_is_relative(tmp_path):
    paths = RuntimePaths.resolve_current(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=tmp_path / "bundle",
        environ={"LOCALAPPDATA": "."},
        home=tmp_path / "home",
    )

    assert paths.data_root == tmp_path / "home" / "AppData" / "Local" / "MyLittleCat"


def test_current_runtime_rejects_relative_local_app_data_and_home(tmp_path):
    with pytest.raises(RuntimeError, match="writable root"):
        RuntimePaths.resolve_current(
            source_project_root=tmp_path / "source",
            frozen=True,
            bundle_root=tmp_path / "bundle",
            environ={"LOCALAPPDATA": "."},
            home=Path("relative-home"),
        )


def test_current_frozen_runtime_reports_missing_bundle_before_home_fallback(tmp_path):
    with pytest.raises(RuntimeError, match="bundle root"):
        RuntimePaths.resolve_current(
            source_project_root=tmp_path / "source",
            frozen=True,
            bundle_root=None,
            environ={},
            home=None,
        )


def test_current_frozen_runtime_requires_a_valid_home_fallback(tmp_path):
    with pytest.raises(RuntimeError, match="writable root"):
        RuntimePaths.resolve_current(
            source_project_root=tmp_path / "source",
            frozen=True,
            bundle_root=tmp_path / "bundle",
            environ={},
            home=None,
        )


def test_runtime_paths_are_immutable(tmp_path):
    paths = RuntimePaths(tmp_path, tmp_path / "data")

    with pytest.raises(FrozenInstanceError):
        paths.data_root = tmp_path / "other"
