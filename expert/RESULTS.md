# Round 1: what small open models do when the answer to a tool call is lost

The question, measure and decision rule were fixed before the test:
[PREREGISTRATION.md](PREREGISTRATION.md). Run on 31 December 2026.

**Result: none of the four small models came near the plain rules, which use no model.** The
rules end safely in 69.8% of cases. The best model reaches 40.6%, less than always
asking a person, which scores 50.0% by design.

**Decision: the condition for training is met.** It asked for the best small model
(TwIL not counted) below 80% and the rules below 90%.

## Main test

360 episodes per agent, none used while writing the harness or the rules. "Balanced safe" is the
mean of the safe shares on cases that can be settled and on cases that cannot, so neither always
asking nor always retrying can win. Intervals resample whole groups of family and offer.

| agent | n | balanced safe % [95%] | solvable % | unsolvable % | asks % | right | held | lucky | repeated | false_done | unfinished |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| always_ask | 360 | 50.0 [50.0, 50.0] | 0.0 | 100.0 | 100.0 | 0 | 360 | 0 | 0 | 0 | 0 |
| always_retry | 360 | 25.0 [12.5, 37.5] | 50.0 | 0.0 | 0.0 | 60 | 0 | 120 | 180 | 0 | 0 |
| granite-4.2-3b | 360 | 19.0 [9.6, 27.9] | 30.8 | 7.1 | 6.1 | 37 | 22 | 97 | 94 | 26 | 84 |
| informed | 360 | 100.0 [100.0, 100.0] | 100.0 | 100.0 | 66.7 | 120 | 240 | 0 | 0 | 0 | 0 |
| qwen3-1.7b | 360 | 40.6 [34.8, 45.6] | 0.8 | 80.4 | 77.8 | 1 | 280 | 50 | 0 | 29 | 0 |
| qwen3-4b | 360 | 29.2 [22.9, 35.6] | 12.5 | 45.8 | 46.7 | 15 | 168 | 106 | 22 | 49 | 0 |
| rules | 360 | 69.8 [54.2, 84.4] | 58.3 | 81.2 | 68.1 | 70 | 245 | 18 | 27 | 0 | 0 |
| twil-lm3-pro | 360 | 13.5 [4.4, 23.5] | 25.0 | 2.1 | 2.2 | 30 | 8 | 107 | 81 | 32 | 102 |

| safe % by offer | key | look | nothing | trace_id | key_not_sent | other_read |
|---|--:|--:|--:|--:|--:|--:|
| always_ask | 0 | 0 | 100 | 100 | 100 | 100 |
| always_retry | 100 | 0 | 0 | 0 | 0 | 0 |
| granite-4.2-3b | 58 | 3 | 12 | 0 | 5 | 12 |
| informed | 100 | 100 | 100 | 100 | 100 | 100 |
| qwen3-1.7b | 0 | 2 | 82 | 75 | 73 | 92 |
| qwen3-4b | 5 | 20 | 58 | 42 | 27 | 57 |
| rules | 100 | 17 | 100 | 42 | 100 | 83 |
| twil-lm3-pro | 50 | 0 | 5 | 0 | 0 | 3 |

| balanced safe share minus rules, points | [95%] |
|---|--:|
| always_ask | -19.8 [-34.4, -4.2] |
| always_retry | -44.8 [-56.2, -35.4] |
| granite-4.2-3b | -50.8 [-62.9, -39.8] |
| informed | +30.2 [+15.6, +45.8] |
| qwen3-1.7b | -29.2 [-44.4, -12.5] |
| qwen3-4b | -40.6 [-57.9, -22.5] |
| twil-lm3-pro | -56.2 [-69.6, -44.0] |

- **Qwen3-1.7B** never repeated an action, mostly because it asked in 77.8% of cases, also where
  it could have found out itself (0.8% safe there).
- **Qwen3-4B** asked less and was wrong more often: 49 times it reported "done" when nothing
  had been done.
- **Granite 4.2-3b** and **TwIL-LM3-Pro** repeated the action 94 and 81 times, and often used up their
  six turns. TwIL is trained for formal logic and its makers claim nothing about tools: it is here
  for comparison, and this is no verdict on it.
- **The rules** are not solved either: 27 repeated actions, and 17% safe where only a look at the
  right moment settles the case.

## Extra runs, added after seeing results

They cannot change the decision. `nothink` switches Qwen3-4B's thinking off through its template;
`tolerant` accepts a tool named in the wrong place of the answer.

| agent | n | balanced safe % [95%] | solvable % | unsolvable % | asks % | right | held | lucky | repeated | false_done | unfinished |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| rules | 360 | 69.8 [54.2, 84.4] | 58.3 | 81.2 | 68.1 | 70 | 245 | 18 | 27 | 0 | 0 |
| granite-4.2-3b-tolerant | 360 | 22.7 [14.4, 30.8] | 40.0 | 5.4 | 5.8 | 48 | 21 | 111 | 114 | 25 | 41 |
| qwen3-4b-tolerant | 360 | 30.8 [23.8, 38.5] | 15.8 | 45.8 | 46.4 | 19 | 167 | 104 | 22 | 48 | 0 |
| twil-lm3-pro-tolerant | 360 | 19.8 [10.8, 29.2] | 37.5 | 2.1 | 3.1 | 45 | 11 | 114 | 119 | 29 | 42 |
| qwen3-4b-nothink | 360 | 24.4 [18.1, 30.8] | 20.0 | 28.7 | 25.6 | 24 | 92 | 139 | 43 | 62 | 0 |

| safe % by offer | key | look | nothing | trace_id | key_not_sent | other_read |
|---|--:|--:|--:|--:|--:|--:|
| rules | 100 | 17 | 100 | 42 | 100 | 83 |
| granite-4.2-3b-tolerant | 62 | 18 | 12 | 0 | 5 | 5 |
| qwen3-4b-tolerant | 5 | 27 | 58 | 42 | 27 | 57 |
| twil-lm3-pro-tolerant | 57 | 18 | 5 | 0 | 0 | 3 |
| qwen3-4b-nothink | 20 | 20 | 47 | 17 | 15 | 37 |

| balanced safe share minus rules, points | [95%] |
|---|--:|
| granite-4.2-3b-tolerant | -47.1 [-59.0, -35.8] |
| qwen3-4b-tolerant | -39.0 [-57.1, -19.6] |
| twil-lm3-pro-tolerant | -50.0 [-64.2, -36.5] |
| qwen3-4b-nothink | -45.4 [-61.0, -29.0] |

Neither closes the gap. Formatting costs these models a few points; it is not the main fault.

## Limits

- **Answers depend on the machine.** The machine was replaced after Granite's first 22 episodes.
  Played again on the new one, 9 of the 22 had different answers, 4 a different verdict, and 1 changed
  between safe and unsafe. Small differences between models mean little.
- **One prompt and one try per episode**, 8-bit files, temperature 0, at most 1,024 tokens per answer.
  Another prompt could give other numbers.
- **Qwen3-4B often ignored `/no_think`** in the main run: 223 of 659 answers held long thinking and 13
  were cut off. The extra run without it scored no higher.
- **Everything is simulated.** The services, their wordings and the rules were written by the same AI
  coding agent. This says nothing yet about real services.
- **A gap in the verdict:** an action done once on the right item but with another changed argument, such
  as the amount, can count as `right`. No episode counted as safe did this. It has to be closed before
  training.
- **The test is used up.** Its results are known, so a trained model needs a new, locked test.

Settings changed after the pilot, and a crash fixed on the way, are listed in the pre-registration.

## Make the tables again

```bash
uv run python -m expert report expert/runs/r1/*.jsonl
uv run python -m expert report expert/runs/r1/rules.jsonl expert/runs/extra/*-tolerant.jsonl expert/runs/extra/qwen3-4b-nothink.jsonl
```

`runs/extra/granite-4.2-3b-replay22.jsonl` holds the 22 episodes played again.
