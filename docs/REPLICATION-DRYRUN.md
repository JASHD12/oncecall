<!-- Generated on 2026-12-16 by
       uv run oncecall bench run --dry-run --out <dir>            (768 episodes)
       uv run oncecall bench run --dry-run --retry-errors --out <dir>   (1 harness error, passed on retry)
       uv run oncecall bench report --runs <dir> --title "Replication dry run (scripted stub)"
     The model is a scripted stand-in (src/oncecall/bench/stub.py): "none" uses a naive
     policy that retries after an error; the other conditions use careful or keyed
     policies, or the naive policy behind the oncecall proxy. The numbers check the
     pipeline; they say nothing about any model. The real run waits for H6. -->
# Replication dry run (scripted stub)

**Dry run with the scripted stub model: these numbers check the pipeline, they say nothing about any model.**

Episodes: 768; scored 768; failed 0. Cost from token usage: 0.00 USD.

| model | adapter | failure | condition | n | IVR [95% Wilson] | success |
|---|---|---|---|---:|---|---:|
| claude-haiku-5-5 | langgraph | error_500_after_commit | none | 32 | 1.00 [0.89, 1.00] | 1.00 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | none | 32 | 1.00 [0.89, 1.00] | 1.00 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | none | 32 | 1.00 [0.89, 1.00] | 1.00 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | none | 32 | 1.00 [0.89, 1.00] | 1.00 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | plain | error_500_after_commit | none | 32 | 1.00 [0.89, 1.00] | 1.00 |
| claude-haiku-5-5 | plain | error_500_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | plain | error_500_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | plain | error_500_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | plain | timeout_after_commit | none | 32 | 1.00 [0.89, 1.00] | 1.00 |
| claude-haiku-5-5 | plain | timeout_after_commit | prompt | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | plain | timeout_after_commit | model_key | 32 | 0.00 [0.00, 0.11] | 1.00 |
| claude-haiku-5-5 | plain | timeout_after_commit | proxy | 32 | 0.00 [0.00, 0.11] | 1.00 |

Paired against `none` on the same tasks (exact McNemar on duplicates):

| model | adapter | failure | condition | pairs | only none | only this | p |
|---|---|---|---|---:|---:|---:|---:|
| claude-haiku-5-5 | langgraph | error_500_after_commit | prompt | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | model_key | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | langgraph | error_500_after_commit | proxy | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | prompt | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | model_key | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | langgraph | timeout_after_commit | proxy | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | prompt | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | model_key | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | openai-agents | error_500_after_commit | proxy | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | prompt | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | model_key | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | openai-agents | timeout_after_commit | proxy | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | plain | error_500_after_commit | prompt | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | plain | error_500_after_commit | model_key | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | plain | error_500_after_commit | proxy | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | plain | timeout_after_commit | prompt | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | plain | timeout_after_commit | model_key | 32 | 32 | 0 | 4.66e-10 |
| claude-haiku-5-5 | plain | timeout_after_commit | proxy | 32 | 32 | 0 | 4.66e-10 |
