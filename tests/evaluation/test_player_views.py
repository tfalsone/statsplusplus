"""Player-page projection displays (finalization §6z, ``evaluation.player_views``): every mark comes from the stored view."""
from __future__ import annotations

import re

import pytest

from statsplusplus.evaluation import player_views as pv

POOL = [38, 41, 43, 44, 45, 46, 47, 48, 48, 49, 50, 50, 51, 52, 53, 54, 55, 57, 59, 62]
PEAK = [41.3, 46.2, 50.6, 55.0, 59.1]           # stored peak composite at 1 in 10 below .. 1 in 10 above


def _labels(svg: str) -> list[str]:
    return re.findall(r"</title>([^<]+)</text>", svg)


def test_peer_share_counts_ties_half():
    assert pv.peer_share([40, 50, 50, 60], 50) == pytest.approx(50.0)
    assert pv.peer_share([40, 50, 60], 61) == pytest.approx(100.0)


def test_bell_prospect_labels_are_peer_shares_of_the_stored_peak():
    b = pv.peer_bell(POOL, 42, bucket="COF", peak=PEAK, potential=69)
    assert b is not None and b["prospect"] and b["pool"] == "MLB COFs"
    sh = b["shares"]
    assert sh["now"] == pytest.approx(pv.peer_share(POOL, 42), abs=0.05)
    assert sh["a"] == pytest.approx(pv.peer_share(POOL, PEAK[1]), abs=0.05)
    assert sh["z"] == pytest.approx(pv.peer_share(POOL, PEAK[3]), abs=0.05)
    assert sh["u"] == pytest.approx(pv.peer_share(POOL, PEAK[4]), abs=0.05)
    assert sh["pot"] == pytest.approx(100.0)
    labels = _labels(b["svg"])
    assert f"{sh['now']:.0f}%" in labels and f"{sh['a']:.0f}–{sh['z']:.0f}%" in labels
    assert "Peak, 1 in 10: better than" in b["svg"] and "of MLB COFs" in b["svg"]
    for word in ("percentile", "median", "mean", "sigma", "best case"):
        assert word not in b["svg"].lower()


def test_bell_established_shows_now_only():
    b = pv.peer_bell(POOL, 55, bucket="SS", peak=None, potential=None)
    assert b is not None and not b["prospect"]
    assert _labels(b["svg"]) == [f"{pv.peer_share(POOL, 55):.0f}%"]
    assert "Peak" not in b["svg"]


def test_bell_needs_a_pool():
    assert pv.peer_bell([50, 51], 50, bucket="SS") is None


def test_one_in_plain_odds():
    assert pv.one_in(1 / 140) == "about 1 in 140"
    assert pv.one_in(0.0069) == "about 1 in 140"
    assert pv.one_in(0.1367) == "about 1 in 7"
    assert pv.one_in(0.0) == "essentially never"
