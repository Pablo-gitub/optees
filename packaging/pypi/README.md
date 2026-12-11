# Optees

A local optimization workbench and solver platform for people, software, and
AI agents.

Optees exposes one tested optimization core through a Python package, a
headless command-line interface, an authenticated loopback REST service, a
private MCP stdio server, and an optional bilingual desktop application.
Formulations and solver jobs are processed on the local machine.

Scripts and compatible agents can discover versioned capabilities, inspect
their exact schemas, validate a formulation, execute a job, and read a
structured result. Job lifecycle, mathematical status, solver diagnostics, and
independent validation are reported as separate fields.

## Installation Profiles

Optees requires Python 3.12 or later. The base package is headless and does
not install Qt.

| Profile | Command | Adds |
| --- | --- | --- |
| Core | `pip install optees` | Library, solvers, and `optees-cli` |
| MCP | `pip install "optees[mcp]"` | `optees-mcp` stdio server for local agents |
| Local service | `pip install "optees[local-service]"` | `optees-server` authenticated loopback REST API |
| Plotting | `pip install "optees[plot]"` | Headless chart rendering |
| Desktop | `pip install "optees[desktop]"` | PySide6 desktop application, started with `optees` |

Extras compose, for example `pip install "optees[mcp,plot]"`. Requesting a
surface whose extra is missing produces a short installation hint instead of
an import traceback.

## First Steps

List the available capabilities from the command line:

```bash
optees-cli list-capabilities
```

The same CLI validates and solves JSON formulations with `optees-cli validate`
and `optees-cli solve`.

To connect a local MCP client such as Claude Desktop, install the `mcp` extra
and follow the
[agent service configuration guide](https://github.com/Pablo-gitub/optees/blob/main/docs/guides/agent-service-configuration.md).

## Desktop Builds

Prebuilt desktop packages for macOS Apple Silicon, Windows x64, and Linux
x86_64, including a dedicated MCP entry point, are published on
[GitHub Releases](https://github.com/Pablo-gitub/optees/releases) with
`SHA256SUMS` for verification.

## Scope

Optees is an educational and decision-support tool. It validates contracts and
calculations, not the business interpretation of a model. NLP results are
local numerical candidates unless a stronger guarantee is stated, and
forecasts and predictive models describe historical structure rather than
guaranteed future behavior.

## Links

- [Website](https://optees.it)
- [Source code](https://github.com/Pablo-gitub/optees)
- [Documentation](https://github.com/Pablo-gitub/optees/blob/main/docs/README.md)
- [Changelog](https://github.com/Pablo-gitub/optees/blob/main/docs/reference/changelog.md)
- [Issues](https://github.com/Pablo-gitub/optees/issues)

Optees is released under the Apache License 2.0.
