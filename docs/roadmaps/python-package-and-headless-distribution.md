# Python Package And Headless Distribution Roadmap

## Document Status

- **State:** in progress
- **Workstream:** `DIST-PY`
- **Evidence source:** operational use of the Classification capability from
  Python, the CLI, and a native Optees installation
- **Current limitation:** native packages omit `optees-cli`, and the
  installation documentation of `DIST-DOC` is not written
- **Current gate:** `DIST-PY-C`, `DIST-PY-W`, `DIST-PUBLISH`, and
  `DIST-PY-ENTRY` completed
- **Contract:** `docs/contracts/python-distribution-profiles.md`
- **Related roadmap:** `native-distribution.md`

## Goal

Make the same versioned Optees core usable in headless Python environments and
native installations without forcing an unused Qt dependency or a source-tree
checkout. Preserve one product version across Python distributions and native
applications while testing each installation profile independently.

## Product Boundary

This track changes distribution, dependency profiles, entry points, release
assets, and documentation. It must not fork the mathematical core, create a
second capability registry, or make headless and desktop installations expose
different solver semantics.

The first publication target is a wheel and source distribution attached to a
GitHub release. PyPI publication follows only after package-name ownership,
trusted publishing, metadata, rollback/yank procedure, and clean-install
evidence are reviewed.

## Target Installation Profiles

| Profile | Required content | Excluded unless requested |
| --- | --- | --- |
| Core Python | domain, application, codecs, solver adapters, CLI | PySide6, FastAPI, MCP SDK |
| Desktop | core plus PySide6 and graphical runtime | REST and MCP dependencies |
| Local service | core plus FastAPI, Pydantic and Uvicorn | PySide6 |
| MCP | core plus MCP SDK | PySide6 and REST server |
| Plotting | core plus headless Matplotlib rendering | PySide6 |
| Development | selected runtime profiles plus tests and lint | release tooling unless explicitly installed |

Optional extras must compose. Installing desktop, local service, MCP, and
plotting together must produce the same complete environment used by native
release builds.

## Phase 0 — Dependency And Import Audit (`DIST-PY-C`)

- [x] Inventory imports reachable from `import optees`, `optees-cli`,
  `optees-server`, `optees-mcp`, and the desktop entry point.
- [x] Prove that headless capability discovery and one small solve do not
  import PySide6.
- [x] Freeze base dependencies and the `desktop`, `local-service`, `mcp`,
  `plot`, `test`, and `dev` extras.
- [x] Decide whether convenience extras such as `all` are justified without
  becoming the documented default.
- [x] Record platform wheel availability and Python constraints for every
  compiled numerical dependency.
- [x] Reject a split that changes capability IDs, schemas, defaults, result
  codecs, or validation behavior between installation profiles.

**Gate `DIST-PY-C`:** the dependency graph and installation-profile contract
are reviewed before `pyproject.toml` changes.

**Gate state:** completed. The reviewed decisions and executable import probe
are recorded in `docs/contracts/python-distribution-profiles.md` and
`tests/packaging/test_python_distribution_profiles.py`.

## Phase 1 — Buildable Python Distributions (`DIST-PY-W`)

- [x] Move PySide6 out of mandatory base dependencies and into the reviewed
  desktop extra.
- [x] Build wheel and source distribution from a clean checkout using the
  canonical version from `optees.__version__`.
- [x] Inspect wheel contents for assets, schemas, licenses, accidental caches,
  credentials, absolute paths, and generated development files.
- [x] Install the wheel into isolated core, desktop, local-service, MCP, and
  combined environments.
- [x] Exercise capability discovery, CLI JSON discipline, one validated solve,
  optional imports, and explicit missing-extra diagnostics in each profile.
- [x] Add a test that the core wheel does not depend on or import PySide6.
- [x] Verify that the source distribution can reproduce the wheel without a
  repository checkout.

**Gate `DIST-PY-W`:** inspected wheel and source distribution install and pass
their bounded acceptance matrix in clean environments.

**Gate state:** completed. Dependency metadata is split, runtime extras compose, and
local wheel/source builds contain the expected entry points and package data.
The broad asset glob was replaced after artifact inspection found that a stale
local build cache could otherwise package `.pyc` files. Clean isolated profile
installation and sdist-to-wheel payload checks are now encoded in the
three-platform CI matrix. A clean Linux acceptance run installed the core,
desktop, local-service, MCP, and combined profiles; confirmed the 16-capability
inventory; completed an independently validated Forecasting solve; and
exercised bounded diagnostics for missing optional stacks. That run exposed
and corrected an isolated sdist-build dependency and two optional-entry-point
import-boundary defects before publication. Wheel and source distribution were
then rebuilt and compared from an archive of the committed Git tree rather
than from the working checkout. The first remote run (CI run `48647774115` on
commit `c052088`) passed the Linux x86-64 and Windows x64 distribution jobs.
Its macOS job never started because GitHub had retired the `macos-14` runner,
so the distribution CI and native release matrices moved together to
`macos-15`. CI run `48655172737` on commit `f2b9e60` then passed the build,
artifact validation, sdist-to-wheel reproduction, and isolated profile steps
on Linux x86-64, Windows x64, and macOS 15 arm64, which completes the gate.

### Follow-up — Entry-Point Start In Acceptance (`DIST-PY-ENTRY`)

Detailed work unit: `python-entry-point-acceptance-plan.md`, approved by the
user on 2026-12-19.

The `DIST-PY-W` evidence proved contract acceptance item 3 by imports only: no
automated job started an installed console entry point, and the profile
environments, created with `--system-site-packages`, contained none. The
manual acceptance of `0.11.1rc2` on macOS 26 found the gap.

- [x] Install every optional profile into a fresh environment that owns its
  console scripts.
- [x] Start `optees-mcp` with a complete MCP session in the `mcp` and `all`
  profiles.
- [x] Start `optees-server` with the REST and reporting smoke in the
  `local-service` and `all` profiles.
- [x] Run the profile smoke's CLI through the installed `optees-cli`.
- [x] Apply the same steps in CI, `python-acceptance`, and `verify-pypi`.

The desktop GUI entry point and the `plot` extra remain outside this unit.

**Gate state:** completed by CI run `50566222027` (pull request #16):
`python-distribution` started the installed entry points on Linux x86-64,
Windows x64, and macOS 15 arm64. The next tag repeats the steps for the
release files and for the packages installed from PyPI.

## Phase 2 — Native CLI Companion (`DIST-CLI`)

- [ ] Add a dedicated PyInstaller CLI entry selected by source path rather than
  positional analysis-table assumptions.
- [ ] Package `optees-cli.exe` on Windows and `optees-cli` inside macOS and
  Linux payloads.
- [ ] Register the Debian launcher and define an explicit AppImage dispatch
  argument without changing normal GUI startup.
- [ ] Preserve stdout as one JSON document and stderr as bounded diagnostics.
- [ ] Smoke-test capability discovery, validation, and one file-backed solve
  against every final native artifact.
- [ ] Verify exit codes for invalid input, unavailable capability, infeasible,
  unbounded, cancelled, and technical failure outcomes.

**Gate `DIST-CLI`:** a user without Python can execute the same CLI contract
from every supported native package.

## Phase 3 — Release Assets And PyPI Decision (`DIST-PUBLISH`)

Detailed work unit: `python-distribution-publication-plan.md`. It records the
name audit, the trusted publisher, the verified `pypi` environment, and the
release-candidate evidence.

- [x] Attach wheel and source distribution to a release only after the tagged
  commit passes Python-distribution acceptance.
- [x] Add their hashes to the release checksum inventory.
- [x] Verify installation by downloading the published assets rather than
  reusing local build output.
- [x] Audit ownership and possible naming confusion before reserving or using
  the `optees` PyPI project name.
- [x] Configure PyPI Trusted Publishing with a narrowly scoped release
  environment; do not store long-lived upload tokens in the repository.
- [x] Publish a release candidate first and verify version, metadata, files,
  dependencies, CLI entry points, and import behavior from the index.
- [x] Document yank and recovery behavior without reusing or silently replacing
  an immutable version.

**Gate `DIST-PUBLISH`:** GitHub assets are reproducible and verified; PyPI is
optional until the separate ownership and trusted-publishing gate passes.

**Gate state:** completed by release candidate `v0.11.1-rc.1` (release run
`48686875789`): `optees 0.11.1rc1` is on PyPI with provenance, its hashes match
the GitHub Release, and installs from the index passed on Linux, Windows, and
macOS. A manual install of `0.11.1rc2` on a physical macOS 26 arm64 machine,
including an MCP client session, is recorded in
[Python package manual acceptance](../evidence/python-package-manual-acceptance.md).

## Phase 4 — Documentation And Handoff (`DIST-DOC`)

- [ ] Add Python installation and supported public-library examples to the
  README without presenting internal modules as stable API.
- [ ] Document each extra and show minimal headless, desktop, REST, and MCP
  installations.
- [ ] Add a complete CLI file example and native executable locations.
- [ ] Add a full REST validate/submit/poll/result example.
- [ ] Make `optees-mcp --help` return bounded command help before starting the
  stdio protocol; normal MCP stdout remains protocol-only.
- [ ] Keep English and Italian user-visible documentation aligned where both
  variants exist.

**Gate `DIST-DOC`:** a clean user can choose an installation profile and run
its first validated operation without reading source code.

## Stop Conditions

Stop and return to contract review if dependency splitting creates different
capability behavior, the wheel omits runtime assets, an entry point imports Qt
in a headless profile, a package name is not demonstrably controlled, or a
release would require mutable replacement of an existing published version.

## Completion Standard

This roadmap is complete when clean environments install the declared profiles,
the core profile excludes PySide6, native packages include the CLI, published
Python artifacts match the application version and checksums, and documentation
describes only tested public entry points.
