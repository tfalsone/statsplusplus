"""One loader of per-player model inputs (Phase R, step R2).

``PLAYER_INPUTS_SQL`` is the single ratings query; ``build_player_inputs`` turns a
row into a typed ``PlayerInputs`` (role / position class, bucket, level key, norm
age, floor and ceiling scores); ``load_player_inputs`` runs both. The batch
(``fv_calc``), the player page, the draft board and ``get_player_card`` all build
their inputs here instead of by hand.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Literal, Mapping, Optional

from statsplusplus.evaluation.composite import compute_combined_value
from statsplusplus.models.player_inputs import ContractTerms, PlayerInputs
from statsplusplus.utils.positions import LEVEL_NORM_AGE, assign_bucket

# "batch": the FV batch's scores (primary/secondary combined, component extras);
# "composite": composite / ceiling only; "legacy": the raw OOTP Ovr / Pot columns.
Scores = Literal["batch", "composite", "legacy"]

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
    scores: Scores = "batch",
) -> Optional[PlayerInputs]:
    """Typed inputs from one ``PLAYER_INPUTS_SQL`` row, or None for a malformed rating."""
    r = dict(row)
    extras: dict[str, Any] = {}
    if scores == "batch":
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
    elif scores == "composite":
        ovr = r.get("composite_score") or r.get("Ovr") or 0
        pot = r.get("true_ceiling") or r.get("ceiling_score") or r.get("Pot") or 0
    else:
        ovr = r.get("Ovr") or 0
        pot = r.get("Pot") or 0
    if scores != "composite":
        extras["_mlb_median"] = 50
    if not isinstance(ovr, (int, float)):
        try:
            ovr = int(ovr)
        except (ValueError, TypeError):
            return None
    role, pos, is_pitcher = classify_player(r, role_map)
    probe = dict(r, _role=role, Pos=pos, _is_pitcher=is_pitcher)
    level_key = level_key_for(r.get("level"))
    return PlayerInputs(
        player_id=r["ID"], age=r["Age"], level=r.get("level"),  # type: ignore[arg-type]
        role=role, pos=pos, is_pitcher=is_pitcher, bucket=assign_bucket(probe),
        level_key=level_key, norm_age=LEVEL_NORM_AGE.get(level_key) if level_key else None,
        composite=(r.get("Ovr") or 0) if scores == "legacy" else (r.get("composite_score") or r.get("Ovr") or 0),
        ceiling=(r.get("Pot") or 0) if scores == "legacy"
        else (r.get("true_ceiling") or r.get("ceiling_score") or r.get("Pot") or 0),
        fv_floor=ovr, fv_ceiling=pot, row=r, extras=extras,
    )


def load_player_inputs(
    conn: sqlite3.Connection,
    role_map: Mapping[str, str],
    player_ids: Optional[Iterable[int]] = None,
    *,
    scores: Scores = "batch",
    extra_select: str = "",
    where: str = "",
    suffix: str = "",
    with_history: bool = False,
) -> list[PlayerInputs]:
    """Inputs for every rated player (or just ``player_ids``).

    ``extra_select`` adds columns after ``LeagueId`` (the draft board adds bats / throws).
    ``where`` is an extra SQL condition (ANDed) and ``suffix`` an ORDER BY / LIMIT tail;
    both are built by the caller from constants, never from user input.
    ``with_history`` fills the MLB career totals (AB, PA, IP) and the contract.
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
    for row in conn.execute(sql, params).fetchall():
        pi = build_player_inputs(row, role_map, scores=scores)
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
            salaries=tuple(c[f"salary_{i}"] if f"salary_{i}" in keys else None for i in range(15)))
    for i in inputs:
        ab, pa = bat.get(i.player_id, (0, 0))
        i.career_ab, i.career_pa = int(ab or 0), int(pa or 0)
        i.career_ip = float(pit.get(i.player_id) or 0.0)
        i.contract = contracts.get(i.player_id)
