# Python Package Manual Acceptance

This record collects manual checks of the published `optees` Python package on
physical machines. It complements, and does not replace, the automated
`python-acceptance` and `verify-pypi` release jobs described in the
[release procedure](../guides/releasing.md). Each run states what it covered
and what it did not.

## `0.11.1rc2` on macOS 26 arm64 (2026-12-19)

### Environment

| Item | Value |
| --- | --- |
| Machine | Apple Silicon (arm64), physical Mac |
| Operating system | macOS 26.6.2 (build 25G83) |
| Interpreter | CPython 3.12.7, fresh `venv` per profile, outside the checkout |
| Package source | `pypi.org`, `pip install --no-cache-dir "optees[...]==0.11.1rc2"` |
| Installed package | `optees` 0.11.1rc2, imported from `site-packages`, not from `src/` |

Resolved dependencies in the `mcp` profile: NumPy 2.5.5, SciPy 1.17.1,
statsmodels 0.14.6, OR-Tools 9.15.6755, OSQP 0.6.7.post3, MCP SDK 1.30.0,
Pydantic 2.14.4, Matplotlib 3.11.2.

The SHA-256 digests reported by the PyPI JSON API for the wheel
(`eb167610…3a703cbd`) and the source distribution (`4c8f761d…de1dea9b5610`)
equal the entries in `SHA256SUMS` of GitHub Release `v0.11.1-rc.2`.

### Results

| Check | Result |
| --- | --- |
| `packaging/smoke_python_distribution.py core` in a core-only environment | Passed: 16 capabilities, verified forecasting solve, bounded missing-extra diagnostics for desktop, local service, and MCP |
| `packaging/smoke_python_distribution.py mcp` | Passed |
| `packaging/smoke_mcp.py <venv>/bin/optees-mcp` | Passed: complete tool list, capability discovery, LP solved `optimal` and `verified` |
| Ad hoc MCP stdio client against the installed `optees-mcp` | 23 tools. `ml.forecasting.univariate` example `verified`; 0/1 Knapsack `optimal` with objective 90 (no independent validator is registered, so validation is `not_available` by design); a two-variable MILP `optimal` and `verified` |
| Protocol order enforcement | Validation before inspection returned `capability_not_inspected`; job creation before validation returned `problem_not_validated` |
| Claude Desktop with `command` set to `<venv>/bin/optees-mcp`, no `args`, no `PYTHONPATH` | Server processes ran from the package environment. A MILP (max `5x + 4y`, `6x + 4y <= 24`, `x + 2y <= 6`, integer `x, y >= 0`) returned `x = 4`, `y = 0`, objective 20, `optimal` through CP-SAT, `verified`, with `optees_version` 0.11.1rc2 |

The MILP answer agrees with the hand calculation: the LP relaxation reaches 21
at `(3, 1.5)`, and the best integer point is `(4, 0)` with 20.

### Not covered

- `desktop`, `local-service`, `plot`, and `all` profiles.
- The native macOS DMG of the same version.
- Intel Macs, macOS releases older than 26, and Python versions other than
  3.12.

### Observations

- The automated `mcp` profile smoke only imports `mcp`, `pydantic`, and
  `matplotlib`; it never launches the wheel's `optees-mcp` entry point.
  Acceptance item 3 of the
  [distribution profiles contract](../contracts/python-distribution-profiles.md)
  requires the advertised entry point to start. In this run
  `packaging/smoke_mcp.py` passed against the installed entry point; the
  automated jobs do not yet run it for the Python package.
- Only `ml.forecasting.univariate` publishes an `example_problem` in
  `optees-cli list-capabilities`, and the MCP capability descriptor exposes
  none. First solves of other capabilities need a payload written from the
  input schema.
- A source development environment created before OSQP became a core
  dependency reported `qp.continuous` as unavailable until it was synchronized
  as described in the [development setup](../guides/development.md).
