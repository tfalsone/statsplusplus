"""tests/test_client_atbats.py — /atbats client wrapper (#145 slice 1).

The fixture is a redacted subset of one real /atbats response (token-only,
text/plain CSV). Offline: `_fetch` is stubbed, no network.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from statsplusplus.client import statsplus as client

FIXTURE = Path(__file__).parent / "fixtures" / "atbats_sample.csv"

EXPECTED_COLUMNS = [
    "id", "player_id", "pitcher_id", "team_id", "game_id", "league_id", "date",
    "time", "game_type", "home_team", "inning", "outs", "spot", "balls",
    "strikes", "result", "sac", "pinch", "base1", "base2", "base3", "close",
    "run_diff", "rbi", "r", "sb", "cs", "hit_loc", "hit_xy", "exit_velo",
    "launch_angle", "sprint_speed",
]


def _serve(monkeypatch, body):
    seen = {}

    def fake_fetch(url, **kw):
        seen["url"] = url
        return body

    monkeypatch.setattr(client, "_fetch", fake_fetch)
    monkeypatch.setattr(client, "_base_url", lambda: "https://x/api")
    return seen


def test_get_atbats_parses_real_sample(monkeypatch):
    seen = _serve(monkeypatch, FIXTURE.read_text())
    rows = client.get_atbats()
    assert seen["url"] == "https://x/api/atbats/"
    assert len(rows) == 21
    assert list(rows[0].keys()) == EXPECTED_COLUMNS
    first = rows[0]
    assert first["id"] == 2 and isinstance(first["id"], int)
    assert first["player_id"] == 232 and first["pitcher_id"] == 33237
    assert first["date"] == "2034-02-23"
    assert first["exit_velo"] == 60.0 and isinstance(first["exit_velo"], float)
    assert first["launch_angle"] == 88 and first["sprint_speed"] == 30


def test_get_atbats_ids_are_unique_in_sample(monkeypatch):
    _serve(monkeypatch, FIXTURE.read_text())
    ids = [r["id"] for r in client.get_atbats()]
    assert len(ids) == len(set(ids))


def test_get_atbats_not_imported_message_returns_empty(monkeypatch):
    _serve(monkeypatch,
           "At-bat data has not been imported for this league yet. "
           "Ask the commissioner to import it.")
    assert client.get_atbats() == []


# Characterization test: pins the current behavior of _parse_csv on a header-only
# body (no rows), which get_atbats relies on.
def test_get_atbats_header_only_csv_returns_empty(monkeypatch):
    header = FIXTURE.read_text().splitlines()[0] + "\n"
    _serve(monkeypatch, header)
    assert client.get_atbats() == []


# Characterization test: pins _parse_csv returning [] for an empty body (HTTP 204).
def test_get_atbats_empty_body_returns_empty(monkeypatch):
    _serve(monkeypatch, "")
    assert client.get_atbats() == []


# --- pacing, caching and streaming (#145 slice 2) --------------------------------------------

def test_atbats_is_paced_like_the_render_endpoints(monkeypatch):
    """/atbats allows about 1 request per 60 s per team, so it shares the render pacing window."""
    slept = []
    now = {"t": 1000.0}
    monkeypatch.setattr(client.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(client.time, "sleep",
                        lambda s: (slept.append(s), now.__setitem__("t", now["t"] + s)))
    monkeypatch.setattr(client, "_resolve_creds", lambda: ("base", "tok"))

    class _Resp:
        headers = {"Content-Type": "text/plain; charset=utf-8"}
        status = 200

        def read(self):
            return b"id\n1\n"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(client.urllib.request, "urlopen", lambda req, **kw: _Resp())
    monkeypatch.setattr(client, "_last_render_ts", 0.0)
    client._fetch("https://x/api/gamehistory/?year=1")       # a render a moment ago
    assert slept == []
    client._fetch("https://x/api/atbats/")
    assert slept and slept[0] >= client._RENDER_MIN_INTERVAL - 1


def test_atbats_payload_is_never_memoized(monkeypatch):
    """The render cache would pin a whole-season payload (tens of MB) for the refresh; /atbats opts out."""
    calls = []
    monkeypatch.setattr(client, "_fetch", lambda url, **kw: (calls.append(url), "id\n1\n")[1])
    monkeypatch.setattr(client, "_base_url", lambda: "https://x/api")
    client.begin_render_cache()
    try:
        client.get_atbats()
        client.get_atbats()
    finally:
        client.clear_render_cache()
    assert len(calls) == 2


def test_iter_atbats_streams_the_same_rows_as_get_atbats(monkeypatch):
    _serve(monkeypatch, FIXTURE.read_text())
    streamed = client.iter_atbats()
    assert iter(streamed) is streamed                       # a generator, not a list
    assert list(streamed) == client.get_atbats()


def test_iter_atbats_not_imported_and_empty(monkeypatch):
    _serve(monkeypatch, "At-bat data has not been imported for this league yet.")
    assert list(client.iter_atbats()) == []
    _serve(monkeypatch, "")
    assert list(client.iter_atbats()) == []
