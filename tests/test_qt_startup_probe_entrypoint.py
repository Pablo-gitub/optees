from __future__ import annotations

import sys
import types

from optees import main


def _module(name: str, **attributes) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    return module


def test_qt_startup_probe_builds_the_window_without_showing_it(monkeypatch, capsys):
    events: list[str] = []

    class FakeApplication:
        def __init__(self, argv):
            events.append(f"application {argv[1:]}")

        def setWindowIcon(self, _icon):
            events.append("icon")

        def platformName(self):
            return "offscreen"

        def exec(self):
            events.append("exec")
            return 1

    class FakeWindow:
        def __init__(self):
            events.append("window")

        def show(self):
            events.append("show")

        def close(self):
            events.append("close")

    fakes = {
        "PySide6": _module("PySide6"),
        "PySide6.QtCore": _module("PySide6.QtCore", qVersion=lambda: "6.12.1"),
        "PySide6.QtGui": _module("PySide6.QtGui", QIcon=lambda path: path),
        "PySide6.QtWidgets": _module("PySide6.QtWidgets", QApplication=FakeApplication),
        "optees.core.assets": _module("optees.core.assets", asset=lambda path: path),
        "optees.core.theme": _module(
            "optees.core.theme",
            is_dark_mode=lambda: False,
            theme=types.SimpleNamespace(
                install_global_theme=lambda _app: events.append("theme")
            ),
        ),
        "optees.presentation.main_window": _module(
            "optees.presentation.main_window", MainWindow=FakeWindow
        ),
    }
    for name, module in fakes.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(main.importlib.util, "find_spec", lambda name: object())
    # setenv records the original state, so the probe's change is undone after the test.
    monkeypatch.setenv("OPTEES_DISABLE_UPDATE_CHECK", "0")

    assert main.main(["--qt-startup-probe"]) == 0
    assert events == ["application []", "theme", "icon", "window", "close"]
    assert main.os.environ["OPTEES_DISABLE_UPDATE_CHECK"] == "1"
    assert capsys.readouterr().out.strip() == (
        "Qt startup probe passed: Qt 6.12.1, platform offscreen"
    )
