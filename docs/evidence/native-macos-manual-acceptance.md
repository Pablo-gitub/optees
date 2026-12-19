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
