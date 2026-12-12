"""Season clock: where the league is in its season, read from the ``games`` table.

One reader for the season phase (``determine_phase``) and the share of the regular season still to be played
(``SeasonClock.remaining``). The evaluation uses it to count only the part of the current season that is still to
play, and to start an established player's path at the next season once the regular season is over.

Source of the schedule length: the median number of regular-season games per team in the latest earlier season
that has games (the ``games`` table holds played games only, so the current season's length is not stored).
Fallback: with no earlier season the length is unknown and nothing is pro-rated (``remaining`` is 1.0).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as _date
from statistics import median
from typing import Any, Optional

PHASE_REGULAR = "Regular Season"
PHASE_POST = "Postseason"
PHASE_OFF = "Offseason"
PHASE_SPRING = "Spring Training"


def _d(s: Any) -> Optional[_date]:
    try:
        return _date(int(s[0:4]), int(s[5:7]), int(s[8:10]))
    except Exception:
        return None


def determine_phase(conn: Any, game_date: str, year: int) -> str:
    """Determine the season phase from actual game data, not month heuristics.

    Adapts to each league's own schedule/format (playoff length, calendar) because it reads that league's
    ``games`` rows rather than assuming month boundaries. Uses ``games.game_type`` (0 = regular season,
    3 = postseason).

    The refresh only stores games UP TO the current sim date, so "season over" cannot be read from "today is past
    the last stored game". Recency is used instead: if the current date is close to the most recent played game of
    a type, the phase is live; a large gap after the last played game means that phase is complete.

    Phases: Regular Season, Postseason, Offseason, Spring Training.
    """
    if not game_date or len(game_date) < 10:
        return PHASE_REGULAR

    row = conn.execute("""
        SELECT
          MAX(CASE WHEN game_type=0 AND played=1 THEN date END) AS reg_last,
          MIN(CASE WHEN game_type=0 AND played=1 THEN date END) AS reg_first,
          MAX(CASE WHEN game_type=3 AND played=1 THEN date END) AS post_last,
          MIN(CASE WHEN game_type=3 AND played=1 THEN date END) AS post_first
        FROM games WHERE date LIKE ?
    """, (f"{year}%",)).fetchone()

    today = _d(game_date)
    reg_last, reg_first = _d(row[0]) if row else None, _d(row[1]) if row else None
    post_last, post_first = _d(row[2]) if row else None, _d(row[3]) if row else None

    # "Recent" = within this many days of the last played game of a phase; the sim advances a few times a week,
    # so the current date trails the last game by only a handful of days while a phase is live.
    _RECENT = 10

    if today is None:
        return PHASE_REGULAR

    # Postseason: playoff games have been played and the current date is at/after the first playoff game and
    # still close to the latest played playoff game.
    if post_first and post_last and today >= post_first:
        if (today - post_last).days <= _RECENT:
            return PHASE_POST
        return PHASE_OFF  # well past the last playoff game: season over

    # Regular season: reg games played and today is close to the latest one. A large gap after the last reg game
    # with no playoffs recorded means the season has ended (playoffs not yet pulled, or between reg & post).
    if reg_last and today >= (reg_first or reg_last):
        if (today - reg_last).days <= _RECENT:
            return PHASE_REGULAR
        return PHASE_POST if (today - reg_last).days <= 30 else PHASE_OFF

    # No games played yet this year: preseason (Spring) in the typical ramp-up window, else Offseason.
    return PHASE_SPRING if 2 <= today.month <= 4 else PHASE_OFF


def _team_games(conn: Any, year: int) -> dict[int, int]:
    """Played regular-season games per team in ``year``."""
    rows = conn.execute("""
        SELECT t, COUNT(*) FROM (
            SELECT home_team AS t FROM games WHERE game_type=0 AND played=1 AND date LIKE ?
            UNION ALL
            SELECT away_team FROM games WHERE game_type=0 AND played=1 AND date LIKE ?
        ) GROUP BY t""", (f"{year}%", f"{year}%")).fetchall()
    return {int(r[0]): int(r[1]) for r in rows if r[0] is not None}


def scheduled_games(conn: Any, year: int) -> Optional[int]:
    """Games per team in a full regular season: the median in the latest season before ``year`` with games
    (None when there is none)."""
    row = conn.execute(
        "SELECT MAX(CAST(substr(date, 1, 4) AS INTEGER)) FROM games "
        "WHERE game_type=0 AND played=1 AND CAST(substr(date, 1, 4) AS INTEGER) < ?", (year,)).fetchone()
    if not row or row[0] is None:
        return None
    counts = list(_team_games(conn, int(row[0])).values())
    return int(round(median(counts))) if counts else None


@dataclass(frozen=True)
class SeasonClock:
    """The league's position in the season at the evaluation date.

    ``over`` is True once the regular season has been played (postseason or offseason, or the last scheduled game
    done): the current season then contributes nothing, an established player's path starts at the next season
    (``shift`` = 1 from the game year while that season is in the same calendar year as the games, else 0), and a
    contract's ``current_year`` still indexes the finished season (OOTP advances it when the new season begins).
    """

    phase: str
    year: int
    over: bool
    shift: int
    scheduled: Optional[int]
    played: dict[int, int] = field(default_factory=dict)

    def remaining(self, team_id: Optional[int]) -> float:
        """Share of the regular season still to be played by ``team_id`` (1.0 before the season, after it
        the next season's full 1.0). Unknown schedule length or team: 1.0 (no pro-rating)."""
        if self.over or self.phase != PHASE_REGULAR or not self.scheduled:
            return 1.0
        g = self.played.get(int(team_id)) if team_id is not None else None
        if g is None:
            if not self.played:
                return 1.0
            g = int(median(self.played.values()))
        return max(0.0, min(1.0, 1.0 - g / self.scheduled))


def load_clock(conn: Any, game_date: str, year: int) -> SeasonClock:
    """Read the season clock at ``game_date`` (the league's current ``year``)."""
    phase = determine_phase(conn, game_date, year)
    played = _team_games(conn, year)
    scheduled = scheduled_games(conn, year)
    over = phase in (PHASE_POST, PHASE_OFF)
    if phase == PHASE_REGULAR and scheduled and played and median(played.values()) >= scheduled:
        over = True        # the last scheduled game is done before the playoffs are recorded
    if over and not played and scheduled is None:
        over = False       # a league with no games stored at all: nothing says a season has been played
    shift = 1 if over and played else 0
    return SeasonClock(phase=phase, year=int(year), over=over, shift=shift, scheduled=scheduled, played=played)
