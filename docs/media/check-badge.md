# The README's check badge

`docs/media/check-badge.svg` is what `oncecall check --badge` writes for the practice
payments server with keys:

```bash
oncecall check --preset payments --stdio "oncecall world --service payments --mode keys" --badge docs/media/check-badge.svg
```

CI job `action` runs the GitHub Action with the same server and `badge:` input, and fails
if the badge it produced differs from this file. "1 of 2 repeat" means: of the two retry
rounds with evidence, the one without a key repeated the payment, the one with the same
key did not. Amber, because that repeat does not fail the run outside `--strict`. A badge
never says "safe"; a run without evidence says "inconclusive" in grey.

Use it in your own repository with the Action's `badge` input (README, "Checking an MCP
server"), and commit or publish the file it writes.
