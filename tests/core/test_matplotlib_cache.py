from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from optees.core import matplotlib_cache
from optees.core.matplotlib_cache import (
    MPLCONFIGDIR,
    bundle_cache_key,
    configure_frozen_matplotlib_cache,
    persistent_cache_directory,
    user_cache_root,
)


class _TemporaryDirectories:
    def __init__(self, root: Path) -> None:
        self._root = root
        self.created: list[str] = []
        self.cleanups: list[tuple[object, tuple[object, ...], dict[str, object]]] = []

    def make(self) -> str:
        path = self._root / f"temporary-{len(self.created)}"
        path.mkdir(parents=True)
        self.created.append(str(path))
        return str(path)

    def register(self, function: object, *args: object, **kwargs: object) -> None:
        self.cleanups.append((function, args, kwargs))


@pytest.fixture
def temporary(tmp_path: Path) -> _TemporaryDirectories:
    return _TemporaryDirectories(tmp_path / "tmp")


def _configure(
    environ: dict[str, str],
    home: Path,
    temporary: _TemporaryDirectories,
    *,
    bundle_root: Path,
    platform: str = "linux",
    version: str = "1.2.3rc1",
) -> str | None:
    return configure_frozen_matplotlib_cache(
        version=version,
        bundle_root=bundle_root,
        make_temporary_directory=temporary.make,
        environ=environ,
        platform=platform,
        home=home,
        register_cleanup=temporary.register,
    )


@pytest.mark.parametrize(
    ("platform", "environ", "expected"),
    [
        ("darwin", {}, Path("home/Library/Caches/Optees")),
        ("win32", {"LOCALAPPDATA": "local"}, Path("local/Optees")),
        ("win32", {}, Path("home/AppData/Local/Optees")),
        ("linux", {}, Path("home/.cache/optees")),
        ("linux", {"XDG_CACHE_HOME": "relative/cache"}, Path("home/.cache/optees")),
    ],
)
def test_cache_root_follows_the_optees_per_user_cache_layout(platform, environ, expected):
    assert user_cache_root(platform=platform, environ=environ, home=Path("home")) == expected


def test_cache_root_uses_an_absolute_xdg_cache_home(tmp_path: Path):
    environ = {"XDG_CACHE_HOME": str(tmp_path / "xdg")}

    root = user_cache_root(platform="linux", environ=environ, home=Path("home"))

    assert root == tmp_path / "xdg" / "optees"


def test_cache_key_changes_with_version_and_bundle_location(tmp_path: Path):
    bundle = tmp_path / "Applications" / "optees.app"
    moved = tmp_path / "Downloads" / "optees.app"

    key = bundle_cache_key("0.11.1rc2", bundle)

    assert key == bundle_cache_key("0.11.1rc2", bundle)
    assert key.startswith("0.11.1rc2-")
    assert key != bundle_cache_key("0.11.1", bundle)
    assert key != bundle_cache_key("0.11.1rc2", moved)


def test_cache_key_keeps_only_path_safe_version_characters(tmp_path: Path):
    key = bundle_cache_key("1.0/../x y", tmp_path)

    assert "/" not in key and " " not in key
    assert key.startswith("1.0_.._x_y-")


def test_frozen_build_uses_a_persistent_per_version_cache(tmp_path: Path, temporary):
    home = tmp_path / "home"
    bundle = tmp_path / "opt" / "optees" / "_internal"
    environ: dict[str, str] = {}

    selected = _configure(environ, home, temporary, bundle_root=bundle)

    expected = home / ".cache" / "optees" / "matplotlib" / bundle_cache_key("1.2.3rc1", bundle)
    assert selected == str(expected)
    assert environ[MPLCONFIGDIR] == str(expected)
    assert expected.is_dir()
    assert list(expected.iterdir()) == []  # the write probe is removed
    assert temporary.created == [] and temporary.cleanups == []

    # A second process of the same bundle reuses the cache.
    assert _configure({}, home, temporary, bundle_root=bundle) == str(expected)


def test_explicit_mplconfigdir_is_respected(tmp_path: Path, temporary):
    home = tmp_path / "home"
    environ = {MPLCONFIGDIR: str(tmp_path / "custom")}

    selected = _configure(environ, home, temporary, bundle_root=tmp_path / "bundle")

    assert selected == str(tmp_path / "custom")
    assert environ == {MPLCONFIGDIR: str(tmp_path / "custom")}
    assert not home.exists()
    assert temporary.created == []


def test_empty_mplconfigdir_is_treated_as_unset(tmp_path: Path, temporary):
    environ = {MPLCONFIGDIR: ""}

    selected = _configure(environ, tmp_path / "home", temporary, bundle_root=tmp_path / "b")

    assert selected is not None and selected.startswith(str(tmp_path / "home"))
    assert environ[MPLCONFIGDIR] == selected


def test_unwritable_cache_root_falls_back_to_a_removed_temporary_directory(
    tmp_path: Path, temporary
):
    home = tmp_path / "home"
    blocked_root = home / ".cache" / "optees"
    blocked_root.parent.mkdir(parents=True)
    blocked_root.write_text("not a directory", encoding="utf-8")
    environ: dict[str, str] = {}

    selected = _configure(environ, home, temporary, bundle_root=tmp_path / "bundle")

    assert temporary.created == [selected]
    assert environ[MPLCONFIGDIR] == selected
    assert temporary.cleanups == [(shutil.rmtree, (selected,), {"ignore_errors": True})]


def test_failed_write_probe_falls_back_to_a_temporary_directory(
    tmp_path: Path, temporary, monkeypatch
):
    def refuse(*args, **kwargs):
        raise PermissionError("read-only cache")

    monkeypatch.setattr(matplotlib_cache.tempfile, "mkstemp", refuse)
    environ: dict[str, str] = {}

    selected = _configure(environ, tmp_path / "home", temporary, bundle_root=tmp_path / "b")

    assert temporary.created == [selected]
    assert environ[MPLCONFIGDIR] == selected


def test_unknown_home_directory_falls_back_to_a_temporary_directory(
    tmp_path: Path, temporary, monkeypatch
):
    def no_home() -> Path:
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(matplotlib_cache.Path, "home", staticmethod(no_home))
    environ: dict[str, str] = {}

    selected = configure_frozen_matplotlib_cache(
        version="1.0",
        bundle_root=tmp_path / "bundle",
        make_temporary_directory=temporary.make,
        environ=environ,
        platform="linux",
        register_cleanup=temporary.register,
    )

    assert temporary.created == [selected]


def test_temporary_directory_failure_leaves_matplotlib_to_its_own_fallback(
    tmp_path: Path, monkeypatch
):
    def refuse(*args, **kwargs):
        raise PermissionError("read-only cache")

    def no_temporary_directory() -> str:
        raise OSError("no temporary directory")

    monkeypatch.setattr(matplotlib_cache.tempfile, "mkstemp", refuse)
    environ: dict[str, str] = {}

    selected = configure_frozen_matplotlib_cache(
        version="1.0",
        bundle_root=tmp_path / "bundle",
        make_temporary_directory=no_temporary_directory,
        environ=environ,
        platform="linux",
        home=tmp_path / "home",
        register_cleanup=lambda *args, **kwargs: None,
    )

    assert selected is None
    assert environ == {}


def test_appimage_mount_keeps_the_temporary_cache(tmp_path: Path, temporary):
    mount = tmp_path / ".mount_opteesAbC123"
    environ = {"APPDIR": str(mount), "APPIMAGE": str(tmp_path / "optees.AppImage")}

    assert (
        persistent_cache_directory(
            version="1.0",
            bundle_root=mount / "_internal",
            platform="linux",
            environ=environ,
            home=tmp_path / "home",
        )
        is None
    )
    selected = _configure(environ, tmp_path / "home", temporary, bundle_root=mount / "_internal")

    assert temporary.created == [selected]
    assert not (tmp_path / "home").exists()


def test_unrelated_appdir_does_not_disable_the_persistent_cache(tmp_path: Path):
    environ = {"APPDIR": str(tmp_path / "some-other-appimage")}

    directory = persistent_cache_directory(
        version="1.0",
        bundle_root=tmp_path / "opt" / "optees" / "_internal",
        platform="linux",
        environ=environ,
        home=tmp_path / "home",
    )

    assert directory is not None


def test_translocated_macos_bundle_keeps_the_temporary_cache(tmp_path: Path):
    bundle = (
        tmp_path / "T" / "AppTranslocation" / "6F1B" / "d" / "optees.app" / "Contents" / "Frameworks"
    )

    directory = persistent_cache_directory(
        version="1.0",
        bundle_root=bundle,
        platform="darwin",
        environ={},
        home=tmp_path / "home",
    )

    assert directory is None
