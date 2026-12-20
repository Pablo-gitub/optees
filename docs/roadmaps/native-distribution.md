# Native Distribution And Update Roadmap

## Document Status

- **State:** in progress
- **Shipped baseline:** test-gated native release workflow, Windows per-user
  installer and portable ZIP, macOS DMG, Debian package, portable AppImage,
  checksum publication, updater handoff, and packaged MCP/reporting smoke tests
- **Remaining scope:** clean-account acceptance, signing and notarization,
  post-install version confirmation, AppImage hardening, and bounded self-test
- **Historical evidence:** the pre-installer audit is archived and must not be
  used as the current artifact matrix

This document records the move from portable platform bundles to explicit,
tested installation and update contracts, and tracks the remaining hardening.
It covers release CI, artifact reproducibility, native installation, update
handoff, and acceptance testing. It does not change solver behavior or the
local-service API.

Python wheel/source publication, dependency-profile separation, and the native
CLI companion are sequenced in
`python-package-and-headless-distribution.md`; this roadmap continues to own
platform installers and final native-artifact acceptance.

## Current Baseline

| Platform | Current artifact | Current behavior | Main limitation |
| --- | --- | --- | --- |
| Windows x64 | Inno Setup per-user installer; portable ZIP retained | Install under Local AppData or explicitly choose the portable flow | Signing and post-install version confirmation remain |
| macOS Apple Silicon | DMG containing `optees.app` and an Applications shortcut | User drags the app to Applications | Smooth first launch requires Developer ID signing and notarization |
| Ubuntu/Debian x86_64 | `.deb` package | Install through `apt`/`dpkg` with desktop integration | Clean-account installation and upgrade evidence remains |
| Other Linux x86_64 | AppImage | Mark executable and run from its selected location | Portable fallback with limited desktop integration |

The application checks the latest stable GitHub Release, downloads the selected
asset into a bounded staging location, verifies its checksum, and hands it to
the operating system using platform-specific behavior. An installer launch,
package-manager handoff, or opened disk image is not proof that the new version
was installed; post-install confirmation remains a separate state.

## Product Contracts

Optees must use these terms consistently:

- **Portable package:** runs from a user-selected path and is not registered as
  an installed application.
- **Installer:** registers an application location, version, shortcuts, and an
  uninstall path according to platform conventions.
- **Update check:** discovers a newer compatible release.
- **Verified download:** a complete artifact whose expected checksum entry was
  found and matched.
- **Update handoff:** launches a native installer or presents explicit manual
  replacement steps.
- **Installed update:** verified only after the new application version starts
  from its intended installation location.

The UI must not say that an update was installed merely because the operating
system accepted a request to open the downloaded file.

## Target Artifact Matrix

| Platform | Canonical artifact | Optional artifact | Installation target |
| --- | --- | --- | --- |
| Windows x64 | `optees-windows-x64-setup.exe` built with Inno Setup | Portable ZIP | Per-user application directory under Local AppData |
| macOS Apple Silicon | Signed/notarized DMG when credentials are available | Ad-hoc signed contributor DMG | `/Applications/Optees.app` through the normal drag workflow |
| Linux x86_64 | Debian package for Ubuntu and Debian | AppImage labelled **Portable** | `/opt/optees` with launchers and desktop integration registered by the package |

Architectures not present in this matrix must be reported as unsupported; a
same-platform asset must not be selected while silently ignoring architecture.

## Phase 0 - Merge Gate And Factual Audit

- [x] Merge the local solver platform into `main` with a clean full-suite run.
- [x] Create `codex/native-installers` from the updated `main`.
- [ ] Record the exact behavior of every currently published artifact on a
  clean operating-system account.
- [ ] Record where the current updater downloads files and what application the
  operating system opens for setup, DMG, Debian, and AppImage assets.
- [ ] Confirm whether user configuration and generated data live outside the
  replaceable application directory on every platform.
- [x] Correct documentation that calls a portable archive an installer or an
  update handoff an installed update.

**Exit criterion:** the current behavior and every known manual step are
documented without relying on assumptions from the build workflow.

## Phase 1 - Continuous Integration And Reproducible Build Inputs

- [x] Add a CI workflow for pull requests and pushes independently from tagged
  release publication.
- [x] Run the fast non-GUI suite on every supported development change and
  define scheduled or merge-gate jobs for GUI, benchmark, and TCP groups.
- [x] Make the release workflow depend on a successful test gate for the exact
  release commit.
- [x] Pin PyInstaller, its hooks, and platform packaging tools to reviewed
  versions.
- [x] Replace the rolling AppImageKit `continuous` download with a pinned
  version and verified checksum.
- [ ] Introduce reviewed constraints for the runtime libraries bundled into
  native artifacts while keeping runtime compatibility policy explicit in
  `pyproject.toml`. Build tooling is pinned in
  `packaging/requirements-build.txt`; `NATIVE-MACOS-MIN` pins the Qt bindings
  in `packaging/constraints-native.txt`; the other bundled libraries still
  resolve at build time. This item was previously marked complete although
  only build tooling was pinned.
- [x] Pin third-party GitHub Actions by commit SHA and document the
  update process.
- [ ] Generate `SHA256SUMS` only after every final artifact has passed its
  platform smoke test.

**Exit criterion:** a tagged release cannot be published from an untested
commit or from unreviewed rolling packaging inputs.

## Phase 2 - Platform-Aware Update Orchestration

- [x] Replace generic asset selection with an application-layer update plan
  and continue migrating the download-and-open flow. The plan records
  platform, architecture, artifact kind, staging subdirectory, checksum,
  handoff method, and whether manual action remains.
- [x] Complete use of the update plan through download and handoff instead of
  passing generic filesystem paths through the presentation layer.
- [x] Keep operating-system process launching behind a dedicated port instead
  of placing platform behavior in the Qt controller.
- [x] Represent `downloading`, `downloaded`, `verification_failed`, `installer_launched`,
  `manual_action_required`, and `replacement_scheduled` as distinct states.
- [x] Use a persistent staging location appropriate to the current user rather
  than relying on the system temporary directory for the only copy.
- [x] Fail closed when `SHA256SUMS` exists but contains no matching entry for
  the selected artifact.
- [x] Enforce an expected artifact name, a bounded download size, safe filename
  handling, and cleanup of stale partial downloads.
- [x] Report download progress and do not close Optees until the native handoff
  is known to have started successfully.
- [x] Keep update checks disabled for source/development runs.
- [x] Unit-test platform and architecture selection, verification failure,
  process-launch failure, and every state transition.

**Exit criterion:** the core update flow is deterministic and testable without
starting Qt or performing a real network request.

## Phase 3 - Windows Native Installer

Release-candidate note: `v0.9.0-rc.1` built macOS and Linux successfully but
failed the Windows packaged-service smoke test. RC2 made startup failures
observable and revealed that the companion executable selected a PyInstaller
runtime hook by positional index instead of `local_server.py`. RC3 selects both
Windows entry points by source path while preserving their runtime hooks. Final
Windows acceptance remains pending until that pipeline and the clean-machine
checklist pass.

- [x] Add a versioned Inno Setup script under `packaging/windows/`.
- [x] Install per user under Local AppData without requiring administrator
  privileges.
- [x] Register Optees in Windows installed-app management with publisher,
  version, icon, uninstall command, and stable application identity.
- [x] Add a Start Menu shortcut and make a desktop shortcut opt-in.
- [x] Preserve user configuration across upgrades and uninstall only files
  owned by the installer.
- [x] Build `optees-windows-x64-setup.exe` in GitHub Actions and retain the ZIP
  only when explicitly labelled **Portable**.
- [x] Update release discovery to prefer the setup executable.
- [ ] Launch the visible installer for updates, close the running application
  safely, and verify the new version on the next start. Launch and safe close
  are implemented; post-install version confirmation remains.
- [x] Add Windows version metadata to the executable and installer.
- [x] Package the local API as a dedicated `optees-server.exe` companion so the
  GUI can start it without a console and release smoke tests can capture
  startup failures from the headless process.
- [x] Package a distinct `optees-mcp.exe` stdio companion for local agents;
  never configure the token-authenticated REST executable as an MCP server.
- [ ] Add code signing when a suitable certificate becomes available; until
  then document the SmartScreen limitation without implying trust certification.

**Acceptance tests:** on a clean non-administrator Windows 10/11 account,
install, launch, execute one small solver job, start the local service, update
over the previous version, confirm the version and preserved settings, and
uninstall without leaving application binaries behind.

## Phase 4 - macOS Distribution And Update Handoff

- [x] Keep the DMG drag-to-Applications workflow as the canonical installation
  contract.
- [ ] Normalize the bundle display name and application filename as `Optees`.
- [ ] Mount the final DMG in CI and verify bundle metadata, resources, signature,
  local-service startup, and one small solver execution from the mounted image.
- [ ] When credentials exist, sign nested binaries, enable hardened runtime,
  notarize, staple, and validate the final distributed artifact.
- [x] When credentials do not exist, label the artifact as an ad-hoc signed
  contributor build and retain accurate Gatekeeper instructions.
- [x] Make the updater open the verified DMG and present the remaining
  drag/replace step instead of claiming automatic installation.
- [ ] Test replacement of an existing `/Applications/Optees.app` copy and
  confirm that user settings survive.
- [x] Include `Contents/MacOS/optees-mcp` and smoke-test capability discovery
  from the packaged bundle before DMG creation.
- [x] State a macOS minimum that matches every bundled binary and is checked by
  the release workflow, with pinned Qt bindings and a packaged Qt startup
  probe. Detailed work unit: `native-macos-minimum-plan.md`
  (`NATIVE-MACOS-MIN`): macOS 26 with PySide6 6.12.1, chosen after the
  `v0.11.1-rc.1` DMG declared binaries requiring macOS 26. Gate passed by
  `v0.11.1-rc.2` (release run `48888643012`).
- [x] Keep the bundle a regular application with a Dock icon and menu bar.
  `v0.11.1-rc.2` and every DMG since `v0.9.0` registered as background-only;
  the shared bundle metadata now sets `LSBackgroundOnly` to false and the
  release bundle check rejects background-only keys. Confirmed by
  `v0.11.1-rc.3` (release run `50658301973`): its DMG declares
  `LSBackgroundOnly` false, and on macOS 26 the installed application
  registered as a foreground application with a Dock icon and menu bar
  ([Native macOS manual acceptance](../evidence/native-macos-manual-acceptance.md)).
- [x] Persist Matplotlib's font cache for packaged entry points. PyInstaller's
  runtime hook gives every process a new `MPLCONFIGDIR`, so each packaged
  `optees-mcp` start rebuilds the cache (about 17 seconds on macOS). An
  Optees runtime hook now replaces it with a per-user cache keyed by version
  and bundle location, respects an explicit `MPLCONFIGDIR`, and keeps the
  temporary directory for AppImage, translocated, or unwritable locations.
  Confirmed by `v0.11.1-rc.3` (release run `50658301973`): the Windows,
  macOS, and Linux builds include the Optees hook instead of PyInstaller's,
  and every packaged smoke passed. In the macOS build only the first packaged
  start built the cache, and the MCP smoke took 5 seconds against 25 for
  `v0.11.1-rc.2`; on the user's Mac the installed `optees-mcp` passed the
  smoke in about 3 seconds against about 17. Windows and Linux showed no
  measurable cache cost in either candidate. The rc.3 AppImage passed the MCP
  smoke on Linux with its temporary cache, as designed.

**Acceptance tests:** clean-account installation, first launch with quarantine
attributes, manual update over an older version, local-service startup, one
solver job, and removal of the application bundle.

## Phase 5 - Linux Native And Portable Distribution

- [x] Define the AppImage as a portable contract rather than a package-manager
  installation.
- [x] Select a Debian package as the canonical installed-app contract for
  supported Ubuntu and Debian x86-64 systems. This does not imply support for
  every Linux distribution.
- [x] Build a versioned `.deb` whose payload lives under `/opt/optees`, with
  stable `optees`, `optees-server`, and `optees-mcp` launchers under
  `/usr/bin`.
- [x] Register the desktop entry and application icon under the standard
  `/usr/share/applications` and `/usr/share/icons/hicolor` locations so Optees
  appears in the GNOME application launcher like a normal installed app.
- [x] Declare package metadata, runtime requirements, upgrade behavior, and
  ownership so `apt`/`dpkg` can install, replace, and remove application files
  without deleting per-user settings or exported results.
- [ ] Build and inspect the `.deb` in release CI, then install it on a clean
  Ubuntu 24.04 LTS runner or VM before executing the packaged self-test.
- [x] Update release discovery to prefer the `.deb` on supported Debian-family
  systems while retaining AppImage selection for the portable flow.
- [x] Hand a verified `.deb` update to the system package installer and state
  clearly that administrator confirmation is required; Optees must not attempt
  silent privilege escalation.
- [x] Check in a reproducible Python 3.12 Conda environment and document Conda
  and standard-library `venv` setup for fresh macOS, Windows, and Linux source
  checkouts.
- [ ] Test the final AppImage itself, not only its source PyInstaller directory.
- [ ] Verify normal FUSE execution and the documented extract-and-run fallback
  separately.
- [ ] Add complete desktop metadata, version metadata, icon, and categories.
- [x] Keep AppImage desktop integration outside the Optees contract. Users who
  choose the portable artifact run it from their selected location; Optees
  does not silently move or register it.
- [ ] If self-update is retained, embed reviewed AppImage update information,
  publish the matching `.zsync` asset, and use an atomic replacement strategy.
- [ ] Otherwise, present a verified download and explicit manual replacement
  instructions without closing the current application prematurely.
- [x] Expose the bundled MCP stdio companion through the stable AppImage
  argument `--mcp-server` and smoke-test the final AppImage entry point.

**Acceptance tests:** on a clean Ubuntu 24.04 LTS x86-64 installation, install
the `.deb`, launch Optees from GNOME, run one solver job, start the REST and MCP
companions, upgrade over an older package, confirm preserved user settings, and
remove it through the package manager. Test the AppImage separately on Ubuntu
and at least one non-Debian desktop distribution, including the observed
NVIDIA/Qt/OpenGL startup path and software-rendering fallback.

## Phase 6 - Packaged Runtime Self-Test

- [x] Bundle Matplotlib's dynamically selected SVG backend and require the
  packaged reporting smoke to download and validate both PNG and SVG charts.
- [ ] Add a bounded `--selftest` mode that exercises packaged assets, i18n,
  SciPy LP, OR-Tools MILP, and local-service startup without user data.
- [ ] Run it against the final Windows installer result, mounted macOS bundle,
  and final Linux AppImage.
- [ ] Verify at least one authenticated REST job through completion rather than
  checking capability discovery alone.
- [ ] Keep self-test output machine-readable and free of local secrets.
- [ ] Upload diagnostic logs only on CI failure and never include session tokens.

**Exit criterion:** native library presence and actual solver execution are
verified together in the same artifacts users download.

## Phase 7 - Release Candidate And Documentation

- [x] Prepare the local `0.11.0` version metadata and release summary for QP,
  linear-scenario optimization, and packaged SVG reporting; tag publication and
  native artifact acceptance remain pending.
- [x] Update `README.md`, `docs/architecture/overview.md`, `docs/guides/releasing.md`, and the
  landing page with the local solver platform and truthful platform-specific
  installation/update instructions.
- [x] Publish a release candidate before the stable release.
- [ ] Download every release-candidate artifact from GitHub rather than testing
  only local build outputs.
- [ ] Execute and record the platform acceptance matrix.
- [x] Promote stable releases only after mandatory automated gates pass and
  remaining manual acceptance limitations are recorded explicitly.
- [x] Update the local-service packaging acceptance criterion after the tagged
  artifacts have been verified.

## Priority

### Delivered Release Foundation

- Test-gated release workflow.
- Fail-closed checksum verification.
- Final-artifact smoke tests with one real solver execution.
- Windows Inno Setup installer and truthful portable ZIP labelling.
- Accurate macOS and Linux update handoff text.

### Remaining Release Acceptance

- Clean-account installation and upgrade evidence on every target platform.
- Post-install version confirmation where the native handoff cannot prove it.
- The bounded packaged self-test described in Phase 6.

### P1 - Product Hardening

- Platform-aware update orchestration and persistent staging.
- Progress reporting and post-update version confirmation.
- Ubuntu/Debian `.deb` packaging and native desktop integration.
- AppImage runtime diagnostics and portable update behavior.
- Build dependency constraints and reproducibility evidence.

### P2 - Later Distribution Depth

- Windows signing certificate.
- Apple Developer ID signing and notarization.
- Additional CPU architectures.
- Additional Linux package formats, delta updates, SBOM, and build provenance
  attestations.

## Explicitly Deferred

- Microsoft Store, MSIX, Mac App Store, Snap, and Flatpak distribution.
- Silent privileged installation or background elevation.
- A custom cross-platform package manager inside Optees.
- Automatic rollback before native installer behavior and persistent user-data
  boundaries have been verified.

## Definition Of Done

This roadmap is complete only when a user can install an older release through
the documented platform path, run a solver and the local service, accept an
update, start the new version from the intended location with settings intact,
and uninstall or remove Optees according to the same documented contract.
