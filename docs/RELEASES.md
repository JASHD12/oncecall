# Releases

The package is published by `.github/workflows/release.yml` (T171) from the public
repository only, with PyPI Trusted Publishing: no token is stored anywhere. Every
upload waits for the owner's approval in the GitHub environments `testpypi` and `pypi`
(H7). The version lives only in `pyproject.toml`. On PyPI the package is `oncecall-mcp`
(PyPI does not allow the name `oncecall`); the import package and the command stay
`oncecall`.

## Steps (owner)

1. Rehearsal: in the public repository, Actions, `release`, Run workflow on `main`.
   Approve `testpypi`. The run builds, runs `make check` and the clean install, uploads
   to TestPyPI and runs `oncecall demo` from that upload in a clean container.
2. Refresh the action pins (no Dependabot, `docs/DECISIONS.md`): run
   `python3 scripts/action_pins.py`; if any pin is behind, `--write`, note each new pin
   in `docs/SOURCES.md` with the date, and include it in the release branch.
3. Set the version in `pyproject.toml` through the usual branch and pull request, and write
   what changed in `docs/release-notes/<version>.md`; `make check` passes.
4. Actions, `release`, Run workflow on `main` with **release** ticked (or push the tag
   `v<version>` on `main` yourself). The run tags the version and starts a second run on
   the tag; continue in that second run. Approve `testpypi`, then `pypi`. The run makes a
   GitHub release with the SHA-256 of each file and runs `uvx oncecall-mcp@<version> demo`
   from PyPI in a clean container.
5. When `pypi-install` passed, add a row below. Only then may the README show an install
   line from PyPI (a test enforces it).

A release fails before any upload if the tag does not match the version, or if
`pyproject.toml` still holds an owner placeholder (H15).

## Verified releases

Rows are added only after `pypi-install` passed for that version.

| Version | Date | Release run |
|---|---|---|
| 0.1.2 | 2027-01-01 | [53061623515](https://github.com/JASHD12/oncecall/actions/runs/53061623515) |
| 0.1.1 | 2026-12-31 | [52875900065](https://github.com/JASHD12/oncecall/actions/runs/52875900065) |
| 0.1.0 | 2026-12-20 | [50678805154](https://github.com/JASHD12/oncecall/actions/runs/50678805154) |
