"""Persistent Matplotlib cache directory for native (PyInstaller) builds.

PyInstaller's stock ``pyi_rth_mplconfig`` runtime hook points ``MPLCONFIGDIR``
at a new temporary directory in every process, so each start of a packaged
executable rebuilds Matplotlib's font cache. Native builds replace that hook
with ``packaging/pyinstaller/hooks/rthooks/pyi_rth_optees_mplconfig.py``, which
calls :func:`configure_frozen_matplotlib_cache` before any application code.

The cache lives in the per-user Optees cache root (the same one that holds
update staging) under ``matplotlib/<version>-<bundle hash>``. Matplotlib stores
absolute font paths from inside the bundle, so the key changes whenever the
application version or the bundle location changes.

A runtime hook imports this module before the application starts: keep it free
of third-party and application imports, and never write to standard output,
which carries the MCP protocol.
"""

from __future__ import annotations

import atexit
import hashlib
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Mapping, MutableMapping
from pathlib import Path

MPLCONFIGDIR = "MPLCONFIGDIR"
CACHE_SUBDIRECTORY = "matplotlib"
_UNSAFE_KEY_CHARACTERS = re.compile(r"[^0-9A-Za-z._-]")


def user_cache_root(*, platform: str, environ: Mapping[str, str], home: Path) -> Path:
    """Return the per-user Optees cache root for ``platform`` (a ``sys.platform`` value)."""

    if platform == "win32":
        local_app_data = environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else home / "AppData" / "Local"
        return base / "Optees"
    if platform == "darwin":
        return home / "Library" / "Caches" / "Optees"
    # The XDG specification requires relative values to be ignored.
    xdg_cache_home = environ.get("XDG_CACHE_HOME", "")
    base = Path(xdg_cache_home) if os.path.isabs(xdg_cache_home) else home / ".cache"
    return base / "optees"


def bundle_cache_key(version: str, bundle_root: str | os.PathLike[str]) -> str:
    """Return a directory name unique to this application version and bundle location."""

    location = os.path.normcase(os.path.realpath(bundle_root))
    digest = hashlib.sha256(os.fsencode(location)).hexdigest()[:16]
    safe_version = _UNSAFE_KEY_CHARACTERS.sub("_", version) or "unknown"
    return f"{safe_version}-{digest}"


def is_transient_bundle(
    bundle_root: str | os.PathLike[str], environ: Mapping[str, str]
) -> bool:
    """Return whether the bundle runs from a location that changes between launches.

    An AppImage is mounted (or extracted) at a new ``APPDIR`` on every launch,
    and macOS App Translocation runs a quarantined app from a randomized path.
    A persistent cache would never be reused there and would only accumulate.
    """

    location = Path(os.path.realpath(bundle_root))
    appdir = environ.get("APPDIR")
    if appdir and location.is_relative_to(os.path.realpath(appdir)):
        return True
    return "AppTranslocation" in location.parts


def persistent_cache_directory(
    *,
    version: str,
    bundle_root: str | os.PathLike[str],
    platform: str,
    environ: Mapping[str, str],
    home: Path,
) -> Path | None:
    """Return the persistent cache directory, or ``None`` for a transient bundle."""

    if is_transient_bundle(bundle_root, environ):
        return None
    root = user_cache_root(platform=platform, environ=environ, home=home)
    return root / CACHE_SUBDIRECTORY / bundle_cache_key(version, bundle_root)


def prepare_writable_directory(path: Path) -> bool:
    """Create ``path`` if needed and prove that a file can be written in it."""

    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor, probe = tempfile.mkstemp(prefix=".write-probe-", dir=path)
        os.close(descriptor)
        os.unlink(probe)
    except OSError:
        return False
    return True


def configure_frozen_matplotlib_cache(
    *,
    version: str,
    bundle_root: str | os.PathLike[str],
    make_temporary_directory: Callable[[], str],
    environ: MutableMapping[str, str] | None = None,
    platform: str | None = None,
    home: Path | None = None,
    register_cleanup: Callable[..., object] = atexit.register,
) -> str | None:
    """Point Matplotlib at a persistent per-user cache and return the directory used.

    An ``MPLCONFIGDIR`` that is already set (by the user, or inherited from a
    parent Optees process) is kept unchanged. When the persistent directory is
    unavailable or not writable, fall back to PyInstaller's behaviour: a new
    temporary directory removed at exit. Return ``None`` and leave the
    environment unchanged if even that cannot be created, so Matplotlib applies
    its own fallback instead of the application failing to start.
    """

    environ = os.environ if environ is None else environ
    explicit = environ.get(MPLCONFIGDIR)
    if explicit:
        return explicit

    try:
        candidate = persistent_cache_directory(
            version=version,
            bundle_root=bundle_root,
            platform=sys.platform if platform is None else platform,
            environ=environ,
            home=Path.home() if home is None else home,
        )
    except (OSError, RuntimeError):
        # Path.home() raises RuntimeError when no home directory is known.
        candidate = None

    if candidate is not None and prepare_writable_directory(candidate):
        directory = str(candidate)
    else:
        try:
            directory = make_temporary_directory()
        except OSError:
            return None
        register_cleanup(shutil.rmtree, directory, ignore_errors=True)

    environ[MPLCONFIGDIR] = directory
    return directory
