"""Model-epoch rules for stored history (``history/prospects.json`` entries, ``history/roster_notes.json`` notes).

A grade stored under one model is not comparable with a grade from another: a delta across the boundary is a model
change, not player movement. Pure; ``constants.MODEL_EPOCH`` is the current epoch, an unstamped entry is epoch 0.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence


def entry_epoch(entry: Mapping[str, Any]) -> int:
    """The model epoch an entry was written under (0 when unstamped)."""
    return int(entry.get("model_epoch") or 0)


def same_epoch(entries: Sequence[Mapping[str, Any]], epoch: int) -> list[Mapping[str, Any]]:
    """The entries written under ``epoch``, order kept."""
    return [e for e in entries if entry_epoch(e) == epoch]


def model_change_note(prior_epoch: int, epoch: int) -> str:
    """What a delta across an epoch boundary prints instead of a move."""
    return f"model change (epoch {prior_epoch} -> {epoch})"
