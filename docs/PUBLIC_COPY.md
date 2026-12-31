# The public copy

This repository stays private: it is the working copy. The public repository is built
from it by `scripts/public_export.py` (rules in `audit/export.toml`, which is never
exported) and is never edited by hand. The owner decided this on 2026-12-16
(docs/HANDOVER.md): a clean copy with no history now, rather than waiting for the
14-day rule (plan rule 9) to allow the whole history to be public.

## What the export does

1. Copies the tracked files into a new directory outside the repository.
2. Leaves out `audit/export.toml`, `docs/HUMAN_TODO.md`, and the adapter of each
   project that may not be named yet (they import the library by name).
3. For each such project (`audit/disclosure.toml`: `reported`, and not 14 days past
   `sent`):
   - its name, with version and licence, becomes its letter ("library A"), the same
     letter the site uses (`oncecall.site.library_names`); in a fixed-width table the
     column width is kept;
   - a link that contains the name becomes "(link withheld)";
   - its bullet in `docs/LIBRARIES.md` and `audit/libraries/FINDINGS.md`, its row in
     `docs/RELATED_WORK.md` and its setting notes are replaced by short generic text;
   - its rows in `audit/results/libraries.json` keep their verdicts and effect counts;
     setting notes and error texts (which quote its API) are withheld;
   - its entry in `audit/disclosure.toml` is left out.
4. Runs the publication check on the copy (names, secrets, e-mail addresses, local
   paths, required files), looks for the identifying details listed per project in
   `audit/export.toml`, and looks inside archives for hidden names. Any finding fails
   the export. The owner's parts (author in `CITATION.cff`, the README section "How this
   was built") are listed and block only `--final`.
5. Writes `<dir>-report.md` beside the copy: every file left out and every changed line.

When a project's 14 days have passed, every rule for it stops applying by itself and
the copy shows its name and the full text.

## Reading pass (T101, 2026-12-16)

Every changed line of the report was read, and every mention of the labels. Found and
handled through `audit/export.toml`:

- README quotes, API names, error class names and release dates (the terms are listed
  per project in `audit/export.toml`, which is not exported) in
  `docs/LIBRARIES.md`, `audit/libraries/FINDINGS.md`, `docs/RELATED_WORK.md`,
  `docs/PLAN.md` and `audit/results/libraries.json`: replaced or withheld; the check
  fails if any comes back.
- The install example in `audit/libraries/README.md` used one of the hidden libraries:
  it now shows deduplex, which may be named.
- Kept on purpose, because they describe the behaviour found and not the project:
  the verdict tables, the setting names (`default`, `safest`, `business_key`,
  `stale_60s`, `stale_1s`), "records expire after 24 hours by default", and the
  mechanism in one sentence ("the lease runs out and the next caller runs the function
  again"). The owner reads the report before the first push (H16) and can ask for more.

## Routine (also in AGENTS.md)

After each task that is pushed to the private `main`:

    make public-export PUBLIC=../public-$(date -u +%Y%m%d%H%M)/oncecall

First run `python3 scripts/check_remote.py` in this repository: it refuses when the
private tree's `origin` is not `oncecall-dev` (T187). After the rename (H14) GitHub no
longer redirects the old address, so a clone made before it would push the private
tree to the public repository. If the export prints `READY`, copy the tree into a clone
of the public repository (delete everything there except `.git`, copy the export in **without its own `.git`**, or
the clone loses its remote address,
commit as the private task's message, push). The first push, and any push after `audit/export.toml` or
`audit/disclosure.toml` changed, waits for the owner's OK on the report.
CI job `public-export` runs the export on every push and runs lint, types and tests
inside the copy, so a change that breaks the public copy is seen at once.

## Guard against pushing the private tree (T187)

- `scripts/check_remote.py [remote]` recognises the private tree by files the export
  never produces (`audit/export.toml`, `docs/HUMAN_TODO.md`, `docs/LAUNCH_PLAN.md`, and
  the draft folders `launch/` and `outreach/`). That tree may go only to a repository
  that GitHub confirms is private: the script refuses a public target and one whose
  visibility cannot be read, whatever its name. Before H14 the private repository is
  still named `oncecall`; after H14 it is `oncecall-dev`.
- The public repository runs the job `private-tree-guard` on every push (it is skipped
  while the repository is private). A tree with a private file fails it and opens an
  issue for the owner.

### If the private tree reached the public repository

For the owner, in this order:

1. Make the public repository private at once (Settings, General, Danger Zone).
2. Treat the files as disclosed: anyone may have fetched them already. If the reports of
   H12 are not sent yet, send them the same day.
3. Delete the repository and create it again from the export (`make public-export` must
   print `READY`), then make it public again.
4. Point every clone of the private tree at `oncecall-dev`, or delete it, and check each
   with `python3 scripts/check_remote.py`.

Do not try to remove the files by rewriting the history: that needs a forced push, which
the agent may not do, and it does not reach copies already fetched.
