from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

from optees import __version__
from optees.core.matplotlib_cache import persistent_cache_directory, user_cache_root


ROOT = Path(__file__).resolve().parents[2]
HOOKS_DIR = ROOT / "packaging" / "pyinstaller" / "hooks"
HOOK = HOOKS_DIR / "rthooks" / "pyi_rth_optees_mplconfig.py"

_DRIVER = """
import os, runpy, sys
sys.frozen = True
sys._MEIPASS = sys.argv[1]
runpy.run_path(sys.argv[2])
print(os.environ.get("MPLCONFIGDIR", ""))
"""

_STUB_TEMPFILE = """
import tempfile

def secure_mkdtemp():
    return tempfile.mkdtemp(prefix="pyi-stub-")
"""


def test_spec_replaces_pyinstallers_matplotlib_runtime_hook():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")

    assert '_hooks_dir = _project_root / "packaging" / "pyinstaller" / "hooks"' in spec
    assert "hookspath=[str(_hooks_dir)]" in spec
    assert '_optees_mpl_rthook = "pyi_rth_optees_mplconfig.py"' in spec
    assert '_pyinstaller_mpl_rthook = "pyi_rth_mplconfig.py"' in spec
    # The build fails if PyInstaller stops honouring the override.
    assert "_optees_mpl_rthook not in _runtime_hooks" in spec
    assert "or _pyinstaller_mpl_rthook in _runtime_hooks" in spec
    assert spec.index("_runtime_hooks = {") < spec.index("pyz = PYZ(")


def test_project_rthooks_map_matplotlib_to_the_optees_hook():
    mapping = ast.literal_eval((HOOKS_DIR / "rthooks.dat").read_text(encoding="utf-8"))

    assert mapping == {"matplotlib": ["pyi_rth_optees_mplconfig.py"]}
    assert HOOK.is_file()


def _run_hook(tmp_path: Path, home: Path, extra_env: dict[str, str] | None = None) -> str:
    stub = tmp_path / "stub"
    (stub / "_pyi_rth_utils").mkdir(parents=True, exist_ok=True)
    (stub / "_pyi_rth_utils" / "__init__.py").write_text("", encoding="utf-8")
    (stub / "_pyi_rth_utils" / "tempfile.py").write_text(_STUB_TEMPFILE, encoding="utf-8")
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"MPLCONFIGDIR", "APPDIR", "APPIMAGE", "XDG_CACHE_HOME"}
    }
    environment.update(
        {
            "PYTHONPATH": os.pathsep.join([str(stub), str(ROOT / "src")]),
            "HOME": str(home),
            "USERPROFILE": str(home),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            **(extra_env or {}),
        }
    )
    completed = subprocess.run(
        [sys.executable, "-c", _DRIVER, str(tmp_path / "bundle"), str(HOOK)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert completed.stderr == ""
    return completed.stdout.strip()


def test_runtime_hook_selects_the_persistent_cache(tmp_path: Path):
    home = tmp_path / "home"
    environ = {"LOCALAPPDATA": str(home / "AppData" / "Local")}
    expected = persistent_cache_directory(
        version=__version__,
        bundle_root=tmp_path / "bundle",
        platform=sys.platform,
        environ=environ,
        home=home,
    )

    selected = _run_hook(tmp_path, home)

    assert expected is not None
    assert Path(selected) == expected
    assert expected.is_dir()
    assert __version__ in expected.name


def test_runtime_hook_keeps_an_explicit_mplconfigdir(tmp_path: Path):
    home = tmp_path / "home"
    custom = tmp_path / "custom"

    selected = _run_hook(tmp_path, home, {"MPLCONFIGDIR": str(custom)})

    assert Path(selected) == custom
    assert not home.exists()


def test_runtime_hook_falls_back_to_pyinstallers_temporary_directory(tmp_path: Path):
    home = tmp_path / "home"
    blocked_root = user_cache_root(
        platform=sys.platform,
        environ={"LOCALAPPDATA": str(home / "AppData" / "Local")},
        home=home,
    )
    blocked_root.parent.mkdir(parents=True)
    blocked_root.write_text("not a directory", encoding="utf-8")

    selected = _run_hook(tmp_path, home)

    assert Path(selected).name.startswith("pyi-stub-")
    # Like PyInstaller's hook, the temporary directory is removed at exit.
    assert not Path(selected).exists()
