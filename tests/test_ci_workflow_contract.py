from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_linux_ci_groups_install_the_qt_runtime_before_pytest_collection():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert workflow.count("sudo apt-get install -y libgl1-mesa-glx libegl1") == 3


def test_python_distribution_ci_covers_supported_platforms_and_profiles():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "python-distribution:" in workflow
    assert "ubuntu-22.04" in workflow
    assert "windows-latest" in workflow
    assert "macos-15" in workflow
    assert "macos-14" not in workflow
    assert "packaging/validate_python_distribution.py" in workflow
    assert "--rebuild-sdist" in workflow
    assert "smoke_python_distribution.py core" in workflow
    assert "for profile in local-service mcp desktop all" in workflow
    assert 'smoke_python_distribution.py "${profile}"' in workflow


def test_python_distribution_ci_starts_entry_points_from_each_profile():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "--system-site-packages" not in workflow
    assert 'python -m venv "${environment}"' in workflow
    assert (
        '"${profile_python}" packaging/smoke_mcp.py "${scripts}/optees-mcp${suffix}"'
        in workflow
    )
    assert '"${profile_python}" packaging/smoke_packaged_reporting.py 18766' in workflow
    assert '"${scripts}/optees-server${suffix}"' in workflow


def test_python_package_runs_on_an_older_macos_than_the_native_build():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert "- os: macos-15" in ci
    assert "- os: macos-26\n            label: macOS Apple Silicon" in release
    for workflow in (ci, release):
        assert "macos-14" not in workflow
