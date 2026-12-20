import re
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
_JOB_HEADER = re.compile(r"^  ([a-z][a-z0-9-]*):\s*$", re.MULTILINE)


def _jobs(workflow: str) -> dict[str, str]:
    body = workflow.split("\njobs:\n", 1)[1]
    headers = list(_JOB_HEADER.finditer(body))
    return {
        match.group(1): body[match.end(): headers[index + 1].start() if index + 1 < len(headers) else None]
        for index, match in enumerate(headers)
    }


def test_release_dependencies_pin_validated_frozen_scipy_series():
    with (ROOT / "pyproject.toml").open("rb") as manifest:
        dependencies = tomllib.load(manifest)["project"]["dependencies"]

    assert "scipy>=1.16,<1.18" in dependencies


def test_linux_release_jobs_install_qt_xcb_cursor_runtime():
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert workflow.count("libxcb-cursor0") == 2


def test_release_build_installs_and_smoke_tests_local_service_extra():
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert 'pip install ".[desktop,plot,local-service,mcp]"' in workflow
    assert workflow.count("Smoke test packaged local service") == 3
    assert "/api/v1/capabilities" in workflow


def test_packaged_service_smokes_allow_bounded_cold_start_and_detect_exit():
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert workflow.count("for _ in {1..240}") == 2
    assert "$attempt -lt 240" in workflow
    assert workflow.count('kill -0 "${SERVER_PID}"') == 2
    assert workflow.count("did not become healthy within 60 seconds") == 3


def test_pyinstaller_dispatches_the_headless_server_entrypoint():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")
    main = (ROOT / "src/optees/main.py").read_text(encoding="utf-8")

    assert '"optees.local_server"' in spec
    assert 'arguments[0] == "--local-server"' in main
    assert 'arguments[0] == "--mcp-server"' in main


def test_windows_bundle_has_a_diagnostic_headless_companion():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert 'name="optees-server"' in spec
    assert "console=True" in spec
    assert "dist\\optees\\optees-server.exe" in workflow
    assert "RedirectStandardError" in workflow
    assert "if ($server.HasExited)" in workflow


def test_windows_entrypoints_are_selected_by_path_not_toc_position():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")

    assert "_main_entry" in spec
    assert "_server_entry" in spec
    assert "_server_scripts" in spec
    assert "[a.scripts[" not in spec


def test_native_bundles_include_and_smoke_test_mcp_companion():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert '"src/optees/mcp_server.py"' in spec
    assert 'name="optees-mcp"' in spec
    assert "_mcp_entry" in spec
    assert "_mcp_scripts" in spec
    assert workflow.count("Smoke test packaged MCP companion") == 3
    assert "packaging/smoke_mcp.py" in workflow
    assert "dist\\optees\\optees-mcp.exe" in workflow
    assert "dist/optees.app/Contents/MacOS/optees-mcp" in workflow
    smoke = (ROOT / "packaging/smoke_mcp.py").read_text(encoding="utf-8")
    assert '"optees_create_job"' in smoke
    assert '"lp.continuous"' in smoke
    assert '"mathematical_status") != "optimal"' in smoke


def test_final_appimage_dispatches_and_smoke_tests_mcp():
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert 'if [[ "${1:-}" == "--mcp-server" ]]' in workflow
    assert 'exec "${HERE}/optees-mcp" "$@"' in workflow
    assert "Smoke test final AppImage MCP entry point" in workflow
    assert "./optees-linux-x86_64.AppImage --mcp-server" in workflow


def test_native_bundles_smoke_test_artifact_and_report_workflow():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    smoke_path = ROOT / "packaging" / "smoke_packaged_reporting.py"
    smoke = smoke_path.read_text(encoding="utf-8")

    assert '"matplotlib.backends.backend_svg"' in spec
    assert workflow.count("Smoke test packaged artifact reporting") == 3
    reporting_smoke = "packaging/smoke_packaged_reporting.py"
    jobs = _jobs(workflow)
    # One reporting smoke per native bundle: Linux, macOS, and Windows.
    assert jobs["build"].count(reporting_smoke) == 3
    # Every other use starts the Python package's installed optees-server.
    assert {
        name: job.count(reporting_smoke)
        for name, job in jobs.items()
        if name != "build" and reporting_smoke in job
    } == {"python-acceptance": 1, "verify-pypi": 1}
    assert workflow.count("Verify packaged report template") == 3
    assert "solution_table" in smoke
    assert "feasible_region" in smoke
    assert '"formats": ["png", "svg"]' in smoke
    assert 'b"<svg"' in smoke
    assert "/api/v1/reports/backends" in smoke
    assert "Optees · optees.it" in smoke
    assert 'pdf.startswith(b"%PDF-")' in smoke
    assert "x-content-sha256" in smoke


def test_native_bundles_include_and_smoke_test_forecasting_backend():
    spec = (ROOT / "optees.spec").read_text(encoding="utf-8")
    smoke = (ROOT / "packaging" / "smoke_packaged_reporting.py").read_text(encoding="utf-8")

    assert '"statsmodels.tsa.holtwinters"' in spec
    assert '"ml.forecasting.univariate"' in smoke
    assert '"method": "holt_winters_additive"' in smoke
    assert '"forecast_table"' in smoke
    assert '"forecast_chart"' in smoke
