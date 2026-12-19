# Releasing Optees

This document closes the loop between the source version, packaged application,
GitHub Release, and in-app update checker.

Every version tag is tested before packaging. The release workflow runs the
authoritative complete suite against the exact tagged commit; Windows, macOS,
and Linux builds cannot start unless that gate succeeds. Pull requests and
pushes to `main` also use the independent CI workflow documented in
`docs/guides/testing.md`.

The current procedure describes the artifacts that exist today. Remaining
native-installer, updater, and packaged-acceptance hardening is tracked in
`docs/roadmaps/native-distribution.md`; do not describe those planned
capabilities as already released.

## Reproducible Packaging Inputs

Runtime compatibility remains declared in `pyproject.toml`. Native-release
tools are intentionally separate and exactly pinned in
`packaging/requirements-build.txt`; changing those versions requires review and
new artifact verification on Windows, macOS, and Linux.

The Qt bindings bundled into the native applications (`PySide6`,
`PySide6_Essentials`, `PySide6_Addons`, and `shiboken6`) are pinned together in
`packaging/constraints-native.txt`. The native build, the release quality
gate, and every CI test job install with `--constraint` on that file, so the
tested Qt is the shipped Qt; Python package users still resolve PySide6
themselves. Change the pins only in a reviewed change. PySide6 records the SDK
of its own build host as the minimum macOS of its binding modules (15.0 for
6.11, 26.0 for 6.12), so a new version can raise the minimum without notice:
the macOS gate below rejects it until the promised minimum is raised
deliberately or the previous pin is kept.

SciPy is currently constrained to the validated `>=1.16,<1.18` series. With
SciPy 1.18, the pinned PyInstaller toolchain produced a Linux bundle whose
frozen HiGHS backend failed its packaged health check. Do not remove or widen
this bound until the packaged MCP smoke test solves `lp.continuous`
successfully on all three release platforms.

The Linux workflow downloads `appimagetool` 1.9.1 from the official
`AppImage/appimagetool` release and checks its published SHA-256 digest before
executing it. Do not replace this with a `continuous` or latest-release URL.

Every third-party GitHub Action is referenced by an immutable commit SHA, with
the corresponding major tag retained as an inline comment. Dependabot checks
these references weekly. Review proposed updates against the upstream release
notes and require CI to pass; packaging-related action updates also require a
new release-candidate artifact check before a stable tag is published.

## Release Invariants

For a stable release `vX.Y.Z` or candidate `vX.Y.Z-rc.N`:

1. `src/optees/__init__.py` must contain the PEP 440 equivalent: `X.Y.Z` for a
   stable release or `X.Y.ZrcN` for a candidate.
2. The corresponding Git tag must point to the commit containing that version.
   CI rejects mismatched stable and RC spellings before packaging.
3. `optees.spec` derives native numeric metadata from the same version; do not
   insert a version string into the spec file.
4. The GitHub Release must include the platform artifacts, the Python wheel
   and source distribution, and `SHA256SUMS`.
5. Once any file of a version reaches PyPI, that version is immutable: never
   delete, move, or rebuild its tag, and ship every correction as a new
   version.

The in-app updater compares the installed `__version__` with the latest GitHub
Release tag, selects a platform-specific artifact, and verifies the download
against `SHA256SUMS` when that asset is present.

## Pre-Release Verification

Run this from the project root in the `optees` environment:

```bash
PYTHONPATH=src python -m pytest -q
python -m pip install "build>=1.2,<2" "twine>=6.1,<7"
python -m build --wheel --sdist --outdir dist-python
python packaging/validate_python_distribution.py dist-python --rebuild-sdist
python -m twine check --strict dist-python/*
python -m pip install ".[desktop,plot,local-service,mcp]" \
  --constraint packaging/constraints-native.txt
python -m pip install --requirement packaging/requirements-build.txt
python -m PyInstaller optees.spec --noconfirm --clean
```

These local Python files are only a pre-tag check. Never upload them by hand:
the release workflow builds its own wheel and source distribution from the
tagged commit and is the only publisher to GitHub Releases and PyPI.

On macOS, verify the bundle version and the required runtime assets:

```bash
plutil -p dist/optees.app/Contents/Info.plist
test -f dist/optees.app/Contents/Resources/assets/i18n/en.json
test -f dist/optees.app/Contents/Resources/assets/i18n/it.json
test -f dist/optees.app/Contents/Resources/assets/icons/assistant.png
```

`CFBundleVersion` and `CFBundleShortVersionString` must equal the numeric base
version in `src/optees/__init__.py`; candidate identity remains available in
`CFBundleGetInfoString` and in the application. The command also verifies that
PyInstaller bundles the JSON locales and the Modeling Assistant icon.

The DMG supports macOS 26 or later on Apple silicon. The value is
`MACOS_MINIMUM_SYSTEM_VERSION` in `src/optees/core/build_metadata.py`, which
also sets `LSMinimumSystemVersion`. Release builds run on the GitHub-hosted
`macos-26` arm64 runner, the oldest promised system, and run:

```bash
python packaging/check_macos_minimum.py dist/optees.app
```

The check reads the minimum macOS declared by every Mach-O slice in the bundle
(`minos` in `LC_BUILD_VERSION` or `LC_VERSION_MIN_MACOSX`). It fails when a
slice declares a newer minimum or none, or when `Info.plist` differs, and
prints the count per declared minimum as release evidence. Raising the
minimum means changing that constant, the release notes in `release.yml`,
this guide, and the build runner together; the workflow contract tests
enforce the link between the constant, the runner, and the release notes.

Each native build also runs the packaged application with
`--qt-startup-probe` and `QT_QPA_PLATFORM=offscreen`: it creates the Qt
application, builds the main window without showing it, prints the Qt version,
and exits. Use the same command for a local check without a visible window;
the normal manual acceptance test remains launching the generated `.app` on
macOS.

### Windows OR-Tools integrity

The Windows OR-Tools wheel keeps its native dependency closure in
`ortools/.libs`. `optees.spec` deliberately copies every file from that
directory and removes same-named DLLs that PyInstaller may have discovered
elsewhere on the runner. This prevents a package that either misses
`ortools.dll` or combines it with unrelated Abseil/Protobuf builds.

Packaged artifact generation also exercises the Windows-compatible atomic
storage path. Windows does not provide `os.fchmod`; temporary artifact files
must therefore be restricted through their path before the atomic replace.
The release reporting smoke test is the cross-platform acceptance gate for
both canonical tables and graphical artifacts.

The release workflow compares the SHA-256 hash of every bundled OR-Tools DLL
with the installed wheel before creating the native installer and portable
ZIP. A missing or different file fails the platform build. This integrity
check verifies bundle provenance; a future packaged `--selftest` command
should additionally execute a tiny MILP to verify runtime loading end to end.

### Native MCP companion

Every native artifact must expose MCP stdio independently from the
token-authenticated REST service. Release CI starts the packaged MCP entry
point, initializes an MCP client session, lists its tools, and calls
`optees_list_capabilities`. Linux repeats this check against the final AppImage
through `--mcp-server`.

The packaged local-service smoke allows up to 60 seconds for cold startup on
each platform because the first frozen Matplotlib import may build its font
cache. It still fails immediately when the process exits before becoming
healthy, so a crash is not mistaken for a slow initialization.

Only that first start should pay this cost. `optees.spec` adds
`packaging/pyinstaller/hooks` to `hookspath`; its `rthooks.dat` replaces
PyInstaller's `pyi_rth_mplconfig.py`, which gives every process a new
temporary `MPLCONFIGDIR`, with `pyi_rth_optees_mplconfig.py`. The replacement
keeps the cache under `matplotlib/<version>-<bundle hash>` in the per-user
Optees cache directory (`src/optees/core/matplotlib_cache.py`). PyInstaller
logs that it skips its own Matplotlib runtime hook; that warning is expected,
and the spec fails the build if the replacement is not the hook in use. To
check a local build, run `packaging/smoke_mcp.py` twice against the packaged
`optees-mcp`: only the first run may print "Matplotlib is building the font
cache".

Expected installed entry points are:

- Windows: `optees-mcp.exe` beside `optees.exe`;
- macOS: `optees.app/Contents/MacOS/optees-mcp`;
- Linux: `optees-linux-x86_64.AppImage --mcp-server`.

An `OPTEES_LOCAL_SERVER_TOKEN` error means the REST companion was launched by
mistake and is a release-acceptance failure for an MCP configuration.

## Publish A Release

After the version-bump commit and all checks succeed:

```bash
git push origin main
git tag vX.Y.Z
git push origin vX.Y.Z
```

Pushing the tag starts `.github/workflows/release.yml`. The workflow builds:

| Platform | Artifact |
| --- | --- |
| macOS 26+ Apple Silicon | `optees-macos-arm64.dmg` |
| Windows x64 | `optees-windows-x64-setup.exe` |
| Windows x64, portable | `optees-windows-x64-portable.zip` |
| Ubuntu/Debian x86_64 | `optees-linux-x86_64.deb` |
| Linux x86_64 portable | `optees-linux-x86_64.AppImage` |
| Python 3.12+, all platforms | `optees-<version>-py3-none-any.whl` |
| Python source distribution | `optees-<version>.tar.gz` |

`<version>` is the PEP 440 spelling, for example `0.12.0rc1` for the tag
`v0.12.0-rc.1`.

Before packaging, each native build runs the bundled executable's
`--update-probe`. This verifies that the packaged CA bundle can establish an
HTTPS connection to the public GitHub Releases endpoint; a source-only network
check is not sufficient because frozen Python runtimes have different default
certificate paths. In GitHub Actions the probe uses the workflow's short-lived
`GITHUB_TOKEN` to avoid shared-runner anonymous API rate limits. The token is
passed only to the probe process and is never embedded in a release artifact.

The release job then creates `SHA256SUMS` and attaches it with the artifacts.
Check the completed GitHub Action and download the macOS DMG for a manual
install/update test before announcing the release. On each platform, also
configure a local MCP client against the packaged entry point and run
`optees_list_capabilities` before promoting a release candidate.

### Python package publication

The work unit is `docs/roadmaps/python-distribution-publication-plan.md`. This
path first ran for `v0.11.1-rc.1`, whose evidence is recorded there. The same
tag also publishes the Python package:

1. `python-build` builds the wheel and source distribution once, validates
   them against the tag, rebuilds the wheel from the source distribution, and
   runs `twine check --strict`.
2. `python-acceptance` installs that exact wheel into clean environments for
   every profile on Linux, Windows, and macOS, and starts the installed
   `optees-cli`, `optees-mcp`, and `optees-server` as described in the
   [testing guide](testing.md#python-distribution-gate).
3. The GitHub Release job runs only after native builds and Python acceptance
   succeed, and attaches both Python files with their hashes in `SHA256SUMS`.
4. `publish-pypi` waits for approval in the GitHub environment `pypi`. Open
   the workflow run, choose **Review deployments**, select `pypi`, and approve.
   The job then uploads the same files through PyPI Trusted Publishing; no
   token or password exists in the repository.
5. `verify-pypi` waits for the version on PyPI, checks that every PyPI file has
   the hash listed in the release `SHA256SUMS`, installs every profile from
   `pypi.org` on the three platforms, and starts the same entry points.

Release candidates are published to PyPI as pre-releases. Installers skip
pre-releases only when a final release exists, so the very first candidate is
what an unpinned `pip install optees` receives until the first final release.

The one-time configuration lives outside the repository. On PyPI, the trusted
publisher names owner `Pablo-gitub`, repository `optees`, workflow
`release.yml`, and environment `pypi`. On GitHub, the `pypi` environment
requires a reviewer and accepts deployments only from tags matching `v*`.

### Recovery

- **A job fails before `publish-pypi`:** nothing reached PyPI. Fix the cause and
  publish a new tag; a tag may be replaced only when no file of its version is
  on PyPI.
- **`publish-pypi` fails or PyPI rejects the publisher:** correct the PyPI or
  GitHub configuration and re-run the failed jobs, which asks for approval
  again. Never switch to an API token.
- **Partial upload:** re-run `publish-pypi`. It skips files already on PyPI and
  uploads the missing one; `verify-pypi` must then pass.
- **`verify-pypi` fails, or a defect appears after publication:** yank the
  version on PyPI with a reason, mark the GitHub Release accordingly, and
  release a fixed patch version. Never replace a published file.

### Artifact and report smoke

The tagged release workflow runs the dependency-free portion of this smoke
against every native package before publishing it. It verifies a solved and
independently validated LP, a Markdown table, a PNG chart, authenticated
downloads and SHA-256 headers, a composed Markdown report, the packaged Typst
template, and structured PDF-backend diagnostics. When Pandoc and Typst happen
to be available on the runner, it also composes and verifies a real PDF.

For each installed macOS, Windows, and Linux release candidate:

1. complete one small LP job through the local service;
2. request its canonical result table and one graphical artifact;
3. poll both operations until `available` and verify progress reaches 100;
4. compose and download a Markdown report containing the job status and both
   artifacts;
5. call the report-backend diagnostic through REST or MCP;
6. when `pandoc.typst.v1` is available, compose and download the equivalent
   PDF, inspecting fonts, page breaks, wide tables, captions, links, and footer;
7. start another artifact or report, cancel it, and verify that it remains
   `cancelled` without late publication.

Record the platform, package type, backend versions, generated hashes, and
result in the release acceptance evidence. PDF unavailability is acceptable
while Pandoc and Typst remain optional, but it must be reported through the
structured backend diagnostic rather than a generic failure.

## Signing And Update Handoff

When the Apple Developer ID and notarization secrets are configured, the macOS
workflow signs, notarizes, staples, and verifies the `.app`. Without them, it
ad-hoc signs the bundle, and Gatekeeper blocks its first launch. Since macOS 15
Control-click **Open** no longer bypasses this: after **Done**, open **System
Settings → Privacy & Security** and choose **Open Anyway** for Optees.

The updater downloads and checksum-verifies the release artifact, opens it with
the operating system, and then closes Optees. On Windows, the preferred artifact
is the visible per-user Inno Setup installer; the ZIP remains an explicitly
portable fallback. On Ubuntu and Debian, the preferred artifact is the `.deb`,
which is handed to the system package installer and requires the user's normal
administrator confirmation. Other Linux distributions retain the AppImage
portable flow. On macOS, the user drags the app from the DMG. Optees does not
silently elevate privileges or overwrite a running installation.

On its first installation, Inno Setup also asks for the artifact/report export
directory and defaults to the current user's conventional
`%USERPROFILE%\Downloads\Optees` path. The destination remains editable in the
installer so users with redirected or organization-managed folders can select
the appropriate location. The value is stored in
`%LOCALAPPDATA%\Optees\settings.json` for both desktop and MCP companions.
Upgrades must skip this initialization when the shared settings file exists.
