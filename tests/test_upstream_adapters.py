"""The standalone adapters (bench/upstream/adapters) run the same episode loop as the
adapters used in the pre-registered run (bench/adapters), minus the runner's marker."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAIRS = [
    ("plain_loop.py", "plain.py"),
    ("langgraph_loop.py", "langgraph_agent.py"),
    ("openai_agents_loop.py", "openai_agents.py"),
]


class _DropMarker(ast.NodeTransformer):
    """Remove `open(... "model_called" ...).close()`, the runner's marker file."""

    def visit_Expr(self, node: ast.Expr) -> ast.AST | None:
        if "model_called" in ast.unparse(node):
            return None
        return node


def episode_source(path: Path, drop_marker: bool) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if drop_marker:
        tree = _DropMarker().visit(tree)
    fns = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef | ast.FunctionDef)
           and n.name != "main"]  # fmt: skip
    return "\n".join(ast.unparse(f) for f in fns)


@pytest.mark.parametrize(("original", "port"), PAIRS)
def test_port_runs_the_same_episode(original: str, port: str) -> None:
    a = episode_source(ROOT / "bench" / "adapters" / original, drop_marker=True)
    b = episode_source(ROOT / "bench" / "upstream" / "adapters" / port, drop_marker=False)
    assert a == b


def test_ports_import_nothing_from_oncecall() -> None:
    for path in (ROOT / "bench" / "upstream" / "adapters").glob("*.py"):
        assert "oncecall" not in path.read_text(encoding="utf-8"), path.name
