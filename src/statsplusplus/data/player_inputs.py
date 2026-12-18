"""One loader of per-player model inputs (Phase R, step R2).

``PLAYER_INPUTS_SQL`` is the single ratings query; ``build_player_inputs`` turns a
row into a typed ``PlayerInputs`` (role / position class, bucket, level key, norm
age, floor and ceiling scores); ``load_player_inputs`` runs both. The batch
(``fv_calc``), the player page, the draft board and ``get_player_card`` all build
their inputs here instead of by hand.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Mapping, Optional

from statsplusplus.evaluation.composite import compute_combined_value
from statsplusplus.models.player_inputs import ContractTerms, PlayerInputs
from statsplusplus.utils.positions import LEVEL_NORM_AGE, assign_bucket

LEVEL_INT_KEY = {0: "draft", 2: "aaa", 3: "aa", 4: "a", 5: "a-short", 6: "usl", 8: "intl", 10: "draft", 11: "draft"}
LEVEL_INT_LABEL = {0: "Draft", 1: "MLB", 2: "AAA", 3: "AA", 4: "A", 5: "A-Short", 6: "Rookie", 8: "International", 10: "College", 11: "HS"}


def is_draft_amateur(p: Mapping[str, Any]) -> bool:
    """True if this player is a draft-eligible amateur rather than an
    open-market free agent.

    In the pre-draft window OOTP presents the amateur draft pool with the exact
    same unsigned flags as a free agent (``free_agent=1``, ``team_id=0``,
    ``level=0``), so those alone cannot tell them apart. Two signals do, and
    both must hold:

      - ``draft_eligible = 1`` — the game flags the player as draft-eligible; and
      - ``pro_service_years`` is a real value (not blank/NULL) — the game is
        tracking his professional service, i.e. he is a current amateur. A
        retired/old free agent that still carries ``draft_eligible`` in a
        post-draft league has BLANK service and is correctly excluded.

    Validated across eMLB + PPL (pre-draft) and vMLB (post-draft): recalls the
    full draft-eligible class in the pre-draft leagues and admits none of the
    post-draft veteran-FA cohort.
    """
    if not p.get("draft_eligible"):
        return False
    psy = p.get("pro_service_years")
    return psy is not None and not (isinstance(psy, str) and psy.strip() == "")


PLAYER_INPUTS_SQL = """
    SELECT r.player_id AS ID,
           p.name AS Name, p.age AS Age, p.team_id, p.parent_team_id, p.organization_id, p.level, p.pos, p.role,
           p.free_agent AS free_agent,
           p.draft_eligible AS draft_eligible,
           p.pro_service_years AS pro_service_years,
           r.ovr AS Ovr, r.pot AS Pot,
           r.composite_score, r.ceiling_score, r.secondary_composite, r.tool_only_score AS ToolOnly,
           r.cntct AS Cntct, r.gap AS Gap, r.pow AS Pow, r.eye AS Eye, r.ks AS Ks,
           r.speed AS Speed, r.steal AS Steal,
           r.stf AS Stf, r.mov AS Mov, r.ctrl AS Ctrl, r.ctrl_r AS Ctrl_R, r.ctrl_l AS Ctrl_L,
           r.fst AS Fst, r.snk AS Snk, r.crv AS Crv, r.sld AS Sld, r.chg AS Chg,
           r.splt AS Splt, r.cutt AS Cutt, r.cir_chg AS CirChg, r.scr AS Scr,
           r.frk AS Frk, r.kncrv AS Kncrv, r.knbl AS Knbl, r.stm AS Stm, r.vel AS Vel,
           r.hra AS Hra, r.pot_hra AS PotHra, r.pbabip AS Pbabip, r.pot_pbabip AS PotPbabip,
           r.pot_stf AS PotStf, r.pot_mov AS PotMov, r.pot_ctrl AS PotCtrl,
           r.pot_fst AS PotFst, r.pot_snk AS PotSnk, r.pot_crv AS PotCrv,
           r.pot_sld AS PotSld, r.pot_chg AS PotChg, r.pot_splt AS PotSplt,
           r.pot_cutt AS PotCutt, r.pot_cir_chg AS PotCirChg, r.pot_scr AS PotScr,
           r.pot_frk AS PotFrk, r.pot_kncrv AS PotKncrv, r.pot_knbl AS PotKnbl,
           r.pot_cntct AS PotCntct, r.pot_gap AS PotGap, r.pot_pow AS PotPow,
           r.pot_eye AS PotEye, r.pot_ks AS PotKs,
           r.c AS C, r.ss AS SS, r.second_b AS "2B", r.third_b AS "3B",
           r.first_b AS "1B", r.lf AS LF, r.cf AS CF, r.rf AS RF,
           r.pot_c AS PotC, r.pot_ss AS PotSS, r.pot_second_b AS Pot2B,
           r.pot_third_b AS Pot3B, r.pot_first_b AS Pot1B,
           r.pot_lf AS PotLF, r.pot_cf AS PotCF, r.pot_rf AS PotRF,
           r.ofa AS OFA, r.ifa AS IFA, r.c_arm AS CArm, r.c_blk AS CBlk, r.c_frm AS CFrm,
           r.ifr AS IFR, r.ofr AS OFR, r.ife AS IFE, r.ofe AS OFE, r.tdp AS TDP,
           r.height AS Height,
           r.cntct_l AS Cntct_L, r.cntct_r AS Cntct_R,
           r.stf_l AS Stf_L, r.stf_r AS Stf_R,
           r.int_ AS Int, r.wrk_ethic AS WrkEthic, r.greed AS Greed,
           r.loy AS Loy, r.lead AS Lead, r.acc AS Acc,
           r.league_id AS LeagueId,
           r.offensive_grade, r.baserunning_value, r.defensive_value,
           r.durability_score, r.offensive_ceiling, r.true_ceiling
    FROM ratings r
    JOIN players p ON r.player_id = p.player_id
    WHERE r.snapshot_date = (
        SELECT MAX(r2.snapshot_date) FROM ratings r2 WHERE r2.player_id = r.player_id
    )
"""


_PITCHER_ROLES = ("starter", "reliever", "closer")


def load_pitcher_usage(conn: sqlite3.Connection, player_ids: Optional[Iterable[int]] = None) -> dict[int, str]:
    """Usage role (``pitcher_role.usage_role``) of every pitcher with enough MLB innings in the current or prior season.

    The current season is the latest MLB season with pitching stats; the current season decides when it reaches the
    innings minimum, else the prior one. Pitchers without either are absent.
    """
    from statsplusplus.evaluation.pitcher_role import usage_role
    try:
        latest = conn.execute("SELECT MAX(year) FROM mlb_pitching_stats WHERE split_id=1").fetchone()[0]
    except sqlite3.OperationalError:
        return {}
    if latest is None:
        return {}
    sql = ("SELECT player_id, year, SUM(g), SUM(gs), SUM(ip) FROM mlb_pitching_stats "
           "WHERE split_id=1 AND year IN (?, ?) {where} GROUP BY player_id, year")
    rows: list[Any] = []
    if player_ids is None:
        rows = conn.execute(sql.format(where=""), (latest, latest - 1)).fetchall()
    else:
        ids = list(player_ids)
        for k in range(0, len(ids), 500):
            chunk = ids[k:k + 500]
            rows += conn.execute(sql.format(where=f"AND player_id IN ({','.join('?' * len(chunk))})"),
                                 (latest, latest - 1, *chunk)).fetchall()
    by: dict[int, dict[int, Optional[str]]] = {}
    for pid, year, g, gs, ip in rows:
        by.setdefault(pid, {})[year] = usage_role(float(g or 0), float(gs or 0), float(ip or 0.0))
    out: dict[int, str] = {}
    for pid, seasons in by.items():
        role = seasons.get(latest) or seasons.get(latest - 1)
        if role:
            out[pid] = role
    return out


def classify_player(row: Mapping[str, Any], role_map: Mapping[str, str]) -> tuple[str, str, bool]:
    """``(role, pos, is_pitcher)`` for a row with ``role`` and ``pos`` columns."""
    role = role_map.get(str(row.get("role") or 0), "position_player")
    pos = str(row.get("pos") or "")
    return role, pos, (pos == "P" or role in _PITCHER_ROLES)


def level_key_for(level: Any) -> Optional[str]:
    """LEVEL_NORM_AGE key for ``players.level``: MLB (1) grades at the AAA norm."""
    try:
        lv = int(level or 0)
    except (TypeError, ValueError):
        return None
    return "aaa" if lv == 1 else LEVEL_INT_KEY.get(lv)


def build_player_inputs(
    row: Mapping[str, Any],
    role_map: Mapping[str, str],
    *,
    use_custom_scores: bool = True,
    usage: Optional[Mapping[int, str]] = None,
    ratings_scale: Optional[str] = None,
) -> Optional[PlayerInputs]:
    """Typed inputs from one ``PLAYER_INPUTS_SQL`` row, or None for a malformed rating.

    ``use_custom_scores`` is the league setting: True reads the app's composite / ceiling
    (primary and secondary combined, component extras); False reads the raw OOTP Ovr / Pot.
    ``usage`` is ``load_pitcher_usage``; a pitcher's bucket is ``pitcher_role`` (usage, else the game label, else the
    listed position). ``ratings_scale`` is accepted for the callers' convenience and not used by the role.
    """
    r = dict(row)
    extras: dict[str, Any] = {}
    if use_custom_scores:
        if r.get("secondary_composite") is not None:
            ovr: Any = compute_combined_value(r.get("composite_score") or r.get("Ovr") or 0,
                                              r.get("secondary_composite") or 0)
        else:
            ovr = r.get("composite_score") or r.get("Ovr") or 0
        pot: Any = r.get("true_ceiling") or r.get("ceiling_score") or r.get("Pot") or 0
        for src, key in (("defensive_value", "_defensive_value"), ("offensive_grade", "_offensive_grade"),
                         ("offensive_ceiling", "_offensive_ceiling")):
            if r.get(src) is not None:
                extras[key] = r[src]
    else:
        ovr = r.get("Ovr") or 0
        pot = r.get("Pot") or 0
    extras["_mlb_median"] = 50
    if not isinstance(ovr, (int, float)):
        try:
            ovr = int(ovr)
        except (ValueError, TypeError):
            return None
    role, pos, is_pitcher = classify_player(r, role_map)
    level_key = level_key_for(r.get("level"))
    usage_role = (usage or {}).get(r["ID"]) if is_pitcher else None
    role_source: Optional[str] = None
    if is_pitcher:
        from statsplusplus.evaluation.pitcher_role import pitcher_role_source
        bucket, role_source = pitcher_role_source(role, usage_role, r.get("pos"), r.get("role"))
    else:
        bucket = assign_bucket(dict(r, _role=role, Pos=pos, _is_pitcher=is_pitcher))
    return PlayerInputs(
        player_id=r["ID"], age=r["Age"], level=r.get("level"),  # type: ignore[arg-type]
        role=role, pos=pos, is_pitcher=is_pitcher, bucket=bucket, usage_role=usage_role, role_source=role_source,
        stamina=r.get("Stm"), pbabip=r.get("Pbabip"), hra=r.get("Hra"), pot_hra=r.get("PotHra"),
        level_key=level_key, norm_age=LEVEL_NORM_AGE.get(level_key) if level_key else None,
        composite=(r.get("composite_score") or r.get("Ovr") or 0) if use_custom_scores else (r.get("Ovr") or 0),
        ceiling=(r.get("true_ceiling") or r.get("ceiling_score") or r.get("Pot") or 0) if use_custom_scores
        else (r.get("Pot") or 0),
        fv_floor=ovr, fv_ceiling=pot, row=r, extras=extras,
    )


def load_player_inputs(
    conn: sqlite3.Connection,
    role_map: Mapping[str, str],
    player_ids: Optional[Iterable[int]] = None,
    *,
    use_custom_scores: bool = True,
    extra_select: str = "",
    where: str = "",
    suffix: str = "",
    with_history: bool = False,
    ratings_scale: Optional[str] = None,
) -> list[PlayerInputs]:
    """Inputs for every rated player (or just ``player_ids``).

    ``extra_select`` adds columns after ``LeagueId`` (the draft board adds bats / throws).
    ``where`` is an extra SQL condition (ANDed) and ``suffix`` an ORDER BY / LIMIT tail;
    both are built by the caller from constants, never from user input.
    ``with_history`` fills the MLB career totals (AB, PA, IP) and the contract.
    ``ratings_scale`` is passed through to ``build_player_inputs`` (no effect on the role since the step 4 review).
    """
    sql = PLAYER_INPUTS_SQL
    if extra_select:
        sql = sql.replace("r.league_id AS LeagueId", "r.league_id AS LeagueId, " + extra_select)
    params: tuple[Any, ...] = ()
    if player_ids is not None:
        ids = tuple(player_ids)
        if not ids:
            return []
        sql += f" AND r.player_id IN ({','.join('?' * len(ids))})"
        params = ids
    if where:
        sql += f" AND ({where})"
    if suffix:
        sql += " " + suffix
    out = []
    usage = load_pitcher_usage(conn, None if player_ids is None else params)
    for row in conn.execute(sql, params).fetchall():
        pi = build_player_inputs(row, role_map, use_custom_scores=use_custom_scores, usage=usage,
                                 ratings_scale=ratings_scale)
        if pi is not None:
            out.append(pi)
    if with_history:
        _fill_history(conn, out, None if player_ids is None else [i.player_id for i in out])
    return out


def _fill_history(conn: sqlite3.Connection, inputs: list[PlayerInputs], only: Optional[list[int]]) -> None:
    """Career MLB AB / PA / IP and the contract onto each input (SQL as the batch always ran it)."""
    def keyed(sql: str, ids_col: str) -> list[Any]:
        if only is None:
            return conn.execute(sql.format(where="", group="GROUP BY player_id")).fetchall()
        rows: list[Any] = []
        for k in range(0, len(only), 500):
            chunk = only[k:k + 500]
            rows += conn.execute(
                sql.format(where=f"AND player_id IN ({','.join('?' * len(chunk))})", group="GROUP BY player_id"),
                chunk).fetchall()
        return rows

    bat = {r[0]: (r[1], r[2]) for r in keyed(
        "SELECT player_id, SUM(ab), SUM(ab + COALESCE(bb,0) + COALESCE(hbp,0) + COALESCE(sf,0)) "
        "FROM mlb_batting_stats WHERE split_id=1 {where} {group}", "player_id")}
    pit = {r[0]: r[1] for r in keyed(
        "SELECT player_id, SUM(ip) FROM mlb_pitching_stats WHERE split_id=1 {where} {group}", "player_id")}
    contracts: dict[int, ContractTerms] = {}
    if only is None:
        crows = conn.execute("SELECT * FROM contracts").fetchall()
    else:
        crows = []
        for k in range(0, len(only), 500):
            chunk = only[k:k + 500]
            crows += conn.execute(
                f"SELECT * FROM contracts WHERE player_id IN ({','.join('?' * len(chunk))})", chunk).fetchall()
    for c in crows:
        keys = c.keys()
        contracts[c["player_id"]] = ContractTerms(
            years=c["years"] or 0, current_year=c["current_year"] or 0,
            salaries=tuple(c[f"salary_{i}"] if f"salary_{i}" in keys else None for i in range(15)),
            **{f"{s}_{k}_option": bool(c[f"{s}_{k}_option"]) if f"{s}_{k}_option" in keys else False
               for s in ("last_year", "next_last_year") for k in ("team", "player", "vesting")},
            last_year_option_buyout=int(c["last_year_option_buyout"] or 0) if "last_year_option_buyout" in keys else 0,
            next_last_year_option_buyout=(int(c["next_last_year_option_buyout"] or 0)
                                          if "next_last_year_option_buyout" in keys else 0))

    # Merge pending contract_extensions onto ContractTerms (#15) so years of
    # control, salary schedule, option flags, and surplus reflect signed extensions.
    try:
        if only is None:
            erows = conn.execute("SELECT * FROM contract_extensions").fetchall()
        else:
            erows = []
            for k in range(0, len(only), 500):
                chunk = only[k:k + 500]
                erows += conn.execute(
                    f"SELECT * FROM contract_extensions WHERE player_id IN ({','.join('?' * len(chunk))})",
                    chunk,
                ).fetchall()
    except sqlite3.OperationalError:
        erows = []
    for ext in erows:
        ext_years = int(ext["years"] or 0)
        if ext_years <= 0:
            continue
        ekeys = ext.keys()
        n_ext = min(ext_years, 15)
        ext_sals = tuple(ext[f"salary_{i}"] if f"salary_{i}" in ekeys else None for i in range(n_ext))
        ext_last_team = bool(ext["last_year_team_option"]) if "last_year_team_option" in ekeys else False
        ext_last_player = bool(ext["last_year_player_option"]) if "last_year_player_option" in ekeys else False
        ext_last_vest = bool(ext["last_year_vesting_option"]) if "last_year_vesting_option" in ekeys else False
        ext_last_bo = int(ext["last_year_option_buyout"] or 0) if "last_year_option_buyout" in ekeys else 0
        ext_next_team = bool(ext["next_last_year_team_option"]) if "next_last_year_team_option" in ekeys else False
        ext_next_player = bool(ext["next_last_year_player_option"]) if "next_last_year_player_option" in ekeys else False
        ext_next_vest = bool(ext["next_last_year_vesting_option"]) if "next_last_year_vesting_option" in ekeys else False
        ext_next_bo = int(ext["next_last_year_option_buyout"] or 0) if "next_last_year_option_buyout" in ekeys else 0

        pid = ext["player_id"]
        cur = contracts.get(pid)
        if cur is not None and cur.years > 0:
            base_sals = tuple(cur.salaries[:cur.years])
            combined_sals = base_sals + ext_sals
            # Penultimate option slot: if extension is 1 year, it falls on the
            # prior contract's final year; otherwise it comes from the extension.
            if n_ext == 1:
                next_team, next_player, next_vest, next_bo = (
                    cur.last_year_team_option,
                    cur.last_year_player_option,
                    cur.last_year_vesting_option,
                    cur.last_year_option_buyout,
                )
            else:
                next_team, next_player, next_vest, next_bo = (
                    ext_next_team, ext_next_player, ext_next_vest, ext_next_bo
                )
            contracts[pid] = ContractTerms(
                years=len(combined_sals),
                current_year=cur.current_year,
                salaries=combined_sals,
                last_year_team_option=ext_last_team,
                last_year_player_option=ext_last_player,
                last_year_vesting_option=ext_last_vest,
                last_year_option_buyout=ext_last_bo,
                next_last_year_team_option=next_team,
                next_last_year_player_option=next_player,
                next_last_year_vesting_option=next_vest,
                next_last_year_option_buyout=next_bo,
            )
        else:
            contracts[pid] = ContractTerms(
                years=len(ext_sals),
                current_year=int(ext["current_year"] or 0) if "current_year" in ekeys else 0,
                salaries=ext_sals,
                last_year_team_option=ext_last_team,
                last_year_player_option=ext_last_player,
                last_year_vesting_option=ext_last_vest,
                last_year_option_buyout=ext_last_bo,
                next_last_year_team_option=ext_next_team,
                next_last_year_player_option=ext_next_player,
                next_last_year_vesting_option=ext_next_vest,
                next_last_year_option_buyout=ext_next_bo,
            )

    for i in inputs:
        ab, pa = bat.get(i.player_id, (0, 0))
        i.career_ab, i.career_pa = int(ab or 0), int(pa or 0)
        i.career_ip = float(pit.get(i.player_id) or 0.0)
        i.contract = contracts.get(i.player_id)
