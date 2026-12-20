# Native macOS Manual Acceptance

This record collects manual checks of the native macOS DMG on physical Macs.
It complements the automated release build checks described in the
[release procedure](../guides/releasing.md) and supplies evidence step 5 of
[`NATIVE-MACOS-MIN`](../roadmaps/native-macos-minimum-plan.md). Each run
states what it covered and what it did not.

## `v0.11.1-rc.2` DMG on macOS 26 arm64 (2026-12-19)

### Environment And Artifact

| Item | Value |
| --- | --- |
| Machine | Apple Silicon (arm64), physical Mac |
| Operating system | macOS 26.6.2 (build 25G83) |
| Artifact | `optees-macos-arm64.dmg` from GitHub Release `v0.11.1-rc.2`, downloaded with Safari |
| Size | 158,735,608 bytes, equal to the release asset; the SHA-256 was not computed in this run |
| Installation | `optees.app` dragged from the DMG to `/Applications` |
| Bundle metadata | `CFBundleShortVersionString` 0.11.1, `CFBundleGetInfoString` "Optees 0.11.1-rc.2", `LSMinimumSystemVersion` 26.0 |
| Signature | ad-hoc, no team identifier; `codesign --verify --deep --strict` passes |

`packaging/check_macos_minimum.py` reports a highest declared minimum of 26.0
for the installed bundle; `optees` and `optees-mcp` themselves declare 11.0.

### Results

| Check | Result |
| --- | --- |
| First launch | Gatekeeper blocked the app as unverifiable. After **Done**, **System Settings → Privacy & Security → Open Anyway** and authentication, `syspolicyd` logged "Allowing code due to user override" and the app opened. Control-click **Open** is no longer offered on macOS 15 and later |
| Desktop window | Rendered correctly through the Cocoa platform plugin; Settings shows "Optees 0.11.1rc2" and the updater reports no newer version |
| MCP companion | `packaging/smoke_mcp.py /Applications/optees.app/Contents/MacOS/optees-mcp` passed: complete tool list, capability discovery, LP `optimal` and `verified` |
| MCP solves | An ad hoc stdio client saw 23 tools and 16 capabilities; the forecasting example was `verified`, a 0/1 Knapsack `optimal` with objective 90, and a MILP `optimal` and `verified` |
| Launch Services registration | **Failed.** The app registered as `BackgroundOnly`: no Dock icon, no app switcher or Force Quit entry, and no menu bar |

### Defect: Background-Only Bundle

The installed `Info.plist` contains `LSBackgroundOnly = true`, although no
repository file sets it. PyInstaller 6.20.0 gives `COLLECT` the `console`
setting of the last collected executable and `BUNDLE` the setting of
`COLLECT`. Since `optees-mcp` (`console=True`) is collected after the GUI, the
bundle inherits `console=True`, and PyInstaller then adds
`LSBackgroundOnly = true`. The defect has existed since the MCP companion was
added to native builds in `v0.9.0`.

The correction sets `LSBackgroundOnly` to `False` in `macos_info_plist()`,
which PyInstaller applies after its defaults, and makes the release bundle
check reject `LSBackgroundOnly` or `LSUIElement`. It was verified locally:

- a minimal two-executable PyInstaller 6.20.0 build reproduces
  `LSBackgroundOnly = true` without the key and produces `false` with the
  repository metadata;
- the updated check rejects the installed `v0.11.1-rc.2` bundle with exactly
  this problem;
- a copy of the `v0.11.1-rc.2` bundle whose only change is
  `LSBackgroundOnly = false`, re-signed ad hoc, registers as `Foreground`, and
  its `optees-mcp` passes `packaging/smoke_mcp.py` without being registered as
  an application.

A release build of the corrected specification has not yet been observed.

### Startup Latency

Every start of the packaged `optees-mcp` took about 17 seconds (16.85 s and
16.81 s in two consecutive smoke runs), because Matplotlib rebuilds its font
cache each time. PyInstaller's `pyi_rth_mplconfig` runtime hook points
`MPLCONFIGDIR` at a new temporary directory for every process. The Python
package reuses the per-user Matplotlib cache and does not pay this cost after
its first start. MCP clients with a short startup timeout may fail to connect.

### Not Covered

- An MCP desktop client configured with the packaged executable; the clients
  were the repository smoke and an ad hoc stdio client.
- Update over an existing installation and preservation of user settings.
- The local REST service started from the desktop application.
- Intel Macs and macOS releases older than 26.

## Persistent Matplotlib Font Cache, Local Build (2026-12-19)

This run checks the correction for the startup latency above. It is a local
contributor build, not a release artifact.

| Item | Value |
| --- | --- |
| Machine | The same Mac, macOS 26.6.2 arm64 |
| Build | `python -m PyInstaller optees.spec --noconfirm` from the correction branch, PyInstaller 6.20.0 and pyinstaller-hooks-contrib 2026.5 |
| Environment | Python 3.12.9 and Matplotlib 3.10.7 from a local conda environment; PySide6 6.9.3 instead of the release pin 6.12.1 |
| Bundle | `dist/optees.app`, ad-hoc signed by PyInstaller, started in place without a DMG or `/Applications` copy |

The build log shows PyInstaller skipping its own Matplotlib runtime hook and
including `pyi_rth_optees_mplconfig.py`; the spec check passed.
Each row is one wall-clock run of `packaging/smoke_mcp.py` against
`dist/optees.app/Contents/MacOS/optees-mcp`, in order:

| Run | `MPLCONFIGDIR` | Wall time | Font cache message |
| --- | --- | --- | --- |
| Baseline 1 | New temporary directory per process, as PyInstaller's hook did | 16.97 s | Printed |
| Baseline 2 | New temporary directory per process | 15.42 s | Printed |
| Persistent 1 | Unset; the hook created `~/Library/Caches/Optees/matplotlib/0.11.1rc2-3bfe3082f18d3f83` | 15.33 s | Printed |
| Persistent 2 | Unset; same directory | 2.65 s | Not printed |
| Persistent 3 | Unset; same directory | 2.62 s | Not printed |
| Moved bundle | Unset; the bundle moved to `dist/moved/optees.app` received the new key `0.11.1rc2-58a80c2437738d74` | 15.46 s | Printed |

All runs passed the smoke. The baseline set `MPLCONFIGDIR` explicitly, and the
hook kept it: no persistent directory was created during those runs. The cache
directory holds one 125,346-byte `fontlist-v390.json`. The packaged
`optees --qt-startup-probe` with `QT_QPA_PLATFORM=offscreen` passed in 4.11 s
afterwards and created no other cache directory.

Not covered: a release build with the pinned PySide6, the DMG installed in
`/Applications`, an MCP desktop client, Windows and Linux bundles (covered
only by unit tests and a simulated runtime-hook run), and the AppImage and
unwritable-directory fallbacks in a packaged build.
