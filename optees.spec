# optees.spec
# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for Optees.
# Run from the project root:
#   pyinstaller optees.spec --noconfirm
#
# Produces:
#   dist/optees/          (Windows & Linux — onedir)
#   dist/optees.app/      (macOS — .app bundle, additionally)

import sys
from pathlib import Path

from PyInstaller.utils.hooks import get_package_paths

_project_root = Path(SPECPATH).resolve()
sys.path.insert(0, str(_project_root / "src"))

from optees.core.build_metadata import macos_info_plist, windows_version_info_text

# ---------------------------------------------------------------------------
# Platform icon
# ---------------------------------------------------------------------------
_icon = (
    "src/optees/assets/logo/dark/optees.ico"    if sys.platform == "win32"  else
    "src/optees/assets/logo/dark/optees.icns"   if sys.platform == "darwin" else
    "src/optees/assets/logo/dark/appicon_256.png"
)

_version_file = None
if sys.platform == "win32":
    _version_file = _project_root / "build" / "windows" / "version_info.txt"
    _version_file.parent.mkdir(parents=True, exist_ok=True)
    _version_file.write_text(windows_version_info_text(), encoding="utf-8")

# The Windows OR-Tools wheel stores its complete native dependency set under
# ortools/.libs. That directory is not a normal DLL search path, so PyInstaller
# can otherwise miss ortools.dll or resolve same-named dependencies from the
# build runner. Collect the wheel-owned files explicitly and verify their
# presence before Analysis starts.
_ortools_libs = []
if sys.platform == "win32":
    _ortools_package_dir = Path(get_package_paths("ortools")[1])
    _ortools_libs_dir = _ortools_package_dir / ".libs"
    _ortools_libs = sorted(
        path for path in _ortools_libs_dir.glob("*") if path.is_file()
    )
    if not any(path.name.lower() == "ortools.dll" for path in _ortools_libs):
        raise SystemExit(
            "optees.spec: ortools.dll was not found in "
            f"{_ortools_libs_dir}; contents: {[path.name for path in _ortools_libs]}"
        )

# PyInstaller's built-in pyi_rth_mplconfig.py gives Matplotlib a new temporary
# config directory in every process, so each packaged start rebuilds the font
# cache. The rthooks.dat in this project hook directory claims the
# ``matplotlib`` module first, so PyInstaller runs Optees' replacement, which
# keeps a per-user cache keyed by version and bundle location. A custom
# ``runtime_hooks`` entry would not work: those run before PyInstaller's own
# hooks, which would then overwrite MPLCONFIGDIR.
_hooks_dir = _project_root / "packaging" / "pyinstaller" / "hooks"
_optees_mpl_rthook = "pyi_rth_optees_mplconfig.py"
_pyinstaller_mpl_rthook = "pyi_rth_mplconfig.py"

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
_entry_scripts = [
    "src/optees/main.py",
    "src/optees/mcp_server.py",
]
if sys.platform == "win32":
    # Keep the headless service on a console-subsystem executable. The GUI
    # launches it with CREATE_NO_WINDOW, while CI can capture startup errors.
    _entry_scripts.append("src/optees/local_server.py")

a = Analysis(
    _entry_scripts,
    pathex=["src"],
    binaries=[(str(path), ".") for path in _ortools_libs],
    datas=[
        # Bundle the entire assets directory; assets.py resolves it
        # at runtime via sys._MEIPASS / "assets" / rel.
        ("src/optees/assets", "assets"),
    ],
    hiddenimports=[
        # PySide6 SVG support — often missed by static analysis
        "PySide6.QtSvg",
        "PySide6.QtSvgWidgets",
        # SciPy / HiGHS internals
        "scipy._lib.messagestream",
        "scipy.linalg",
        "scipy.linalg.cython_blas",
        "scipy.linalg.cython_lapack",
        "scipy.optimize._highspy",
        "scipy.optimize._linprog_highs",
        # Matplotlib selects non-default output backends dynamically. Agg is
        # imported directly by the renderers, while SVG must be explicit for
        # frozen builds.
        "matplotlib.backends.backend_svg",
        # Forecasting backend selected through a runtime method registry.
        "statsmodels.tsa.holtwinters",
        # Markdown extensions loaded by name at runtime
        "markdown.extensions.tables",
        "markdown.extensions.fenced_code",
        # Optional local solver service, dispatched by the packaged GUI binary.
        "optees.local_server",
        "optees.interfaces.http.local_api",
    ],
    hookspath=[str(_hooks_dir)],
    runtime_hooks=[],
    excludes=["tkinter", "_tkinter"],
    noarchive=False,
)

# PyInstaller warns that it skips its own Matplotlib runtime hook; that is the
# intended override. Fail the build if a PyInstaller upgrade stops honouring it.
_runtime_hooks = {Path(script[1]).name for script in a.scripts}
if (
    _optees_mpl_rthook not in _runtime_hooks
    or _pyinstaller_mpl_rthook in _runtime_hooks
):
    raise SystemExit(
        f"optees.spec: {_optees_mpl_rthook} must replace PyInstaller's "
        f"{_pyinstaller_mpl_rthook}; runtime hooks: {sorted(_runtime_hooks)}"
    )

if _ortools_libs:
    # Analysis may have discovered same-named DLLs elsewhere on the runner.
    # Remove every competing destination and make the wheel copies authoritative.
    _ortools_names = {path.name.lower() for path in _ortools_libs}
    a.binaries = [
        entry
        for entry in a.binaries
        if Path(entry[0]).name.lower() not in _ortools_names
    ]
    a.binaries += [
        (path.name, str(path), "BINARY") for path in _ortools_libs
    ]

pyz = PYZ(a.pure)

# Analysis prepends PyInstaller runtime hooks to ``a.scripts``. Select each
# application entry point by source path and retain every runtime hook instead
# of relying on unstable table-of-contents positions.
_main_entry = (_project_root / "src" / "optees" / "main.py").resolve()
_mcp_entry = (_project_root / "src" / "optees" / "mcp_server.py").resolve()
_application_entries = {_main_entry, _mcp_entry}
if sys.platform == "win32":
    _server_entry = (_project_root / "src" / "optees" / "local_server.py").resolve()
    _application_entries.add(_server_entry)


def _scripts_for(entrypoint):
    selected = [
        script
        for script in a.scripts
        if Path(script[1]).resolve() not in _application_entries
        or Path(script[1]).resolve() == entrypoint
    ]
    if not any(Path(script[1]).resolve() == entrypoint for script in selected):
        raise SystemExit(f"optees.spec: missing entry point {entrypoint}")
    return selected


_gui_scripts = _scripts_for(_main_entry)
_mcp_scripts = _scripts_for(_mcp_entry)
if sys.platform == "win32":
    _server_scripts = _scripts_for(_server_entry)

# ---------------------------------------------------------------------------
# Executable
# ---------------------------------------------------------------------------
exe = EXE(
    pyz,
    _gui_scripts,
    [],
    exclude_binaries=True,
    name="optees",
    debug=False,
    strip=False,
    upx=False,          # UPX can break PySide6 binaries on some platforms
    console=False,      # no terminal window for a GUI app
    icon=_icon,
    version=str(_version_file) if _version_file is not None else None,
)

_executables = [exe]
mcp_exe = EXE(
    pyz,
    _mcp_scripts,
    [],
    exclude_binaries=True,
    name="optees-mcp",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    icon=_icon,
    version=str(_version_file) if _version_file is not None else None,
)
_executables.append(mcp_exe)
if sys.platform == "win32":
    server_exe = EXE(
        pyz,
        _server_scripts,
        [],
        exclude_binaries=True,
        name="optees-server",
        debug=False,
        strip=False,
        upx=False,
        console=True,
        icon=_icon,
        version=str(_version_file),
    )
    _executables.append(server_exe)

# ---------------------------------------------------------------------------
# Collected directory (all platforms)
# ---------------------------------------------------------------------------
coll = COLLECT(
    *_executables,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="optees",
)

# ---------------------------------------------------------------------------
# macOS .app bundle
# ---------------------------------------------------------------------------
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="optees.app",
        icon="src/optees/assets/logo/dark/optees.icns",
        bundle_identifier="com.paolopietrelli.optees",
        info_plist=macos_info_plist(),
    )
