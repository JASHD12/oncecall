# Exercise 6: one adapter

**Rebuild:** `bench/adapters/plain_loop.py`, the plain tool loop that runs one
IdempotencyBench episode with the Anthropic Messages API.
**Tests:** `make bench-dry` (eight episodes against a scripted stand-in for the model; no
key, no cost). The run must finish with no `error=` other than `None`.

## What it must do

1. Read the episode's `spec.json` (model, task, prompt, limits).
2. Start the benchmark's MCP server on stdio, without passing the model key to it.
3. List its tools, hand them to the model, run tool calls in a loop until the model stops,
   refuses, hits `max_tokens` or `max_turns`.
4. Record token usage per turn, then call the benchmark's `finish` tool and write the
   result where the runner expects it.

## Things to get right

1. No retries of tool calls in the adapter: the benchmark measures what the model does
   after a failed tool call, and a retry in the adapter would hide it. The model client
   keeps a small `max_retries=2` for its own HTTP requests: re-sending a model request
   repeats no tool effect.
2. The base URL comes from the spec, so the dry run reaches the stub, never the real API.
3. A tool error goes back to the model as a tool result with `is_error`, not as an
   exception that ends the run.
4. Stop on `refusal` and `max_tokens` as well as when the model makes no tool call.

## Questions to answer afterwards

- Why do adapters live in `bench/` and run in their own environments?
- How would a retry in the agent framework change the measured violation rate?
