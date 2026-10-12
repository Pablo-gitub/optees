# MILP gap options

The schema-v1 `milp.linear` problem accepts optional solver options:

```json
"solver": {"time_limit": 60, "mip_gap": 0.01, "mip_abs_gap": 0.001}
```

Both gaps must be finite non-negative JSON numbers (not strings or booleans).
Zero is valid; absent or null options leave backend defaults unchanged.
`mip_abs_gap` is expressed in objective units, not a percentage.

| Backend | Relative option | Absolute option |
| --- | --- | --- |
| CP-SAT | `relative_gap_limit` | `absolute_gap_limit` |
| CBC through OR-Tools | `MPSolverParameters.RELATIVE_MIP_GAP` | Unsupported |

Names verified with OR-Tools 9.15.6755 and CBC 2.10.12. CBC's underlying native
`allowableGap` is not exposed by the current OR-Tools CBC wrapper; passing a
solver-specific parameter string is rejected. No new backend is introduced.
Automatic backend selection is unchanged: integer variables and integer-like
data use CP-SAT; continuous variables or fractional data use CBC.

Result envelope diagnostics contain `mip_gap_requested`, `mip_gap_applied`,
`mip_abs_gap_requested`, `mip_abs_gap_applied`, `best_bound`, `absolute_gap`,
and `relative_gap`. Applied means an explicitly requested parameter was passed
to a supported native interface, not that it caused termination. Unsupported
CBC absolute tolerance is accompanied by an envelope warning. Unavailable
incumbent/bound diagnostics are null. Bound and objective include the same
objective offset. `absolute_gap = abs(objective - best_bound)`;
the existing `relative_gap = absolute_gap / max(1, abs(objective))` is a
normalized diagnostic, not necessarily the engine's native stopping formula.
The engine objective excludes the constant offset, as before; its native
relative stopping rule is evaluated in that coordinate system. Absolute gap
is invariant to this constant shift.

`optimal` follows the engine's own optimal status under numerical and gap
tolerances. It does not assert exact zero gap or independent proof of
optimality. Time-limited feasible incumbents are not promoted by Optees.
The independent MILP validator checks feasibility and objective reconstruction,
not a global optimality certificate.

Desktop import/export and model edits preserve the absolute tolerance; this
increment does not add a new desktop input widget. Packing options are outside
this MILP-only change. The real T-008 CBC timing comparison remains pending;
unsupported absolute gap cannot improve CBC termination in this increment.

## Italiano

`solver.mip_abs_gap` e' una tolleranza assoluta nelle unita' dell'obiettivo:
numero finito non negativo, zero incluso. CP-SAT la applica; CBC tramite
OR-Tools non la supporta e restituisce un avviso esplicito con
`mip_abs_gap_applied=false`. Il gap relativo viene applicato a entrambi.
Import/export e modifiche del modello preservano il parametro; non viene
aggiunto un campo grafico in questo intervento. `optimal` descrive lo stato
del motore entro le tolleranze, non un certificato esatto indipendente.
Obiettivo e bound includono lo stesso offset. Il gap relativo diagnostico
usa `max(1, abs(obiettivo))` e puo' differire dal criterio nativo del motore.

## Verification evidence — 2026-10-12

- 78 focused MILP and release-version tests passed, including native CP-SAT
  and CBC solves, parameter interception, min/max offsets, zero/absent/invalid
  options, public schema, serialization, mutations, validator regressions,
  time-limit semantics, and offscreen desktop flows.
- Ruff checks for changed numerical/model/codec/controller/test modules,
  `git diff --check`, and internal `v0.11.1` version consistency passed.
- The broader `not gui and not benchmark and not tcp` suite was interrupted
  after progress stopped around 77%; it is not a completed acceptance gate.
  During that run the hardcoded old-version test was corrected and its seven
  release tests were rerun successfully. No full-suite pass is claimed.
- No external T-008 payload, native installer build, remote push, tag, release,
  or deployment was performed.
