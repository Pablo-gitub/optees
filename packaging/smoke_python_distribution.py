from __future__ import annotations

import importlib
import importlib.util
import json
import os
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path


# PySide6.QtCore loads the shiboken and QtCore native libraries; QtGui is left
# out because it needs system graphics libraries on Linux runners.
PROFILE_IMPORTS = {
    "core": (),
    "local-service": ("fastapi", "pydantic", "uvicorn", "matplotlib"),
    "mcp": ("mcp", "pydantic", "matplotlib"),
    "desktop": ("PySide6", "PySide6.QtCore", "certifi", "matplotlib", "markdown"),
    "all": ("PySide6", "PySide6.QtCore", "fastapi", "mcp", "matplotlib"),
}


def main(argv: list[str] | None = None) -> int:
    if not argv or len(argv) != 1 or argv[0] not in PROFILE_IMPORTS:
        raise SystemExit("usage: smoke_python_distribution.py PROFILE")
    profile = argv[0]
    with tempfile.TemporaryDirectory(prefix="optees-wheel-smoke-") as directory:
        os.environ.setdefault("MPLCONFIGDIR", directory)
        for module_name in PROFILE_IMPORTS[profile]:
            importlib.import_module(module_name)

        if profile == "core":
            for module_name in ("PySide6", "fastapi", "mcp", "matplotlib"):
                if importlib.util.find_spec(module_name) is not None:
                    raise RuntimeError(f"Core environment unexpectedly contains {module_name}.")
            # On Windows the desktop launcher is a GUI program without a
            # standard error stream, so its diagnostic is checked as a module.
            _require_missing_extra(
                directory,
                [sys.executable, "-m", "optees.main"],
                "Install optees[desktop].",
            )
            _require_missing_extra(
                directory,
                [installed_script("optees-server")],
                "Install optees[local-service].",
                environment={
                    "OPTEES_LOCAL_SERVER_TOKEN": "distribution-smoke-" + "x" * 32,
                },
            )
            _require_missing_extra(
                directory,
                [installed_script("optees-mcp")],
                "Install optees[mcp].",
            )

        cli = installed_script("optees-cli")
        completed = subprocess.run(
            [cli, "list-capabilities"],
            cwd=Path(directory),
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(completed.stdout)
        if payload.get("contract_version") != "1" or len(payload.get("capabilities", [])) != 16:
            raise RuntimeError("Installed CLI did not expose the expected capability inventory.")
        forecasting = next(
            item for item in payload["capabilities"] if item["id"] == "ml.forecasting.univariate"
        )
        solved = subprocess.run(
            [cli, "solve", "ml.forecasting.univariate"],
            cwd=Path(directory),
            input=json.dumps(forecasting["example_problem"]),
            check=True,
            capture_output=True,
            text=True,
        )
        result = json.loads(solved.stdout)
        if result.get("validation", {}).get("status") != "verified":
            raise RuntimeError("Installed CLI did not return an independently verified solve.")
    print(json.dumps({"ok": True, "profile": profile, "capabilities": 16}))
    return 0


def installed_script(name: str) -> str:
    """Return a console script that pip installed for the running interpreter."""

    directory = Path(sysconfig.get_path("scripts"))
    path = directory / (name + (".exe" if os.name == "nt" else ""))
    if not path.is_file():
        raise RuntimeError(f"Console script {name} is not installed in {directory}.")
    return str(path)


def _require_missing_extra(
    directory: str,
    command: list[str],
    expected_hint: str,
    *,
    environment: dict[str, str] | None = None,
) -> None:
    process_environment = dict(os.environ)
    process_environment.update(environment or {})
    completed = subprocess.run(
        command,
        cwd=Path(directory),
        env=process_environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    if completed.returncode != 2 or expected_hint not in completed.stderr:
        raise RuntimeError(
            f"{' '.join(command)} did not return its bounded missing-extra diagnostic: "
            f"exit={completed.returncode}, stderr={completed.stderr!r}"
        )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
