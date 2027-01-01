# Bugs found

## By the simulator

Every failing schedule the simulator finds is listed here with its seed, the service
mode, the violated invariant (DESIGN.md), the cause and the fix. Each one is then kept
as a regression test in `tests/test_sim.py`. `nightly-sim.yml` runs 5,000 seeds per
mode each night, on a new block of seeds each run.

The five seeded bugs of B7 are not listed here: they are deliberate, and
`test_each_seeded_bug_is_caught` checks that the simulator finds each one.

| Date | Mode | Seed | Invariant | Cause | Fix |
|---|---|---|---|---|---|
| 2026-12-16 | read_back | 1715, 1937 (6 of 3,000) | I1, I2 | With late commits up to 0.9 of `in_flight_bound` and pauses of up to 2 s between the write-ahead and the send, a commit can land after the read-back. The read-back finds nothing, the protocol sends again, and the payment happens twice | Not a code bug, a limit of the read-back row: the bound must cover pauses before the send as well as in-flight time (DESIGN.md). Guaranteed runs keep late commits at or under half the bound (`late_commit_max = 0.5`); `test_read_back_bound_must_cover_pauses` keeps seed 1715 as a regression test |

## In front of servers that answer like common MCP servers (2026-12-21, version 0.1.0)

The simulator could not find these: its services answered an error only when nothing had
happened, and its look-ups were always clear. It now has error answers after an effect and
unclear or failing look-ups, and two tests show that it catches both old mistakes.

| # | What happened in 0.1.0 | Fix | Regression test |
|---|---|---|---|
| 1 | A server paid and then answered with an error; the proxy took the error as "nothing happened" and paid again | An error is ambiguous unless its text is named in `rejected_text` | `test_an_error_after_the_payment_never_pays_twice` |
| 2 | "No payment found", `{"payments": []}` and `{"count": 0}` counted as found: the agent heard success and nothing was paid | A look-up decides only by a clear shape or a template | `test_a_look_up_decides_only_by_a_clear_shape`, `test_an_answer_in_words_needs_a_template` |
| 3 | A look-up that failed counted as "not found": paid twice | It is asked again, then the call is held | `test_a_failed_look_up_holds_the_call` |
| 4 | The look-up's answer did not fit the tool's output schema, so the client raised | Protected tools are listed without an output schema | `test_a_protected_tool_is_listed_without_an_output_schema` |
| 11 | After a refusal, the corrected call was refused for good, in the proxy and in `@once` | A failed record accepts other arguments | `test_a_named_refusal_can_be_corrected`, `test_a_refused_call_can_be_corrected` |
| 13 | An error sent as an ordinary result was stored as the result, so every retry got the old error | `rejected_text` is compared with every answer | `test_an_error_sent_as_an_ordinary_result_does_not_block_the_retry` |
| 5 | Resources, prompts, instructions and later pages of the tool list were gone behind the proxy | They are forwarded, and only what the server has is announced | `test_resources_prompts_completions_and_instructions_pass_through`, `test_every_page_of_the_tool_list_passes_and_only_what_exists_is_announced` |
| 8 | A server that was down when the proxy reconnected stopped the proxy | It retries with growing pauses and refuses calls before their claim | `test_an_http_server_goes_down_and_comes_back`, `test_a_stdio_server_that_dies_is_started_again` |
| 12 | One JSON-RPC error on any tool closed the shared connection; a payment in flight ended as held | Only a closed connection is reopened | `test_an_error_on_one_call_leaves_the_others_alone` |
| 14 | A server that needs a key could not be used with `proxy`, `check` or `init` | `--header` and `--pass-env`, which name an environment variable | `test_a_server_that_needs_a_key` |
| 6 | The proxy printed 16 of 64 characters of a key, `release` wanted all of them, and `pending` did not list held calls | The refusal prints the whole command, the start of a key is enough, held calls are listed | `test_a_held_call_is_listed_and_released_with_the_printed_command` |
| 7 | With a Postgres store the approvals were in the proxy's memory, so `approve` never arrived | Approvals live in the store | `test_an_approval_reaches_the_proxy` |
| 9 | DESIGN.md promised that old records are deleted; nothing did it | `retention_days`; by default all are kept | `test_old_records_are_deleted_only_if_the_config_says_so` |
| 10 | The checker reported a safe tool as `repeats` when the read tool's answer moves by itself (a time, a counter) | It waits and reads once more; an answer that still changes gives `error` | `test_a_moving_answer_is_an_error_and_never_a_verdict` |
| 15 | An approval counted for the operation, not for its arguments: a yes to one amount also covered another | An approval covers the exact arguments | `test_an_approval_covers_only_the_arguments_it_was_given_for` |
| 16 | Two people who released a held call at once could both succeed, and the later answer won | A release takes the next attempt number; the second one is refused | `test_of_two_people_who_release_at_once_one_wins` |
| 17 | A call released as completed without a `--response` made every later call fail | The proxy answers that a person confirmed it | `test_an_operators_answer_becomes_a_tool_result` |

## Reported by users

| Issue | What happened in 0.1.1 | Fix | Regression test |
|---|---|---|---|
| [2](https://github.com/JASHD12/oncecall/issues/2) | `check` stopped with "could not execute" when the retry was refused with a JSON-RPC error, although the effect had happened once | The refusal is noted and the probe decides, if the server still answers; a lost connection or a time-out still ends the run | `test_a_guard_that_answers_a_repeat_with_a_json_rpc_error` |
