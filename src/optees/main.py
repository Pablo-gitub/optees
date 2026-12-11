# src/optees/main.py
import importlib.util
import logging
import os
import sys


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments == ["--update-probe"]:
        from optees.data.adapters.github.update_provider_adapter import (
            GitHubUpdateProvider,
        )

        release = GitHubUpdateProvider(
            api_token=os.getenv("GITHUB_TOKEN"),
        ).get_latest_release()
        if not release.tag_name:
            raise RuntimeError("The GitHub update endpoint returned no release tag.")
        print(f"GitHub update endpoint reachable: {release.tag_name}")
        return 0
    if len(arguments) == 2 and arguments[0] == "--set-export-directory":
        from optees.data.adapters.settings import LocalExportSettings

        LocalExportSettings().set_directory(arguments[1])
        return 0
    if arguments and arguments[0] == "--local-server":
        from optees.local_server import main as server_main

        return server_main(arguments[1:])
    if arguments and arguments[0] == "--mcp-server":
        from optees.mcp_entrypoint import main as mcp_main

        mcp_main()
        return 0
    if arguments == ["--qt-startup-probe"]:
        # Release builds run this with QT_QPA_PLATFORM=offscreen to prove that
        # the packaged Qt libraries load and the main window can be built.
        os.environ["OPTEES_DISABLE_UPDATE_CHECK"] = "1"
        return _run_desktop([], probe=True)
    return _run_desktop(arguments, probe=False)


def _run_desktop(arguments: list[str], *, probe: bool) -> int:
    logging.basicConfig(level=os.getenv("OPTEES_LOG", "WARNING").upper())
    if importlib.util.find_spec("PySide6") is None:
        print(
            "The optional desktop dependency is missing. Install optees[desktop].",
            file=sys.stderr,
        )
        return 2
    from PySide6.QtCore import qVersion
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from optees.core.assets import asset
    from optees.core.theme import is_dark_mode, theme
    from optees.presentation.main_window import MainWindow

    app = QApplication([sys.argv[0], *arguments])
    theme.install_global_theme(app)
    variant = "dark" if is_dark_mode() else "light"
    app.setWindowIcon(QIcon(str(asset(f"logo/{variant}/appicon_256.png"))))
    win = MainWindow()
    if probe:
        print(f"Qt startup probe passed: Qt {qVersion()}, platform {app.platformName()}")
        win.close()
        return 0
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
