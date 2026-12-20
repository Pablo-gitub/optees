from __future__ import annotations

import re
from pathlib import Path

import pytest

from optees.core.build_metadata import MACOS_MINIMUM_SYSTEM_VERSION

ROOT = Path(__file__).resolve().parents[1]
RELEASE = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
_JOB_HEADER = re.compile(r"^  ([a-z][a-z0-9-]*):\s*$", re.MULTILINE)


def _jobs(workflow: str) -> dict[str, str]:
    body = workflow.split("\njobs:\n", 1)[1]
    headers = list(_JOB_HEADER.finditer(body))
    return {
        match.group(1): body[match.end(): headers[index + 1].start() if index + 1 < len(headers) else None]
        for index, match in enumerate(headers)
    }


def _runners(job: str) -> list[str]:
    return re.findall(r"^\s+- os: (\S+)$", job, re.MULTILINE)


JOBS = _jobs(RELEASE)


def test_release_jobs_run_in_publication_order():
    assert "needs: quality-gate" in JOBS["python-build"]
    assert "needs: python-build" in JOBS["python-acceptance"]
    assert "needs: [build, python-acceptance]" in JOBS["release"]
    assert "needs: release" in JOBS["publish-pypi"]
    assert "needs: publish-pypi" in JOBS["verify-pypi"]


def test_write_permissions_are_granted_only_where_they_are_needed():
    top_level = RELEASE.split("\njobs:\n", 1)[0]

    assert re.search(r"^permissions:\n  contents: read\b", top_level, re.MULTILINE)
    assert RELEASE.count("contents: write") == 1
    assert "contents: write" in JOBS["release"]
    assert RELEASE.count("id-token: write") == 1
    assert "id-token: write" in JOBS["publish-pypi"]


def test_pypi_upload_uses_trusted_publishing_in_the_approved_environment():
    job = JOBS["publish-pypi"]

    assert "name: pypi" in job
    assert "url: https://pypi.org/project/optees/" in job
    assert re.search(r"uses: pypa/gh-action-pypi-publish@[0-9a-f]{40} # v\d", job)
    assert "skip-existing: true" in job
    assert "name: python-distributions" in job
    for forbidden in ("password:", "secrets.", "user:", "repository-url:"):
        assert forbidden not in job


def test_python_distributions_are_built_once_and_validated_against_the_tag():
    job = JOBS["python-build"]

    assert "python -m build --wheel --sdist --outdir dist-python" in job
    assert "--rebuild-sdist --expected-version \"${GITHUB_REF_NAME}\"" in job
    assert "twine check --strict dist-python/*" in job
    assert "name: python-distributions" in job
    for other in ("python-acceptance", "release", "publish-pypi", "verify-pypi"):
        assert "python -m build" not in JOBS[other]


# The Python package is the documented path for macOS older than the DMG floor.
PYTHON_PACKAGE_MACOS = "macos-15"


def test_python_jobs_cover_native_platforms_and_the_older_macos():
    expected = [
        PYTHON_PACKAGE_MACOS if runner.startswith("macos-") else runner
        for runner in _runners(JOBS["build"])
    ]

    assert _runners(JOBS["python-acceptance"]) == expected
    assert _runners(JOBS["verify-pypi"]) == expected
    assert _runners(_jobs(CI)["python-distribution"]) == expected
    for job in ("python-acceptance", "verify-pypi"):
        assert "for profile in local-service mcp desktop all" in JOBS[job]


PROFILE_LOOP = "for profile in local-service mcp desktop all; do"
PROFILE_PYTHON = '"${profile_python}" '
PROFILE_SMOKE = PROFILE_PYTHON + 'packaging/smoke_python_distribution.py "${profile}"'
MCP_SMOKE = 'packaging/smoke_mcp.py "${scripts}/optees-mcp${suffix}"'
SERVICE_SMOKE = (
    "packaging/smoke_packaged_reporting.py 18766 \\\n"
    '                "${scripts}/optees-server${suffix}"'
)
PYTHON_PACKAGE_JOBS = {
    "python-acceptance": JOBS["python-acceptance"],
    "verify-pypi": JOBS["verify-pypi"],
    "ci-python-distribution": _jobs(CI)["python-distribution"],
}


def _profile_loop(job: str) -> str:
    start = job.index(PROFILE_LOOP)
    return job[start:job.index("\n          done\n", start)]


def _guard(loop: str, position: int) -> str:
    return loop[loop.rindex("if [[", 0, position):position]


@pytest.mark.parametrize("name", PYTHON_PACKAGE_JOBS)
def test_each_profile_owns_its_environment_and_entry_points(name):
    job = PYTHON_PACKAGE_JOBS[name]
    loop = _profile_loop(job)

    # A venv that sees the core install gets no optees-* scripts of its own.
    assert "--system-site-packages" not in job
    assert 'python -m venv "${environment}"' in loop
    assert 'scripts="${environment}/Scripts"\n              suffix=".exe"' in loop
    assert 'scripts="${environment}/bin"\n              suffix=""' in loop
    assert 'profile_python="${scripts}/python${suffix}"' in loop


@pytest.mark.parametrize("name", PYTHON_PACKAGE_JOBS)
def test_profile_loops_start_the_installed_entry_points(name):
    loop = _profile_loop(PYTHON_PACKAGE_JOBS[name])
    smoke = loop.index(PROFILE_SMOKE)
    mcp = loop.index(MCP_SMOKE)
    service = loop.index(SERVICE_SMOKE)

    assert smoke < mcp < service
    # The profile interpreter has the MCP SDK; the runner's interpreter has not.
    for position in (mcp, service):
        assert loop[position - len(PROFILE_PYTHON):position] == PROFILE_PYTHON
    assert _guard(loop, mcp).startswith(
        'if [[ "${profile}" == "mcp" || "${profile}" == "all" ]]; then'
    )
    assert _guard(loop, service).startswith(
        'if [[ "${profile}" == "local-service" || "${profile}" == "all" ]]; then'
    )


def test_python_package_jobs_share_one_entry_point_block():
    loops = {name: _profile_loop(job) for name, job in PYTHON_PACKAGE_JOBS.items()}
    blocks = {name: loop[loop.index(PROFILE_SMOKE):] for name, loop in loops.items()}

    assert len(set(blocks.values())) == 1, blocks


def test_native_macos_build_runs_on_the_promised_minimum():
    major = MACOS_MINIMUM_SYSTEM_VERSION.split(".")[0]

    assert [runner for runner in _runners(JOBS["build"]) if runner.startswith("macos-")] == [
        f"macos-{major}"
    ]
    assert f"macOS {major}+ (Apple Silicon)" in JOBS["release"]


def test_macos_build_checks_the_declared_minimum_before_the_dmg():
    job = JOBS["build"]
    check = job.index("python packaging/check_macos_minimum.py dist/optees.app")

    assert job.index("python -m PyInstaller optees.spec") < check < job.index("hdiutil create")


def test_release_checksums_and_assets_include_python_distributions():
    job = JOBS["release"]

    assert "merge-multiple: true" in job
    assert "sha256sum optees-* > SHA256SUMS" in job
    assert "files: artifacts/*" in job


def test_index_verification_compares_hashes_and_installs_from_pypi():
    job = JOBS["verify-pypi"]

    assert "gh release download" in job
    assert "verify_pypi_release.py \"${GITHUB_REF_NAME}\" \\\n" in job
    assert "--checksums release-assets/SHA256SUMS" in job
    assert "--index-url https://pypi.org/simple --no-cache-dir" in job
    assert 'optees[${profile}]==${VERSION}' in job


@pytest.mark.parametrize("workflow", [RELEASE, CI], ids=["release", "ci"])
def test_third_party_actions_are_pinned_to_commits(workflow):
    references = re.findall(r"uses: (\S+)", workflow)

    assert references
    for reference in references:
        assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", reference), reference


def test_ci_checks_package_metadata_rendering():
    assert "twine check --strict dist-python/*" in _jobs(CI)["python-distribution"]


NATIVE_CONSTRAINTS = "--constraint packaging/constraints-native.txt"
QT_BINDINGS = {"PySide6", "PySide6_Essentials", "PySide6_Addons", "shiboken6"}


def _native_pins() -> dict[str, str]:
    text = (ROOT / "packaging/constraints-native.txt").read_text(encoding="utf-8")
    pins = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, version = line.split("==")
            pins[name] = version
    return pins


def test_native_constraints_pin_every_qt_binding_to_one_version():
    pins = _native_pins()

    assert set(pins) == QT_BINDINGS
    assert len(set(pins.values())) == 1


@pytest.mark.parametrize(
    ("workflow", "expected"), [(RELEASE, 2), (CI, 4)], ids=["release", "ci"]
)
def test_source_tree_installs_use_the_native_constraints(workflow, expected):
    installs = re.findall(r'pip install "\.\[[^"]*\]".*', workflow)

    assert len(installs) == expected
    for install in installs:
        assert install.endswith(NATIVE_CONSTRAINTS), install


def test_python_package_installs_stay_unconstrained():
    for job in ("python-acceptance", "verify-pypi"):
        assert NATIVE_CONSTRAINTS not in JOBS[job]
    assert NATIVE_CONSTRAINTS not in _jobs(CI)["python-distribution"]


@pytest.mark.parametrize(
    "executable",
    [
        "dist/optees/optees --qt-startup-probe",
        "dist/optees.app/Contents/MacOS/optees --qt-startup-probe",
        "-FilePath 'dist\\optees\\optees.exe' `\n            -ArgumentList '--qt-startup-probe'",
    ],
    ids=["linux", "macos", "windows"],
)
def test_native_builds_prove_that_packaged_qt_starts(executable):
    job = JOBS["build"]
    position = job.index(executable)
    step = job[job.rindex("- name:", 0, position):position]

    assert "QT_QPA_PLATFORM: offscreen" in step
    # A windowed build that fails may open an error dialog nobody closes.
    assert "timeout-minutes: 5" in step
    assert job.index("python -m PyInstaller optees.spec") < position
