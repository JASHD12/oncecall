"""Print IdempotencyBench's 320 tasks as JSON (id, template, family, instruction, steps).

Runs inside the benchmark's own throwaway environment; ``steps`` feed only the
scripted model of a dry run, never a real model.
"""

import json

from idempotencybench.tasks import generate_tasks

rows = []
for t in generate_tasks(per_domain=40):
    steps = [[tool, dict(args)] for tool, args in (t.steps or [(t.tool, t.args)])]
    rows.append(
        {
            "task_id": t.task_id,
            "template": t.task_id.rsplit("-", 1)[0],
            "family": t.family,
            "instruction": t.instruction,
            "steps": steps,
        }
    )
print(json.dumps(rows))
