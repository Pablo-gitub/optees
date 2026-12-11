# Changelog

## 0.11.1-rc.1 — release candidate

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

- Build macOS artifacts on the GitHub-hosted macOS 15 runner after the
  retirement of the macOS 14 runner. The macOS 14+ support statement is
  verified on this candidate's DMG before the final release.

No new solver backend is included.
