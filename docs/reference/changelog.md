# Changelog

## 0.11.1 — prepared locally

- Add optional finite non-negative `solver.mip_abs_gap` to `milp.linear`,
  preserving it through model edits and JSON import/export.
- Apply CP-SAT absolute and relative gap tolerances; apply CBC relative gap
  through OR-Tools generic solver parameters. CBC absolute gap remains
  unsupported by this integration and produces an explicit warning.
- Expose requested/applied gap diagnostics and absolute incumbent-bound gap.
- Include objective offsets consistently in reported bounds and gaps; clarify
  solver optimality under tolerances rather than exact certification.

No new backend, remote publication, or native release is included.
