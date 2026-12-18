# How the audit servers were chosen

Downloads in the month to 2026-12-16, read from api.npmjs.org and
pypistats.org by `uv run python -m oncecall.selection fetch` and stored in
`audit/selection/2026-12-16.json`. This page is generated from that file and
`audit/selection/review.toml`; do not edit by hand.

Filters, in order: an MCP server and not a library; at least one write tool; runs
against a local back end with no account, API key or hosted service; telemetry
can be switched off. Packages were reviewed in order of downloads.

Limits: npm downloads count CI and mirror installs, not users. The npm pool is the
npm search results for 'keywords:mcp-server', 'keywords:modelcontextprotocol', 'mcp server', so a server
without these keywords is missed. PyPI has no search ranked by downloads, so the
PyPI pool is a hand-written list.
Lookups that failed after five attempts: 22 npm packages (listed in the JSON file; they are not ranked).
A slow one-by-one retry of those 22 on 2026-12-16 gave counts for all of them; the largest was 750,083, below the cut.

## npm

| package | downloads last month | decision |
|---|---:|---|
| `@modelcontextprotocol/sdk` | 403,961,655 | library, not a server |
| `@modelcontextprotocol/core` | 201,641,609 | library, not a server |
| `@modelcontextprotocol/server` | 155,532,203 | library, not a server |
| `@modelcontextprotocol/client` | 99,282,837 | library, not a server |
| `@modelcontextprotocol/node` | 40,796,579 | library, not a server |
| `chrome-devtools-mcp` | 12,601,449 | excluded: drives a Chrome browser; its effects are browser state, not a back end a probe can read |
| `@modelcontextprotocol/express` | 11,892,146 | library, not a server |
| `@storybook/mcp` | 11,641,505 | excluded: serves knowledge about components (its description); no write tools |
| `@modelcontextprotocol/server-pdf` | 9,944,337 | excluded: loads and extracts text from PDF files (its description); no write tools |
| `agent-device` | 5,806,886 | excluded: controls mobile and web devices (its description); needs a device or emulator |
| `@upstash/context7-mcp` | 5,566,593 | excluded: documentation lookup through the hosted Context7 service; no write tools |
| `@modelcontextprotocol/server-filesystem` | 5,542,116 | audited (`audit/targets/filesystem.toml`) |
| `@wonderwhy-er/desktop-commander` | 4,974,112 | audited (`audit/targets/desktop-commander.toml`) |
| `@processon/mcp-server-processon-node` | 2,948,965 | excluded: creates mind maps in the hosted ProcessOn service; needs an account |
| `@bytebase/dbhub` | 1,718,705 | audited (`audit/targets/dbhub.toml`) |
| `@notionhq/notion-mcp-server` | 1,551,291 | excluded: Notion API; needs an account |
| `@modelcontextprotocol/server-everything` | 1,328,655 | excluded: a test server that exercises protocol features; no real back end |
| `rea-agents` | 1,245,541 | excluded: a reverse-engineering CLI and server (its description); no write back end |
| `@tanstack/ai-mcp` | 1,245,529 | library, not a server |
| `@modelcontextprotocol/hono` | 1,218,187 | library, not a server |
| `@sentry/mcp-server` | 1,080,635 | excluded: Sentry API; needs an account |
| `@deepseek-ai/dsh-mcp-manager` | 1,064,079 | excluded: manages other MCP clients (its description); no back end of its own |
| `@mongodb-js/mcp-types` | 1,045,675 | library, not a server |
| `mongodb-mcp-server` | 1,037,862 | audited (`audit/targets/mongodb.toml`) |
| `@pandacss/mcp` | 1,029,084 | excluded: answers questions about Panda CSS (its description); no write back end |
| `@modelcontextprotocol/server-memory` | 1,001,409 | audited (`audit/targets/memory.toml`) |

## pypi

| package | downloads last month | decision |
|---|---:|---|
| `mcp-server-fetch` | 873,541 | excluded: fetches and converts web content (its description); no write tools |
| `postgres-mcp` | 579,066 | excluded: 0.3.0, its latest version, cannot be installed: it pins pglast==7.2.0, which PyPI no longer lists (checked 2026-12-16) |
| `mcp-server-time` | 494,253 | excluded: time and time-zone conversion; no write tools |
| `mcp-server-git` | 463,442 | audited (`audit/targets/git.toml`) |
| `chroma-mcp` | 322,567 | audited (`audit/targets/chroma.toml`) |
| `awslabs-aws-documentation-mcp-server` | 300,990 | excluded: AWS documentation (its description); no write tools |
| `markitdown-mcp` | 209,602 | excluded: document conversion with the markitdown library (its description); no write tools |
| `serena-agent` | 131,153 | audited (`audit/targets/serena.toml`) |
| `basic-memory` | 61,313 | audited (`audit/targets/basic-memory.toml`) |
| `mcp-server-sqlite` | 41,108 | audited (`audit/targets/sqlite.toml`) |
| `mcp-server-motherduck` | 34,742 | audited (`audit/targets/motherduck.toml`) |
| `mcp-server-qdrant` | 28,697 | audited (`audit/targets/qdrant.toml`) |
| `mcp-obsidian` | 13,855 | excluded: works with Obsidian through its REST plugin (its description); needs the desktop app running |
| `redis-mcp-server` | 11,433 | audited (`audit/targets/redis.toml`) |
