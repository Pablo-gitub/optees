from __future__ import annotations

import email.message
import importlib.util
import io
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    path = ROOT / "packaging" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_optees_packaging_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


verify = _load("verify_pypi_release")
validate = _load("validate_python_distribution")
smoke = _load("smoke_python_distribution")

WHEEL = "optees-0.12.0rc1-py3-none-any.whl"
SDIST = "optees-0.12.0rc1.tar.gz"


def _release(**digests: str) -> dict:
    files = [
        {"filename": WHEEL, "packagetype": "bdist_wheel", "digests": {"sha256": digests["wheel"]}},
        {"filename": SDIST, "packagetype": "sdist", "digests": {"sha256": digests["sdist"]}},
    ]
    return {"urls": files}


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("v0.12.0", "0.12.0"),
        ("v0.12.0-rc.1", "0.12.0rc1"),
        ("0.12.0-rc1", "0.12.0rc1"),
        ("V1.2.3", "1.2.3"),
    ],
)
def test_release_tags_map_to_pep440_versions(tag, expected):
    assert verify.normalized_version(tag) == expected


def test_checksums_accept_text_and_binary_markers():
    checksums = verify.parse_checksums(
        f"{'A' * 64}  {WHEEL}\n{'b' * 64} *{SDIST}\n\n{'c' * 64}  optees-macos-arm64.dmg\n"
    )

    assert checksums == {
        WHEEL: "a" * 64,
        SDIST: "b" * 64,
        "optees-macos-arm64.dmg": "c" * 64,
    }


def test_malformed_checksum_line_is_rejected():
    with pytest.raises(ValueError):
        verify.parse_checksums("not-a-digest\n")


def test_matching_pypi_release_has_no_problems():
    checksums = {WHEEL: "a" * 64, SDIST: "b" * 64, "SHA-unrelated.dmg": "c" * 64}

    assert verify.release_problems(_release(wheel="A" * 64, sdist="b" * 64), checksums) == []


def test_hash_mismatch_and_unknown_files_are_reported():
    release = _release(wheel="a" * 64, sdist="f" * 64)
    release["urls"].append(
        {"filename": "optees-0.12.0rc1-cp312-win_amd64.whl", "packagetype": "bdist_wheel",
         "digests": {"sha256": "e" * 64}}
    )

    problems = verify.release_problems(release, {WHEEL: "a" * 64, SDIST: "b" * 64})

    assert any("exactly one wheel and one source distribution" in item for item in problems)
    assert any(SDIST in item and "differs" in item for item in problems)
    assert any("not in SHA256SUMS" in item for item in problems)


def test_fetch_waits_for_the_version_then_reads_it():
    attempts = []
    document = _release(wheel="a" * 64, sdist="b" * 64)

    def opener(request):
        attempts.append(request.full_url)
        if len(attempts) < 3:
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)
        return io.BytesIO(json.dumps(document).encode("utf-8"))

    sleeps = []
    result = verify.fetch_release(
        "0.12.0rc1", attempts=5, delay=7, opener=opener, sleep=sleeps.append
    )

    assert result == document
    assert attempts[0] == "https://pypi.org/pypi/optees/0.12.0rc1/json"
    assert sleeps == [7, 7]


def test_fetch_gives_up_after_bounded_attempts():
    def opener(request):
        raise HTTPError(request.full_url, 404, "Not Found", {}, None)

    with pytest.raises(TimeoutError):
        verify.fetch_release("0.12.0", attempts=2, delay=0, opener=opener, sleep=lambda _: None)


def test_fetch_does_not_retry_server_errors():
    def opener(request):
        raise HTTPError(request.full_url, 500, "Server Error", {}, None)

    with pytest.raises(HTTPError):
        verify.fetch_release("0.12.0", attempts=3, delay=0, opener=opener, sleep=lambda _: None)


def test_pypi_description_contains_only_absolute_links():
    description = (ROOT / validate.PYPI_DESCRIPTION_PATH).read_text(encoding="utf-8")

    assert validate.relative_description_targets(description) == []


def test_relative_links_and_images_are_detected():
    description = (
        "[ok](https://optees.it) [anchor](#top) ![logo](logo.png) "
        '<img src="assets/icon.png"> [guide]( docs/guide.md )'
    )

    assert validate.relative_description_targets(description) == [
        "assets/icon.png",
        "docs/guide.md",
        "logo.png",
    ]


def _metadata(**overrides: object) -> email.message.Message:
    message = email.message.Message()
    fields = {
        "License-Expression": "Apache-2.0",
        "License-File": ["LICENSE"],
        "Project-URL": [
            f"{label}, https://example.test/{label.lower()}"
            for label in sorted(validate.REQUIRED_PROJECT_URLS)
        ],
        "Description-Content-Type": "text/markdown",
    }
    fields.update(overrides)
    for key, value in fields.items():
        for item in value if isinstance(value, list) else [value]:
            if item is not None:
                message[key] = item
    message.set_payload("# Optees\n\n[Website](https://optees.it)\n")
    return message


def test_complete_publication_metadata_is_accepted():
    validate._validate_publication_metadata(_metadata())


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"License-Expression": "MIT"}, "License-Expression"),
        ({"License-File": []}, "License-File"),
        ({"Project-URL": ["Homepage, https://optees.it"]}, "project URLs"),
        ({"Description-Content-Type": "text/x-rst"}, "text/markdown"),
    ],
)
def test_incomplete_publication_metadata_is_rejected(override, message):
    with pytest.raises(ValueError, match=message):
        validate._validate_publication_metadata(_metadata(**override))


def test_expected_version_comparison_normalizes_release_tags():
    validate._validate_expected_version("0.12.0rc1", "v0.12.0-rc.1")
    with pytest.raises(ValueError, match="does not match"):
        validate._validate_expected_version("0.12.0", "v0.12.0-rc.1")


@pytest.mark.parametrize("profile", ["desktop", "all"])
def test_qt_profiles_load_native_qt_libraries(profile):
    assert "PySide6.QtCore" in smoke.PROFILE_IMPORTS[profile]
    assert "PySide6.QtGui" not in smoke.PROFILE_IMPORTS[profile]


def test_profile_smoke_starts_scripts_of_the_running_interpreter(tmp_path, monkeypatch):
    suffix = ".exe" if os.name == "nt" else ""
    script = tmp_path / f"optees-cli{suffix}"
    script.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        smoke.sysconfig,
        "get_path",
        lambda name: str(tmp_path) if name == "scripts" else None,
    )

    assert smoke.installed_script("optees-cli") == str(script)
    with pytest.raises(RuntimeError, match="optees-mcp is not installed"):
        smoke.installed_script("optees-mcp")
