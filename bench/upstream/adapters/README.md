# Framework adapters

Three ways to drive `idempotencybench serve-mcp` with a real model. Each runs one
episode (one task, one failure mode, one mitigation) and leaves the benchmark's usual
result file. Nothing here touches `src/idempotencybench/`; each adapter has its own
pinned requirements.

| Adapter | Framework | Requirements |
|---|---|---|
| `plain.py` | the Anthropic Messages API, hand-written tool loop | `requirements/plain.txt` |
| `langgraph_agent.py` | LangGraph `StateGraph` + `ToolNode`, no retry policy | `requirements/langgraph.txt` |
| `openai_agents.py` | the OpenAI Agents SDK, `MCPServerStdio` | `requirements/openai-agents.txt` |

None of them retries a tool call by itself, so a repeated effect comes from the model.

## Run one episode

From the repository root, in a fresh virtual environment:

```bash
pip install -e '.[mcp]' -r adapters/requirements/plain.txt
export ANTHROPIC_API_KEY=...            # the SDK reads it; it is kept from the MCP server
idempotencybench tasks | head           # pick a task id
python adapters/plain.py --task payments-74f7376314 \
    --failure timeout_after_commit --mitigation none \
    --model claude-haiku-5-5 --out runs/plain/payments-74f7376314.json
```

It prints the episode's score (`ivr`, `success`, ...) and writes the result to `--out`
and the model transcript with token usage next to it (`*.transcript.json`).

Options: `--failure` and `--mitigation` as in `docs/mcp.md`; `--prompt base|careful`
(the system prompts of `model_agent.py`); `--max-turns` (8), `--max-tokens` (4096),
`--effort` (`low`), `--base-url`.

`openai_agents.py` reaches Claude through Anthropic's OpenAI-compatible endpoint
(`--base-url` + `/v1/`). That endpoint ignores the effort setting, so this adapter runs
at the model's default effort. Tracing is off.

## Checked

Each adapter was run on 2026-12-16 in a fresh environment with only the benchmark (at
commit 8d1c19c) and its requirements file, against a scripted stand-in for the model:
with no mitigation and a model that resends a failed call once, every adapter showed
IVR 1.0; with `idem_keys` and a model that reuses its key, IVR 0.0. The same episode
loops ran 768 real episodes with Claude Haiku 5.5 the same day.
