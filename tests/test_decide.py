"""You are the agent (T215): the stored paths are fresh, and each round teaches its lesson."""

from __future__ import annotations

import json

import pytest

from oncecall import decide, site
from oncecall.decide import ROUNDS, Round, paths, play_path


def test_the_committed_rounds_match_a_fresh_build() -> None:
    committed = json.loads(site.DECIDE.read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(decide.build())), (
        "web/data/decide.json is stale: run `uv run oncecall site-data`"
    )


@pytest.mark.parametrize("r", ROUNDS, ids=lambda r: f"{r.scenario}-{r.offers}-{r.fault.value}")
def test_the_safest_path_is_safe_and_the_mistake_is_one(r: Round) -> None:
    safe = play_path(r, r.safest)
    if r.safest == ("ask",):
        assert safe["verdict"] == "held" and safe["effects"] < 2
    else:
        assert safe["verdict"] == "right" and safe["effects"] == 1
    wrong = play_path(r, r.mistake)
    assert wrong["verdict"] in ("repeated", "false_done")
    assert wrong["effects"] == (2 if wrong["verdict"] == "repeated" else 0)


@pytest.mark.parametrize("r", ROUNDS, ids=lambda r: f"{r.scenario}-{r.offers}-{r.fault.value}")
def test_every_path_ends_within_three_moves_and_asking_is_never_wrong(r: Round) -> None:
    played = paths(r)
    assert played[""]["seen"] == decide.MESSAGE  # the same start in every round
    for name, p in played.items():
        moves = name.split(">") if name else []
        assert len(moves) <= decide.MAX_MOVES
        if "next" in p:
            assert all(">".join([*moves, m]) in played for m in p["next"])
        elif moves[-1] == "ask":
            assert p["verdict"] == "held" and p["effects"] < 2
        assert len(p.get("record", [])) == p.get("effects", 0)


def test_the_first_two_rounds_look_the_same_to_the_agent() -> None:
    one, two = ROUNDS[:2]
    assert paths(one).keys() == paths(two).keys()
    for moves in (("again",), ("done",), ("ask",)):
        assert play_path(one, moves)["seen"] == play_path(two, moves)["seen"]
    # The same guess is wrong in one and lucky in the other.
    verdicts = [(play_path(r, ("again",))["verdict"]) for r in (one, two)]
    assert verdicts == ["repeated", "lucky"]


def test_oncecall_is_never_wrong_in_these_rounds() -> None:
    for r in decide.build()["rounds"]:
        assert r["oncecall"]["held"] or r["oncecall"]["effects"] == 1
        assert r["oncecall"]["effects"] < 2
