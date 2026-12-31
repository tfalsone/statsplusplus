"""Thread-safe per-app read-only cache attached to ``app.extensions["league_cache"]``."""

from __future__ import annotations

import copy, os, threading, time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar
from flask import current_app, has_app_context

T = TypeVar("T")
_IMMUTABLE = frozenset((str, int, float, bool, bytes, type(None)))


def _clone(val: T) -> T:
    return val if type(val) in _IMMUTABLE else copy.deepcopy(val)


def _stat_sig(path: Path) -> tuple[int, int]:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (-1, -1)


def _put_lru(store: OrderedDict[Any, Any], key: Any, value: Any, limit: int) -> None:
    store[key] = value; store.move_to_end(key)
    while len(store) > limit: store.popitem(last=False)


class LeagueCache:
    """Bounded, thread-safe per-app cache with WAL-aware and TTL buckets."""

    def __init__(self, *, max_entries: int = 64, max_leagues: int = 32,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._max_entries, self._max_leagues, self._clock = max(1, max_entries), max(1, max_leagues), clock
        self._lock, self.game_date_lock = threading.Lock(), threading.Lock()
        self._leagues: OrderedDict[str, OrderedDict[Any, Any]] = OrderedDict()
        self._global: OrderedDict[Any, Any] = OrderedDict()
        self._ttl: OrderedDict[str, OrderedDict[Any, tuple[float, Any]]] = OrderedDict()
        self._league_gen: dict[str, int] = {}
        self._global_gen = 0

    def league_signature(self, slug: str, league_dir: Path) -> tuple[Any, ...]:
        cfg = league_dir / "config"
        wal = _stat_sig(league_dir / "league.db-wal")
        wal_sig = (-1, -1) if wal[1] == 0 else wal
        with self._lock: gen = self._league_gen.get(slug, 0)
        return (
            *_stat_sig(league_dir / "league.db"), *wal_sig,
            *_stat_sig(cfg / "league_settings.json"), *_stat_sig(cfg / "state.json"),
            *_stat_sig(cfg / "league_averages.json"), gen, str(league_dir),
        )

    def global_signature(self, data_dir: Path, app_config_path: Path) -> tuple[Any, ...]:
        try:
            dirs = tuple(sorted((e.name, *_stat_sig(Path(e.path) / "config" / "league_settings.json"))
                                for e in os.scandir(data_dir) if e.is_dir()))
        except OSError:
            dirs = ()
        with self._lock: gen = self._global_gen
        return (str(data_dir), *_stat_sig(app_config_path), dirs,
                os.environ.get("STATSPP_LEAGUE", ""), os.environ.get("STATSPP_DEV_MODE", ""), gen)

    def _read_through(self, slug: Optional[str], fk: Any, loader: Callable[[], T], copy_value: bool) -> T:
        with self._lock:
            gen = self._global_gen if slug is None else self._league_gen.get(slug, 0)
            bucket = self._global if slug is None else self._leagues.get(slug)
            if bucket is not None and fk in bucket:
                if slug is not None: self._leagues.move_to_end(slug)
                bucket.move_to_end(fk)
                val: T = bucket[fk]
                return _clone(val) if copy_value else val
        stored = _clone(loader()) if copy_value else loader()
        with self._lock:
            if (self._global_gen if slug is None else self._league_gen.get(slug, 0)) == gen:
                if slug is None: _put_lru(self._global, fk, stored, self._max_entries)
                else:
                    bucket = self._leagues.get(slug) or OrderedDict()
                    _put_lru(bucket, fk, stored, self._max_entries)
                    _put_lru(self._leagues, slug, bucket, self._max_leagues)
        return _clone(stored) if copy_value else stored

    def get_or_set_league(self, slug: str, sig: tuple[Any, ...], key: Any,
                          loader: Callable[[], T], *, copy_value: bool = True) -> T:
        return self._read_through(slug, (slug, sig, key), loader, copy_value)

    def get_or_set_global(self, sig: tuple[Any, ...], key: Any,
                          loader: Callable[[], T], *, copy_value: bool = True) -> T:
        return self._read_through(None, (sig, key), loader, copy_value)

    def invalidate_league(self, slug: str) -> None:
        with self._lock:
            self._league_gen[slug] = self._league_gen.get(slug, 0) + 1
            self._leagues.pop(slug, None); self._ttl.pop(slug, None)

    def invalidate_global(self) -> None:
        with self._lock: self._global_gen += 1; self._global.clear()

    def get_ttl(self, slug: str, key: Any, *, copy_value: bool = True) -> Any:
        now = self._clock()
        with self._lock:
            bucket = self._ttl.get(slug)
            if bucket is None or key not in bucket: return None
            exp, val = bucket[key]
            if now >= exp: del bucket[key]; return None
            self._ttl.move_to_end(slug); bucket.move_to_end(key)
            return _clone(val) if copy_value else val

    def set_ttl(self, slug: str, key: Any, value: Any, ttl_seconds: float, *, copy_value: bool = True) -> None:
        stored = _clone(value) if copy_value else value
        with self._lock:
            bucket = self._ttl.get(slug) or OrderedDict()
            _put_lru(bucket, key, (self._clock() + ttl_seconds, stored), self._max_entries)
            _put_lru(self._ttl, slug, bucket, self._max_leagues)

    def invalidate_ttl(self, slug: Optional[str] = None) -> None:
        with self._lock: self._ttl.clear() if slug is None else self._ttl.pop(slug, None)


def get_league_cache(app: Any = None) -> Optional[LeagueCache]:
    """Return the per-app LeagueCache from ``app.extensions``, or None outside Flask."""
    target = app if app is not None else (current_app if has_app_context() else None)
    cache = target.extensions.get("league_cache") if target is not None else None
    return cache if isinstance(cache, LeagueCache) else None
