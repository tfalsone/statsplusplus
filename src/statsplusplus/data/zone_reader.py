"""Read the batted balls behind the Statcast tab's zone field and the hand toggle (#145). Read-only: nothing is written.

* ``player_balls`` reads a player's regular-season balls in play for a season in one query (his own rows by index, the opponent's
  hands as primary-key lookups inside it), each with the hand of the man on the other side of it (the pitcher's throwing hand for a
  hitter; the batter's side for a pitcher, a switch hitter batting opposite the pitcher). His own hands are one more lookup
  (``own_hands``), read once by the caller. The field, the handedness split and the batted-ball card's hand-filtered figures all come
  from these rows.
* ``league_matchups`` is the league reference: the league's hands (one read of ``ratings``) and one pass over the season's balls in
  play, counted per matchup (batter side by pitcher hand) into integer lists: zone counts and the figures the card compares. Kept in
  memory per database file, season, exit-velocity unit and thresholds for ``TTL`` seconds, like the other league references (an
  in-memory database is never cached); ``plate_appearance_reader.clear_contact_cache`` clears it. About 0.6 s on a 250,000-row season.

Hands come from ``ratings.bats`` (R, L or S) and ``ratings.throws`` (R or L), the letters every league checked holds. A ball whose
hands are unknown is in no split: it is in the player's "all" totals and counted in ``field_block``'s ``unknown_hand``.
"""

from __future__ import annotations

import sqlite3
import threading
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Optional

from statsplusplus import ball_classes as bc
from statsplusplus import contact_quality as cq
from statsplusplus import hit_zones as hz
from statsplusplus.data import plate_appearance_reader as reader

TTL = reader.CONTACT_TTL
HANDS = ("L", "R")
_SIDE_COLUMN = {"batter": "batter_id", "pitcher": "pitcher_id"}
_OPPONENT_COLUMN = {"batter": "pitcher_id", "pitcher": "batter_id"}
_IN_PLAY = ",".join(str(c) for c in sorted(cq.IN_PLAY))
# one row per player, whatever the table holds (a ratings snapshot per date would repeat a player), read once as a derived table
_HANDS_SQL = "(SELECT player_id, MAX(bats) AS bats, MAX(throws) AS throws FROM ratings GROUP BY player_id)"


class Ball(NamedTuple):
    """One ball in play: ``hand`` is the opposing hand of the split it belongs to ('L' or 'R'), None when unknown."""
    hit_loc: Optional[int]
    exit_velo: Optional[float]
    launch_angle: Optional[float]
    result: int
    sac: int
    date: Optional[str]
    hand: Optional[str]


def opposing_hand(side: str, own_throws: Optional[str], opp_bats: Optional[str], opp_throws: Optional[str]) -> Optional[str]:
    """The split a ball belongs to. A hitter's split is the pitcher's throwing hand. A pitcher's is the batter's side against him
    (a switch hitter bats opposite the pitcher's hand)."""
    if side == "batter":
        return opp_throws if opp_throws in HANDS else None
    return hz.batter_side(opp_bats, own_throws)


def own_hands(conn: sqlite3.Connection, pid: int) -> tuple[Optional[str], Optional[str]]:
    """(bats, throws) of a player; None for what the league does not know."""
    row = conn.execute("SELECT MAX(bats), MAX(throws) FROM ratings WHERE player_id = ?", (pid,)).fetchone()
    return (row[0], row[1]) if row else (None, None)


def player_balls(conn: sqlite3.Connection, pid: int, side: str, season: int, own_throws: Optional[str] = None) -> list[Ball]:
    """His regular-season balls in play for a season, oldest first, with the opposing hand of each. One query: the opponent's hands are
    primary-key lookups inside it. ``own_throws`` is a pitcher's own throwing hand (``own_hands``), which decides a switch hitter's side
    against him; the caller reads it once and passes it in."""
    if side not in _SIDE_COLUMN:
        raise ValueError(f"side must be 'batter' or 'pitcher', not {side!r}")
    col, opp = _SIDE_COLUMN[side], _OPPONENT_COLUMN[side]          # fixed column names, never the caller's input
    sql = (f"SELECT pa.hit_loc, {reader.ev_select(conn, 'pa.exit_velo')}, pa.launch_angle, pa.result, pa.sac, pa.date, "
           f"(SELECT MAX(bats) FROM ratings r WHERE r.player_id = pa.{opp}), (SELECT MAX(throws) FROM ratings r WHERE r.player_id = pa.{opp}) "
           f"FROM plate_appearances pa "
           f"WHERE pa.{col} = ? AND pa.year = ? AND pa.game_type = ? AND pa.result IN ({_IN_PLAY}) ORDER BY pa.date, pa.pa_id")
    return [Ball(r[0], r[1], r[2], r[3], r[4] or 0, r[5], opposing_hand(side, own_throws, r[6], r[7]))
            for r in conn.execute(sql, (pid, season, reader.REGULAR_SEASON))]


def is_zone_ball(b: Ball) -> bool:
    """A ball the field counts: it has a location code above zero."""
    return b.hit_loc is not None and b.hit_loc > 0


def zone_counts_by_hand(balls: Sequence[Ball]) -> dict[str, Counter[str]]:
    """Drawn-cell counts per opposing hand ('L', 'R'); every hand is present, empty when he has no such ball."""
    out: dict[str, Counter[str]] = {h: Counter() for h in HANDS}
    for b in balls:
        if b.hand in out and is_zone_ball(b):
            cell = hz.CODE_CELL.get(b.hit_loc)          # type: ignore[arg-type]
            if cell is not None:
                out[b.hand][cell] += 1
    return out


@dataclass
class MatchupStats:
    """The league's balls for one matchup: drawn-cell counts and the figures the batted-ball card sets beside a player's."""
    zones: Counter[str] = field(default_factory=Counter)
    bip: int = 0
    sum_ev: float = 0.0
    hard_n: int = 0
    sweet_n: int = 0
    launch: list[int] = field(default_factory=lambda: [0, 0, 0, 0])            # ground balls, line drives, fly balls, pop-ups
    classes: list[int] = field(default_factory=lambda: [0] * len(bc.KEYS))


@dataclass(frozen=True)
class Cuts:
    """The thresholds of the season's league row, so the league's figures are counted the way the player's aggregate is."""
    hard_ev: float
    sweet_lo: int
    sweet_hi: int
    gb_max: int
    ld_max: int
    fb_max: int


def launch_index(angle: float, cuts: Cuts) -> int:
    return 0 if angle < cuts.gb_max else 1 if angle < cuts.ld_max else 2 if angle < cuts.fb_max else 3


_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, MatchupStats]]] = {}
_LOCK = threading.Lock()
_KEY_LOCKS: dict[tuple[Any, ...], threading.Lock] = {}
_CACHE_SIZE = 8


def clear_cache() -> None:
    """Forget every league reference (``plate_appearance_reader.clear_contact_cache`` calls this too)."""
    with _LOCK:
        _CACHE.clear()
        _KEY_LOCKS.clear()


_MATCHUPS = tuple(b + p for b in HANDS for p in HANDS)


def _side_by_hands() -> dict[tuple[Optional[str], Optional[str]], str]:
    """(ratings.bats, pitcher's ratings.throws) -> the matchup, from the one hand rule (hit_zones.batter_side); any other pair is in none."""
    out: dict[tuple[Optional[str], Optional[str]], str] = {}
    for b in hz.BATS_CODES:
        for t in HANDS:
            side = hz.batter_side(b, t)
            if side is not None:
                out[(b, t)] = side + t
    return out


_SIDE_BY_HANDS = _side_by_hands()


def _read_matchups(conn: sqlite3.Connection, season: int, cuts: Cuts) -> dict[str, MatchupStats]:
    """One read of the season's balls in play with both hands, counted into plain integer lists: a drawn-cell index per code from
    ``hit_zones.CELL_INDEX`` (no Counter per ball), and each distinct (exit velocity, launch angle) classified once."""
    zones = {m: [0] * len(hz.CELLS) for m in _MATCHUPS}
    out = {m: MatchupStats() for m in _MATCHUPS}
    cell_index, side_of = hz.CELL_INDEX, _SIDE_BY_HANDS
    klass: dict[tuple[float, float], int] = {}
    hard, lo, hi, g, ld, fb = cuts.hard_ev, cuts.sweet_lo, cuts.sweet_hi, cuts.gb_max, cuts.ld_max, cuts.fb_max
    # the hands, read once (a few thousand rows), so the season's read needs no join
    bats_of: dict[int, Any] = {}
    throws_of: dict[int, Any] = {}
    for pid, bats, throws in conn.execute(f"SELECT player_id, bats, throws FROM {_HANDS_SQL}"):
        bats_of[pid], throws_of[pid] = bats, throws
    sql = (f"SELECT batter_id, pitcher_id, hit_loc, {reader.ev_select(conn)}, launch_angle, result, sac FROM plate_appearances "
           f"WHERE year = ? AND game_type = ? AND result IN ({_IN_PLAY})")
    for batter, pitcher, loc, ev, la, res, sac in conn.execute(sql, (season, reader.REGULAR_SEASON)):
        m = side_of.get((bats_of.get(batter), throws_of.get(pitcher)))
        if m is None:
            continue
        ci = cell_index.get(loc) if loc else None
        if ci is not None:
            zones[m][ci] += 1
        # cq.is_batted, inlined: a ball in play with a velocity above 0 and an angle, and not a sacrifice hit (a flagged ground out)
        if la is None or not isinstance(ev, (int, float)) or ev <= 0 or (sac and res == 4):
            continue
        st = out[m]
        st.bip += 1
        st.sum_ev += ev
        st.hard_n += ev >= hard
        st.sweet_n += lo <= la <= hi
        st.launch[0 if la < g else 1 if la < ld else 2 if la < fb else 3] += 1
        k = klass.get((ev, la))
        if k is None:
            k = klass[(ev, la)] = bc.class_index(ev, la)
        st.classes[k] += 1
    for m in _MATCHUPS:
        out[m].zones = Counter({hz.CELLS[i]: n for i, n in enumerate(zones[m]) if n})
    return out


def league_matchups(conn: sqlite3.Connection, season: int, cuts: Cuts, ttl: float = TTL) -> dict[str, MatchupStats]:
    """The league's regular-season balls in play for a season, counted per matchup ``<batter side><pitcher hand>`` (``"LL"``, ``"LR"``,
    ``"RL"``, ``"RR"``; a switch hitter bats opposite the pitcher). One grouped read, whatever the number of players. A ball with an
    unknown hand is in no matchup."""
    path = reader._db_file(conn)

    def read() -> dict[str, MatchupStats]:
        return _read_matchups(conn, season, cuts)

    if path is None:
        return read()
    key = (path, season, reader.league_ev_unit(conn), cuts)
    hit = _CACHE.get(key)
    if hit is not None and reader._now() - hit[0] < ttl:
        return hit[1]
    with _LOCK:                                   # one build per key at a time; a build for another league or season does not wait
        key_lock = _KEY_LOCKS.setdefault(key, threading.Lock())
    with key_lock:
        hit = _CACHE.get(key)
        if hit is not None and reader._now() - hit[0] < ttl:
            return hit[1]
        value = read()
        with _LOCK:
            while len(_CACHE) >= _CACHE_SIZE and key not in _CACHE:
                _KEY_LOCKS.pop(next(iter(_CACHE)), None)
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[key] = (reader._now(), value)
        return value


def matchup_of(kind: str, hand: str, bats: Optional[str], throws: Optional[str]) -> list[str]:
    """The league matchups a player's split ``hand`` is compared with. A hitter's (his own side against that pitcher hand; a switch hitter
    bats opposite it): one matchup, or both sides when his side is unknown. A pitcher's: that batter side against his own throwing hand
    (two matchups when his hand is unknown)."""
    if kind == "batter":
        side = hz.batter_side(bats, hand)
        return [(side or s) + hand for s in ([side] if side else HANDS)]
    return [hand + t for t in ([throws] if throws in HANDS else HANDS)]


def merged(stats: dict[str, MatchupStats], keys: Sequence[str]) -> MatchupStats:
    """The sum of the league's matchups ``keys``."""
    out = MatchupStats()
    for k in keys:
        m = stats[k]
        out.zones.update(m.zones)
        out.bip += m.bip
        out.sum_ev += m.sum_ev
        out.hard_n += m.hard_n
        out.sweet_n += m.sweet_n
        out.launch = [a + b for a, b in zip(out.launch, m.launch)]
        out.classes = [a + b for a, b in zip(out.classes, m.classes)]
    return out


_TITLES = {"batter": {"L": "vs LHP", "R": "vs RHP"}, "pitcher": {"L": "vs LHB", "R": "vs RHB"}}
_THIRDS = {"pull_right": ("Pull", "Center", "Oppo"), "pull_left": ("Oppo", "Center", "Pull"), "absolute": ("Left", "Center", "Right")}


def _thirds(kind: str, side: Optional[str]) -> list[str]:
    """The names of the field's three thirds, left to right as seen from behind the plate: pull, center, oppo for a hitter (which way
    flips with the side he bats from), left, center, right for a pitcher or a hitter whose side is unknown."""
    if kind == "batter" and side in HANDS:
        return list(_THIRDS["pull_right" if side == "R" else "pull_left"])
    return list(_THIRDS["absolute"])


def field_block(conn: sqlite3.Connection, pid: int, side: str, season: int, balls: Sequence[Ball], cuts: Cuts,
                bats: Optional[str], throws: Optional[str]) -> Optional[dict[str, Any]]:
    """The zone field's payload: one field per opposing hand (both always present, so the page can show them side by side), each with
    every cell's counts, shares and tone (``hit_zones.zone_field``) against the league at the same matchup. None when neither the player
    nor the league has a single ball with a location (a league without the data draws no card). No minimum of balls anywhere."""
    by_hand = zone_counts_by_hand(balls)
    league = league_matchups(conn, season, cuts)
    fields = []
    total = 0
    for h in HANDS:
        lg = merged(league, matchup_of(side, h, bats, throws))
        zf = hz.zone_field(by_hand[h], lg.zones)
        total += zf["balls"] + sum(lg.zones.values())
        own_side = hz.batter_side(bats, h) if side == "batter" else None
        fields.append({"hand": h, "title": _TITLES[side][h], "side": own_side, "thirds": _thirds(side, own_side),
                       "n": sum(1 for b in balls if b.hand == h), "balls": zf["balls"], "groups": zf["groups"], "cells": zf["cells"],
                       "league_balls": sum(lg.zones.values())})
    if not total:
        return None
    # balls in play whose opponent's hand the league does not know: in his "all" figures, in neither field
    return {"kind": side, "fade_k": hz.FADE_K, "fields": fields, "unknown_hand": sum(1 for b in balls if b.hand not in HANDS)}
