"""The unit of a league's stored exit velocity (#145).

``plate_appearances.exit_velo`` is stored as the API sent it. Most leagues send miles per hour; a league whose export is
metric sends kilometres per hour (about 1.609 times larger: a mean of 142 where mph leagues have 86, a floor at 70 and a cap
near 180). Every reader converts to mph once, at read time (``plate_appearance_reader.league_ev_unit`` finds the unit and
``sql`` is the converting column), so the fixed mph thresholds of ``ball_classes`` and ``contact_quality`` keep their meaning.

Detection: a league's median batted-ball exit velocity above ``KMH_MEDIAN_ABOVE`` (120) means km/h. mph leagues sit near 88
(a league's median above 100 mph is not physical: the hardest-hit balls of a whole season are about 120) and a km/h league
near 142, so 120 splits them with a wide margin each way. The median is taken over a bounded, stable sample: the first
``SAMPLE`` (2,000) stored batted balls in (season, pa_id) order, read through the unique (year, pa_id) index (no sort of the
table). Later pulls add rows after that prefix, so the answer does not flip as a league grows. A sample under ``MIN_BALLS``
(300) is never called km/h. 300 is also ``batted_ball_aggregate.MIN_LEAGUE_BIP``, the fewest batted balls a season needs
before an aggregate is built, so a league that has an aggregate always has a unit decided from at least that many balls.
A league can set ``exit_velo_unit`` ("mph" or "kmh", edited by hand) in ``config/league_settings.json``; that wins over detection.

The unit is one value for the whole league. A league whose export changed unit part-way through its stored history would be
read in its current unit throughout: a known limit, not handled.

The raw values keep a floor at exactly 70 and a cap near 180 in a km/h export (43.5 and 112 mph once converted). They are
read as they are: no correction is invented for them.
"""

from __future__ import annotations

from typing import Any, Optional

KMH_PER_MPH = 1.609344
MPH, KMH = "mph", "kmh"
KMH_MEDIAN_ABOVE = 120.0
MIN_BALLS = 300                 # also the aggregate's minimum batted balls per season (one constant, see above)
SAMPLE = 2000                   # batted balls the detection median is taken over
SETTING_KEY = "exit_velo_unit"


def parse_setting(value: Any) -> Optional[str]:
    """``"mph"`` or ``"kmh"`` (any case, spaces ignored); anything else, including "auto", means detect."""
    if isinstance(value, str) and value.strip().lower() in (MPH, KMH):
        return value.strip().lower()
    return None


def detect(median: Optional[float], n: int) -> str:
    """The unit the data shows: km/h for a median above 120 over at least 300 batted balls, else mph."""
    return KMH if median is not None and n >= MIN_BALLS and median > KMH_MEDIAN_ABOVE else MPH


def to_mph(value: Optional[float], unit: str) -> Optional[float]:
    if value is None or unit != KMH:
        return value
    return value / KMH_PER_MPH


def sql(unit: str, column: str = "exit_velo") -> str:
    """The column as mph for a SELECT: the bare column for mph (the SQL of an mph league is unchanged), a division for km/h."""
    return column if unit != KMH else f"({column} / {KMH_PER_MPH})"
