"""The overhead report is computed from the measured series (T052)."""

from oncecall.overhead import _stats, report


def test_stats_median_and_p99() -> None:
    s = _stats([float(i) for i in range(1, 101)])
    assert s["n"] == 100
    assert s["median"] == 50.5
    assert s["p99"] == 99.0
    assert s["max"] == 100.0


def test_report_uses_the_numbers_it_is_given() -> None:
    def series(m: float) -> dict[str, float]:
        return {"n": 10, "median": m, "p99": m + 1, "max": m + 2}

    r = {
        "machine": "test box",
        "calls": 10,
        "warmup": 2,
        "direct": series(1.0),
        "proxied_new": series(4.0),
        "proxied_replay": series(0.5),
    }
    text = report(r, "2026-12-16")
    assert "| direct to the service | 1.00 | 2.00 | 3.00 |" in text
    assert "Added median latency for a new operation: 3.00 ms" in text
    assert "test box" in text
