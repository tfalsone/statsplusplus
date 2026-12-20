"""
projections.py — Player projection utilities for depth chart and roster planning.

Pure functions — no DB access. Takes player dicts as input, returns projections.
Used by the depth chart (``web/team_queries.get_depth_chart``) and the spring page
(``web/offseason_queries``).
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, cast

from statsplusplus.evaluation.development import GrowthRates, closure_between, development_ages

# ---------------------------------------------------------------------------
# OPS+ model — calibrated from 2,573 qualified hitter-seasons (PA >= 200)
# R² = 0.45, RMSE = 11.5 OPS+ points
# Inputs on 1-100 raw scale
# ---------------------------------------------------------------------------
_OPS_B0 = 48.55
_OPS_B  = {"cntct": 0.287, "gap": 0.074, "pow": 0.442, "eye": 0.198}

# ---------------------------------------------------------------------------
# Pitcher ERA/FIP — WAR-based derivation
# ERA: repl_era = lg_era + 0.40, RMSE = 1.00
# FIP: repl_fip = lg_fip + 0.53, RMSE = 0.73
# Both: projected = repl - peak_war * 81 / full_season_ip
# ---------------------------------------------------------------------------
_ERA_REPL_OFFSET = 0.40
_FIP_REPL_OFFSET = 0.53
_SP_FULL_IP = 200
_RP_FULL_IP = 65


def _to_model_scale(val: float, scale: str) -> float:
    """Convert a tool rating to the 1-100 scale used by projection model coefficients.
    On 1-100 leagues this is a no-op. On 20-80 leagues, maps 20→0, 50→50, 80→100."""
    if scale == "20-80":
        return (val - 20) / 60 * 100
    return val


def project_ops_plus(cntct: float, gap: float, pow_: float, eye: float, scale: str) -> float:
    """Ratings -> OPS+ projection. Inputs are converted from the league ratings
    ``scale`` (``EvaluationContext.ratings_scale``) to the model scale."""
    c, g, p, e = (_to_model_scale(v, scale) for v in (cntct, gap, pow_, eye))
    return _OPS_B0 + _OPS_B["cntct"] * c + _OPS_B["gap"] * g \
        + _OPS_B["pow"] * p + _OPS_B["eye"] * e


def _int_or(val: Any, default: int = 50) -> int:
    """Coerce to int, returning default for None or non-numeric values."""
    if val is None:
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def project_ops_plus_splits(ratings: dict[str, Any], scale: str) -> tuple[float, float, float]:
    """Weighted OPS+ from L/R splits. ~60% of PA come vs RHP.

    ratings: dict with cntct_l, cntct_r, pow_l, pow_r, eye_l, eye_r, gap_l, gap_r
    Returns (overall_ops_plus, ops_vs_l, ops_vs_r).
    """
    vl = project_ops_plus(_int_or(ratings.get("cntct_l")) or _int_or(ratings.get("cntct")),
                          _int_or(ratings.get("gap_l")) or _int_or(ratings.get("gap")),
                          _int_or(ratings.get("pow_l")) or _int_or(ratings.get("pow")),
                          _int_or(ratings.get("eye_l")) or _int_or(ratings.get("eye")), scale)
    vr = project_ops_plus(_int_or(ratings.get("cntct_r")) or _int_or(ratings.get("cntct")),
                          _int_or(ratings.get("gap_r")) or _int_or(ratings.get("gap")),
                          _int_or(ratings.get("pow_r")) or _int_or(ratings.get("pow")),
                          _int_or(ratings.get("eye_r")) or _int_or(ratings.get("eye")), scale)
    weighted = vr * 0.60 + vl * 0.40  # 60% of PA vs RHP
    return weighted, vl, vr


def project_era(war: float, bucket: str, lg_era: float = 4.55) -> float:
    """Projected ERA from a full-season WAR (the stored path's ``war_rate``) -> run prevention."""
    ip_full = _SP_FULL_IP if bucket == "SP" else _RP_FULL_IP
    repl = lg_era + _ERA_REPL_OFFSET
    return repl - war * 81 / ip_full


def project_fip(war: float, bucket: str, lg_fip: float = 4.55) -> float:
    """Projected FIP from a full-season WAR (the stored path's ``war_rate``) -> run prevention."""
    ip_full = _SP_FULL_IP if bucket == "SP" else _RP_FULL_IP
    repl = lg_fip + _FIP_REPL_OFFSET
    return repl - war * 81 / ip_full


def project_ratings(ratings: dict[str, Any], year_offset: float, age: float, bucket: str,
                    development: Optional[Mapping[int, GrowthRates]] = None) -> dict[str, float]:
    """Interpolate ratings toward potential by the share of the gap the league's development rates close.

    ``development`` is the league's per-age rates for the player's type (``evaluation.service.development_ages``);
    None uses the common prior. The share is the same one FV and the surplus projection use, so the depth chart,
    the player page and the farm agree on how much a young player is expected to grow.

    Returns a new dict with projected values for cntct, gap, pow, eye,
    stf, mov, ctrl (averaged from ctrl_r/ctrl_l).
    """
    dev = development if development is not None else development_ages(
        None, "pitcher" if bucket in ("SP", "RP") else "hitter")
    progress = min(1.0, closure_between(dev, age, age + year_offset)) if year_offset > 0 else 0.0

    def _interp(cur: Any, pot: Any) -> float:
        if cur is None:
            return pot or 50
        if pot is None or pot <= cur:
            return cast(float, cur)
        return cast(float, cur + (pot - cur) * progress)

    return {
        "cntct": _interp(ratings.get("cntct"), ratings.get("pot_cntct")),
        "gap":   _interp(ratings.get("gap"),   ratings.get("pot_gap")),
        "pow":   _interp(ratings.get("pow"),   ratings.get("pot_pow")),
        "eye":   _interp(ratings.get("eye"),   ratings.get("pot_eye")),
        "stf":   _interp(ratings.get("stf"),   ratings.get("pot_stf")),
        "mov":   _interp(ratings.get("mov"),   ratings.get("pot_mov")),
        "ctrl":  _interp(
            ratings.get("ctrl") or ((ratings.get("ctrl_r") or 50) + (ratings.get("ctrl_l") or 50)) / 2,
            ratings.get("pot_ctrl")
        ),
    }


# ---------------------------------------------------------------------------
# Position viability thresholds (same as bucketing in player_utils / farm guide)
# ---------------------------------------------------------------------------
POS_THRESHOLDS = {
    "C": ("c", 45), "SS": ("ss", 50), "2B": ("second_b", 50),
    "3B": ("third_b", 45), "1B": ("first_b", 45),
    "LF": ("lf", 45), "CF": ("cf", 55), "RF": ("rf", 45),
}

# Level discount on playing time (how likely a non-MLB player contributes)
LEVEL_DISCOUNT = {"MLB": 1.0, "AAA": 0.5, "AA": 0.25, "A": 0.1, "A-Short": 0.05,
                  "Rookie": 0.02, "Intl": 0.0}

# Full-season baselines
DEFAULT_TEAM_PA = 6200
DEFAULT_TEAM_IP = 1450
SP_IP_SHARES = [0.20, 0.19, 0.18, 0.17, 0.16, 0.10]  # top 6 SP


def viable_positions(ratings: dict[str, Any], use_pot: bool = False) -> list[str]:
    """Return list of diamond positions a player is viable at, given ratings dict."""
    positions = []
    for pos, (field, thresh) in POS_THRESHOLDS.items():
        key = f"pot_{field}" if use_pot else field
        val = ratings.get(key) or ratings.get(field) or 0
        if val >= thresh:
            positions.append(pos)
    return positions


def assign_diamond_positions(player: dict[str, Any], fielding_games: Optional[dict[int, int]] = None,
                             batting_games: Optional[int] = 0, use_pot: bool = False) -> list[tuple[str, float]]:
    """Determine which diamond positions a player appears at and their weight.

    player: dict with ratings fields + 'role'. May also include:
        'dh_primary': True if player was DH-primary in year 1 (persists to future years)
        'primary_pos': str position from year 1 (e.g. 'CF') for premium lock in future years
        'war_proj': projected WAR (used for premium position lock)
    fielding_games: dict of {pos_num: games} from fielding_stats (year 1 only)
    batting_games: total batting games (to detect full-time DH)
    use_pot: use potential ratings for viability (future years / young prospects)

    Returns list of (position_str, weight) tuples. Weights sum to 1.0.
    """
    role = player.get("role", 0)
    # A NULL games value (player with a stat row but no games logged) coalesces
    # to 0 rather than crashing the >= comparison below.
    batting_games = batting_games or 0
    # Pitchers don't appear on the diamond
    if role in (11, 12, 13):
        return []

    POS_NUM_MAP = {2:"C", 3:"1B", 4:"2B", 5:"3B", 6:"SS", 7:"LF", 8:"CF", 9:"RF", 10:"DH"}

    # Year 1: use fielding data if available, with ratings fallback
    if fielding_games:
        field_pos: dict[str, float] = {POS_NUM_MAP[p]: g for p, g in fielding_games.items()
                     if p in POS_NUM_MAP and p != 10 and g >= 3}
        if not field_pos:
            # Every observed position is under the 3-game threshold (e.g. a
            # utility man with 2/2/2 games). Weight by what he actually played
            # rather than discarding it; the ratings fallback is only for
            # players with no fielding data at all.
            field_pos = {POS_NUM_MAP[p]: g for p, g in fielding_games.items()
                         if p in POS_NUM_MAP and p != 10 and g and g > 0}

        # Detect DH-primary: if player has many more batting games than fielding games,
        # they're DHing most of the time (e.g. Vlad Jr, Devers, Yordan Alvarez).
        total_fld = sum(g for p, g in fielding_games.items() if p in POS_NUM_MAP and p != 10)
        dh_games = max(batting_games - total_fld, 0)
        if batting_games >= 5 and dh_games / batting_games >= 0.50:
            # DH-primary player who also plays the field sometimes
            dh_weight = dh_games / batting_games
            field_weight = 1.0 - dh_weight
            result = [("DH", dh_weight)]
            if field_pos:
                ftotal = sum(field_pos.values())
                for pos, g in field_pos.items():
                    result.append((pos, field_weight * g / ftotal))
            else:
                # DH-primary with viable field positions from ratings
                viable = viable_positions(player, use_pot=use_pot)
                if viable:
                    for vp in viable:
                        result.append((vp, field_weight / len(viable)))
            return result

        # Ratings fallback: if a player has only 1 fielding position and few
        # total games (bench player), add viable positions from ratings.
        # Skip for everyday players (15+ fielding games) and elite premium positions.
        if field_pos and len(field_pos) <= 1 and total_fld < 15:
            primary_pos = next(iter(field_pos))
            war = player.get("war_proj", 0)
            premium_lock = primary_pos in ("CF", "SS", "C") and war >= 5.0
            if not premium_lock:
                viable = viable_positions(player, use_pot=use_pot)
                for vp in viable:
                    if vp not in field_pos:
                        field_pos[vp] = max(1, min(g for g in field_pos.values()) * 0.10)
        if field_pos:
            total = sum(field_pos.values())
            return [(pos, g / total) for pos, g in field_pos.items()]

    # DH-primary flag persists across years — a player who was DH in year 1
    # stays DH in future years (they don't suddenly become a fielder).
    # Also catches year-1 DH detection (batting games but no fielding).
    if player.get("dh_primary") or (batting_games >= 5 and not fielding_games):
        dh_viable = viable_positions(player, use_pot=use_pot)
        if dh_viable:
            result = [("DH", 0.90)]
            weights = {}
            for pos in dh_viable:
                fld, _ = POS_THRESHOLDS[pos]
                key = f"pot_{fld}" if use_pot else fld
                weights[pos] = player.get(key) or player.get(fld) or 0
            wt_total = sum(weights.values()) or 1
            for pos, w in weights.items():
                result.append((pos, 0.10 * w / wt_total))
            return result
        return [("DH", 1.0)]

    # Fallback: use ratings
    positions = viable_positions(player, use_pot=use_pot)
    if not positions:
        return [("DH", 1.0)]

    # Premium position lock: elite players at CF/SS/C stay at their position
    primary = player.get("primary_pos")
    war = player.get("war_proj", 0)
    if primary in ("CF", "SS", "C") and war >= 3.0 and primary in positions:
        return [(primary, 1.0)]

    # Weight toward highest-rated position, with primary position inertia.
    # A player who started at a position in year 1 should keep most of their
    # weight there in future years — they don't abandon their starting job
    # just because they *could* play elsewhere.
    weights = {}
    for pos in positions:
        field, _ = POS_THRESHOLDS[pos]
        key = f"pot_{field}" if use_pot else field
        val = player.get(key) or player.get(field) or 0
        weights[pos] = val
    if primary and primary in weights:
        # Strong inertia at primary position — premium positions get locked harder
        boost = 4.0 if primary in ("CF", "SS", "C") else 2.0
        weights[primary] *= boost
    total = sum(weights.values()) or 1
    return [(pos, w / total) for pos, w in weights.items()]


def identify_dh_candidates(players: list[dict[str, Any]],
                           position_assignments: dict[int, list[tuple[str, float]]]) -> list[dict[str, Any]]:
    """Find players who should be DH — significant hitters with no/minimal field position.

    players: list of player dicts (with 'player_id', 'war_proj', 'role')
    position_assignments: dict of player_id -> [(pos, weight), ...]

    Returns list of (player_dict, weight) for DH slot.
    """
    candidates = []
    for p in players:
        if p.get("role", 0) != 0:
            continue  # pitchers
        assignments = position_assignments.get(p["player_id"], [])
        field_weight = sum(w for pos, w in assignments if pos != "DH")
        # DH candidate if: no field position, or very low field weight
        if field_weight < 0.1 and p.get("war_proj", 0) > 0:
            candidates.append(p)
    # Sort by WAR, take top 3
    candidates.sort(key=lambda x: x.get("war_proj", 0), reverse=True)
    return candidates[:5]


def allocate_playing_time(players_by_pos: dict[str, list[dict[str, Any]]], team_pa: Optional[float] = None,
                          team_ip: Optional[float] = None) -> dict[str, list[dict[str, Any]]]:
    """Allocate playing time across positions.

    players_by_pos: dict of position -> list of player dicts, each with:
        'player_id', 'name', 'war_proj', 'level_discount', 'pos_weight',
        'split_ops_plus', 'ovr_ops_plus', 'ops_vs_l', 'ops_vs_r'
    team_pa: total team PA for the season
    team_ip: total team IP for the season

    Two-pass algorithm:
    1. Allocate per-position (85/15 starter/backup split)
    2. Enforce per-player PA cap — redistribute excess to backups

    Returns dict of position -> list of player dicts with 'pt_pct' and 'pa' added.
    """
    team_pa = team_pa or DEFAULT_TEAM_PA
    team_ip = team_ip or DEFAULT_TEAM_IP

    # Per-player PA cap: no player should exceed what an elite starter gets.
    # Top starters get 95% of a slot = ~654 PA. Catchers cap lower (~75%)
    # because they need more rest — but the position total stays the same.
    pos_pa_base = team_pa / 9
    MAX_PA = round(pos_pa_base * 0.95)       # ~654
    MAX_PA_C = round(pos_pa_base * 0.75)     # ~517

    # Position PA budget: every position gets the same total PA per season.
    # Catchers don't get fewer total PA — the position is filled every game.
    # The reduced workload is reflected in the starter/backup split, not the total.
    pos_pa_base = team_pa / 9
    pos_pa_map = {p: pos_pa_base for p in
                  ["C","1B","2B","3B","SS","LF","CF","RF","DH"]}

    FIELD_POSITIONS = ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"]

    # Catcher starter share is lower — 65-75% due to physical demands
    CATCHER_STARTER_MAX = 0.75

    # Pass 1: initial allocation per position
    raw: dict[str, list[tuple[dict[str, Any], float]]] = {}  # pos -> [(player_dict, share), ...]
    for pos in FIELD_POSITIONS:
        players = players_by_pos.get(pos, [])
        if not players:
            raw[pos] = []
            continue

        # Compute effective WAR for ranking at this position.
        # Level discount and platoon splits affect ranking.
        # pos_weight does NOT affect ranking — a 2.1 WAR utility player
        # is still a 2.1 WAR option at any position he plays.
        # The per-player PA cap (pass 2) prevents him from exceeding
        # a full-time starter's total across all positions.
        for p in players:
            base = p["war_proj"] * p.get("level_discount", 1.0)
            s_ops = p.get("split_ops_plus")
            o_ops = p.get("ovr_ops_plus")
            if s_ops and o_ops and o_ops > 0:
                p["_eff_war"] = base * (s_ops / o_ops)
            else:
                p["_eff_war"] = base
        players.sort(key=lambda x: x["_eff_war"], reverse=True)

        # Find the starter: highest WAR player with meaningful presence at this position.
        # Prefer players with 40%+ of their games here, but if the best player
        # at the position has vastly higher WAR (3x+), they win regardless.
        entries = []
        starter_idx = 0  # default: best WAR
        for i, p in enumerate(players[:5]):
            if p.get("pos_weight", 1.0) >= 0.40:
                if i == 0 or players[0]["_eff_war"] < p["_eff_war"] * 3:
                    starter_idx = i
                break

        starter = players[starter_idx]
        w = starter["_eff_war"]
        if pos == "C":
            starter_share = min(CATCHER_STARTER_MAX, max(0.65, 0.65 + 0.025 * w))
        elif pos == "DH":
            starter_share = min(0.98, max(0.92, 0.92 + 0.015 * w))
        else:
            starter_share = min(0.95, max(0.85, 0.85 + 0.025 * w))
        entries.append((starter, starter_share))

        # Backups get the remainder, split by effective WAR with platoon bonus.
        # If a backup beats the starter by 5+ OPS+ vs a handedness, they get
        # a minimum floor of playing time from those games (~40% vs LHP, ~60% vs RHP).
        backup_pct = 1.0 - starter_share
        backups = [p for j, p in enumerate(players[:5]) if j != starter_idx]

        s_vl = starter.get("ops_vs_l", 0)
        s_vr = starter.get("ops_vs_r", 0)
        backup_weights = []
        platoon_floors = []  # minimum share for platoon backups
        for p in backups:
            w = max(p["_eff_war"], 0.01)
            backup_weights.append(w)
            # Platoon floor: if backup is 5+ OPS+ better vs a hand,
            # they should start a meaningful share of those games
            p_vl = p.get("ops_vs_l", 0)
            p_vr = p.get("ops_vs_r", 0)
            floor = 0.0
            if s_vl and p_vl > s_vl + 5:
                floor += 0.40 * min((p_vl - s_vl) / 30, 1.0)  # up to 40% of games vs LHP
            if s_vr and p_vr > s_vr + 5:
                floor += 0.60 * min((p_vr - s_vr) / 30, 1.0)  # up to 60% of games vs RHP
            platoon_floors.append(floor * backup_pct)

        # Distribute: first honor platoon floors (capped to backup_pct), then split remainder by WAR
        total_floor = sum(platoon_floors)
        if total_floor > backup_pct and total_floor > 0:
            scale = backup_pct / total_floor
            platoon_floors = [f * scale for f in platoon_floors]
            total_floor = backup_pct
        remaining_pct = max(backup_pct - total_floor, 0)
        total_bk = sum(backup_weights) or 1
        for i, p in enumerate(backups):
            war_share = remaining_pct * (backup_weights[i] / total_bk)
            share = platoon_floors[i] + war_share
            entries.append((p, share))
        raw[pos] = entries

    # Pass 2: enforce per-player PA cap across all positions
    # Sum each player's total PA across positions, then scale down if over cap
    player_total_pa: dict[Any, float] = {}  # pid -> total PA
    for pos, entries in raw.items():
        pos_pa = pos_pa_map.get(pos, team_pa / 9)
        for p, share in entries:
            pid = p["player_id"]
            pa = pos_pa * share
            player_total_pa[pid] = player_total_pa.get(pid, 0) + pa

    # Compute scale factors for over-cap players
    player_scale = {}
    # Track which players are DH-primary (>50% of their raw PA from DH)
    player_dh_pa: dict[Any, float] = {}
    for pos, entries in raw.items():
        pos_pa = pos_pa_map.get(pos, team_pa / 9)
        for p, share in entries:
            pid = p["player_id"]
            if pos == "DH":
                player_dh_pa[pid] = player_dh_pa.get(pid, 0) + pos_pa * share

    for pid, total in player_total_pa.items():
        # Check if this player is a catcher at any position
        is_catcher = any(pos == "C" and any(pp["player_id"] == pid for pp, _ in entries)
                         for pos, entries in raw.items())
        # DH-primary players can play every game — higher cap (~98%)
        is_dh_primary = player_dh_pa.get(pid, 0) > total * 0.50
        if is_catcher:
            cap = MAX_PA_C
        elif is_dh_primary:
            cap = round(pos_pa_base * 0.98)
        else:
            cap = MAX_PA
        if total > cap:
            player_scale[pid] = cap / total

    # Pass 3: build final output, redistributing excess PA to backups
    result: dict[str, list[dict[str, Any]]] = {}
    fshares: dict[str, list[float]] = {}  # unrounded shares, parallel to result
    for pos in FIELD_POSITIONS:
        entries = raw.get(pos, [])
        if not entries:
            result[pos] = []
            fshares[pos] = []
            continue

        pos_pa = pos_pa_map.get(pos, team_pa / 9)
        excess = 0.0
        allocated = []
        fs: list[float] = []

        for i, (p, share) in enumerate(entries):
            pid = p["player_id"]
            scale = player_scale.get(pid, 1.0)
            adj_share = share * scale
            fs.append(adj_share)
            excess += share - adj_share  # accumulate what this player gave up

            p_out = {k: v for k, v in p.items() if not k.startswith("_eff")}
            p_out["pa"] = round(pos_pa * adj_share)
            p_out["pt_pct"] = round(adj_share * 100, 1)
            allocated.append(p_out)

        # Redistribute excess to backups who aren't themselves capped
        if excess > 0 and len(allocated) > 1:
            bk_idx = [j for j in range(1, len(allocated))
                      if allocated[j]["player_id"] not in player_scale]
            if not bk_idx:
                bk_idx = list(range(1, len(allocated)))  # fallback: spread among all backups
            backup_war = sum(max(allocated[j].get("war_proj", 0)
                                 * allocated[j].get("level_discount", 1.0), 0.01) for j in bk_idx)
            for j in bk_idx:
                b = allocated[j]
                bw = max(b.get("war_proj", 0) * b.get("level_discount", 1.0), 0.01)
                extra_share = excess * (bw / backup_war)
                b["pa"] += round(pos_pa * extra_share)
                b["pt_pct"] = round(b["pt_pct"] + extra_share * 100, 1)
                fs[j] += extra_share

        result[pos] = allocated
        fshares[pos] = fs

    # Pass 4: pass-3 redistribution can push a backup (e.g. one listed at several
    # positions) back over the per-player cap. Re-apply the cap until stable.
    _recap_playing_time(result, fshares, pos_pa_map, pos_pa_base, MAX_PA, MAX_PA_C)

    return result


_RECAP_MAX_ITERS = 8


def _player_pa_caps(result: dict[str, list[dict[str, Any]]], pa_of: Any,
                    pos_pa_base: float, max_pa: float,
                    max_pa_c: float) -> tuple[dict[Any, float], dict[Any, float]]:
    """Per-player (total PA, cap). ``pa_of(pos, i)`` gives entry i's PA at pos.

    Cap rules: catcher (listed at C) ``max_pa_c``; DH-primary (over half his PA
    at DH) 98% of a slot; otherwise ``max_pa``.
    """
    totals: dict[Any, float] = {}
    dh_pa: dict[Any, float] = {}
    catchers = set()
    for pos, entries in result.items():
        for i, e in enumerate(entries):
            pid = e["player_id"]
            pa = pa_of(pos, i)
            totals[pid] = totals.get(pid, 0.0) + pa
            if pos == "DH":
                dh_pa[pid] = dh_pa.get(pid, 0.0) + pa
            if pos == "C":
                catchers.add(pid)
    caps: dict[Any, float] = {}
    for pid, total in totals.items():
        if pid in catchers:
            caps[pid] = max_pa_c
        elif dh_pa.get(pid, 0.0) > total * 0.50:
            caps[pid] = round(pos_pa_base * 0.98)
        else:
            caps[pid] = max_pa
    return totals, caps


def _recap_playing_time(result: dict[str, list[dict[str, Any]]], fshares: dict[str, list[float]],
                        pos_pa_map: dict[str, float], pos_pa_base: float,
                        max_pa: float, max_pa_c: float) -> None:
    """Enforce the per-player PA cap on already-allocated ``result`` (in place).

    Excess from an over-cap player goes to that position's other backups,
    weighted by WAR. The loop is bounded; the last few rounds clamp without
    redistributing, so nobody is left over the cap. Entries are rewritten only
    when a violation exists, so compliant allocations keep their rounding.
    """
    def over_cap() -> dict[Any, float]:
        totals, caps = _player_pa_caps(
            result, lambda pos, i: pos_pa_map.get(pos, pos_pa_base) * fshares[pos][i],
            pos_pa_base, max_pa, max_pa_c)
        return {pid: caps[pid] / t for pid, t in totals.items() if t > caps[pid] + 1e-6}

    scales = over_cap()
    if not scales:
        return
    for it in range(_RECAP_MAX_ITERS + 4):
        redistribute = it < _RECAP_MAX_ITERS
        for pos, entries in result.items():
            fs = fshares[pos]
            excess = 0.0
            for i, e in enumerate(entries):
                sc = scales.get(e["player_id"])
                if sc is not None:
                    excess += fs[i] * (1 - sc)
                    fs[i] *= sc
            if redistribute and excess > 0:
                rec = [i for i, e in enumerate(entries)
                       if i > 0 and e["player_id"] not in scales]
                weights = {i: max(entries[i].get("war_proj", 0)
                                  * entries[i].get("level_discount", 1.0), 0.01) for i in rec}
                wsum = sum(weights.values())
                for i in rec:
                    fs[i] += excess * weights[i] / wsum
        scales = over_cap()
        if not scales:
            break
    for pos, entries in result.items():
        pos_pa = pos_pa_map.get(pos, pos_pa_base)
        for e, sh in zip(entries, fshares[pos]):
            e["pa"] = round(pos_pa * sh)
            e["pt_pct"] = round(sh * 100, 1)


# Defensive opportunity cost of DHing a player from each position (DH backfill).
_DH_DEF_PEN = {"C": 15, "SS": 12, "CF": 12, "2B": 6, "3B": 4, "LF": 2, "RF": 2, "1B": 0}


def backfill_dh(pos_result: dict[str, list[dict[str, Any]]], team_pa: Optional[float] = None) -> None:
    """Fill DH playing time the primary DH leaves open, in place.

    When the primary DH rests, a field player DHs. Bat-first players at
    non-premium positions are preferred; elite CF/SS/C rarely DH. A player's
    DH PA are limited to his remaining headroom under the per-player cap, so
    nobody is listed beyond a season's worth of PA across positions.
    """
    team_pa = team_pa or DEFAULT_TEAM_PA
    pos_pa = team_pa / 9
    dh_players = pos_result.get("DH", [])
    dh_gap = 100.0 - sum(p["pt_pct"] for p in dh_players)
    if dh_gap <= 1.0:
        return
    totals: dict[Any, float] = {}
    catchers = set()
    for pos, entries in pos_result.items():
        for e in entries:
            totals[e["player_id"]] = totals.get(e["player_id"], 0) + e.get("pa", 0)
            if pos == "C":
                catchers.add(e["player_id"])

    def headroom_pct(pid: Any) -> float:
        cap = round(pos_pa * (0.75 if pid in catchers else 0.95))
        return max(cap - totals.get(pid, 0), 0) / pos_pa * 100

    candidates = []
    seen = {p["player_id"] for p in dh_players}
    for fpos in ["1B", "LF", "RF", "3B", "2B", "SS", "CF"]:
        for p in pos_result.get(fpos, []):
            if p["player_id"] in seen:
                continue
            seen.add(p["player_id"])
            if headroom_pct(p["player_id"]) * pos_pa / 100 < 1:
                continue  # already at his PA cap
            ops = p.get("ovr_ops_plus", 0) or 0
            war = p.get("war_proj", 0)
            score = ops - _DH_DEF_PEN.get(fpos, 0) * max(war, 0.5)
            candidates.append((p, score))
    candidates.sort(key=lambda x: x[1], reverse=True)
    top = candidates[:5]
    granted = {id(p): 0.0 for p, _ in top}
    remaining = dh_gap
    active = list(top)
    for _ in range(len(top) + 1):
        if remaining <= 0.05 or not active:
            break
        total_s = sum(max(sc, 1) for _, sc in active) or 1
        spent = 0.0
        still = []
        for p, sc in active:
            room = headroom_pct(p["player_id"]) - granted[id(p)]
            want = remaining * max(sc, 1) / total_s
            give = min(want, room)
            granted[id(p)] += give
            spent += give
            if room - give > 1e-9:
                still.append((p, sc))
        remaining -= spent
        active = still
    for p, _ in top:
        share = granted[id(p)]
        if share <= 0:
            continue
        dh_entry = {k: v for k, v in p.items() if not k.startswith("_")}
        dh_entry["pt_pct"] = round(share, 1)
        dh_entry["pa"] = round(pos_pa * share / 100)
        dh_players.append(dh_entry)
    pos_result["DH"] = dh_players


def allocate_pitcher_time(sp_list: list[dict[str, Any]], rp_list: list[dict[str, Any]],
                          team_ip: Optional[float] = None,
                          staff_ip: Optional[tuple[float, float]] = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Allocate innings to SP and RP lists.

    Each pitcher dict needs: 'player_id', 'name', 'war_proj', 'level_discount'
    Returns (sp_result, rp_result) with 'pt_pct' and 'ip' added. ``staff_ip`` = (rotation IP, bullpen IP) from the
    league's own history replaces the generic 62 / 38 split of ``team_ip`` (the depth chart passes it).
    """
    if staff_ip is not None:
        sp_ip_total, rp_ip_total = staff_ip
        team_ip = sp_ip_total + rp_ip_total
    else:
        team_ip = team_ip or DEFAULT_TEAM_IP
        sp_ip_total = team_ip * 0.62  # ~62% of innings to starters
        rp_ip_total = team_ip - sp_ip_total

    # SP: rank by WAR, assign shares — redistribute if fewer than 6 SP
    sp_list.sort(key=lambda x: x["war_proj"] * x.get("level_discount", 1.0), reverse=True)
    sp_count = min(len(sp_list), 6)
    sp_shares = SP_IP_SHARES[:sp_count]
    if sp_shares:
        # Normalize so shares sum to 1.0
        share_total = sum(sp_shares)
        sp_shares = [s / share_total for s in sp_shares]
    sp_result = []
    for i, p in enumerate(sp_list[:sp_count]):
        share = sp_shares[i]
        ip = round(sp_ip_total * share, 1)
        p_out = {k: v for k, v in p.items()}
        p_out["pt_pct"] = round(share * 100, 1)
        p_out["ip"] = ip
        sp_result.append(p_out)

    # RP: rank by WAR, distribute remaining IP proportionally
    rp_list.sort(key=lambda x: x["war_proj"] * x.get("level_discount", 1.0), reverse=True)
    n_rp = min(len(rp_list), 8)
    rp_result = []
    if n_rp > 0:
        # Weighted distribution: top RP gets more IP, declining
        rp_weights = [max(1.0 - i * 0.12, 0.3) for i in range(n_rp)]
        wt_total = sum(rp_weights)
        for i, p in enumerate(rp_list[:n_rp]):
            ip = round(rp_ip_total * rp_weights[i] / wt_total, 1)
            p_out = {k: v for k, v in p.items()}
            p_out["pt_pct"] = round((ip / team_ip) * 100, 1)
            p_out["ip"] = ip
            if i == 0:
                p_out["rp_role"] = "CL"
            elif i <= 2:
                p_out["rp_role"] = "SU"
            else:
                p_out["rp_role"] = "MR"
            rp_result.append(p_out)

    return sp_result, rp_result


# ---------------------------------------------------------------------------
# Roster availability — determine which players are under team control
# for each year in a multi-year projection window.
# ---------------------------------------------------------------------------

def _war_at(p: dict[str, Any], off: int) -> float:
    """WAR for year offset ``off``: the stored path's value, else its nearest offset, else ``war_proj``."""
    wbo: dict[int, float] = p.get("war_by_offset") or {}
    if off in wbo:
        return wbo[off]
    if wbo:
        return wbo[min(wbo, key=lambda k: (abs(k - off), k))]
    return float(p.get("war_proj", 0.0) or 0.0)


def roster_availability(players: list[dict[str, Any]], ctx: Any,
                        year_offsets: tuple[int, ...] = (0, 1, 2),
                        arb_salary_fn: Optional[Callable[[int, int, int], int]] = None) -> dict[int, list[dict[str, Any]]]:
    """Determine which players are available in each projected year.

    ``ctx`` is the league ``EvaluationContext`` ($/WAR, minimum salary). ``arb_salary_fn(player_id, arbitration year,
    current salary)`` projects an arbitration salary for the non-tender gate (the caller supplies
    ``evaluation.service.projected_arb_salary``); without it a one-year player is never non-tendered.
    Each player dict must include:
        player_id, name, age, level,
        contract: {years, current_year, salaries: [sal0..sal14],
                   team_option, player_option},
        control: {ctrl_years, pre_arb_left} or None (for FA/unknown),
        war_proj (full-season WAR at current age),
        war_by_offset (optional {year offset: WAR} from the stored value path; used for option decisions;
                       a missing offset takes the nearest one, else war_proj),
        ovr, pot, bucket

    Returns dict of {year_offset: [player_dict, ...]} with players available
    that year. Players gain 'salary' and 'ctrl_type' fields.
    """
    dpw = ctx.dollars_per_war
    min_sal = ctx.league_minimum
    import math

    result: dict[int, list[dict[str, Any]]] = {off: [] for off in year_offsets}

    for p in players:
        c = p.get("contract")
        ctrl = p.get("control")
        age = p["age"]
        level = p.get("level", "MLB")

        # Prospects without contracts are always available
        if not c or level != "MLB":
            for off in year_offsets:
                result[off].append(p)
            continue

        yrs_total = c["years"]
        cur_yr = c["current_year"] or 0
        yrs_left = yrs_total - cur_yr  # years remaining including current
        has_to = c.get("team_option", False)
        has_po = c.get("player_option", False)

        for off in year_offsets:
            if off == 0:
                # Current year — everyone on the roster is available
                result[off].append(p)
                continue

            # Multi-year contract: check if it extends to this year
            if yrs_total > 1:
                last_yr_off = yrs_left - 1  # offset of the final contract year

                if off < yrs_left:
                    # Check if this is the option year (last year of contract)
                    if off == last_yr_off and has_to:
                        # Team option — exercise if surplus > 0
                        future_war = _war_at(p, off)
                        opt_idx = cur_yr + off
                        opt_sal = c["salaries"][opt_idx] if opt_idx < 15 else 0
                        if future_war * dpw > (opt_sal or 0):
                            result[off].append(p)
                        # else: option declined, player departs
                    elif off == last_yr_off and has_po:
                        # Player option on last year — assume exercised
                        result[off].append(p)
                    else:
                        # Guaranteed year
                        result[off].append(p)
                # else: contract expired, player is a free agent
                continue

            # 1-year contract: use estimated control
            if ctrl and ctrl.get("ctrl_years", 0) > off:
                # Check non-tender gate for arb-eligible years
                pre_arb = ctrl.get("pre_arb_left", 0)
                if off >= pre_arb and arb_salary_fn is not None:
                    arb_yr = off - pre_arb + 1  # 1-indexed
                    base_sal = c["salaries"][0] if c["salaries"] else min_sal
                    arb_sal = arb_salary_fn(p["player_id"], arb_yr, base_sal)
                    future_war = _war_at(p, off)
                    if arb_sal > max(future_war * dpw, min_sal):
                        continue  # non-tendered
                result[off].append(p)
            elif ctrl is None:
                # Unknown control (likely 1yr FA deal) — gone after this year
                pass
            # else: control exhausted

    return result
