"""Lazy Draft API, Slice 2c client lock, uncached contract & LeagueDraftHelpers tests (#142 slice 3e-1)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_HELPERS, _MONEY = _ROOT / "web/static/league_draft_helpers.js", _ROOT / "web/static/money.js"


@pytest.mark.real_web
def test_api_league_draft_payload_lock_and_uncached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/league/draft returns 200 JSON on OVR & OVR-less fixtures, holds game_date_lock, never caches."""
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STATSPP_LEAGUE", "_dr_ovr")
    build_fixture("_dr_ovr", with_ovr=True)
    build_fixture("_dr_noovr", with_ovr=False)
    try:
        import queries
        from statsplusplus.client import statsplus as sp_client
        from statsplusplus.config.league_context import set_statsplus_token
        from statsplusplus.web.app import create_app

        set_statsplus_token("tok-ovr", tmp_path / "_dr_ovr")
        app = create_app()
        app.config["TESTING"] = True
        cache = app.extensions["league_cache"]

        lock_log: list[tuple[str, bool]] = []
        pool_calls, cache_keys, ttl_writes = [0], [], []
        orig_pool, orig_get_or_set, orig_set_ttl = queries.get_draft_pool, cache.get_or_set_league, cache.set_ttl

        monkeypatch.setattr(sp_client, "configure", lambda slug, tok: lock_log.append(("configure", cache.game_date_lock.locked())))
        monkeypatch.setattr(sp_client, "get_draft", lambda *a, **kw: (lock_log.append(("get_draft", cache.game_date_lock.locked())), [])[1])
        monkeypatch.setattr(sp_client, "get_draft_pool", lambda *a, **kw: (lock_log.append(("get_draft_pool", cache.game_date_lock.locked())), [])[1])
        monkeypatch.setattr(queries, "get_draft_pool", lambda *a, **kw: (pool_calls.__setitem__(0, pool_calls[0] + 1), orig_pool(*a, **kw))[1])
        monkeypatch.setattr(cache, "get_or_set_league", lambda slug, sig, key, *a, **kw: (cache_keys.append(key), orig_get_or_set(slug, sig, key, *a, **kw))[1])
        monkeypatch.setattr(cache, "set_ttl", lambda slug, key, *a, **kw: (ttl_writes.append(key), orig_set_ttl(slug, key, *a, **kw))[1])

        with app.test_client() as client:
            r1 = client.get("/api/league/draft")
            snap_r1 = set(cache._leagues.get("_dr_ovr", {}).keys())
            r2 = client.get("/api/league/draft")
            assert r1.status_code == 200 and r2.status_code == 200
            d1, d2 = r1.get_json(), r2.get_json()
            assert set(d1) == {"draft_pool", "draft_depth", "num_teams"} and d1 == d2
            assert d1["num_teams"] > 0 and d1["draft_pool"]["state"] == "no_data" and d1["draft_pool"]["players"] == []
            assert isinstance(d1["draft_depth"], dict) and "C" in d1["draft_depth"]
            assert pool_calls == [2] and ttl_writes == []
            assert set(cache._leagues.get("_dr_ovr", {}).keys()) == snap_r1
            assert all("draft" not in str(k).lower() for k in cache_keys)
            assert [n for n, _ in lock_log] == ["configure", "get_draft", "get_draft_pool"] * 2 and all(h for _, h in lock_log)

            with client.session_transaction() as sess:
                sess["active_league"] = "_dr_noovr"
            r_no = client.get("/api/league/draft")
            assert r_no.status_code == 200 and pool_calls == [3] and set(r_no.get_json()) == {"draft_pool", "draft_depth", "num_teams"}

            monkeypatch.setattr(queries, "get_draft_pool", lambda *a, **kw: (pool_calls.__setitem__(0, pool_calls[0] + 1), {})[1])
            assert client.get("/api/league/draft").get_json()["draft_depth"] == {} and pool_calls == [4]

            app.extensions.pop("league_cache", None)
            monkeypatch.setattr(queries, "get_draft_pool", lambda *a, **kw: (pool_calls.__setitem__(0, pool_calls[0] + 1), orig_pool(*a, **kw))[1])
            assert client.get("/api/league/draft").status_code == 200 and pool_calls == [5] and ttl_writes == []
    finally:
        remove_fixture("_dr_ovr")
        remove_fixture("_dr_noovr")


def test_league_draft_helpers_static_and_node_behavior() -> None:
    """LeagueDraftHelpers: static hygiene, 800-row batched DOM, delegated idempotency & all 5 toolbar states."""
    src = _HELPERS.read_text(encoding="utf-8")
    assert "insertAdjacentHTML" not in src and "{{" not in src and "{%" not in src
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", src, flags=re.S))

    node_script = r"""
const assert = require('assert');
global.window = global;
require(process.argv[2]);
const H = require(process.argv[1]);
assert.strictEqual(window.LeagueDraftHelpers, H);

let writes = 0, html = 'stale';
const tbody = {
  get innerHTML() { return html; },
  set innerHTML(v) { writes += 1; html = v; },
  insertAdjacentHTML() { throw new Error('insertAdjacentHTML forbidden'); },
};
const rows = Array.from({ length: 800 }, (_, i) => `<tr class="draft-row" data-pid="${i + 1}"><td>${i + 1}</td></tr>`);
assert.strictEqual(H.renderDraftRowsBatched(tbody, rows), 800);
assert.strictEqual(writes, 1);
assert(html.includes('data-pid="1"') && html.includes('data-pid="800"'));
assert.strictEqual(H.renderDraftRowsBatched(tbody, []), 0);
assert.strictEqual(writes, 2);
assert.strictEqual(html, '');

const listeners = {}, log = [];
const dtbody = { addEventListener(t, fn) { (listeners[t] = listeners[t] || []).push(fn); }, contains() { return true; } };
H.bindDraftTbodyDelegation(dtbody, { onCompareToggle: () => log.push('stale'), onRowSelect: () => log.push('stale') });
H.bindDraftTbodyDelegation(dtbody, {
  onCompareToggle: (pid, checked, cb) => log.push(['cmp', pid, checked, cb.dataset.pid]),
  onRowSelect: (pid, row) => log.push(['row', pid, row.dataset.pid]),
});
assert.strictEqual(listeners.change.length, 1);
assert.strictEqual(listeners.click.length, 1);

let stopped = false;
const cb = { dataset: { pid: '42' }, checked: true, closest: s => (s === '.dd-cmp-cb' ? cb : null) };
listeners.change[0]({ target: cb, stopPropagation() { stopped = true; } });
assert.strictEqual(stopped, true);
assert.deepStrictEqual(log, [['cmp', 42, true, '42']]);

const rowEl = { dataset: { pid: '77' } };
listeners.click[0]({ target: { tagName: 'TD', closest: s => (s === '.draft-row' ? rowEl : null) } });
assert.deepStrictEqual(log[1], ['row', 77, '77']);
for (const tag of ['A', 'INPUT', 'BUTTON', 'LABEL']) {
  listeners.click[0]({ target: { tagName: tag, closest: s => (s === '.draft-row' ? rowEl : null) } });
}
listeners.click[0]({ target: { tagName: 'SPAN', closest: s => (s.includes('a,') ? { tagName: 'A' } : rowEl) } });
assert.strictEqual(log.length, 2);

const depth = {
  SS: { mlb: 12000000, farm: 5500000, total: 17500000, ratio: 1.35 },
  CF: { mlb: 5000000, farm: 3000000, total: 8000000, ratio: 0.85 },
  C: { mlb: 42500, farm: 825, total: 43325, ratio: 0.45 },
};
const box = { innerHTML: '' };
const checkBtns = s => { const bs = s.match(/<button\b[^>]*>/g) || []; assert(bs.length > 0 && bs.every(b => b.includes('type="button"'))); };

window.MONEY_UNIT = 'M';
H.renderDraftToolbarAndNeeds(box, 'uploaded', 120, 0, depth);
checkBtns(box.innerHTML);
assert(box.innerHTML.includes('120 prospects') && box.innerHTML.includes('Update Picks') && box.innerHTML.includes('Clear Picks') && box.innerHTML.includes('openDraftSimModal()'));
assert(box.innerHTML.includes('needs-ok') && box.innerHTML.includes('needs-thin') && box.innerHTML.includes('needs-gap'));
assert(box.innerHTML.includes('SS: MLB $12M · Farm $5.5M · Total $17.5M (135% of league avg)'));

window.MONEY_UNIT = 'K';
H.renderDraftToolbarAndNeeds(box, 'live_pool', 85, 0, depth);
checkBtns(box.innerHTML);
assert(box.innerHTML.includes('85 prospects · Live Pool') && box.innerHTML.includes('C: MLB $42.5K · Farm $825 · Total $43.3K (45% of league avg)'));

H.renderDraftToolbarAndNeeds(box, 'active', 85, 14, depth);
checkBtns(box.innerHTML);
assert(box.innerHTML.includes('14 picks') && box.innerHTML.includes('Update Picks') && box.innerHTML.includes('Clear Picks'));

H.renderDraftToolbarAndNeeds(box, 'pre_draft', 400, 0, depth);
checkBtns(box.innerHTML);
assert(box.innerHTML.includes('400 picks') && box.innerHTML.includes('Approximate') && !box.innerHTML.includes('--orange'));
assert(!box.innerHTML.includes('Update Picks') && !box.innerHTML.includes('Clear Picks') && box.innerHTML.includes('Requires uploaded draft pool') && box.innerHTML.includes('aria-disabled="true"'));

H.renderDraftToolbarAndNeeds(box, 'no_data', 0, 0, {});
checkBtns(box.innerHTML);
assert(box.innerHTML.includes('lt-empty') && box.innerHTML.includes('Upload Draft Pool') && box.innerHTML.includes('openUploadPoolModal()'));

delete window.LeagueTabs;
const nSlot = { innerHTML: '' }, rSlot = { innerHTML: '' };
const slotted = { querySelector: s => (s === '.draft-needs-bar' ? nSlot : s === '.draft-controls-right' ? rSlot : null) };
H.renderDraftToolbarAndNeeds(slotted, 'uploaded', 10, 0, { "C'\"><img src=x onerror=alert(1)>": { mlb: 0, farm: 0, total: 0, ratio: 0.2 } });
assert(!nSlot.innerHTML.includes('<img') && nSlot.innerHTML.includes('&lt;img') && nSlot.innerHTML.includes('this.dataset.pos') && rSlot.innerHTML.includes('10 prospects'));

let ltEsc = 0;
window.LeagueTabs = { escapeHtml: v => { ltEsc += 1; return String(v).replace(/</g, '&lt;').replace(/"/g, '&quot;'); } };
H.renderDraftToolbarAndNeeds(slotted, 'uploaded', 10, 0, { SS: { mlb: 0, farm: 0, total: 0, ratio: 1.0 } });
assert(ltEsc > 0);
"""
    proc = subprocess.run(["node", "-e", node_script, str(_HELPERS), str(_MONEY)], cwd=str(_ROOT), capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
