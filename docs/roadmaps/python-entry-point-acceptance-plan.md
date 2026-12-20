# Python Entry-Point Acceptance Plan

## Work Unit

- **ID:** `DIST-PY-ENTRY`
- **State:** complete. Approved by the user on 2026-12-19, merged to `main`
  in pull request #16 (`ec4ca3a`), gate passed by CI run `50566222027` on
  2026-12-20
- **Type:** Python package acceptance in CI and release workflows
- **Parent roadmap:** `python-package-and-headless-distribution.md`, Phase 1
  follow-up
- **Contract:** `../contracts/python-distribution-profiles.md`, acceptance
  item 3
- **Origin:** manual acceptance of `0.11.1rc2` on macOS 26, recorded in
  `../evidence/python-package-manual-acceptance.md` ("Observations")
- **Gate:** `DIST-PY-ENTRY`
- **Implementation owner:** coding agent, for workflows, smoke script, tests,
  and documentation
- **Publication owner:** the user, for pushing the branch, merging, and every
  version tag
- **Independent of:** `NATIVE-MACOS-MIN`. This unit changes no version
  metadata and no changelog release heading; the final `0.11.1` version commit
  belongs to another work unit.

## Problem

Acceptance item 3 of the distribution profiles contract requires that "every
extra is independently installable and its advertised entry point or service
starts". Before this unit, the automated jobs that test the Python package
started no console entry point:

- `packaging/smoke_python_distribution.py` imported the extra's modules and ran
  the CLI as `python -m optees.cli`, never through the installed `optees-cli`
  script.
- For `mcp` and `all` it imported `mcp`, `pydantic`, and `matplotlib` only.
  `optees-mcp` was never launched.
- For `local-service` and `all` it imported `fastapi`, `pydantic`, `uvicorn`,
  and `matplotlib` only. `optees-server` was never launched.
- `packaging/smoke_mcp.py` and `packaging/smoke_packaged_reporting.py` already
  drove complete MCP and REST sessions, but the release workflow ran them only
  against the native builds.

## Recorded Findings

Reproduced on 2026-12-19 on Linux with Python 3.12, a wheel built from this
checkout, and the profile loop of the three jobs:

1. **The profile environments contained no Optees entry points.** The jobs
   install the core wheel into the runner's interpreter, then created each
   profile environment with `python -m venv --system-site-packages`. In that
   environment pip finds `optees` already installed in the base interpreter,
   installs only the extra's dependencies, and creates no `optees-*` script.
   `.venv-mcp/bin/optees-mcp` and `.venv-local-service/bin/optees-server` did
   not exist, so a step calling them in those environments would have failed
   before testing anything.
2. **The only `optees-mcp` belonged to the core interpreter.** Its launcher runs
   the base interpreter, which has no MCP SDK; it exits with code 2 and the
   bounded hint `Install optees[mcp].`
3. **Fresh environments work.** Without `--system-site-packages`, each profile
   environment receives all console scripts. Installing `mcp` or
   `local-service` took 24–27 seconds with a warm pip cache.
   `smoke_mcp.py` against `<venv>/bin/optees-mcp` passed in 3 seconds;
   `smoke_packaged_reporting.py 18766 <venv>/bin/optees-server` passed in
   3 seconds; the installed `optees-cli list-capabilities` returned contract
   version 1 with 16 capabilities.

The fresh environment is also what the contract and the manual acceptance
describe: a user installs `optees[mcp]` into a new environment, not on top of
a core installation.

## Coverage Decisions

| Entry point | Profile | Decision |
| --- | --- | --- |
| `optees-mcp` | `mcp`, `all` | In scope. Item 3 requires it, and the manual acceptance found the gap. Reuse `smoke_mcp.py`. |
| `optees-server` | `local-service`, `all` | In scope. Same gap: the contract's required behavior for this profile is authenticated REST jobs, artifacts, and reports, and `smoke_packaged_reporting.py` already proves exactly that. The Windows native build already runs it against `optees-server.exe`, which takes the same `--port` and `--log-level` arguments as the wheel's script. |
| `optees-cli` | every profile | In scope, inside the profile smoke. The core profile's required behavior names `optees-cli`; running it through the installed script instead of `python -m` adds no workflow step. |
| `optees` (GUI) | `desktop`, `all` | Out of scope; candidate follow-up. Starting Qt from the wheel needs Qt system libraries on the Linux runners in three jobs, and the Windows GUI launcher's behavior in CI is unverified. Until then item 3 remains unproven for `desktop`. |
| `optees-ollama-chat` | core | Out of scope. It needs a running Ollama server and belongs to no extra. |

The `plot` extra has no entry point and is not installed by the profile loop.
Its independent installability is a separate observation for the parent
roadmap, not part of this unit.

## Implementation Steps

### E1. Fresh environment per profile

In the profile loop of `ci.yml` (`python-distribution`), `release.yml`
(`python-acceptance`), and `release.yml` (`verify-pypi`):

- create each environment with `python -m venv` without
  `--system-site-packages`;
- derive the scripts directory and executable suffix once per platform
  (`Scripts` and `.exe` on Windows, `bin` and none elsewhere), and use them for
  the profile interpreter and the entry points.

The core check keeps using the runner's interpreter. Installs remain
unconstrained, and `verify-pypi` keeps `--no-cache-dir` and its retry wrapper.

### E2. Start the MCP entry point

In the same loop, after the profile smoke, for `mcp` and `all`:

```bash
"${profile_python}" packaging/smoke_mcp.py "${scripts}/optees-mcp${suffix}"
```

The profile interpreter runs the client because it has the MCP SDK; the
runner's interpreter does not.

### E3. Start the local service entry point

For `local-service` and `all`:

```bash
"${profile_python}" packaging/smoke_packaged_reporting.py 18766 \
  "${scripts}/optees-server${suffix}"
```

The smoke sets the session token, waits for `/health`, solves a Forecasting
and an LP job, downloads artifacts with hash checks, composes a Markdown
report, and composes a PDF only when the report backend says it is available.

### E4. Console scripts in the profile smoke

In `packaging/smoke_python_distribution.py`:

- resolve installed scripts from the running interpreter's
  `sysconfig.get_path("scripts")`, with a clear error naming the missing script;
- run `list-capabilities` and the Forecasting solve through `optees-cli`
  instead of `python -m optees.cli`;
- in the core profile, launch the `optees-mcp` and `optees-server` scripts for
  the missing-extra diagnostic (exit code 2 and the bounded hint). The desktop
  diagnostic stays on `python -m optees.main`, because the Windows GUI launcher
  has no standard error stream.

### E5. Regression coverage

- `tests/test_release_workflow_contract.py`: for `python-acceptance`,
  `verify-pypi`, and CI `python-distribution`, no `--system-site-packages`;
  the MCP and local-service smokes run inside the profile loop, after the
  profile smoke, guarded by the right profiles; and the entry-point block is
  identical in the three jobs.
- `tests/test_ci_workflow_contract.py`: the CI loop starts `optees-mcp` and
  `optees-server` from the profile environment.
- A focused test of the script lookup in the smoke: a present script resolves
  inside the interpreter's scripts directory; a missing one fails with its name.

### E6. Documentation

- This plan: state, local evidence, and gate evidence as they arrive.
- Parent roadmap: the Phase 1 follow-up checkboxes, the document status, and
  the honest note that `DIST-PY-W` proved item 3 by imports only.
- `README.md` in this directory: the register row.
- `docs/guides/testing.md` ("Python Distribution Gate") and
  `docs/guides/releasing.md` (`python-acceptance` and `verify-pypi` steps):
  fresh environments and started entry points.
- `docs/reference/changelog.md`: one line under the existing "Python package"
  section, without touching the release heading.
- The manual acceptance record stays as written: it is dated evidence.

## Required Evidence

Before review:

- the focused tests pass locally:
  `tests/test_release_workflow_contract.py`,
  `tests/test_ci_workflow_contract.py`, and the packaging tests touched by E5;
- on Linux, a freshly built wheel passes the new loop for core, `local-service`,
  `mcp`, `desktop`, and `all`, run from the workflow's own commands, with the
  times recorded here.

For the gate, the user pushes the branch; agents read the results:

1. CI `python-distribution` passes on Linux x86-64, Windows x64, and macOS 15
   arm64, and its log shows the MCP session and the REST smoke for `mcp`,
   `local-service`, and `all`;
2. no job lost an existing check.

**Gate `DIST-PY-ENTRY`:** passed when this evidence is recorded. The next tag
repeats the same steps in `python-acceptance` and, after upload,
`verify-pypi`, which confirms them for packages from the index.

## Local Evidence

Recorded on 2026-12-19 on Linux x86-64. Each run used a new CPython 3.12
Conda interpreter as the runner's interpreter, which, like the hosted
runner's, is not a virtual environment. The commands were the `run` text
extracted unchanged from the workflows.

- **CI `python-distribution` block**, with a wheel built from this branch:
  core, `local-service`, `mcp`, `desktop`, and `all` passed in 368 seconds.
  Every profile environment held its own `optees-*` scripts; `optees-mcp`
  completed the MCP session in `mcp` and `all`, and `optees-server` completed
  the REST and reporting smoke in `local-service` and `all`.
- **`verify-pypi` block**, against `optees==0.11.1rc2` from `pypi.org` without
  a cache: all five profiles passed in 261 seconds. The first install of `all`
  failed because the local scratch disk ran out of quota; the workflow's retry
  wrapper installed it on the second attempt.
- **`python-acceptance` block:** not run separately. It differs from the CI
  block only by a pip upgrade before the loop, and a contract test requires the
  entry-point block to be identical in the three jobs.
- **Tests:** `tests/test_release_workflow_contract.py`,
  `tests/test_ci_workflow_contract.py`, and `tests/packaging` pass (72 tests).
  The new workflow contract tests fail against the previous workflows (seven
  failures). Ruff passes on the changed Python files.

Windows and macOS have not run these steps yet.

## Gate Evidence

CI run `50566222027` on `1266a77`, the head of pull request #16, merged as
`ec4ca3a`. Every job passed; the benchmark job was skipped, as on every pull
request.

1. `python-distribution` passed on Linux x86-64 (`ubuntu-22.04`), Windows x64
   (`windows-2025-vs2026`), and macOS arm64 (`macos-15-arm64`). In each log
   the profile step runs under `bash -e -o pipefail` and shows the loop that
   starts `smoke_mcp.py` against the profile environment's own `optees-mcp`
   for `mcp` and `all`, and `smoke_packaged_reporting.py` against its own
   `optees-server` for `local-service` and `all`. Both smokes print only on
   failure, so the step's success is their result. Every profile reported
   `"ok": true` with 16 capabilities.
2. The run has the same jobs and steps as the last CI run on `main` before the
   merge (run `50559132514` on `43c5ace`). Inside the profile step, the core
   profile's missing-extra diagnostics and the CLI capability list and
   forecasting solve remain; the CLI, `optees-server`, and `optees-mcp` checks
   now start the installed scripts instead of modules. Fast tests passed
   (1500 passed, 3 skipped), as did the GUI tests (249 passed, 1 skipped) and
   the loopback tests (2 passed, 1 skipped).

**Gate `DIST-PY-ENTRY`:** passed. The next tag repeats the steps in
`python-acceptance` and, after upload, `verify-pypi`.

## Release Coordination

To cover `0.11.1`, this unit must reach `main` before the final tag is pushed.
If the final release is tagged first, it ships with the gap as recorded today,
and the first later tag closes it. The order is the user's decision.

## Stop Conditions

Stop and return to the user if:

- an entry point is missing from a fresh profile environment on any platform,
  which is a packaging defect and a contract review;
- `smoke_mcp.py` or `smoke_packaged_reporting.py` fails against a wheel entry
  point for a product reason. The check is not weakened, skipped, or allowed to
  fail;
- the local service needs more than the smoke's 30-second health window on a
  hosted runner; the window is not raised without a recorded measurement;
- on Windows, a stopped `optees-server` launcher leaves a server holding the
  port;
- the change would require version metadata or the changelog release heading.

## Out Of Scope

- starting the desktop GUI entry point from the wheel (candidate follow-up);
- adding `plot` to the profile loop;
- native artifact smokes, which already start `optees-mcp` and the service;
- `optees-mcp --help` (`DIST-DOC`);
- Python versions other than 3.12 and runners other than the current matrix.

## Recorded Risks

- Fresh environments reinstall NumPy, SciPy, statsmodels, OR-Tools, and OSQP
  for each of four profiles. CI and `python-acceptance` reuse the pip cache;
  `verify-pypi` downloads them four times by design. Expected cost: a few
  minutes per job.
- Each job binds port 18766 on its own runner; a collision with another
  process is unlikely but would fail the job visibly.
- The Windows pip launcher starts a child interpreter. The native Windows smoke
  proves the MCP client over a native executable, not over this launcher;
  CI on Windows is the first evidence.
