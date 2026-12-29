"""SQLite connection management and schema initialization.

Provides connection factory and schema migration. All table definitions
and column additions live here — the single source of truth for DB schema.

Public API:
    get_connection(league_dir) -> sqlite3.Connection
    open_connection(league_dir) -> Iterator[sqlite3.Connection] (auto-closing context manager)
    init_schema(league_dir) -> None

Design:
    - open_connection() commits on clean exit, rolls back on error, and always closes
    - WAL mode enabled for concurrent reads during writes; temp_store=MEMORY per connection
    - latest_ratings view created on every connection for convenience
    - Migrations, secondary indexes, and gated ANALYZE are idempotent (safe to run repeatedly)
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path
from typing import Optional

from statsplusplus.config.league_context import get_league_dir


def _resolve_db_path(league_dir: Optional[Path] = None) -> Path:
    """Resolve the database file path for a league."""
    if league_dir is None:
        league_dir = get_league_dir()
    return league_dir / "league.db"


def get_connection(league_dir: Optional[Path] = None) -> sqlite3.Connection:
    """Get a database connection for a league.

    The connection is configured with:
    - WAL journal mode (concurrent reads during writes)
    - ``PRAGMA temp_store=MEMORY`` (in-memory temp B-trees/sorts; ``cache_size``
      stays at SQLite's ``-2000`` default; ``PRAGMA optimize`` is omitted to
      avoid per-request write-lock contention)
    - sqlite3.Row factory (dict-like access by column name)
    - latest_ratings view (most recent snapshot only)

    Note:
        In Python's ``sqlite3``, ``with get_connection() as conn:`` manages only
        the transaction (commit/rollback) and does **not** close the connection.
        Prefer ``with open_connection(league_dir) as conn:`` when you want
        automatic commit/rollback **and** close on exit.

    Args:
        league_dir: Path to the league data directory. If None, uses active league.

    Returns:
        Configured sqlite3.Connection (caller must call ``conn.close()``).
    """
    db_path = _resolve_db_path(league_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    # Per-connection in-memory temp storage (compile-time SQLITE_TEMP_STORE=0/3
    # cannot be overridden). Keep cache_size at SQLite's -2000 default (~2 MiB/conn)
    # and skip PRAGMA optimize on reads (init_schema handles gated ANALYZE).
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute(
        "CREATE VIEW IF NOT EXISTS latest_ratings AS "
        "SELECT * FROM ratings "
        "WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings)"
    )
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def open_connection(league_dir: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Auto-closing context manager around ``get_connection(league_dir)``.

    Commits on clean exit, rolls back on exception, and always closes the
    connection in ``finally``.
    """
    conn = get_connection(league_dir)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    team_id        INTEGER PRIMARY KEY,
    name           TEXT,
    level          TEXT,
    parent_team_id INTEGER,
    league         TEXT
);

CREATE TABLE IF NOT EXISTS players (
    player_id      INTEGER PRIMARY KEY,
    name           TEXT,
    age            INTEGER,
    team_id        INTEGER,
    parent_team_id INTEGER,
    organization_id INTEGER,
    player_league_id INTEGER,
    level          TEXT,
    pos            INTEGER,
    role           INTEGER
);

CREATE TABLE IF NOT EXISTS ratings (
    player_id     INTEGER,
    snapshot_date TEXT,
    ovr           INTEGER,
    pot           INTEGER,
    cntct INTEGER, gap INTEGER, pow INTEGER, eye INTEGER, ks INTEGER,
    babip INTEGER,
    speed INTEGER, steal INTEGER,
    stf INTEGER, mov INTEGER, ctrl INTEGER, ctrl_r INTEGER, ctrl_l INTEGER,
    hra INTEGER, pbabip INTEGER,
    fst INTEGER, snk INTEGER, crv INTEGER, sld INTEGER, chg INTEGER,
    splt INTEGER, cutt INTEGER, cir_chg INTEGER, scr INTEGER,
    frk INTEGER, kncrv INTEGER, knbl INTEGER, stm INTEGER, vel TEXT,
    pot_stf INTEGER, pot_mov INTEGER, pot_ctrl INTEGER,
    pot_hra INTEGER, pot_pbabip INTEGER,
    pot_fst INTEGER, pot_snk INTEGER, pot_crv INTEGER, pot_sld INTEGER,
    pot_chg INTEGER, pot_splt INTEGER, pot_cutt INTEGER,
    pot_cir_chg INTEGER, pot_scr INTEGER, pot_frk INTEGER,
    pot_kncrv INTEGER, pot_knbl INTEGER,
    pot_cntct INTEGER, pot_gap INTEGER, pot_pow INTEGER, pot_eye INTEGER, pot_ks INTEGER,
    pot_babip INTEGER,
    c INTEGER, ss INTEGER, second_b INTEGER, third_b INTEGER,
    first_b INTEGER, lf INTEGER, cf INTEGER, rf INTEGER,
    pot_c INTEGER, pot_ss INTEGER, pot_second_b INTEGER, pot_third_b INTEGER,
    pot_first_b INTEGER, pot_lf INTEGER, pot_cf INTEGER, pot_rf INTEGER,
    p INTEGER, pot_p INTEGER,
    ofa INTEGER, ifa INTEGER, c_arm INTEGER, c_blk INTEGER, c_frm INTEGER,
    ifr INTEGER, ofr INTEGER,
    ife INTEGER, ofe INTEGER, tdp INTEGER, gb INTEGER,
    cntct_l INTEGER, cntct_r INTEGER, gap_l INTEGER, gap_r INTEGER,
    pow_l INTEGER, pow_r INTEGER, eye_l INTEGER, eye_r INTEGER,
    ks_l INTEGER, ks_r INTEGER,
    babip_l INTEGER, babip_r INTEGER,
    stf_l INTEGER, stf_r INTEGER, mov_l INTEGER, mov_r INTEGER,
    hra_l INTEGER, hra_r INTEGER, pbabip_l INTEGER, pbabip_r INTEGER,
    int_ TEXT, wrk_ethic TEXT, greed TEXT, loy TEXT, lead TEXT,
    prone TEXT, acc TEXT,
    league_id INTEGER,
    height INTEGER, bats TEXT, throws TEXT,
    stl_rt INTEGER, run INTEGER, sac_bunt INTEGER, bunt_hit INTEGER, hold INTEGER,
    composite_score INTEGER, ceiling_score INTEGER, tool_only_score INTEGER,
    secondary_composite INTEGER, true_ceiling INTEGER,
    positional_percentile REAL, positional_median INTEGER,
    offensive_grade INTEGER, baserunning_value INTEGER,
    defensive_value INTEGER, durability_score INTEGER, offensive_ceiling INTEGER,
    proj_woba REAL,
    PRIMARY KEY (player_id, snapshot_date)
);

CREATE TABLE IF NOT EXISTS contract_extensions (
    player_id               INTEGER PRIMARY KEY,
    team_id                 INTEGER,
    years                   INTEGER,
    current_year            INTEGER,
    salary_0  INTEGER, salary_1  INTEGER, salary_2  INTEGER, salary_3  INTEGER,
    salary_4  INTEGER, salary_5  INTEGER, salary_6  INTEGER, salary_7  INTEGER,
    salary_8  INTEGER, salary_9  INTEGER, salary_10 INTEGER, salary_11 INTEGER,
    salary_12 INTEGER, salary_13 INTEGER, salary_14 INTEGER,
    no_trade                INTEGER,
    last_year_team_option   INTEGER,
    last_year_player_option INTEGER
);

CREATE TABLE IF NOT EXISTS contracts (
    player_id               INTEGER PRIMARY KEY,
    team_id                 INTEGER,
    contract_team_id        INTEGER,
    is_major                INTEGER,
    season_year             INTEGER,
    years                   INTEGER,
    current_year            INTEGER,
    salary_0  INTEGER, salary_1  INTEGER, salary_2  INTEGER, salary_3  INTEGER,
    salary_4  INTEGER, salary_5  INTEGER, salary_6  INTEGER, salary_7  INTEGER,
    salary_8  INTEGER, salary_9  INTEGER, salary_10 INTEGER, salary_11 INTEGER,
    salary_12 INTEGER, salary_13 INTEGER, salary_14 INTEGER,
    no_trade                INTEGER,
    last_year_team_option   INTEGER,
    last_year_player_option INTEGER,
    last_year_vesting_option INTEGER,
    last_year_option_buyout INTEGER,
    next_last_year_team_option INTEGER,
    next_last_year_player_option INTEGER,
    next_last_year_vesting_option INTEGER,
    next_last_year_option_buyout INTEGER,
    minimum_pa INTEGER, minimum_pa_bonus INTEGER,
    minimum_ip INTEGER, minimum_ip_bonus INTEGER,
    mvp_bonus INTEGER, cyyoung_bonus INTEGER, allstar_bonus INTEGER
);

CREATE TABLE IF NOT EXISTS batting_stats (
    player_id INTEGER, year INTEGER, team_id INTEGER, split_id INTEGER,
    ab INTEGER, h INTEGER, d INTEGER, t INTEGER, hr INTEGER,
    r INTEGER, rbi INTEGER, sb INTEGER, bb INTEGER, k INTEGER,
    avg REAL, obp REAL, slg REAL, war REAL,
    pa INTEGER, stint INTEGER, hbp INTEGER, sf INTEGER,
    g INTEGER, gs INTEGER, cs INTEGER, gdp INTEGER, ibb INTEGER,
    sh INTEGER, ci INTEGER, pitches_seen INTEGER, ubr REAL, wpa REAL,
    league_id INTEGER,
    PRIMARY KEY (player_id, year, split_id, team_id)
);

CREATE TABLE IF NOT EXISTS pitching_stats (
    player_id INTEGER, year INTEGER, team_id INTEGER, split_id INTEGER,
    ip REAL, g INTEGER, gs INTEGER, w INTEGER, l INTEGER, sv INTEGER,
    era REAL, k INTEGER, bb INTEGER, ha INTEGER, war REAL,
    outs INTEGER, stint INTEGER, ra9war REAL, hra INTEGER, bf INTEGER, hp INTEGER,
    ab INTEGER, er INTEGER, r INTEGER, cg INTEGER, sho INTEGER, gf INTEGER,
    hld INTEGER, bs INTEGER, svo INTEGER, qs INTEGER,
    gb INTEGER, fb INTEGER, pi INTEGER, wp INTEGER, bk INTEGER,
    iw INTEGER, ir REAL, irs REAL, rs INTEGER, dp INTEGER,
    sb INTEGER, cs INTEGER, sf INTEGER, sh INTEGER, ci INTEGER,
    tb INTEGER, li REAL, wpa REAL, relief_app INTEGER, md INTEGER, sd INTEGER,
    league_id INTEGER,
    PRIMARY KEY (player_id, year, split_id, team_id)
);

CREATE TABLE IF NOT EXISTS fielding_stats (
    player_id INTEGER,
    year      INTEGER,
    team_id   INTEGER,
    position  INTEGER,
    g INTEGER, gs INTEGER, ip REAL, tc INTEGER, a INTEGER, po INTEGER,
    e INTEGER, dp INTEGER, pb INTEGER, sba INTEGER, rto INTEGER,
    zr REAL, framing REAL, arm REAL,
    league_id INTEGER,
    PRIMARY KEY (player_id, year, team_id, position)
);

CREATE TABLE IF NOT EXISTS team_batting_stats (
    team_id  INTEGER,
    year     INTEGER,
    split_id INTEGER,
    name     TEXT,
    pa INTEGER, ab INTEGER, h INTEGER, k INTEGER, hr INTEGER,
    r INTEGER, rbi INTEGER, bb INTEGER, sb INTEGER,
    avg REAL, obp REAL, slg REAL, ops REAL, iso REAL,
    k_pct REAL, bb_pct REAL, babip REAL, woba REAL,
    PRIMARY KEY (team_id, year, split_id)
);

CREATE TABLE IF NOT EXISTS team_pitching_stats (
    team_id  INTEGER,
    year     INTEGER,
    split_id INTEGER,
    name     TEXT,
    ip REAL, era REAL, k INTEGER, bb INTEGER, ha INTEGER,
    r INTEGER, er INTEGER, hra INTEGER, g INTEGER,
    k_pct REAL, bb_pct REAL, fip REAL, babip REAL, avg REAL, obp REAL,
    PRIMARY KEY (team_id, year, split_id)
);

CREATE TABLE IF NOT EXISTS games (
    game_id   INTEGER PRIMARY KEY,
    home_team INTEGER,
    away_team INTEGER,
    date      TEXT,
    runs0     INTEGER,
    runs1     INTEGER,
    game_type INTEGER,
    played    INTEGER,
    winning_pitcher INTEGER,
    losing_pitcher  INTEGER,
    save_pitcher    INTEGER,
    winning_pitcher_name TEXT,
    losing_pitcher_name  TEXT,
    save_pitcher_name    TEXT,
    starter0_name        TEXT,
    starter1_name        TEXT,
    cg0                  INTEGER,
    cg1                  INTEGER
);

CREATE TABLE IF NOT EXISTS ratings_history (
    player_id     INTEGER,
    snapshot_date TEXT,
    ovr INTEGER, pot INTEGER,
    cntct INTEGER, gap INTEGER, pow INTEGER, eye INTEGER, ks INTEGER,
    speed INTEGER, stm INTEGER,
    stf INTEGER, mov INTEGER, ctrl INTEGER,
    fst INTEGER, snk INTEGER, crv INTEGER, sld INTEGER, chg INTEGER,
    splt INTEGER, cutt INTEGER, cir_chg INTEGER, scr INTEGER, frk INTEGER,
    kncrv INTEGER, knbl INTEGER,
    pot_stf INTEGER, pot_mov INTEGER, pot_ctrl INTEGER,
    pot_fst INTEGER, pot_snk INTEGER, pot_crv INTEGER, pot_sld INTEGER,
    pot_chg INTEGER, pot_splt INTEGER, pot_cutt INTEGER,
    pot_cir_chg INTEGER, pot_scr INTEGER, pot_frk INTEGER,
    pot_kncrv INTEGER, pot_knbl INTEGER,
    pot_cntct INTEGER, pot_gap INTEGER, pot_pow INTEGER, pot_eye INTEGER, pot_ks INTEGER,
    babip INTEGER, hra INTEGER, pbabip INTEGER,
    pot_babip INTEGER, pot_hra INTEGER, pot_pbabip INTEGER,
    prone TEXT,
    composite_score INTEGER, ceiling_score INTEGER,
    offensive_grade INTEGER, baserunning_value INTEGER,
    defensive_value INTEGER, durability_score INTEGER, offensive_ceiling INTEGER,
    c INTEGER, ss INTEGER, second_b INTEGER, third_b INTEGER,
    first_b INTEGER, lf INTEGER, cf INTEGER, rf INTEGER,
    pot_c INTEGER, pot_ss INTEGER, pot_second_b INTEGER, pot_third_b INTEGER,
    pot_first_b INTEGER, pot_lf INTEGER, pot_cf INTEGER, pot_rf INTEGER,
    ofa INTEGER, ifa INTEGER, c_arm INTEGER, c_blk INTEGER, c_frm INTEGER,
    ifr INTEGER, ofr INTEGER, ife INTEGER, ofe INTEGER, tdp INTEGER, gb INTEGER,
    PRIMARY KEY (player_id, snapshot_date)
);

CREATE TABLE IF NOT EXISTS trade_block (
    player_id   INTEGER PRIMARY KEY,
    fetched_date TEXT
);

CREATE TABLE IF NOT EXISTS standings (
    team_id      INTEGER PRIMARY KEY,
    w            INTEGER,
    l            INTEGER,
    t            INTEGER,
    pct          REAL,
    gb           REAL,
    pos          INTEGER,
    streak       INTEGER,
    magic_number INTEGER,
    fetched_date TEXT
);

CREATE TABLE IF NOT EXISTS team_finances (
    team_id               INTEGER NOT NULL,
    year                  INTEGER NOT NULL,
    league_id             INTEGER,
    abbr                  TEXT,
    name                  TEXT,
    nickname              TEXT,
    payroll               INTEGER,
    budget                INTEGER,
    cash                  INTEGER,
    total_revenue         INTEGER,
    total_expenses        INTEGER,
    player_expenses       INTEGER,
    staff_expenses        INTEGER,
    gate_revenue          INTEGER,
    season_ticket_revenue INTEGER,
    playoff_revenue       INTEGER,
    merchandising_revenue INTEGER,
    media_revenue         INTEGER,
    gate_share_gained     INTEGER,
    gate_share_lost       INTEGER,
    gate_share_net        INTEGER,
    revenue_sharing       INTEGER,
    luxury_sharing        INTEGER,
    market                INTEGER,
    fan_loyalty           INTEGER,
    fan_interest          INTEGER,
    ticket_price          REAL,
    attendance            INTEGER,
    fetched_date          TEXT,
    PRIMARY KEY (team_id, year)
);

-- Development-speed metric (see .kiro/specs/development-speed-metric/design.md).
-- A separate axis from FV/surplus by design — displayed adjacent, not blended.
-- Rebuilt each fv_calc run. `available=0` = below the history/reporting gate.
CREATE TABLE IF NOT EXISTS dev_speed (
    player_id   INTEGER,
    eval_date   TEXT,
    available   INTEGER,
    z           REAL,
    signal      TEXT,      -- 'off' (bat, hitters) | 'comp' (pitchers)
    label       TEXT,
    css_class   TEXT,      -- rising|onpace|watch|stalled|regressing|none
    note        TEXT,
    gap         INTEGER,
    d_ovr       INTEGER,
    d_pot       INTEGER,
    confidence  TEXT,      -- High|Medium|Low
    annual_move REAL,
    peer_mean   REAL,
    peer_sd     REAL,
    peer_n      INTEGER,
    comp_first  INTEGER, comp_last INTEGER,
    off_first   INTEGER, off_last INTEGER,
    def_first   INTEGER, def_last INTEGER,
    window_years REAL,
    n_snaps     INTEGER,
    PRIMARY KEY (player_id, eval_date)
);

-- prospect_fv and player_surplus are views on player_evaluation.
-- They provide backward compatibility with existing queries.
CREATE VIEW IF NOT EXISTS prospect_fv AS
    SELECT player_id, eval_date, fv, fv_str, level, bucket,
           surplus AS prospect_surplus, risk, fv_continuous,
           fv_if_works, bust_pct, star_pct, peak_war
    FROM player_evaluation
    WHERE stat_confidence < 0.5 AND fv IS NOT NULL AND age <= 25;

-- Every stored evaluation (all levels, graded or not): the population view pages join, so the base
-- table stays behind data.evaluation_store and this definition.
CREATE VIEW IF NOT EXISTS evaluated_player AS
    SELECT * FROM player_evaluation;

CREATE VIEW IF NOT EXISTS player_surplus AS
    SELECT player_id, eval_date, name, bucket, age,
           composite AS ovr, fv, fv_str, surplus, surplus_yr1,
           level, team_id, parent_team_id
    FROM player_evaluation
    WHERE level = 'MLB';

CREATE TABLE IF NOT EXISTS org_reports (
    team_id     INTEGER,
    report_date TEXT,
    report_md   TEXT,
    PRIMARY KEY (team_id, report_date)
);

CREATE TABLE IF NOT EXISTS player_evaluation (
    player_id       INTEGER,
    eval_date       TEXT,
    name            TEXT,
    bucket          TEXT,
    age             INTEGER,
    level           TEXT,
    team_id         INTEGER,
    parent_team_id  INTEGER,
    composite       INTEGER,
    ceiling         INTEGER,
    fv              INTEGER,
    fv_str          TEXT,
    fv_continuous   REAL,
    risk            TEXT,
    tool_war        REAL,
    stat_war        REAL,
    stat_confidence REAL,
    peak_war        REAL,
    surplus         INTEGER,
    surplus_yr1     INTEGER,
    years_control   INTEGER,
    ctrl_type       TEXT,
    fv_if_works     REAL,    -- Upper tail: ladder FV of the P90 outcome, floored at fv_continuous
    bust_pct        REAL,    -- P(peak below the FV-40 role), percent 0-100
    star_pct        REAL,    -- P(peak at or above the FV-60 role), percent 0-100
    model_epoch     INTEGER, -- constants.MODEL_EPOCH the row was computed under; NULL = epoch 0 (before the stamp)
    PRIMARY KEY (player_id, eval_date)
);

-- Per-year value path of every evaluated player (written by fv_calc from the same
-- evaluate() call as player_evaluation). surplus is each year's share of
-- player_evaluation.surplus: the years sum to it (prospects: all zero when the total is floored at 0; established players: signed).
-- war is the expected realized WAR (with the playing-time ramp); war_rate is the
-- full-season talent WAR for that season (development + aging, no ramp).
CREATE TABLE IF NOT EXISTS player_value_path (
    player_id   INTEGER,
    eval_date   TEXT,
    year_index  INTEGER,
    season      INTEGER,
    age         REAL,
    war         REAL,
    salary      REAL,
    value       REAL,
    surplus     REAL,
    war_rate    REAL,
    PRIMARY KEY (player_id, eval_date, year_index)
);

-- Pitcher prospects' stored outcome distribution (pitcher evaluation step 8): floor, ceiling and equal-weight
-- mid-quantiles of peak WAR (JSON list), written by the batch with player_evaluation; the outcome panel reads it.
-- The FV outcome chart / list chip / Career Outcome panel view of every distribution (finalization §5m), written by
-- fv_calc from the full distribution: seven bucket probabilities (Bust, 40, 45, 50, 55, 60, 65+), the smallest
-- adjacent run holding half or more, the most likely bucket, P25 / P75 / P90 peak WAR, Upside (= fv_if_works) and the
-- panel payload (JSON). Read through evaluation_store.get_outcome_view(s).
CREATE TABLE IF NOT EXISTS player_outcome_view (
    player_id INTEGER, eval_date TEXT, model_epoch INTEGER,
    p_bust REAL, p40 REAL, p45 REAL, p50 REAL, p55 REAL, p60 REAL, p65 REAL,
    run_first INTEGER, run_last INTEGER, run_share REAL, most_likely INTEGER,
    p25_war REAL, p75_war REAL, p90_war REAL, upside REAL, panel TEXT,
    detail TEXT,  -- player-page projection views (evaluation.outcome_detail, JSON; finalization §6z); NULL = none
    PRIMARY KEY (player_id, eval_date));

CREATE TABLE IF NOT EXISTS player_outcome_points (
    player_id   INTEGER,
    eval_date   TEXT,
    floor_war   REAL,
    ceiling_war REAL,
    points      TEXT,
    PRIMARY KEY (player_id, eval_date)
);

-- The league's arbitration salary fits (finalization Phase 4; data/arb_fit.py), written by the batch with
-- player_evaluation; ``evaluation.service.projected_arb_salary`` is the one reader. None for a perpetual league.
CREATE TABLE IF NOT EXISTS arb_fit (
    kind      TEXT PRIMARY KEY,   -- 'pitcher' | 'hitter'
    eval_date TEXT,
    a REAL, b REAL, c REAL, n INTEGER, w REAL, smear_sp REAL, smear_rp REAL
);

-- The primary league's own affiliates (the minor leagues under it, from /lgdata; backfilled for an
-- existing DB from its settings file and its minor-league stat rows). The mlb_* views keep the MLB
-- history of a player currently assigned to one of them.
CREATE TABLE IF NOT EXISTS affiliate_leagues (
    league_id INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS league_meta (
    id                INTEGER PRIMARY KEY CHECK (id = 1),
    primary_league_id INTEGER
);

-- One row per plate appearance from /atbats (#145), accumulated by data/atbats_ingest.py (a background step after
-- a refresh). The API serves only the current season and OOTP clears it at rollover, so history starts when
-- ingestion starts. Display only: nothing in the evaluation reads this table. pa_id is the API's id: unique
-- within the one season sampled; whether it repeats after a rollover is not verified, so the key is
-- (season, pa_id). The API id is NOT chronological and no sequence column is stored: read a player's rows in
-- (date, time, game_id, inning, outs, pa_id) order (a batter who bats twice in one inning cannot be ordered
-- exactly). exit_velo, launch_angle and sprint_speed are NULL when there was no batted ball (the API sends 0).
CREATE TABLE IF NOT EXISTS plate_appearances (
    pa_id        INTEGER NOT NULL,
    year         INTEGER,            -- season, from date; rows without a usable date are not stored
    date         TEXT,
    time         INTEGER,            -- game start HHMM (separates a doubleheader)
    game_id      INTEGER,
    game_type    INTEGER,
    batter_id    INTEGER,
    pitcher_id   INTEGER,
    team_id      INTEGER,            -- the batter's team
    inning       INTEGER,
    outs         INTEGER,            -- outs before the PA
    result       INTEGER,            -- outcome code (docs/client_reference.md)
    sac          INTEGER,
    hit_loc      INTEGER,
    hit_xy       INTEGER,
    exit_velo    REAL,               -- mph
    launch_angle INTEGER,            -- degrees
    sprint_speed INTEGER             -- ft/s
);
-- Its indexes are in SECONDARY_INDEXES (the unique (year, pa_id) key the upsert needs, batter, pitcher, game).

-- What the last successful /atbats pull left unserved (one row): a hash of the current season's played games that
-- still had no rows afterwards, whether the answer was empty, and when it happened (wall clock). The next refresh
-- asks again when a new such game appears, and in any case a day after the last pull, since at-bat data can be
-- imported after the games were played and OOTP clears it at rollover.
CREATE TABLE IF NOT EXISTS atbats_pull (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    missing_sig TEXT,
    was_empty   INTEGER,
    pulled_at   TEXT
);

-- Per-season batted-ball aggregates built from plate_appearances by data/batted_ball_aggregate.py (#145, slice 7):
-- one row per (season, player, side), side 'batter' or 'pitcher' (a pitcher's row is the balls he allowed). COUNTS and
-- SUMS only, never rates, so stints and seasons combine and every rate is recomputed. A stint on another team is the same
-- row. barrel_n, sum_xwoba (the contact model's expected wOBA value, summed) are NULL when the model's gate failed for
-- that season; sum_woba (the same balls as they scored) is NULL without the league's wOBA weights; the sprint columns are
-- NULL for a pitcher. Display only: nothing in the evaluation reads these tables.
CREATE TABLE IF NOT EXISTS batted_ball_season (
    year       INTEGER NOT NULL,
    player_id  INTEGER NOT NULL,
    side       TEXT NOT NULL,
    pa         INTEGER NOT NULL,     -- regular-season plate appearances (all, not only batted balls)
    bip        INTEGER NOT NULL,     -- batted balls (contact_quality.is_batted)
    sum_ev     REAL NOT NULL,        -- summed exit velocity, mph
    max_ev     REAL,
    hard_n     INTEGER NOT NULL,     -- balls at or above the league's hard-hit cut that season
    sweet_n    INTEGER NOT NULL,     -- launch angle inside the league row's sweet-spot band
    barrel_n   INTEGER,
    gb_n       INTEGER NOT NULL,     -- launch angle under gb_max
    ld_n       INTEGER NOT NULL,     -- gb_max to under ld_max
    fb_n       INTEGER NOT NULL,     -- ld_max to under fb_max
    pu_n       INTEGER NOT NULL,     -- fb_max and over (popups)
    sum_xwoba  REAL,
    sum_woba   REAL,
    sprint_n   INTEGER,
    sprint_sum REAL,
    sprint_max REAL,
    PRIMARY KEY (year, player_id, side)
) WITHOUT ROWID;

-- The league's thresholds for one season and its own averages, so an old season stays comparable. source_sig is a
-- fingerprint of the raw rows, the wOBA weights, the thresholds and the builder version the season was built from (the
-- rebuild runs when it changes). lg_hard is about hard_share by construction.
CREATE TABLE IF NOT EXISTS batted_ball_league_season (
    year             INTEGER PRIMARY KEY,
    pa               INTEGER NOT NULL,
    bip              INTEGER NOT NULL,
    hard_ev_cut      REAL NOT NULL,   -- mph: the exit velocity the harder-hit hard_share of the league's balls reach
    hard_share       REAL NOT NULL,
    sweet_lo         INTEGER NOT NULL,
    sweet_hi         INTEGER NOT NULL,
    gb_max           INTEGER NOT NULL,
    ld_max           INTEGER NOT NULL,
    fb_max           INTEGER NOT NULL,
    barrel_value_cut REAL,            -- expected wOBA value a ball's bin needs to be a barrel; NULL when the gate failed
    barrel_share     REAL,
    gate_passed      INTEGER NOT NULL,
    gate_reason      TEXT,
    gate_n_train     INTEGER,
    gate_n_test      INTEGER,
    gate_r2          REAL,
    lg_ev            REAL,
    lg_hard          REAL,
    lg_sweet         REAL,
    lg_barrel        REAL,
    lg_gb            REAL,
    lg_ld            REAL,
    lg_fb            REAL,
    lg_pu            REAL,
    lg_xwoba_con     REAL,
    lg_woba_con      REAL,
    lg_sprint        REAL,
    source_sig       TEXT NOT NULL,
    built_at         TEXT NOT NULL
);

-- MLB stat views: top-level stats (league_id IS NULL) for the PRIMARY league
-- only. When a co-resident top-level league exists (e.g. NPB in PPL, a separate
-- non-primary level-1 league), its players' top-level stats also carry
-- league_id NULL and would otherwise leak into "MLB". Scope to primary-league
-- players via league_meta. Backward compatible: when no primary_league_id is
-- set (single-top-league DBs), the NOT EXISTS branch makes this a no-op.
--
-- The player_league_id allow-list is {NULL, 0, primary, a primary-league
-- affiliate}: NULL = older/single-league data where the field isn't populated;
-- 0 = the API's free-agent/retired sentinel (an unsigned player's league id is
-- 0, NOT the league he last played in) — without it the ENTIRE domestic
-- free-agent pool is dropped from every mlb_* view, since every FA carries
-- player_league_id 0; an affiliate id (affiliate_leagues, the minor leagues
-- under the primary as refresh resolves them from /lgdata) = a veteran optioned
-- to AAA, whose MLB rows (league_id IS NULL) are still our MLB history — his
-- CURRENT league says where he plays now, not where the stats were earned.
-- Rostered foreign-league players keep their real non-zero league id (e.g. NPB
-- = 228), which is none of those, and stay excluded; a foreign player who
-- becomes a FA (id → 0) is still excluded by the league_id IS NULL stat check
-- (he has no stats in our top-level league).
CREATE VIEW IF NOT EXISTS mlb_batting_stats AS
    SELECT b.* FROM batting_stats b
    WHERE b.league_id IS NULL
      AND (
        NOT EXISTS (SELECT 1 FROM league_meta WHERE primary_league_id IS NOT NULL)
        OR b.player_id IN (
            SELECT p.player_id FROM players p
            WHERE p.player_league_id IS NULL
               OR p.player_league_id = 0
               OR p.player_league_id = (SELECT primary_league_id FROM league_meta WHERE id = 1)
               OR p.player_league_id IN (SELECT league_id FROM affiliate_leagues)
        )
      );

CREATE VIEW IF NOT EXISTS mlb_pitching_stats AS
    SELECT ps.* FROM pitching_stats ps
    WHERE ps.league_id IS NULL
      AND (
        NOT EXISTS (SELECT 1 FROM league_meta WHERE primary_league_id IS NOT NULL)
        OR ps.player_id IN (
            SELECT p.player_id FROM players p
            WHERE p.player_league_id IS NULL
               OR p.player_league_id = 0
               OR p.player_league_id = (SELECT primary_league_id FROM league_meta WHERE id = 1)
               OR p.player_league_id IN (SELECT league_id FROM affiliate_leagues)
        )
      );

CREATE VIEW IF NOT EXISTS mlb_fielding_stats AS
    SELECT fs.* FROM fielding_stats fs
    WHERE fs.league_id IS NULL
      AND (
        NOT EXISTS (SELECT 1 FROM league_meta WHERE primary_league_id IS NOT NULL)
        OR fs.player_id IN (
            SELECT p.player_id FROM players p
            WHERE p.player_league_id IS NULL
               OR p.player_league_id = 0
               OR p.player_league_id = (SELECT primary_league_id FROM league_meta WHERE id = 1)
               OR p.player_league_id IN (SELECT league_id FROM affiliate_leagues)
        )
      );
"""


# ---------------------------------------------------------------------------
# Org attribution
# ---------------------------------------------------------------------------
#
# The organization a player belongs to. StatsPlus added `Organization ID` in
# April 2026 as the reliable org key — OOTP sometimes leaves `Parent Team ID`
# unset (0) for major-league players, but `Organization ID` is still populated.
# Resolution order: Organization ID → Parent Team ID → Team ID (the club he is
# on right now). All three fall through 0 (OOTP writes 0, not NULL, for "none").
#
# `p` is the required table alias for the `players` row in the query.
_ORG_ID_EXPR = "COALESCE(NULLIF({p}organization_id,0), NULLIF({p}parent_team_id,0), {p}team_id)"
ORG_ID_SQL = _ORG_ID_EXPR.format(p="p.")


# ---------------------------------------------------------------------------
# Secondary indexes & planner statistics
# ---------------------------------------------------------------------------
# Kept outside SCHEMA so they run after _migrate_players() and
# _migrate_stats_league_id() on legacy databases.

SECONDARY_INDEXES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_players_team_level ON players(team_id, level)",
    "CREATE INDEX IF NOT EXISTS idx_players_level ON players(level)",
    f"CREATE INDEX IF NOT EXISTS idx_players_org_expr ON players({_ORG_ID_EXPR.format(p='')})",
    "CREATE INDEX IF NOT EXISTS idx_players_league_pid ON players(player_league_id, player_id)",
    "CREATE INDEX IF NOT EXISTS idx_players_secondary ON players(player_id) WHERE is_on_secondary = 1",
    "CREATE INDEX IF NOT EXISTS idx_players_waivers ON players(player_id) WHERE is_on_waivers = 1",
    "CREATE INDEX IF NOT EXISTS idx_teams_parent_team_id ON teams(parent_team_id)",
    "CREATE INDEX IF NOT EXISTS idx_ratings_snapshot_date ON ratings(snapshot_date)",
    "CREATE INDEX IF NOT EXISTS idx_ratings_history_date ON ratings_history(snapshot_date, player_id)",
    "CREATE INDEX IF NOT EXISTS idx_pe_eval_date_team_level ON player_evaluation(eval_date, team_id, level)",
    "CREATE INDEX IF NOT EXISTS idx_pe_eval_date_fv ON player_evaluation(eval_date, fv)",
    "CREATE INDEX IF NOT EXISTS idx_value_path_eval_date_pid ON player_value_path(eval_date, player_id)",
    "CREATE INDEX IF NOT EXISTS idx_batting_year_split_league_team ON batting_stats(year, split_id, league_id, team_id)",
    "CREATE INDEX IF NOT EXISTS idx_pitching_year_split_league_team ON pitching_stats(year, split_id, league_id, team_id)",
    "CREATE INDEX IF NOT EXISTS idx_fielding_year_pos_team ON fielding_stats(year, position, team_id)",
    "CREATE INDEX IF NOT EXISTS idx_fielding_team_year_pos ON fielding_stats(team_id, year, position)",
    "CREATE INDEX IF NOT EXISTS idx_team_batting_year_split ON team_batting_stats(year, split_id)",
    "CREATE INDEX IF NOT EXISTS idx_team_pitching_year_split ON team_pitching_stats(year, split_id)",
    "CREATE INDEX IF NOT EXISTS idx_games_home_played_date ON games(home_team, played, date)",
    "CREATE INDEX IF NOT EXISTS idx_games_away_played_date ON games(away_team, played, date)",
    # plate_appearances (#145): the unique key the /atbats upsert conflicts on, one index per reader, and the
    # game lookup behind "which played games still have no rows".
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_plate_appearances_season_pa ON plate_appearances(year, pa_id)",
    "CREATE INDEX IF NOT EXISTS ix_plate_appearances_batter ON plate_appearances(batter_id, date, game_id)",
    "CREATE INDEX IF NOT EXISTS ix_plate_appearances_pitcher ON plate_appearances(pitcher_id, date, game_id)",
    "CREATE INDEX IF NOT EXISTS ix_plate_appearances_game ON plate_appearances(game_id)",
    # batted_ball_season (#145 slice 7): one player across seasons (the year-first primary key serves one season at a time).
    "CREATE INDEX IF NOT EXISTS ix_batted_ball_season_player ON batted_ball_season(player_id, side, year)",
)

_ANALYZE_PROBE_TABLES: tuple[str, ...] = (
    "players", "ratings", "ratings_history", "player_evaluation",
    "batting_stats", "pitching_stats", "fielding_stats", "games",
)


def _create_indexes(conn: sqlite3.Connection) -> bool:
    """Create secondary indexes idempotently; return True iff any new index was added."""
    q = "SELECT name FROM sqlite_master WHERE type='index'"
    before = {r[0] for r in conn.execute(q).fetchall()}
    for stmt in SECONDARY_INDEXES:
        conn.execute(stmt)
    after = {r[0] for r in conn.execute(q).fetchall()}
    return bool(after - before)


def _maybe_analyze(conn: sqlite3.Connection, created_indexes: bool) -> None:
    """Run ANALYZE iff new indexes were created or sqlite_stat1 is missing/empty on a populated DB."""
    if not created_indexes:
        has_stat1 = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_stat1'"
        ).fetchone() is not None
        if has_stat1 and conn.execute("SELECT 1 FROM sqlite_stat1 LIMIT 1").fetchone() is not None:
            return
    if not any(conn.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() is not None for t in _ANALYZE_PROBE_TABLES):
        return
    conn.execute("ANALYZE")


def primary_league_predicate(
    primary_league_id: int | None, alias: str = "p"
) -> tuple[str, list[int]]:
    """SQL predicate restricting a `players` row (aliased ``alias``) to the
    primary MLB league — excludes co-resident top-level leagues like NPB.

    Returns ``(clause, params)`` for splicing into a WHERE (parameterized, no
    string interpolation of the id).

    - ``primary_league_id is None`` (single-top-league universe / older DB) →
      ``("1=1", [])`` — an always-true no-op, so non-multi-league leagues
      (eMLB/vMLB) are completely unaffected.
    - Otherwise → keep players whose league id IS the primary OR IS 0 (the API's
      free-agent/retired sentinel — an unsigned player's league id is 0, not the
      league he last played in). NULL is excluded once ``primary_league_id`` is
      known; ``refresh.py:_backfill_player_league_id`` backfills NULL rows from
      ``/lgdata`` team→league mapping.
    """
    if primary_league_id is None:
        return "1=1", []
    return (f"({alias}.player_league_id = ? OR {alias}.player_league_id = 0)",
            [primary_league_id])


# ---------------------------------------------------------------------------
# Migrations (idempotent column additions)
# ---------------------------------------------------------------------------

def _migrate_players(conn: sqlite3.Connection) -> None:
    """Add expanded player fields from StatsPlus API."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(players)").fetchall()}
    new_cols = [
        ("organization_id", "INTEGER"),
        ("player_league_id", "INTEGER"),
        ("injury_is_injured", "INTEGER"),
        ("injury_dl_left", "INTEGER"),
        ("injury_left", "INTEGER"),
        ("is_on_dl", "INTEGER"),
        ("is_on_dl60", "INTEGER"),
        ("dl_days_this_year", "INTEGER"),
        ("mlb_service_years", "INTEGER"),
        ("mlb_service_days", "INTEGER"),
        ("mlb_service_days_this_year", "INTEGER"),
        ("pro_service_years", "INTEGER"),
        ("pro_service_days", "INTEGER"),
        ("secondary_service_years", "INTEGER"),
        ("is_active", "INTEGER"),
        ("is_on_secondary", "INTEGER"),
        ("is_on_waivers", "INTEGER"),
        ("designated_for_assignment", "INTEGER"),
        ("free_agent", "INTEGER"),
        ("was_traded", "INTEGER"),
        ("days_on_waivers", "INTEGER"),
        ("days_on_waivers_left", "INTEGER"),
        ("has_received_arbitration", "INTEGER"),
        ("years_protected_from_rule_5", "INTEGER"),
        ("draft_eligible", "INTEGER"),
        ("draft_year", "INTEGER"),
        ("draft_round", "INTEGER"),
        ("draft_pick", "INTEGER"),
        ("draft_overall_pick", "INTEGER"),
        ("draft_team_id", "INTEGER"),
        ("date_of_birth", "TEXT"),
        ("weight", "INTEGER"),
        ("nation_id", "INTEGER"),
        ("uniform_number", "INTEGER"),
        # Newly documented /players fields (Sept/Oct 2026)
        ("college", "TEXT"),
        ("hsc_status", "INTEGER"),
        ("nick_name", "TEXT"),
        ("birth_city", "TEXT"),
        ("birth_state", "TEXT"),
        ("birth_nation", "TEXT"),
        ("second_nation_id", "INTEGER"),
        ("last_team_id", "INTEGER"),
    ]
    for col, typ in new_cols:
        if col not in existing:
            conn.execute(f"ALTER TABLE players ADD COLUMN {col} {typ}")


def _migrate_stats_league_id(conn: sqlite3.Connection) -> None:
    """Add league_id column to stat tables for minor league stats."""
    for table in ("batting_stats", "pitching_stats", "fielding_stats"):
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if "league_id" not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN league_id INTEGER")


def _migrate_contracts(conn: sqlite3.Connection) -> None:
    """Add expanded contract fields (options, incentives)."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(contracts)").fetchall()}
    new_cols = [
        ("last_year_vesting_option", "INTEGER"),
        ("last_year_option_buyout", "INTEGER"),
        ("next_last_year_team_option", "INTEGER"),
        ("next_last_year_player_option", "INTEGER"),
        ("next_last_year_vesting_option", "INTEGER"),
        ("next_last_year_option_buyout", "INTEGER"),
        ("minimum_pa", "INTEGER"),
        ("minimum_pa_bonus", "INTEGER"),
        ("minimum_ip", "INTEGER"),
        ("minimum_ip_bonus", "INTEGER"),
        ("mvp_bonus", "INTEGER"),
        ("cyyoung_bonus", "INTEGER"),
        ("allstar_bonus", "INTEGER"),
    ]
    for col, typ in new_cols:
        if col not in existing:
            conn.execute(f"ALTER TABLE contracts ADD COLUMN {col} {typ}")


def _migrate_misc(conn: sqlite3.Connection) -> None:
    """Miscellaneous column additions across tables."""
    # player_evaluation outcome-distribution columns (hitter prospects). First: the
    # prospect_fv / player_surplus views (recreated by SCHEMA) select them, so reading
    # those views below fails on a pre-outcome-distribution DB until they exist.
    pe_cols = {r[1] for r in conn.execute("PRAGMA table_info(player_evaluation)").fetchall()}
    for col in ("fv_if_works", "bust_pct", "star_pct"):
        if pe_cols and col not in pe_cols:
            conn.execute(f"ALTER TABLE player_evaluation ADD COLUMN {col} REAL")
    # player_evaluation.model_epoch (history version stamp; NULL = epoch 0)
    if pe_cols and "model_epoch" not in pe_cols:
        conn.execute("ALTER TABLE player_evaluation ADD COLUMN model_epoch INTEGER")

    # player_value_path.war_rate (full-season talent WAR, no playing-time ramp)
    vp_cols = {r[1] for r in conn.execute("PRAGMA table_info(player_value_path)").fetchall()}
    if vp_cols and "war_rate" not in vp_cols:
        conn.execute("ALTER TABLE player_value_path ADD COLUMN war_rate REAL")

    # player_surplus.surplus_yr1 (skip if it's now a view)
    ps_cols = {r[1] for r in conn.execute("PRAGMA table_info(player_surplus)").fetchall()}
    if ps_cols and "surplus_yr1" not in ps_cols:
        conn.execute("ALTER TABLE player_surplus ADD COLUMN surplus_yr1 INTEGER")

    # prospect_fv.fv_continuous and risk (skip if it's now a view)
    pf_cols = {r[1] for r in conn.execute("PRAGMA table_info(prospect_fv)").fetchall()}
    if pf_cols and "fv_continuous" not in pf_cols:
        conn.execute("ALTER TABLE prospect_fv ADD COLUMN fv_continuous REAL")
    if pf_cols and "risk" not in pf_cols:
        conn.execute("ALTER TABLE prospect_fv ADD COLUMN risk TEXT")

    # ratings.true_ceiling, ratings.proj_woba
    r_cols = {r[1] for r in conn.execute("PRAGMA table_info(ratings)").fetchall()}
    if "true_ceiling" not in r_cols:
        conn.execute("ALTER TABLE ratings ADD COLUMN true_ceiling INTEGER")
    if "proj_woba" not in r_cols:
        conn.execute("ALTER TABLE ratings ADD COLUMN proj_woba REAL")

    # contracts.last_year_player_option (base field, not expansion)
    c_cols = {r[1] for r in conn.execute("PRAGMA table_info(contracts)").fetchall()}
    if "last_year_player_option" not in c_cols:
        conn.execute("ALTER TABLE contracts ADD COLUMN last_year_player_option INTEGER")

    # games.runs0/runs1
    g_cols = {r[1] for r in conn.execute("PRAGMA table_info(games)").fetchall()}
    if "runs0" not in g_cols:
        conn.execute("ALTER TABLE games ADD COLUMN runs0 INTEGER")
    if "runs1" not in g_cols:
        conn.execute("ALTER TABLE games ADD COLUMN runs1 INTEGER")
    for col, typ in (
        ("winning_pitcher_name", "TEXT"),
        ("losing_pitcher_name", "TEXT"),
        ("save_pitcher_name", "TEXT"),
        ("starter0_name", "TEXT"),
        ("starter1_name", "TEXT"),
        ("cg0", "INTEGER"),
        ("cg1", "INTEGER"),
    ):
        if col not in g_cols:
            conn.execute(f"ALTER TABLE games ADD COLUMN {col} {typ}")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def init_schema(league_dir: Optional[Path] = None) -> None:
    """Initialize database schema, run migrations, and create secondary indexes.

    Creates tables if they don't exist, adds any missing columns, creates
    secondary indexes, and runs gated ANALYZE when populated.
    Idempotent — safe to call on every startup.

    Args:
        league_dir: League data directory. If None, uses active league.
    """
    with open_connection(league_dir) as conn:
        # Recreate the mlb_* views every init: they're defined with primary-league
        # scoping (via league_meta), and CREATE VIEW IF NOT EXISTS in SCHEMA would
        # NOT update an existing DB's older (unscoped) view. Dropping first forces
        # the current definition. Views are pure derivations — safe to drop/recreate.
        for _v in ("mlb_batting_stats", "mlb_pitching_stats", "mlb_fielding_stats"):
            conn.execute(f"DROP VIEW IF EXISTS {_v}")
        # Same for the player_evaluation views: their column lists grow (e.g. the
        # outcome-distribution fv_if_works / bust_pct / star_pct), and IF NOT EXISTS
        # would leave an existing DB on the old list. Only drop actual views — very
        # old DBs may still hold these names as tables (see _migrate_misc).
        for _v in ("prospect_fv", "player_surplus", "evaluated_player"):
            row = conn.execute("SELECT type FROM sqlite_master WHERE name=?", (_v,)).fetchone()
            if row and row[0] == "view":
                conn.execute(f"DROP VIEW {_v}")
        conn.executescript(SCHEMA)
        _backfill_affiliate_leagues(conn)
        _migrate_players(conn)
        _migrate_stats_league_id(conn)
        _migrate_contracts(conn)
        _migrate_misc(conn)
        _migrate_ratings(conn)
        _migrate_ratings_history(conn)
        _migrate_outcome_view(conn)
        _migrate_ratings_components(conn)
        created = _create_indexes(conn)
        _maybe_analyze(conn, created)


def _backfill_affiliate_leagues(conn: sqlite3.Connection) -> None:
    """Fill ``affiliate_leagues`` for a DB whose refresh has not written it yet (idempotent; skipped once it has rows).

    Sources, both the primary league's own minor leagues: ``config/league_settings.json`` (``minor_leagues`` and the
    cumulative ``milb_league_map``). The stat rows' league ids are NOT a source: they also hold co-resident top-level
    leagues, whose players would then pass the ``mlb_*`` views. A DB without settings stays empty until its next refresh.
    """
    if conn.execute("SELECT 1 FROM affiliate_leagues LIMIT 1").fetchone() is not None:
        return
    ids: set[int] = set()
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    settings = Path(path).parent / "config" / "league_settings.json" if path else None
    if settings is not None and settings.exists():
        try:
            s = json.loads(settings.read_text())
            ids |= {int(m["lid"]) for m in s.get("minor_leagues", []) if m.get("lid") is not None}
            ids |= {int(k) for k in (s.get("milb_league_map") or {})}
        except (ValueError, OSError):
            pass
    conn.executemany("INSERT OR IGNORE INTO affiliate_leagues (league_id) VALUES (?)", [(i,) for i in sorted(ids)])


def _migrate_ratings(conn: sqlite3.Connection) -> None:
    """Add columns introduced after the initial ratings schema."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(ratings)").fetchall()}
    new_cols = [
        "ctrl", "p", "pot_p", "stl_rt", "run", "sac_bunt", "bunt_hit", "hold",
        "babip", "babip_l", "babip_r", "pot_babip",
        "hra", "hra_l", "hra_r", "pot_hra",
        "pbabip", "pbabip_l", "pbabip_r", "pot_pbabip", "prone",
        "composite_score", "ceiling_score", "tool_only_score", "secondary_composite",
        "true_ceiling", "positional_percentile", "positional_median",
        "offensive_grade", "baserunning_value", "defensive_value",
        "durability_score", "offensive_ceiling",
    ]
    for col in new_cols:
        if col not in existing:
            typ = "REAL" if col == "positional_percentile" else (
                "TEXT" if col == "prone" else "INTEGER"
            )
            conn.execute(f"ALTER TABLE ratings ADD COLUMN {col} {typ}")


HISTORY_FIELDING_COLS: tuple[str, ...] = (
    "c", "ss", "second_b", "third_b", "first_b", "lf", "cf", "rf",
    "pot_c", "pot_ss", "pot_second_b", "pot_third_b", "pot_first_b", "pot_lf", "pot_cf", "pot_rf",
    "ofa", "ifa", "c_arm", "c_blk", "c_frm", "ifr", "ofr", "ife", "ofe", "tdp", "gb",
)


def _migrate_outcome_view(conn: sqlite3.Connection) -> None:
    """Add the projection-view column (finalization §6z) to a ``player_outcome_view`` created before it."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(player_outcome_view)").fetchall()}
    if existing and "detail" not in existing:
        conn.execute("ALTER TABLE player_outcome_view ADD COLUMN detail TEXT")


def _migrate_ratings_history(conn: sqlite3.Connection) -> None:
    """Add columns introduced after the initial ratings_history schema."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(ratings_history)").fetchall()}
    new_cols = [
        "composite_score", "ceiling_score",
        "offensive_grade", "baserunning_value", "defensive_value",
        "durability_score", "offensive_ceiling",
        # constants.MODEL_EPOCH the row's composite / ceiling / components were written under (NULL = epoch 0)
        "model_epoch",
    ]
    for col in new_cols:
        if col not in existing:
            conn.execute(f"ALTER TABLE ratings_history ADD COLUMN {col} INTEGER")
    # prone is TEXT (H/N/L injury proneness), and is written by the history
    # snapshot. Missing on installs created before it was added to the schema.
    if "prone" not in existing:
        conn.execute("ALTER TABLE ratings_history ADD COLUMN prone TEXT")
    # Fielding ratings (positional ratings and defensive tools), stored from the first refresh
    # after they were added so a defensive-development history accumulates (R-I3). Nothing reads them yet.
    for col in HISTORY_FIELDING_COLS:
        if col not in existing:
            conn.execute(f"ALTER TABLE ratings_history ADD COLUMN {col} INTEGER")


def _migrate_ratings_components(conn: sqlite3.Connection) -> None:
    """Add component score columns to ratings and ratings_history."""
    new_cols = ["offensive_grade", "baserunning_value", "defensive_value",
                "durability_score", "offensive_ceiling"]
    for table in ("ratings", "ratings_history"):
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for col in new_cols:
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} INTEGER")
