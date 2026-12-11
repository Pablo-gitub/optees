"""Verify that the files published on PyPI are the files of the GitHub Release."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROJECT = "optees"
PYPI_JSON_URL = "https://pypi.org/pypi/{project}/{version}/json"
EXPECTED_PACKAGE_TYPES = {"bdist_wheel", "sdist"}


def normalized_version(tag_or_version: str) -> str:
    """Return the PEP 440 version that a release tag publishes on PyPI."""

    from packaging.version import Version

    return str(Version(tag_or_version))


def parse_checksums(text: str) -> dict[str, str]:
    """Parse `sha256sum` output into a filename-to-digest mapping."""

    checksums: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        digest, separator, filename = line.strip().partition(" ")
        if not separator:
            raise ValueError(f"Malformed checksum line: {line!r}")
        filename = filename.strip().lstrip("*")
        if len(digest) != 64 or not filename:
            raise ValueError(f"Malformed checksum line: {line!r}")
        checksums[filename] = digest.lower()
    return checksums


def release_problems(release: dict[str, Any], checksums: dict[str, str]) -> list[str]:
    """Compare one PyPI release document with the GitHub Release checksums."""

    files = release.get("urls", [])
    problems: list[str] = []
    package_types = sorted(entry.get("packagetype", "") for entry in files)
    if package_types != sorted(EXPECTED_PACKAGE_TYPES):
        problems.append(
            f"Expected exactly one wheel and one source distribution, found {package_types}."
        )
    for entry in files:
        filename = entry.get("filename", "")
        published = entry.get("digests", {}).get("sha256", "").lower()
        expected = checksums.get(filename)
        if expected is None:
            problems.append(f"{filename} is on PyPI but not in SHA256SUMS.")
        elif published != expected:
            problems.append(f"{filename} differs: PyPI {published}, release {expected}.")
    return problems


def fetch_release(
    version: str,
    *,
    attempts: int,
    delay: float,
    opener: Callable[[Request], Any] = urlopen,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Read the PyPI JSON document for a version, waiting a bounded time for it."""

    url = PYPI_JSON_URL.format(project=PROJECT, version=version)
    last_error = "no attempt made"
    for attempt in range(1, attempts + 1):
        try:
            with opener(Request(url, headers={"Accept": "application/json"})) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code != 404:
                raise
            last_error = "HTTP 404"
        except URLError as error:
            last_error = str(error.reason)
        if attempt < attempts:
            sleep(delay)
    raise TimeoutError(f"{url} was not available after {attempts} attempts: {last_error}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="Release tag, for example v0.12.0-rc.1.")
    parser.add_argument(
        "--print-version",
        action="store_true",
        help="Print the normalized PyPI version for the tag and exit.",
    )
    parser.add_argument("--checksums", type=Path, help="SHA256SUMS of the GitHub Release.")
    parser.add_argument("--attempts", type=int, default=20)
    parser.add_argument("--delay", type=float, default=15.0)
    args = parser.parse_args(argv)

    version = normalized_version(args.tag)
    if args.print_version:
        print(version)
        return 0
    if args.checksums is None:
        parser.error("--checksums is required unless --print-version is given")

    checksums = parse_checksums(args.checksums.read_text(encoding="utf-8"))
    release = fetch_release(version, attempts=args.attempts, delay=args.delay)
    problems = release_problems(release, checksums)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    files = sorted(entry["filename"] for entry in release["urls"])
    print(json.dumps({"ok": True, "version": version, "files": files}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
