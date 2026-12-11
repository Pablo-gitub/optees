from __future__ import annotations

import argparse
import email.parser
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath


OPTIONAL_CORE_DEPENDENCIES = {
    "certifi",
    "fastapi",
    "markdown",
    "matplotlib",
    "mcp",
    "pydantic",
    "pyside6",
    "uvicorn",
}
REQUIRED_EXTRAS = {"all", "desktop", "dev", "local-service", "mcp", "plot", "test"}
REQUIRED_ENTRY_POINTS = {
    "optees",
    "optees-cli",
    "optees-mcp",
    "optees-ollama-chat",
    "optees-server",
}
REQUIRED_ENTRY_POINT_TARGETS = {
    "optees-mcp = optees.mcp_entrypoint:main",
}
REQUIRED_LICENSE_EXPRESSION = "Apache-2.0"
REQUIRED_PROJECT_URLS = {"Homepage", "Documentation", "Source", "Issues", "Changelog"}
PYPI_DESCRIPTION_PATH = "packaging/pypi/README.md"
_MARKDOWN_TARGET = re.compile(r"\]\(\s*<?([^)\s>]+)")
_HTML_TARGET = re.compile(r"""\b(?:href|src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate built Optees Python distributions.")
    parser.add_argument("artifact_directory", type=Path)
    parser.add_argument(
        "--rebuild-sdist",
        action="store_true",
        help="Build a second wheel from the sdist and compare its payload.",
    )
    parser.add_argument(
        "--expected-version",
        help="Release tag or version that the built files must carry after PEP 440 normalization.",
    )
    args = parser.parse_args(argv)

    wheel = _exactly_one(args.artifact_directory, "optees-*.whl")
    source = _exactly_one(args.artifact_directory, "optees-*.tar.gz")
    version = _validate_wheel(wheel)
    _validate_sdist(source, version)
    if args.expected_version is not None:
        _validate_expected_version(version, args.expected_version)
    if args.rebuild_sdist:
        _rebuild_and_compare(source, wheel)
    print(json.dumps({"ok": True, "version": version, "wheel": wheel.name, "sdist": source.name}))
    return 0


def _exactly_one(directory: Path, pattern: str) -> Path:
    matches = sorted(directory.glob(pattern))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one {pattern} in {directory}, found {len(matches)}.")
    return matches[0]


def _validate_wheel(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        _reject_unsafe_or_generated(names, archive_name=path.name)
        metadata_name = _exact_member(names, ".dist-info/METADATA")
        entry_points_name = _exact_member(names, ".dist-info/entry_points.txt")
        metadata = email.parser.BytesParser().parsebytes(archive.read(metadata_name))
        version = metadata.get("Version", "")
        if not version or path.name != f"optees-{version}-py3-none-any.whl":
            raise ValueError("Wheel filename and METADATA version do not agree.")

        extras = set(metadata.get_all("Provides-Extra", []))
        if not REQUIRED_EXTRAS <= extras:
            raise ValueError(f"Wheel is missing extras: {sorted(REQUIRED_EXTRAS - extras)}")
        for requirement in metadata.get_all("Requires-Dist", []):
            if (
                ";" not in requirement
                and _requirement_name(requirement) in OPTIONAL_CORE_DEPENDENCIES
            ):
                raise ValueError(f"Optional dependency leaked into core metadata: {requirement}")

        entry_points = archive.read(entry_points_name).decode("utf-8")
        missing_entries = {
            entry for entry in REQUIRED_ENTRY_POINTS if f"{entry} =" not in entry_points
        }
        if missing_entries:
            raise ValueError(f"Wheel is missing entry points: {sorted(missing_entries)}")
        missing_targets = {
            target for target in REQUIRED_ENTRY_POINT_TARGETS if target not in entry_points
        }
        if missing_targets:
            raise ValueError(f"Wheel has unexpected entry-point targets: {sorted(missing_targets)}")
        required_files = {
            "optees/assets/i18n/en.json",
            "optees/assets/i18n/it.json",
            "optees/assets/reports/optees.typst",
        }
        if not required_files <= set(names):
            raise ValueError(
                f"Wheel is missing package data: {sorted(required_files - set(names))}"
            )
        if not any(name.endswith(".dist-info/licenses/LICENSE") for name in names):
            raise ValueError("Wheel does not contain LICENSE.")
        _validate_publication_metadata(metadata)
        return version


def _validate_publication_metadata(metadata) -> None:
    if metadata.get("License-Expression") != REQUIRED_LICENSE_EXPRESSION:
        raise ValueError(f"Wheel must declare License-Expression {REQUIRED_LICENSE_EXPRESSION}.")
    if "LICENSE" not in metadata.get_all("License-File", []):
        raise ValueError("Wheel metadata must reference LICENSE as a License-File.")
    labels = {
        entry.split(",", 1)[0].strip() for entry in metadata.get_all("Project-URL", [])
    }
    if not REQUIRED_PROJECT_URLS <= labels:
        raise ValueError(f"Wheel is missing project URLs: {sorted(REQUIRED_PROJECT_URLS - labels)}")
    content_type = metadata.get("Description-Content-Type", "")
    if not content_type.startswith("text/markdown"):
        raise ValueError("Wheel description must be declared as text/markdown.")
    description = metadata.get_payload()
    if not isinstance(description, str) or not description.strip():
        raise ValueError("Wheel metadata does not contain a package description.")
    relative = relative_description_targets(description)
    if relative:
        raise ValueError(f"Package description contains non-absolute links: {relative}")


def relative_description_targets(description: str) -> list[str]:
    """Return link or image targets that would not resolve on a package index page."""

    targets = _MARKDOWN_TARGET.findall(description) + _HTML_TARGET.findall(description)
    return sorted(
        {target for target in targets if not target.startswith(("https://", "#"))}
    )


def _validate_expected_version(built_version: str, expected: str) -> None:
    from packaging.version import Version

    if Version(built_version) != Version(expected):
        raise ValueError(
            f"Built version {built_version} does not match expected version {expected}."
        )


def _validate_sdist(path: Path, version: str) -> None:
    expected_root = f"optees-{version}"
    with tarfile.open(path, "r:gz") as archive:
        names = archive.getnames()
        _reject_unsafe_or_generated(names, archive_name=path.name)
        required = {
            f"{expected_root}/LICENSE",
            f"{expected_root}/pyproject.toml",
            f"{expected_root}/src/optees/__init__.py",
            f"{expected_root}/src/optees/assets/i18n/en.json",
            f"{expected_root}/src/optees/assets/i18n/it.json",
            f"{expected_root}/{PYPI_DESCRIPTION_PATH}",
            f"{expected_root}/PKG-INFO",
        }
        if not required <= set(names):
            raise ValueError(f"Sdist is missing files: {sorted(required - set(names))}")


def _rebuild_and_compare(source: Path, original_wheel: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="optees-sdist-rebuild-") as temporary:
        root = Path(temporary)
        with tarfile.open(source, "r:gz") as archive:
            archive.extractall(root, filter="data")
        source_root = next(path for path in root.iterdir() if path.is_dir())
        output = root / "wheel"
        subprocess.run(
            [sys.executable, "-m", "build", "--wheel", "--outdir", str(output)],
            cwd=source_root,
            check=True,
        )
        rebuilt = _exactly_one(output, "optees-*.whl")
        if _wheel_payload(original_wheel) != _wheel_payload(rebuilt):
            raise ValueError("Wheel rebuilt from the sdist has a different payload.")


def _wheel_payload(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {
            _normalized_wheel_member(name): _normalized_wheel_content(name, archive.read(name))
            for name in archive.namelist()
            if not name.endswith("/RECORD")
        }


def _normalized_wheel_member(name: str) -> str:
    if ".dist-info/" not in name:
        return name
    return ".dist-info/" + name.split(".dist-info/", 1)[1]


def _normalized_wheel_content(name: str, content: bytes) -> bytes:
    if not name.endswith(".dist-info/WHEEL"):
        return content
    return b"\n".join(line for line in content.splitlines() if not line.startswith(b"Generator:"))


def _reject_unsafe_or_generated(names: list[str], *, archive_name: str) -> None:
    for name in names:
        path = PurePosixPath(name)
        lowered = name.lower()
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Unsafe archive member in {archive_name}: {name}")
        if "__pycache__" in path.parts or lowered.endswith((".pyc", ".pyo")):
            raise ValueError(f"Generated Python cache in {archive_name}: {name}")
        if any(part in {".git", ".env"} for part in path.parts):
            raise ValueError(f"Development or secret path in {archive_name}: {name}")


def _exact_member(names: list[str], suffix: str) -> str:
    matches = [name for name in names if name.endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one archive member ending in {suffix}.")
    return matches[0]


def _requirement_name(requirement: str) -> str:
    return requirement.split("[", 1)[0].split(" ", 1)[0].split("<", 1)[0].split(">", 1)[0].lower()


if __name__ == "__main__":
    raise SystemExit(main())
