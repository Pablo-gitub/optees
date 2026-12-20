# Changelog

## 0.11.1-rc.3 — release candidate

### Build and release

- The macOS application is a regular application again, with a Dock icon,
  an app switcher entry, and a menu bar. Since `0.9.0` the bundle had been
  marked background-only because it also contains the console `optees-mcp`
  companion. The release build now fails if `Info.plist` hides the
  application.
- Release notes and the release guide describe the macOS first-launch step
  as **Open Anyway** in Privacy & Security; Control-click **Open** no longer
  works on macOS 15 and later.
- Native builds keep Matplotlib's font cache between starts instead of
  rebuilding it in every process, which made each packaged `optees-mcp`
  start take about 17 seconds on macOS. An Optees runtime hook replaces
  PyInstaller's `pyi_rth_mplconfig` and uses a per-user cache directory keyed
  by the application version and bundle location: `~/Library/Caches/Optees`,
  `%LOCALAPPDATA%\Optees`, or `$XDG_CACHE_HOME/optees` (default
  `~/.cache/optees`), under `matplotlib`. An `MPLCONFIGDIR` set in the
  environment is respected. AppImage launches, translocated macOS apps, and
  unwritable cache directories keep the previous temporary directory.

### Python package

- Package acceptance installs each optional profile into its own fresh
  environment and starts the installed `optees-cli`, `optees-mcp`, and
  `optees-server` there: a complete MCP session, and a REST session with jobs,
  artifacts, and reports. Before, it only imported their modules.

## 0.11.1-rc.2 — release candidate

### MILP

- Add optional finite non-negative `solver.mip_abs_gap` to `milp.linear`,
  preserving it through model edits and JSON import/export.
- Apply CP-SAT absolute and relative gap tolerances; apply CBC relative gap
  through OR-Tools generic solver parameters. CBC absolute gap remains
  unsupported by this integration and produces an explicit warning.
- Expose requested/applied gap diagnostics and absolute incumbent-bound gap.
- Include objective offsets consistently in reported bounds and gaps; clarify
  solver optimality under tolerances rather than exact certification.

### Python package

- Publish Optees on PyPI as `optees`. The base package is headless and does
  not install PySide6; the `desktop`, `local-service`, `mcp`, and `plot`
  extras enable the other surfaces.
- Attach the wheel and source distribution to the GitHub Release with their
  hashes in `SHA256SUMS`. The release workflow tests those exact files on
  Linux, Windows, and macOS, uploads them through PyPI Trusted Publishing after
  approval, and verifies the published files from the index.

### Build and release

- The macOS DMG requires macOS 26 or later on Apple silicon. The PySide6 6.12
  binding modules it bundles are built for macOS 26; `0.11.1-rc.1` already
  contained them while stating macOS 14+. The library, CLI, and MCP server do
  not use Qt and keep working on older macOS through the Python package.
- Build macOS artifacts on the GitHub-hosted macOS 26 runner. Each release
  build checks the minimum macOS declared by every bundled binary and proves on
  Linux, Windows, and macOS that the packaged application starts Qt.
- Pin the Qt bindings for native builds and tests in
  `packaging/constraints-native.txt`, so the tested Qt is the shipped Qt.

No new solver backend is included.
