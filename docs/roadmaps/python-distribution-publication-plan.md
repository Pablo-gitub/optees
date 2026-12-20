# Python Distribution Publication Plan

## Work Unit

- **ID:** `DIST-PUBLISH`
- **State:** completed; gate passed by release candidate `v0.11.1-rc.1`
- **Type:** release pipeline, package metadata, and release procedure
- **Parent roadmap:** `python-package-and-headless-distribution.md`, Phase 3
- **Contract:** `../contracts/python-distribution-profiles.md`
- **Prerequisite:** `DIST-PY-W` completed by CI run `48655172737` on commit
  `f2b9e60`
- **Gate:** `DIST-PUBLISH`
- **Implementation owner:** coding agent, for workflow, metadata, validator,
  tests, and documentation
- **Publication owner:** the user, for PyPI and GitHub settings, version tags,
  deployment approval, and any yank

## Objective

Every version tag produces a wheel and a source distribution without manual
upload steps. The release workflow tests the exact files it later publishes,
attaches them to the GitHub Release with their hashes in `SHA256SUMS`, uploads
them to PyPI through Trusted Publishing after an explicit approval, and then
verifies the published package by installing it from the index.

The published package must expose the same capabilities, schemas, defaults,
and validation behavior as the native applications of the same version.

## Recorded Preconditions

State observed on 2026-12-10:

- **Name audit.** `optees`, `optee`, `op-tee`, and `optees-mcp` do not exist on
  PyPI. The unrelated OP-TEE trusted-execution project was noted as a possible
  source of naming confusion; the user configured the pending publisher for
  `optees`.
- **PyPI pending publisher.** Configured by the user for owner `Pablo-gitub`,
  repository `optees`, workflow `release.yml`, and environment `pypi`. Agents
  cannot inspect it. A pending publisher does not reserve the project name;
  the name is claimed only by the first successful upload.
- **GitHub environment `pypi`.** Verified through the GitHub API: required
  reviewer `Pablo-gitub`, self-review allowed, deployments restricted to tags
  matching `v*`, and no environment secrets or variables. Repository
  administrators may bypass the protection rules, which is the GitHub default.

## Frozen Decisions

1. **Build once, publish the tested files.** One job builds the wheel and the
   source distribution from the tagged commit. Acceptance, the GitHub Release,
   and PyPI all consume that artifact; nothing rebuilds it.
2. **PyPI is the last mutable step.** Order: authoritative tests, native builds
   and Python acceptance, GitHub Release, approved PyPI upload, index
   verification. PyPI comes last because its versions cannot be replaced.
3. **Trusted Publishing only.** The upload uses `pypa/gh-action-pypi-publish`
   pinned by commit SHA, with its default PEP 740 attestations. No API token,
   password, or token fallback is introduced.
4. **First upload is a release candidate on production PyPI.** A tag
   `vX.Y.Z-rc.N` publishes the pre-release `X.Y.ZrcN`. Installers skip
   pre-releases by default only while a final release exists: until the first
   final release, the candidate is the only version and an unpinned
   `pip install optees` installs it. TestPyPI is not used: it needs a separate
   account and publisher, and it would not prove the production configuration.
5. **Dedicated PyPI description.** The repository README uses relative links
   and images that do not resolve on PyPI. The package uses a separate
   Markdown description with absolute links only.
6. **License metadata.** Declare the PEP 639 expression `Apache-2.0` with
   `license-files`, and raise the setuptools build requirement to the first
   release that supports it.
7. **Narrow workflow permissions.** The release workflow defaults to
   `contents: read`; only the GitHub Release job receives `contents: write`,
   and only the PyPI job receives `id-token: write`.
8. **Idempotent re-run.** The PyPI step uses `skip-existing: true`, so a
   re-run after a partial upload completes the set. This is safe only because
   the verification job compares every PyPI file hash with `SHA256SUMS`.
9. **Immutability.** Once a version reaches PyPI, its tag is never deleted,
   moved, or rebuilt. Any correction ships as a new version.

## Implementation Steps

### P1. Package metadata and PyPI description

- Add `description`, `readme`, `license`, `license-files`, `authors`,
  `keywords`, classifiers limited to what is tested (Python 3.12, Linux,
  Windows, macOS, Apache-2.0), and project URLs for the website, source,
  issues, changelog, and documentation.
- Write the PyPI description: purpose, installation profiles (`core`, `mcp`,
  `local-service`, `desktop`, `plot`), console entry points, and absolute links
  to the guides. Describe only tested behavior.
- Extend `packaging/validate_python_distribution.py` to require the license
  expression, the project URLs, a Markdown description, and no relative links
  or images in that description.
- Run `twine check --strict` on the built files in the existing
  `python-distribution` CI job, so metadata problems surface before tagging.

### P2. Release workflow: build and acceptance

- Add a Linux job after `quality-gate` that builds both files, runs the
  validator with `--rebuild-sdist`, runs `twine check --strict`, verifies that
  the normalized versions of tag, wheel, and source distribution are equal,
  and uploads one artifact named `python-distributions`.
- Add a matrix job on the native release runners (Ubuntu 22.04, Windows,
  `macos-15`) that downloads that artifact and installs the wheel into clean
  environments for every profile, reusing
  `packaging/smoke_python_distribution.py`.
- Make the GitHub Release job depend on this acceptance job. Its existing
  merged download and `optees-*` checksum glob then attach both files and
  include them in `SHA256SUMS`. Add a short Python package section to the
  release notes.

### P3. PyPI publication job

- Add `publish-pypi` after the GitHub Release job, bound to environment `pypi`
  with the project URL, holding only `id-token: write`, downloading only
  `python-distributions`, and uploading with the pinned action and
  `skip-existing: true`.

### P4. Index verification job

- Add `verify-pypi` after `publish-pypi` on the same three runners. It waits for
  the version on the PyPI JSON API with a bounded retry, compares the SHA-256
  of every PyPI file with the release `SHA256SUMS`, installs
  `optees[<profile>]==<version>` from `https://pypi.org/simple` without a cache,
  and runs the profile smoke outside the checkout.

### P5. Regression coverage

- Workflow contract tests: job order, environment binding, per-job
  permissions, SHA-pinned actions, absence of token or password inputs,
  inclusion of both files in the checksum inventory, and the same macOS runner
  in CI and release.
- Updater regression: a release that also carries a wheel, a source
  distribution, and a longer `SHA256SUMS` still selects and verifies the correct
  native asset on each platform.
- Version tests: `X.Y.Z` and `X.Y.Z-rc.N` tags map to the PEP 440 version found
  in the built files.

### P6. Documentation

- Update `docs/guides/releasing.md` with the new flow, the approval step, the
  release-candidate rule, the user's manual actions, and the recovery
  procedure below.
- Update roadmap checkboxes and the changelog only as evidence arrives.
- README installation instructions remain in `DIST-DOC`.

## Recovery Procedure

- **Failure before the PyPI job:** nothing is published to PyPI. Fix the cause
  and publish a new tag. A tag may be replaced only if no file of its version
  reached PyPI.
- **PyPI job failed or was rejected:** fix the configuration and re-run the
  failed jobs, which asks for approval again. Never switch to an API token.
- **Partial upload:** re-run the PyPI job; `skip-existing` uploads the missing
  file, and the verification job must then pass.
- **Verification failure or defect found after publication:** the user yanks
  the version on PyPI with a reason, marks the GitHub Release accordingly, and
  a fixed patch version is released. No published file is replaced.

## Required Evidence

Before the work unit can be reviewed:

- the focused and contract tests pass locally;
- built files pass the extended validator and `twine check --strict`;
- the existing CI passes on the three platforms with the new checks.

For the gate, the user pushes the first release-candidate tag; agents read the
results:

1. the release run stops at the `pypi` approval and continues only after it;
2. PyPI lists the candidate with wheel, source distribution, and provenance;
3. every PyPI hash matches `SHA256SUMS` of the GitHub Release;
4. `verify-pypi` passes on Linux, Windows, and macOS;
5. the desktop updater ignores the pre-release, as before.

**Gate `DIST-PUBLISH`:** passed when this evidence is recorded for the first
release candidate. The first final release repeats steps 1 to 4 as
confirmation.

## Gate Evidence

Recorded on 2026-12-11 for tag `v0.11.1-rc.1` on commit `9ad980f`, release run
`48686875789`. CI runs `48666669282` on the branch and `48679528697` on `main`
passed beforehand.

1. After the tests, native builds, Python acceptance on three platforms, and
   the pre-release GitHub Release passed, the run held a pending deployment for
   environment `pypi` with reviewer `Pablo-gitub`. `Publish to PyPI` ran only
   after the user approved it.
2. PyPI lists `optees 0.11.1rc1` as the only version of the project, with
   `optees-0.11.1rc1-py3-none-any.whl` and `optees-0.11.1rc1.tar.gz`. Each
   file carries one provenance attestation naming repository
   `Pablo-gitub/optees`, workflow `release.yml`, and environment `pypi`.
3. Both PyPI SHA-256 digests equal the `SHA256SUMS` entries of the GitHub
   Release: checked by `verify-pypi` on Linux and independently from the
   PyPI JSON API.
4. `verify-pypi` installed the core, local-service, MCP, desktop, and combined
   profiles from `pypi.org` and passed their smoke on Linux x86-64, Windows
   x64, and macOS 15 arm64.
5. The GitHub `releases/latest` endpoint used by the desktop updater still
   returns `v0.11.0`, so the pre-release is not offered as an update.

Still open outside this gate: the "macOS 14+" check of the first DMG built on
`macos-15`, required by `docs/guides/releasing.md` before the final release.
The check failed; `native-macos-minimum-plan.md` (`NATIVE-MACOS-MIN`) replaces
it with an automated macOS 26 gate, which `v0.11.1-rc.2` passed.

## Stop Conditions

Stop and return to the user if:

- another party registers `optees` on PyPI before the first upload;
- PyPI rejects the trusted publisher, and the fix would require a token;
- tag, wheel, and source distribution versions disagree after normalization;
- a PyPI file hash differs from `SHA256SUMS`;
- acceptance fails on any platform, in which case nothing is released;
- a step would replace an already published file.

## Out Of Scope

- the native CLI companion (`DIST-CLI`);
- MCP bundles and the MCP Registry, planned after this gate;
- README installation documentation (`DIST-DOC`);
- updating actions that still target Node.js 20;
- generating release notes from the changelog;
- extending the acceptance matrix beyond Python 3.12.

## Recorded Risks

- `requires-python = ">=3.12"` lets Python 3.13 and later install the package
  without acceptance evidence. Classifiers list only 3.12; widening the matrix
  is a separate decision.
- The "macOS 14+" statement for native builds remains unverified for the first
  DMG built on `macos-15`; see `docs/guides/releasing.md`.
- Release candidates remain on PyPI permanently, as normal for the index.
