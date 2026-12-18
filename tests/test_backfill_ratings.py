"""Unit tests for historical /ratings?date= support and spp-backfill-ratings CLI (#54)."""

from __future__ import annotations

import json
import logging

import pytest

from statsplusplus.client import statsplus as client
from statsplusplus.data import backfill_ratings as bf
from statsplusplus.data import db, refresh


# ---------------------------------------------------------------------------
# Client: date= validation, osa=1, transient retries, get_ratings, AsOf header
# ---------------------------------------------------------------------------


def test_start_ratings_export_validates_date_and_encodes_params(monkeypatch):
    urls: list[str] = []

    def _fake_fetch(url: str, _retries: int = 0) -> str:
        urls.append(url)
        return "Request received. Check https://statsplus.net/test/api/mycsv/?id=abc123"

    monkeypatch.setattr(client, "_fetch", _fake_fetch)
    monkeypatch.setattr(client, "_league_url", "test")
    monkeypatch.setattr(client, "_token", "tok")

    poll = client.start_ratings_export(date="2031-07-01")
    assert poll == "https://statsplus.net/test/api/mycsv/?id=abc123"
    assert urls[-1] == "https://statsplus.net/test/api/ratings/?date=2031-07-01"

    client.start_ratings_export(date="2031-07-01", osa=True)
    assert urls[-1] == "https://statsplus.net/test/api/ratings/?date=2031-07-01&osa=1"

    for bad in ("2031-7-1", "2031/07/01", "2031-02-30", "not-a-date", "2031-07-01&foo=1"):
        with pytest.raises(ValueError):
            client.start_ratings_export(date=bad)


def test_start_ratings_export_retries_transient_and_raises_runtime_error_when_exhausted(monkeypatch):
    monkeypatch.setattr(client, "_league_url", "test")
    monkeypatch.setattr(client, "_token", "tok")
    monkeypatch.setattr(client.time, "sleep", lambda _s: None)

    # Case 1: transient banner resolves on second attempt
    calls = [0]

    def _recovering_fetch(url: str, _retries: int = 0) -> str:
        calls[0] += 1
        if calls[0] == 1:
            return "Ratings are being updated, please try again shortly."
        return "Request received. Check https://statsplus.net/test/api/mycsv/?id=ok1"

    monkeypatch.setattr(client, "_fetch", _recovering_fetch)
    assert client.start_ratings_export(date="2031-07-01") == "https://statsplus.net/test/api/mycsv/?id=ok1"
    assert calls[0] == 2

    # Case 2: persistent transient banner raises RuntimeError (NOT ValueError)
    monkeypatch.setattr(client, "_fetch", lambda url, _retries=0: "Ratings are being updated.")
    with pytest.raises(RuntimeError):
        client.start_ratings_export(date="2031-07-01")


def test_get_ratings_propagates_date_and_osa_on_initial_and_expired_reexport(monkeypatch):
    export_calls: list[tuple[str | None, bool]] = []
    poll_responses = iter([
        "The request ID is no longer valid, please request again.",
        "ID,Ovr,Pot,AsOf\n101,60,65,2031-07-01\n",
    ])

    def _fake_start(date: str | None = None, osa: bool = False) -> str:
        export_calls.append((date, osa))
        return f"https://statsplus.net/test/api/mycsv/?id=job{len(export_calls)}"

    monkeypatch.setattr(client, "start_ratings_export", _fake_start)
    monkeypatch.setattr(client, "_fetch", lambda url, _retries=3: next(poll_responses))
    monkeypatch.setattr(client.time, "sleep", lambda _s: None)

    rows = client.get_ratings(skip_initial_wait=True, date="2031-07-01", osa=True)
    assert export_calls == [("2031-07-01", True), ("2031-07-01", True)]
    assert len(rows) == 1 and rows[0]["ID"] == 101 and rows[0]["AsOf"] == "2031-07-01"


def test_fix_ratings_header_preserves_asof_at_any_position_and_known_sets(caplog):
    # Trailing AsOf on 126-col format with Ctrl bug
    header_126_buggy = (
        ",".join(client._RATINGS_EXPECTED_126)
        .replace(",Ctrl,", ",Ctrl_R,")
        .replace(",Ctrl_R,Stf_L", ",Ctrl_L,Stf_L")
        + ",AsOf"
    )
    row_vals = ",".join(["1"] * len(client._RATINGS_EXPECTED_126)) + ",2031-06-28"
    with caplog.at_level(logging.WARNING, logger="statspp.client"):
        fixed = client._fix_ratings_header(f"{header_126_buggy}\n{row_vals}\n")
    assert "header changed" not in caplog.text.lower()
    assert "differ" not in caplog.text.lower()
    rows = client._parse_csv(fixed)
    assert len(rows) == 1 and rows[0]["AsOf"] == "2031-06-28"
    assert "Ctrl" in rows[0] and "Ctrl_R" in rows[0] and "Ctrl_L" in rows[0]

    # Leading AsOf on a _RATINGS_KNOWN_SETS format (118-col)
    caplog.clear()
    cols_118 = ["AsOf"] + sorted(client._RATINGS_KNOWN_SETS[118])
    row_118 = "2030-07-01," + ",".join(["1"] * len(client._RATINGS_KNOWN_SETS[118]))
    with caplog.at_level(logging.WARNING, logger="statspp.client"):
        fixed_118 = client._fix_ratings_header(f"{','.join(cols_118)}\n{row_118}\n")
    assert "header changed" not in caplog.text.lower()
    assert "differ" not in caplog.text.lower()
    rows_118 = client._parse_csv(fixed_118)
    assert len(rows_118) == 1 and rows_118[0]["AsOf"] == "2030-07-01"


def test_start_ratings_export_past_date_rate_limit_mentions_15_minutes(monkeypatch):
    monkeypatch.setattr(client, "_fetch", lambda url, _retries=0: "Please wait 600 seconds before requesting again.")
    monkeypatch.setattr(client, "_league_url", "test")
    monkeypatch.setattr(client, "_token", "tok")

    with pytest.raises(client.RateLimitedError) as exc_info:
        client.start_ratings_export(date="2030-01-01")
    assert exc_info.value.seconds == 600
    assert "15 minutes" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Backfill CLI: target date generation, pacing, backoff, force, lock, main()
# ---------------------------------------------------------------------------


def test_generate_target_dates_cadence():
    dates = bf.generate_target_dates("2033-04-15", years=4, recent_years=1)
    assert "2029-01-01" in dates and "2029-07-01" in dates
    assert "2029-03-01" not in dates
    assert "2032-05-01" in dates and "2033-04-01" in dates
    assert "2033-05-01" not in dates


def test_backfill_ratings_pacing_backoff_and_idempotent_resumability(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir(parents=True)
    (tmp_path / "config" / "state.json").write_text(json.dumps({"game_date": "2033-07-01"}))
    db.init_schema(tmp_path)

    # Pre-seed 2032-07-15 in ratings_history -> 2032-07-01 (same month) must be skipped
    conn = db.get_connection(tmp_path)
    conn.execute("INSERT INTO ratings_history (player_id, snapshot_date, ovr) VALUES (1, '2032-07-15', 55)")
    conn.commit()
    conn.close()

    clock = [10_000.0]
    sleeps: list[float] = []

    def _sleep(s: float) -> None:
        sleeps.append(s)
        clock[0] += s

    attempts: dict[str, int] = {}

    def _fake_get_ratings(date: str | None = None, osa: bool = False):
        assert date is not None
        attempts[date] = attempts.get(date, 0) + 1
        if date == "2031-07-01" and attempts[date] == 1:
            raise client.RateLimitedError(120, "wait 120s")
        if date == "2032-01-01":
            raise ValueError("Unexpected /ratings/ response: No ratings available for that date")
        return [
            {"ID": 101, "Ovr": 60, "Pot": 65, "Cntct": 55, "Gap": 50, "Pow": 60, "Eye": 55, "Ks": 50, "AsOf": date},
            {"ID": 102, "Ovr": 50, "Pot": 55, "Stf": 60, "Mov": 55, "Ctrl": 50, "AsOf": date},
        ]

    monkeypatch.setattr(client, "get_ratings", _fake_get_ratings)

    # Negative max_dates rejected
    with pytest.raises(ValueError):
        bf.backfill_ratings(tmp_path, dates=["2031-07-01"], max_dates=-1)

    # Dry run with same-month duplicate (2031-07-01 & 2031-07-15) deduplicates to 1 per month
    dry = bf.backfill_ratings(
        tmp_path,
        dates=["2031-07-01", "2031-07-15", "2032-01-01", "2032-07-01", "2033-01-01"],
        dry_run=True,
        sleep_fn=_sleep,
        now_fn=lambda: clock[0],
    )
    assert dry["planned"] == ["2031-07-01", "2032-01-01", "2033-01-01"]
    assert dry["skipped"] == 2  # 2031-07-15 (same month) + 2032-07-01 (in DB)
    assert dry["deferred"] == 0
    assert attempts == {}

    # Run 1 with max_dates=2: skipped stays 1 (not inflated by deferred 2033-01-01!)
    res1 = bf.backfill_ratings(
        tmp_path,
        dates=["2031-07-01", "2032-01-01", "2032-07-01", "2033-01-01"],
        max_dates=2,
        min_interval_secs=905.0,
        sleep_fn=_sleep,
        now_fn=lambda: clock[0],
    )
    assert res1["fetched"] == ["2031-07-01"]
    assert res1["empty"] == ["2032-01-01"]
    assert res1["skipped"] == 1
    assert res1["deferred"] == 1
    assert res1["rows_written"] == 2
    assert len(sleeps) == 2 and all(s >= 905.0 for s in sleeps)

    # Run 2 (resumed): fetches ONLY 2033-01-01
    res2 = bf.backfill_ratings(
        tmp_path,
        dates=["2031-07-01", "2032-01-01", "2032-07-01", "2033-01-01"],
        min_interval_secs=905.0,
        sleep_fn=_sleep,
        now_fn=lambda: clock[0],
    )
    assert res2["fetched"] == ["2033-01-01"]
    assert res2["skipped"] == 3
    assert res2["deferred"] == 0

    # Run 3 (idempotent): 0 remaining dates, 0 extra API calls
    before_attempts = dict(attempts)
    res3 = bf.backfill_ratings(
        tmp_path,
        dates=["2031-07-01", "2032-01-01", "2032-07-01", "2033-01-01"],
        min_interval_secs=905.0,
        sleep_fn=_sleep,
        now_fn=lambda: clock[0],
    )
    assert res3["planned"] == []
    assert attempts == before_attempts

    conn = db.get_connection(tmp_path)
    dates_in_db = sorted(r[0] for r in conn.execute("SELECT DISTINCT snapshot_date FROM ratings_history").fetchall())
    conn.close()
    assert dates_in_db == ["2031-07-01", "2032-07-15", "2033-01-01"]
    assert not (tmp_path / ".refresh.lock").exists()


def test_backfill_force_dates_overwrites_existing_month_and_writes_same_month_dates(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir(parents=True)
    db.init_schema(tmp_path)

    conn = db.get_connection(tmp_path)
    conn.execute("INSERT INTO ratings_history (player_id, snapshot_date, ovr) VALUES (101, '2032-07-01', 40)")
    conn.commit()
    conn.close()

    monkeypatch.setattr(
        client,
        "get_ratings",
        lambda date=None, osa=False: [{"ID": 101, "Ovr": 70, "Pot": 75, "AsOf": date}],
    )

    res = bf.backfill_ratings(
        tmp_path,
        dates=["2032-07-01", "2032-07-15"],
        force_dates=True,
        min_interval_secs=0.0,
        sleep_fn=lambda _s: None,
    )
    assert res["fetched"] == ["2032-07-01", "2032-07-15"]
    assert res["rows_written"] == 2

    conn = db.get_connection(tmp_path)
    rows = conn.execute(
        "SELECT snapshot_date, ovr FROM ratings_history WHERE player_id=101 ORDER BY snapshot_date"
    ).fetchall()
    conn.close()
    assert [(r[0], r[1]) for r in rows] == [("2032-07-01", 70), ("2032-07-15", 70)]


def test_backfill_does_not_blacklist_unexpected_errors_and_respects_refresh_lock(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir(parents=True)
    db.init_schema(tmp_path)

    # Unexpected HTML/server ValueError must raise (NOT blacklist into empty_dates)
    monkeypatch.setattr(
        client,
        "get_ratings",
        lambda date=None, osa=False: (_ for _ in ()).throw(ValueError("Unexpected /ratings/ response: <html>502</html>")),
    )
    with pytest.raises(ValueError):
        bf.backfill_ratings(tmp_path, dates=["2031-07-01"], min_interval_secs=0.0, sleep_fn=lambda _s: None)
    assert bf.load_backfill_state(tmp_path)["empty_dates"] == []

    # Active refresh lock blocks DB write cleanly
    ok, _ = refresh.acquire_refresh_lock(tmp_path)
    assert ok is True
    try:
        monkeypatch.setattr(
            client,
            "get_ratings",
            lambda date=None, osa=False: [{"ID": 101, "Ovr": 60, "Pot": 65}],
        )
        with pytest.raises(RuntimeError, match="refresh lock"):
            bf.backfill_ratings(tmp_path, dates=["2031-07-01"], min_interval_secs=0.0, sleep_fn=lambda _s: None)
    finally:
        refresh.release_refresh_lock(tmp_path)


def test_main_cli_dry_run(tmp_path, monkeypatch, capsys):
    (tmp_path / "config").mkdir(parents=True)
    db.init_schema(tmp_path)
    monkeypatch.setattr(bf, "get_league_dir", lambda: tmp_path)

    rc = bf.main(["--dates", "2031-07-01,2032-01-01", "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Dry run: 2 dates planned" in out
    assert "2031-07-01" in out
