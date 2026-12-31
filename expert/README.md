# expert/: a measurement, not part of the package

Do small open models act twice when the answer to a tool call is lost?
The question, the measure and the decision rule: [PREREGISTRATION.md](PREREGISTRATION.md).

```bash
uv run python -m expert run --agent rules --split dev --out runs/rules.jsonl
uv run python -m expert run --agent NAME --url http://127.0.0.1:8080 --split dev --out runs/NAME.jsonl
uv run python -m expert report runs/*.jsonl
```

The first line needs no model. The second plays any model behind an OpenAI-compatible chat
endpoint. Every service is simulated; nothing real is paid, sent or booked.

| file | what |
|---|---|
| `surfaces.py` | the tool lists, in wordings that differ between train, dev and test |
| `env.py` | one episode and its verdict, on oncecall's simulator |
| `rules.py` | the agents without a model |
| `__main__.py` | runs and report |

Status: round 1 is finished: [RESULTS.md](RESULTS.md). No small model came near the plain rules.
