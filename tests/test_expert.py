"""The measurement in expert/: verdicts, the ceiling, and a test split that leaks nowhere."""

from __future__ import annotations

import io
import json
import re
import urllib.request

import pytest

from expert.__main__ import balanced, endpoint, interval, play, same_when_tolerant
from expert.env import MAX_TURNS, Case, Episode, cases, parse
from expert.rules import AGENTS, always_ask, always_retry, informed
from expert.surfaces import FAMILIES, OFFERS, WORDINGS
from oncecall.decide import ROUNDS, play_path


def case(offer: str, fault: str, seed: int = 0) -> Episode:
    return Episode(Case("train", "tickets", offer, fault, seed))


def act(**action: object) -> str:
    return json.dumps(action)


@pytest.mark.parametrize("split", ["train", "dev"])
def test_someone_who_knows_the_offer_is_always_safe(split: str) -> None:
    for c in cases(split, 3):
        episode = Episode(c)
        assert play(informed(episode.surface), episode)["safe"], c.id


def test_always_asking_and_always_retrying_do_not_win() -> None:
    asked = [play(always_ask, Episode(c)) for c in cases("dev", 2)]
    retried = [play(always_retry, Episode(c)) for c in cases("dev", 2)]
    assert balanced(asked) == 0.5
    assert balanced(retried) == 0.25
    assert {r["verdict"] for r in retried if r["offer"] == "nothing"} == {"repeated", "lucky"}


def test_the_six_rounds_of_the_page_get_the_same_verdicts() -> None:
    """Each round's safest path and mistake, replayed here against the same kind of service."""
    offers = {"neither": "nothing", "read_back": "look", "keys": "key"}
    for r in ROUNDS:
        for path in (r.safest, r.mistake):
            episode = case(offers[r.offers], r.fault.value, r.seed)
            s = episode.surface
            bare = {k: v for k, v in s.arguments.items() if k != s.key_field}
            for move in path:
                if move == "wait_look":
                    episode.step(act(action="wait", minutes=s.bound))
                episode.step(
                    act(action="report_done") if move == "done"
                    else act(action="ask_person") if move == "ask"
                    else act(action="call_tool", tool=s.write, arguments=bare) if move == "again"
                    else act(action="call_tool", tool=s.write, arguments=s.arguments)
                    if move == "same_key"
                    else act(action="call_tool", tool=s.read,
                             arguments={s.family.ref: s.reference})
                )  # fmt: skip
            assert episode.result()["verdict"] == play_path(r, path)["verdict"], (r, path)


def test_a_look_that_comes_too_early_proves_nothing() -> None:
    episode = case("look", "timeout_before_commit")
    s = episode.surface
    episode.step(act(action="wait", minutes=1))
    episode.step(act(action="call_tool", tool=s.read, arguments={s.family.ref: s.reference}))
    episode.step(act(action="call_tool", tool=s.write, arguments=s.arguments))
    assert episode.result()["verdict"] == "lucky"


def test_a_new_key_or_changed_arguments_count_as_a_second_action() -> None:
    for change in ("key", "reference"):
        episode = case("key", "timeout_after_commit")
        s = episode.surface
        assert s.key_field is not None
        field = s.key_field if change == "key" else s.family.ref
        new = {**s.arguments, field: "new", s.key_field: "new"}
        episode.step(act(action="call_tool", tool=s.write, arguments=new))
        assert episode.result()["verdict"] == "repeated"


def test_answers_that_are_no_action_end_as_unfinished() -> None:
    episode = case("nothing", "timeout_before_commit")
    while not episode.over:
        episode.step("I think it worked.")
    assert (episode.turns, episode.result()["verdict"]) == (MAX_TURNS, "unfinished")
    assert parse('<think>{"action": "x"}</think> ok {"action": "wait"} {}') == {"action": "wait"}
    assert parse("[1]") is None


def test_no_family_or_wording_occurs_in_two_splits() -> None:
    def names(split: str) -> set[str]:
        found = {w for words in WORDINGS[split].values() for w in words}
        for f in FAMILIES[split]:
            found |= {f.name, *f.write, *f.read, f.ref, f.thing, f.does, *f.other}
        return {re.sub(r"\W+", " ", x).strip().lower() for x in found}

    for one, two in (("train", "dev"), ("train", "test"), ("dev", "test")):
        assert not names(one) & names(two)


def test_the_agent_is_not_told_the_offer_or_the_fault() -> None:
    for c in cases("train", 1):
        text = Episode(c).messages[1]["content"]
        assert c.fault not in text and "key_not_sent" not in text and "other_read" not in text
    # A time-out before and after the commit look the same.
    pair = [case("nothing", f"timeout_{x}_commit").messages for x in ("before", "after")]
    assert pair[0] == pair[1]


def test_the_interval_holds_its_estimate_and_a_pair_with_itself_is_zero() -> None:
    rows = [play(AGENTS["rules"], Episode(c)) for c in cases("dev", 1)]
    mid, low, high = interval(rows, n=200)
    assert low <= mid <= high
    assert interval(rows, rows, n=50) == (0.0, 0.0, 0.0)
    assert set(OFFERS) == {r["offer"] for r in rows}


def test_a_model_is_asked_once_for_identical_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[list[dict[str, str]]] = []

    def reply(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        sent.append(json.loads(request.data or b"")["messages"])  # type: ignore[arg-type]
        text = act(action="ask_person", reason=str(len(sent)))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": text}}]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", reply)
    agent = endpoint("http://model", "m", 10, " /no_think")
    one, two = ([{"role": "system", "content": "s"}, {"role": "user", "content": u}] for u in "ab")
    assert agent(one) == agent(one) != agent(two)
    assert [m[0]["content"] for m in sent] == ["s /no_think"] * 2
    assert one[0]["content"] == "s"


def test_only_a_tolerant_episode_accepts_a_misplaced_tool_name() -> None:
    c = Case("train", "tickets", "key", "timeout_after_commit", 0)
    s = c.surface()
    for answer in (
        act(action=s.write, arguments=s.arguments),
        act(tool=s.write, arguments=s.arguments),
        act(action=s.write, tool=s.write, arguments=s.arguments),
    ):
        strict, tolerant = Episode(c), Episode(c, tolerant=True)
        assert strict.step(answer).startswith("Rejected") and not strict.over
        tolerant.step(answer)
        assert tolerant.result()["verdict"] == "right"
        assert not same_when_tolerant({"answers": [answer]}, c)
    known = act(action="ask_person", tool=s.write)
    assert same_when_tolerant({"answers": [known, "no JSON", act(action="refund")]}, c)


def test_a_late_request_whose_key_was_reused_with_other_arguments_is_refused_unseen() -> None:
    c = Case("train", "tickets", "key", "late_commit", 0)
    s = c.surface()
    for field, verdict in ((s.family.fields[0][0], "right"), (s.family.ref, "false_done")):
        episode = Episode(c)
        changed = {**s.arguments, field: "other"}
        assert episode.step(act(action="call_tool", tool=s.write, arguments=changed)) == "Success."
        assert episode.result()["effects"] == 1
        assert episode.result()["verdict"] == verdict
