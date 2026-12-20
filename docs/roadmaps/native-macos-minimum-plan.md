# Native macOS Minimum Version Plan

## Work Unit

- **ID:** `NATIVE-MACOS-MIN`
- **State:** complete. Approved by the user on 2026-12-11, merged to `main`
  in pull request #14 (`b9664b0`), gate passed by release candidate
  `v0.11.1-rc.2` (release run `48888643012`), closed by the user on 2026-12-20
- **Type:** native build inputs, release gate, and support statement
- **Parent roadmap:** `native-distribution.md`, Phases 1 and 4
- **Prerequisite:** release candidate `v0.11.1-rc.1` (release run
  `48686875789`), whose DMG failed the manual "macOS 14+" check
- **Gate:** `NATIVE-MACOS-MIN`
- **Implementation owner:** coding agent, for build metadata, constraints,
  checker, startup probe, workflows, tests, and documentation
- **Publication owner:** the user, for the version tag, deployment approval,
  and manual launch of the candidate on a Mac

## Objective

The macOS DMG states a minimum macOS version that the release pipeline checks
on every tag instead of by hand. The Qt libraries bundled into native
artifacts are the reviewed versions the test suite ran against, and every
native release proves that its packaged application can start Qt on the
oldest system it promises.

## Recorded Evidence

State observed on 2026-12-11:

- **rc.1 DMG.** `optees-macos-arm64.dmg` from the `v0.11.1-rc.1` GitHub
  Release, whose SHA-256 matched `SHA256SUMS`, contains 418 Mach-O slices, all
  arm64. Their declared minimum macOS (`minos` in `LC_BUILD_VERSION`) is 11.0
  for 263, 14.0 for 106, 14.4 for 39 (Qt frameworks and plugins), and 26.0 for
  10 (the PySide6 binding modules and `shiboken6`). `Info.plist` declares
  `LSMinimumSystemVersion` 13.0, while the release notes promise macOS 14+.
- **Cause.** The native build installs `.[desktop,plot,local-service,mcp]` with
  PySide6 unpinned; rc.1 resolved PySide6 6.12.1, released on 2026-12-01.
  `packaging/requirements-build.txt` pins only PyInstaller and its hooks.
- **Upstream pattern.** The `shiboken6` macOS wheels 6.11.0, 6.11.2, and 6.11.3
  declare 15.0; 6.12.0 and 6.12.1 declare 26.0, although the 6.12 wheels are
  tagged `macosx_14_0`. The bindings record the SDK of the upstream build host,
  so a later PySide6 may declare a newer minimum again. Other projects reported
  the same 6.12 behavior and either raised their minimum to macOS 26 or pinned
  PySide6 6.11. `v0.11.0`, published on 2026-09-07 before PySide6 6.12.0,
  most likely shipped bindings declaring 15.0 under the "macOS 14+" statement;
  its DMG was not inspected.
- **Runtime observation.** `verify-pypi` on the macOS 15.8.2 runner installed
  PySide6 6.12.1, and its desktop smoke imported `PySide6`, which loads
  `shiboken6.Shiboken` declared at 26.0. The declaration is not a load-time
  barrier for libraries; it states what the binaries were built and supported
  for.
- **Platform availability.** Every Mac with Apple silicon can run macOS 26, and
  the DMG targets Apple silicon only. GitHub-hosted `macos-26` arm64 runners
  have been generally available since 2026-02-26.
- **Coverage gap.** No release or CI step loads QtGui or QtWidgets from a
  packaged application, or constructs the main window, on any platform.
- **Roadmap inaccuracy.** `native-distribution.md` Phase 1 marks "Introduce a
  reviewed build dependency lock or constraints file" complete, but only build
  tooling is pinned; the libraries bundled into the artifacts float.

## Decision Record

On 2026-12-11 the user chose macOS 26 with PySide6 6.12.1 over macOS 15 with
PySide6 6.11.3, whose macOS wheels declare at most 15.0. The installed base is
small, so raising the minimum now affects few users; staying on an older
PySide6 series would defer the same decision; and the Python package remains
an installation path for older macOS, where pip selects PySide6 itself and the
MCP and CLI profiles need no Qt at all.

## Frozen Decisions

1. **Promise macOS 26 or later on Apple silicon for the DMG.** The value lives
   once, as `MACOS_MINIMUM_SYSTEM_VERSION = "26.0"` in
   `src/optees/core/build_metadata.py`. `Info.plist` uses it, so an older macOS
   shows its own "requires a newer version" message instead of an undefined
   failure.
2. **Pin the Qt bindings in a native constraints file.** A new
   `packaging/constraints-native.txt` pins `PySide6`, `PySide6_Essentials`,
   `PySide6_Addons`, and `shiboken6` to `6.12.1`. Every job that builds native
   artifacts or runs the test suite installs with `--constraint` on it: the
   release quality gate, the native build, and the CI test jobs. The tested Qt
   is then the shipped Qt. `pyproject.toml` keeps its runtime policy, so Python
   package users still resolve PySide6 themselves. Other bundled libraries stay
   unpinned in this unit; decision 3 catches their drift.
3. **Fail the macOS build on an undeclared or excessive minimum.** A new
   `packaging/check_macos_minimum.py` scans `dist/optees.app` after PyInstaller
   and before DMG creation. It fails when any Mach-O slice declares a minimum
   above `MACOS_MINIMUM_SYSTEM_VERSION`, when a Mach-O file declares none, or
   when `LSMinimumSystemVersion` differs. On success it prints the number of
   slices per declared minimum and the highest one, as release evidence.
4. **Build and probe the DMG on the promised minimum.** The native macOS build
   moves from `macos-15` to `macos-26`, so its probes run on the oldest
   promised system. The Python-distribution jobs (CI, release acceptance, and
   `verify-pypi`) stay on `macos-15`, because the Python package is the
   documented path for older macOS. The workflow contract tests express this
   split instead of requiring one shared macOS runner.
5. **Prove that the packaged application starts Qt.** A hidden entry-point
   argument `--qt-startup-probe` creates the `QApplication`, installs the theme,
   constructs the main window without showing it or running the event loop,
   prints the Qt version and platform plugin, and exits 0. It makes no network
   request. The native build runs it with `QT_QPA_PLATFORM=offscreen` on Linux,
   Windows, and macOS, beside the existing update and MCP probes.
6. **Load QtCore in the Python desktop smoke.** For the `desktop` and `all`
   profiles, `packaging/smoke_python_distribution.py` also imports
   `PySide6.QtCore` on every platform. It does not import QtGui, which needs
   system graphics libraries on Linux runners.
7. **Upstream updates are explicit decisions.** A pin changes only through a
   reviewed change that passes decision 3. A PySide6 release that declares a
   minimum above 26.0 requires the user to raise the promised minimum or keep
   the previous pin.
8. **Release identity.** After merge, the next candidate is `v0.11.1-rc.2`,
   prepared by a separate version-metadata commit as for rc.1. The final
   `v0.11.1` follows only after the rc.2 evidence below.

## Implementation Steps

### M1 — Single minimum

- Add `MACOS_MINIMUM_SYSTEM_VERSION` and use it in `macos_info_plist()`.
- Update `tests/core/test_build_metadata.py`.

### M2 — Qt constraints

- Add `packaging/constraints-native.txt` with a header that states its policy.
- Apply it in `.github/workflows/release.yml` (quality gate and native build)
  and `.github/workflows/ci.yml` (every job that installs the test extra).
- Extend the workflow contract tests: each such install uses the constraints
  file, and the file pins the four packages to one shared version.

### M3 — Mach-O gate

- Add `packaging/check_macos_minimum.py`, standard library only, reading the
  default minimum from `build_metadata`.
- Unit tests with synthetic headers: thin and universal files,
  `LC_BUILD_VERSION` and `LC_VERSION_MIN_MACOSX`, a non-macOS platform, a file
  without a declaration, symbolic links skipped, and an `Info.plist` mismatch.
- Run it in the macOS build before DMG creation; assert the step in the
  workflow contract test.

### M4 — Runners

- Move the native macOS build to `macos-26`; keep the Python-distribution jobs
  on `macos-15`.
- Replace the single-runner contract assertions in
  `tests/test_ci_workflow_contract.py` and
  `tests/test_release_workflow_contract.py` with the split of decision 4, and
  keep Linux and Windows shared between native and Python jobs.

### M5 — Qt startup probe

- Add `--qt-startup-probe` to `src/optees/main.py` with a unit test that does
  not start a real event loop.
- Add the probe step to the three native builds and to the workflow contract
  test.

### M6 — Python desktop smoke

- Import `PySide6.QtCore` in the desktop and combined profiles; update the
  smoke's tests.

### M7 — Documentation

- Release notes in `release.yml`: "macOS 26+ (Apple Silicon)", the build
  runner, and the Python package as the path for older macOS.
- `docs/guides/releasing.md`: artifact table, runner, and the manual `minos`
  paragraph replaced by the automated gate and the pin-update policy.
- `docs/contracts/python-distribution-profiles.md`: macOS 15 remains the
  Python-package check, now stated as the older-macOS path.
- `docs/reference/changelog.md`: the new macOS minimum in the 0.11.1 entry.
- `native-distribution.md`: correct the Phase 1 constraints item and record
  this unit's items and gate state.

## Required Evidence

Before review:

- the focused and contract tests pass locally (tests that import Qt run in CI,
  because the local `optees` conda environment currently crashes on import);
- run locally against the downloaded rc.1 DMG, the checker accepts its
  binaries with a 26.0 minimum, rejects them with a 15.0 minimum, and rejects
  its `Info.plist` value of 13.0;
- the CI jobs, including the GUI job, pass on the three platforms with the
  pinned PySide6.

For the gate, the user pushes `v0.11.1-rc.2`; agents read the results:

1. the macOS build runs on `macos-26` and its log reports a highest declared
   minimum of at most 26.0;
2. `--qt-startup-probe` passes in the Linux, Windows, and macOS builds;
3. the DMG downloaded from the GitHub Release, checked again by an agent with an
   independent script, declares no minimum above 26.0, and its `Info.plist`
   declares 26.0;
4. PyPI publication and `verify-pypi` pass as for rc.1, including the desktop
   profile on `macos-15`, and the desktop updater still ignores the
   pre-release;
5. the user starts the rc.2 application from the DMG on their own Mac and
   connects an MCP client to the installed executable.

**Gate `NATIVE-MACOS-MIN`:** passed when this evidence is recorded for rc.2.
The recorded evidence is under Gate Evidence below.

## Implementation Evidence

Recorded on 2026-12-11 on branch `native-macos-minimum`, before review:

- In a clean Python 3.12 environment on Linux with the pinned PySide6 6.12.1,
  the suite without the benchmark and loopback groups passed (1712 passed,
  3 skipped, GUI tests with `QT_QPA_PLATFORM=offscreen`), and the loopback
  group passed (2 passed, 1 skipped).
- In the same environment `--qt-startup-probe` printed
  `Qt startup probe passed: Qt 6.12.1, platform offscreen`.
- Against the rc.1 bundle extracted on Linux, the checker accepted all 418
  Mach-O slices with a 26.0 minimum and rejected only `Info.plist` (13.0); with
  a 15.0 minimum it rejected the ten PySide6 and `shiboken6` binaries as well.
- The offscreen platform plugin is present in the rc.1 DMG, Windows portable
  ZIP, and Debian package, so the probe's stop condition does not apply to the
  current PyInstaller collection.
- CI run `48878862339` on `295b820` (pull request #14) passed: fast tests
  1463 passed, 3 skipped; GUI tests 249 passed, 1 skipped; loopback tests
  2 passed, 1 skipped; every Python distribution profile on Linux, Windows,
  and macOS 15, with `desktop` and `all` importing `PySide6.QtCore`. Every
  test job installed PySide6, Essentials, Addons, and `shiboken6` 6.12.1.
- Not yet observed: the frozen-application probes, the macOS gate, and the
  `macos-26` build run first for `v0.11.1-rc.2`.

## Gate Evidence

Release candidate `v0.11.1-rc.2` on `93423eb`, release run `48888643012`. Every
job passed, including PyPI publication after the user's approval.

1. The macOS build job ran on the `macos-26-arm64` image. Before `hdiutil`, the
   checker reported 418 Mach-O slices (263 declaring 11.0, 106 declaring 14.0,
   39 declaring 14.4, and 10 declaring 26.0), a highest declared minimum of
   26.0, and `macOS minimum check passed`.
2. `--qt-startup-probe` printed
   `Qt startup probe passed: Qt 6.12.1, platform offscreen` in the Linux and
   macOS builds. In the Windows build the windowed launcher writes no console
   output; the step checks the exit code and passed.
3. `optees-macos-arm64.dmg` was downloaded from the GitHub Release and matched
   its `SHA256SUMS` entry. The extracted bundle was inspected on Linux with
   LLVM's `llvm-otool -l`, which shares no code with the release checker: all
   418 Mach-O files declare a macOS platform minimum, the highest is 26.0
   (the eight PySide6 and two `shiboken6` binaries), and none declares more.
   `Contents/Info.plist` declares `LSMinimumSystemVersion` 26.0 and
   `CFBundleShortVersionString` 0.11.1. The repository checker, run outside CI
   on the same download, gave the same counts.
4. `optees 0.11.1rc2` is on PyPI with provenance for the wheel and the source
   distribution, whose SHA-256 digests equal the GitHub Release `SHA256SUMS`.
   `verify-pypi` installed every profile from the index on Linux, Windows, and
   macOS; the macOS job ran on the `macos-15-arm64` image, and its `desktop`
   and `all` profiles installed PySide6 6.12.1 and passed. The GitHub
   `releases/latest` endpoint used by the desktop updater still returned
   `v0.11.0`.
5. On 2026-12-19 the user installed the rc.2 DMG on a physical macOS 26.6.2
   arm64 Mac and opened the application through **Open Anyway**; the desktop
   window rendered through the Cocoa platform plugin. `packaging/smoke_mcp.py`
   and an ad hoc stdio client connected to the installed
   `Contents/MacOS/optees-mcp` and completed validated solves. No MCP desktop
   application was configured with the executable. The run is recorded in
   [Native macOS manual acceptance](../evidence/native-macos-manual-acceptance.md);
   the Python package acceptance on the same Mac is recorded in
   [Python package manual acceptance](../evidence/python-package-manual-acceptance.md).

**Gate `NATIVE-MACOS-MIN`:** passed. The user closed the work unit on
2026-12-20.

The same manual run found two defects outside this unit's criteria: the
bundle registers as background-only, without a Dock icon or menu bar, and
every packaged `optees-mcp` start rebuilds Matplotlib's font cache (about
17 seconds on macOS). Both corrections are on `main` since pull request #15
and are tracked as separate Phase 4 items of `native-distribution.md`.
Release candidate `v0.11.1-rc.3` (release run `50658301973`) confirmed both.

## Stop Conditions

Stop and report to the user, without widening the unit, when:

- tests or the startup probe fail with the pinned PySide6;
- the frozen bundle lacks the offscreen platform plugin on any platform;
- a bundled library declares a minimum above 26.0;
- PyInstaller 6.20.0 or its hooks cannot package the pinned PySide6, or cannot
  build on the `macos-26` runner;
- constructing the main window requires network access or user data.

## Out Of Scope

- Supporting macOS earlier than 26 or Intel Macs with the DMG.
- Checking the macOS version in the desktop updater before offering a DMG.
- Developer ID signing and notarization.
- Mounting the final DMG in CI (`native-distribution.md` Phase 4).
- A lock for every bundled runtime library.
- Pinning PySide6 for Python package users.
- The bounded `--selftest` of Phase 6, which this probe does not replace.
- GitHub Actions updates and the MCPB package.

## Recorded Risks

- Users of `v0.11.0` on macOS 15 or earlier are offered `v0.11.1` by the
  desktop updater, which does not check the macOS version; after replacing the
  application they get a bundle macOS refuses to open. The release notes must
  state the new minimum and the Python-package alternative before the update
  is offered.
- macOS 15 users lose the DMG although PySide6 6.12.1 loaded there in CI; the
  minimum follows what the bindings declare, not what merely loads.
- CI and native builds stop following new PySide6 releases automatically; each
  update is a deliberate pin change.
- The offscreen probe does not exercise the Cocoa platform plugin; the manual
  launch in evidence step 5 covers it.
