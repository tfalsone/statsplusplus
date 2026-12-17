# Architecture Decision Records (ADRs)

Short, durable records of significant architectural and product decisions for `statsplusplus`.

## When to Write an ADR

Write an ADR only when **all three** hold:
1. **Hard to reverse** (one-way or high-cost migration).
2. **Surprising without context** (a future contributor might otherwise undo it).
3. **Result of a real trade-off** (meaningful alternatives were weighed).

Routine feature choices and reversible implementation details belong in specs (`.kiro/specs/`) or living docs (`docs/system_overview.md`, `docs/evaluation_system_overview.md`). Earlier pre-ADR design decisions remain documented in `docs/system_overview.md`.

## How to Add One

1. Copy [`0000-template.md`](0000-template.md) to `NNNN-short-slug.md` (next sequential 4-digit number).
2. Fill in Date, Status (`Accepted` / `Superseded`), Decision, Considered Options (optional), and Consequences.
3. Add a row to the index table below.

## Index

| ADR | Title | Date | Status |
|---|---|---|---|
| — | *(No ADRs recorded yet)* | — | — |
