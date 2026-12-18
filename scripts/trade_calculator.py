"""
trade_calculator.py — Trade surplus balance calculator.

Usage (simple):
  python3 scripts/trade_calculator.py --offer 62201,201 --receive 59877
  python3 scripts/trade_calculator.py --offer "Jeff Hudson" --receive "Greg Brewer"

Usage (full JSON, for salary retention or manual prospect overrides):
  python3 scripts/trade_calculator.py --trade '<json>'

Trade JSON format:
  {
    "my_team_send": [
      {"player_id": 62201, "retention": 0.15},
      {"player_id": 201, "is_prospect": true, "fv": 50, "age": 23, "level": "AAA", "bucket": "2B"}
    ],
    "my_team_receive": [
      {"player_id": 59877}
    ]
  }

  Legacy keys "angels_send"/"angels_receive" are also accepted.
"""

import argparse, json, os, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from statsplusplus.config.league_context import get_league_dir, get_active_league_slug
from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.data.db import get_connection
from statsplusplus.presentation import grade5, war_divergence_flags

league_dir = get_league_dir(get_active_league_slug())
_cfg = LeagueConfig(base_dir=league_dir)
_ctx = load_evaluation_context(league_dir)
_weights = _ctx.weights
_dpw = _ctx.dollars_per_war
_min_sal = _ctx.league_minimum

def _get_conn():
    return get_connection(league_dir)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------------------
# Name / ID resolution
# ---------------------------------------------------------------------------

def resolve_player(token):
    """Accept player_id (int or str) or player name. Returns {"player_id": int}."""
    token = str(token).strip()
    if token.isdigit():
        return {"player_id": int(token)}
    # Name lookup
    conn = _get_conn()
    rows = conn.execute(
        "SELECT player_id, name FROM players WHERE name LIKE ? ORDER BY level LIMIT 5",
        (f"%{token}%",)
    ).fetchall()
    conn.close()
    if not rows:
        raise ValueError(f"Player not found: '{token}'")
    if len(rows) > 1:
        matches = ", ".join(f"{r['name']} (id:{r['player_id']})" for r in rows)
        raise ValueError(f"Ambiguous name '{token}': {matches}")
    return {"player_id": rows[0]["player_id"]}


def parse_player_list(arg):
    """Parse comma-separated player IDs or names into spec list."""
    specs = []
    for token in arg.split(","):
        token = token.strip()
        if not token:
            continue
        specs.append(resolve_player(token))
    return specs

def value_player(spec):
    """
    Given a trade spec entry, return a valuation dict.

    No overrides: the stored evaluation (``data.evaluation_store``), with salary
    retention added as retained salary over the remaining years. Overrides (fv, age,
    level, bucket): ``evaluate(..., Overrides)`` — the same model as the batch, with
    the what-if applied (hitter prospects re-price their outcome distribution; an FV
    override prices that one FV).
    """
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.evaluation.service import Overrides, evaluate, scenario_surplus

    pid = spec["player_id"]
    retention = spec.get("retention", 0.0)
    SENSITIVITY = {"pessimistic": 0.85, "base": 1.00, "optimistic": 1.15}

    conn = _get_conn()

    # Get player info
    player = conn.execute(
        "SELECT name, age, level FROM players WHERE player_id=?", (pid,)
    ).fetchone()
    if not player:
        conn.close()
        return {"type": "unknown", "player_id": pid, "error": f"Player {pid} not found"}
    name = player["name"]
    age = spec.get("age") or player["age"]

    # Get ratings
    rr = conn.execute(
        "SELECT ovr, composite_score FROM ratings WHERE player_id=? ORDER BY snapshot_date DESC LIMIT 1",
        (pid,)
    ).fetchone()
    if not rr:
        conn.close()
        return {"type": "unknown", "player_id": pid, "error": f"No ratings for {name}"}
    composite = rr["composite_score"] or rr["ovr"] or 0

    pe = store.get_evaluation(conn, pid)
    has_overrides = any(spec.get(k) for k in ("fv", "level", "bucket", "age"))

    if pe and not has_overrides:
        # Fast path: the stored evaluation
        fv_int = pe.fv
        base_surplus = pe.surplus

        # Apply retention (reduces salary cost — increases surplus)
        if retention > 0 and pe.stat_confidence and pe.stat_confidence >= 0.5:
            # Retention adds value proportional to remaining salary cost
            # Rough: retention_pct × annual_salary × years_remaining
            c = conn.execute("SELECT salary_0, years, current_year FROM contracts WHERE player_id=?", (pid,)).fetchone()
            if c and c["salary_0"]:
                remaining_yrs = max(1, (c["years"] or 1) - (c["current_year"] or 0))
                retention_value = int(retention * c["salary_0"] * remaining_yrs)
                base_surplus += retention_value

        total_surplus = {s: scenario_surplus(base_surplus, mult) for s, mult in SENSITIVITY.items()}
        conn.close()

        val_type = "contract" if (pe.stat_confidence or 0) >= 0.75 else "prospect"
        return {"type": val_type, "data": {
            "player_id": pid, "name": name, "bucket": pe.bucket,
            "age": age, "ovr": composite,
            "fv": fv_int, "fv_display": pe.fv_str or str(fv_int),
            # fv_if_works = Upside (the P90 grade of the outcome distribution, never below FV); the stored risk
            # label is no longer sent (Phase 5).
            "level": pe.level,
            "fv_if_works": pe.fv_if_works, "bust_pct": pe.bust_pct,
            "years_left": pe.years_control or 1,
            "total_surplus": total_surplus,
            "retention_pct": retention,
            "flags": war_divergence_flags(pe.tool_war, pe.stat_war),
        }}

    # What-if: the batch model with the overrides applied. A missing bucket comes from the
    # player's own evaluation (stored row or the inputs loader), as in the batch.
    ev = evaluate(conn, [pid], _ctx, Overrides(
        age=spec.get("age") or None, level=spec.get("level") or None, bucket=spec.get("bucket") or None,
        fv_continuous=float(spec["fv"]) if spec.get("fv") else None,
        salary_retention=retention or 0.0)).get(pid)
    conn.close()
    if ev is None:
        return {"type": "unknown", "player_id": pid, "error": f"{name} cannot be valued (no evaluation inputs)"}

    total_surplus = {s: scenario_surplus(ev.surplus, mult) for s, mult in SENSITIVITY.items()}
    fv_int = int(spec["fv"]) if spec.get("fv") else ev.fv
    val_type = "contract" if ev.stat_confidence >= 0.75 else "prospect"
    return {"type": val_type, "data": {
        "player_id": pid, "name": name, "bucket": ev.bucket,
        "age": age, "ovr": composite,
        "fv": fv_int, "fv_display": str(fv_int) if fv_int is not None else "—",
        "level": ev.level,
        "years_left": ev.years_control,
        "total_surplus": total_surplus,
        "retention_pct": retention,
        "flags": war_divergence_flags(ev.tool_war, ev.stat_war),
    }}

# ---------------------------------------------------------------------------
# Trade balance
# ---------------------------------------------------------------------------

def evaluate_trade(trade_spec):
    # Support both new keys and legacy "angels_send"/"angels_receive"
    my_send    = trade_spec.get("my_team_send") or trade_spec.get("angels_send", [])
    my_receive = trade_spec.get("my_team_receive") or trade_spec.get("angels_receive", [])

    # Resolve names to player_ids if needed (--trade JSON format may use {"name": "..."})
    def _resolve(specs):
        resolved = []
        for s in specs:
            if "player_id" not in s and "name" in s:
                s = {**s, **resolve_player(s["name"])}
            resolved.append(s)
        return resolved

    my_send = _resolve(my_send)
    my_receive = _resolve(my_receive)

    send_valuations    = [value_player(s) for s in my_send]
    receive_valuations = [value_player(s) for s in my_receive]

    def net_surplus(valuations):
        total = {"pessimistic": 0, "base": 0, "optimistic": 0}
        for v in valuations:
            if v["type"] in ("contract", "prospect"):
                t = v["data"]["total_surplus"]
                for s in total:
                    total[s] += t.get(s, t.get("base", 0))
        return total

    my_receive_surplus = net_surplus(receive_valuations)
    my_send_surplus    = net_surplus(send_valuations)

    my_net    = {s: my_receive_surplus[s] - my_send_surplus[s] for s in ("pessimistic", "base", "optimistic")}
    other_net = {s: -my_net[s] for s in my_net}

    return {
        "my_team_send":    send_valuations,
        "my_team_receive": receive_valuations,
        "my_net":          my_net,
        "other_team_net":  other_net,
    }

# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------

def fmt_millions(n):
    return f"${n/1_000_000:.1f}M" if abs(n) >= 1_000_000 else f"${n:,}"

def player_summary_line(v):
    if v["type"] == "contract":
        d = v["data"]
        t = d["total_surplus"]
        flags = f"  [{', '.join(d['flags'])}]" if d["flags"] else ""
        ret   = f"  (Angels retain {d['retention_pct']*100:.0f}%)" if d["retention_pct"] else ""
        surplus_str = f"base {fmt_millions(t['base'])} | pessimistic {fmt_millions(t['pessimistic'])} | optimistic {fmt_millions(t['optimistic'])}"
        return f"  {d['name']:25s} | {d['bucket']:4s} | Age {d['age']} | {d['years_left']} yrs left{ret}{flags}\n    Surplus: {surplus_str}"
    elif v["type"] == "prospect":
        d = v["data"]
        t = d["total_surplus"]
        fv_str = d.get("fv_display", d["fv"])
        surplus_str = f"base {fmt_millions(t['base'])} | pessimistic {fmt_millions(t['pessimistic'])} | optimistic {fmt_millions(t['optimistic'])}"
        dist = (f" (Upside {grade5(d['fv_if_works'])}, {d['bust_pct']:.0f}% bust)"
                if d.get("bust_pct") is not None and d.get("fv_if_works") is not None else "")
        return f"  {d['name']:25s} | {d['bucket']:4s} | FV {fv_str}{dist} | {d['level']} | Age {d['age']}\n    Surplus: {surplus_str}"
    else:
        return f"  [ERROR] Player {v['player_id']}: {v.get('error', 'unknown error')}"

def verdict(my_net, my_team):
    b = my_net["base"]
    p = my_net["pessimistic"]
    o = my_net["optimistic"]
    if b > 0 and p > 0:
        return f"{my_team} win in all scenarios (base: {fmt_millions(b)})"
    elif b > 0 and p < 0:
        return f"{my_team} win in base/optimistic, lose in pessimistic (base: {fmt_millions(b)})"
    elif b < 0 and o > 0:
        return f"{my_team} lose in base/pessimistic, win only in optimistic (base: {fmt_millions(b)})"
    else:
        return f"{my_team} lose in all scenarios (base: {fmt_millions(b)})"

def print_trade(result):
    my_team = _cfg.team_names_map.get(_cfg.my_team_id, "My Team")
    print("\n" + "="*60)
    print("TRADE SUMMARY")
    print("="*60)

    print(f"\n{my_team.upper()} SEND:")
    for v in result["my_team_send"]:
        print(player_summary_line(v))

    print(f"\n{my_team.upper()} RECEIVE:")
    for v in result["my_team_receive"]:
        print(player_summary_line(v))

    mn = result["my_net"]
    on = result["other_team_net"]
    print(f"\n{my_team.upper()} NET:  pessimistic {fmt_millions(mn['pessimistic'])} | base {fmt_millions(mn['base'])} | optimistic {fmt_millions(mn['optimistic'])}")
    print(f"OTHER TEAM NET:  pessimistic {fmt_millions(on['pessimistic'])} | base {fmt_millions(on['base'])} | optimistic {fmt_millions(on['optimistic'])}")

    print(f"\nVERDICT: {verdict(mn, my_team)}")
    print("="*60)

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Trade surplus balance calculator")
    parser.add_argument("--offer", default=None,
                        help="Players my team sends: comma-separated IDs or names. "
                             "E.g. --offer 'Jeff Hudson,Pat Showalter'")
    parser.add_argument("--receive", default=None,
                        help="Players my team receives: comma-separated IDs or names.")
    parser.add_argument("--trade", default=None,
                        help="Full JSON trade spec (for salary retention or prospect overrides).")
    args = parser.parse_args()

    if args.trade:
        try:
            trade_spec = json.loads(args.trade)
        except json.JSONDecodeError as e:
            print(f"Invalid trade JSON: {e}"); sys.exit(1)
    elif args.offer or args.receive:
        try:
            trade_spec = {
                "my_team_send":    parse_player_list(args.offer or ""),
                "my_team_receive": parse_player_list(args.receive or ""),
            }
        except ValueError as e:
            print(f"Error: {e}"); sys.exit(1)
    else:
        parser.print_help(); sys.exit(1)

    result = evaluate_trade(trade_spec)
    print_trade(result)

if __name__ == "__main__":
    main()
