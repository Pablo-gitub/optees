from __future__ import annotations

import re
from pathlib import Path

import pytest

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


def test_python_acceptance_and_index_verification_cover_the_native_matrix():
    native = _runners(JOBS["build"])

    assert _runners(JOBS["python-acceptance"]) == native
    assert _runners(JOBS["verify-pypi"]) == native
    assert _runners(_jobs(CI)["python-distribution"]) == native
    for job in ("python-acceptance", "verify-pypi"):
        assert "for profile in local-service mcp desktop all" in JOBS[job]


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
