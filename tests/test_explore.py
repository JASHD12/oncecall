"""T132: the explorer's cube agrees with the replication report and the site."""

from __future__ import annotations

import json
import re

from oncecall import site
from oncecall.bench.runner import load_rows, report


def test_committed_cube_matches_a_fresh_build() -> None:
    committed = json.loads(site.CUBE.read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(site.cube())), (
        "web/data/cube.json is stale: run `uv run oncecall site-data`"
    )


def test_cube_cells_equal_the_report_table() -> None:
    cube = site.cube()
    rows = load_rows(site.ROOT / site.REPLICATION.rsplit("/", 1)[0])
    table = re.findall(
        r"^\| (\S+) \| (\S+) \| (\S+) \| (\S+) \| (\d+) \| "
        r"([\d.]+) \[([\d.]+), ([\d.]+)\] \| ([\d.]+) \|$",
        report(rows, "t"),
        re.M,
    )
    assert len(table) == 24
    for model, adapter, failure, condition, n, rate, lo, hi, success in table:
        cell = cube["cells"][f"*|{model}|{adapter}|{failure}|{condition}|*"]
        assert cell["n"] == int(n)
        assert f"{cell['rate']:.2f}" == rate
        assert (f"{cell['low']:.2f}", f"{cell['high']:.2f}") == (lo, hi)
        assert f"{cell['success'] / cell['n']:.2f}" == success


def test_cube_total_equals_the_site() -> None:
    rep = site.replication()
    total = site.cube()["cells"]["*|*|*|*|*|*"]
    assert (total["n"], total["repeated"]) == (rep["scored"], rep["repeated"])


def test_every_filter_value_sums_to_the_total() -> None:
    cube = site.cube()
    total = cube["cells"]["*|*|*|*|*|*"]["n"]
    for i, dim in enumerate(cube["dims"]):
        parts = 0
        for v in dim["values"]:
            key = ["*"] * len(cube["dims"])
            key[i] = v
            parts += cube["cells"].get("|".join(key), {"n": 0})["n"]
        assert parts == total, dim["label"]
