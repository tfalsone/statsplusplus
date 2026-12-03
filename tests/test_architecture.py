"""Architecture rules for the evaluation model (docs: .kiro/specs/evaluation-model-finalization/architecture.md §5).

Rules (imports found with ``ast``, including in-function imports):
  1. ``web/`` and ``scripts/`` reach evaluation only through ``evaluation.service``,
     ``data.evaluation_store`` and ``config.evaluation_context``.
  2. ``web/`` never imports ``scripts/`` modules.
  3. Nothing in ``src/`` outside ``statsplusplus.web`` imports ``flask``.
  6. ``web/`` and ``scripts/`` read ``player_evaluation``, ``prospect_fv``, ``player_surplus`` and
     ``player_value_path`` only through ``data.evaluation_store``: their SQL never names those tables.
     Entries carry the number of string constants naming a table (``table:count``); counts only go down.
  5. Nothing under ``src/statsplusplus/evaluation/`` except ``service.py`` (the package's one I/O edge)
     imports ``statsplusplus.data``.
  4. Only ``config.evaluation_context`` names ``model_weights.json``, ``tool_weights.json``
     or ``development_rates.json``.

Today's violations live in ``tests/architecture_allowlist.py`` (ratchet, decision A4): new
violations fail, a fixed violation must be removed from the list, and the list may never
grow past ``ALLOWLIST_PIN``. Empty list is the exit condition of Phase R (step R8).
"""
from __future__ import annotations

import ast
from pathlib import Path

import re

from architecture_allowlist import ALLOWLIST, ALLOWLIST_PIN, TABLE_READS_PIN

ROOT = Path(__file__).resolve().parent.parent
PKG = "statsplusplus"

FACADES = {
    "statsplusplus.evaluation.service",
    "statsplusplus.data.evaluation_store",
    "statsplusplus.config.evaluation_context",
}
# Data-layer modules that are part of the evaluation computation, not just storage.
EVAL_DATA_MODULES = {
    "statsplusplus.data.evaluation_engine",
    "statsplusplus.data.fv_calc",
    "statsplusplus.data.prospect_valuation",
    "statsplusplus.data.development_rates",
    "statsplusplus.data.outcome_validation",
    "statsplusplus.data.calibrate",
    "statsplusplus.data.player_inputs",   # inputs loader: the service loads inputs itself (R3)
}
WEIGHT_FILES = ("model_weights.json", "tool_weights.json", "development_rates.json")
LOADER = "src/statsplusplus/config/evaluation_context.py"

RULE_EVAL, RULE_SCRIPTS, RULE_FLASK, RULE_FILES = "eval-import", "web-imports-scripts", "src-imports-flask", "weights-file"
RULE_PURE = "evaluation-imports-data"
RULE_TABLES = "store-table-read"
STORED_TABLES = ("player_evaluation", "prospect_fv", "player_surplus", "player_value_path")
_TABLE_RE = re.compile(r"\b(" + "|".join(STORED_TABLES) + r")\b")


def _py_files(*dirs: str) -> list[Path]:
    out: list[Path] = []
    for d in dirs:
        out += [p for p in (ROOT / d).rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(out)


def _rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def imported_modules(tree: ast.AST) -> list[str]:
    """Every imported module path in the tree, in-function imports included."""
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods.append(node.module)
            mods += [f"{node.module}.{a.name}" for a in node.names]   # ``from pkg import module``
    return mods


def _is_eval(mod: str) -> bool:
    return (mod == f"{PKG}.evaluation" or mod.startswith(f"{PKG}.evaluation.")
            or mod in EVAL_DATA_MODULES)


def _is_facade(mod: str) -> bool:
    return any(mod == f or mod.startswith(f + ".") for f in FACADES)


def _eval_target(mod: str, all_mods: list[str]) -> bool:
    # ``from statsplusplus.evaluation import war`` yields both the package and ``...evaluation.war``;
    # count only the most specific entry.
    if not _is_eval(mod) or _is_facade(mod):
        return False
    return mod != f"{PKG}.evaluation" or not any(m.startswith(f"{PKG}.evaluation.") for m in all_mods)


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def scan() -> set[tuple[str, str, str]]:
    """All current violations as ``(rule, relative file, detail)``."""
    found: set[tuple[str, str, str]] = set()
    script_stems = {p.stem for p in (ROOT / "scripts").glob("*.py")}
    consumers = _py_files("web", "scripts", "src/statsplusplus/web")
    for path in consumers:
        tree = ast.parse(path.read_text(), filename=str(path))
        mods = imported_modules(tree)
        rel = _rel(path)
        for m in mods:
            if _eval_target(m, mods):
                found.add((RULE_EVAL, rel, m))
            if rel.startswith("web/") and (m.split(".")[0] in script_stems or m.startswith("scripts.")):
                found.add((RULE_SCRIPTS, rel, m.split(".")[0] if not m.startswith("scripts.") else m))
    for path in _py_files("src"):
        tree = ast.parse(path.read_text(), filename=str(path))
        rel = _rel(path)
        if not rel.startswith("src/statsplusplus/web/") and any(
                m == "flask" or m.startswith("flask.") for m in imported_modules(tree)):
            found.add((RULE_FLASK, rel, "flask"))
        if rel == LOADER:
            continue
        doc = _docstring_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc:
                for f in WEIGHT_FILES:
                    if node.value == f or node.value.endswith("/" + f):
                        found.add((RULE_FILES, rel, f))
    for path in _py_files("src/statsplusplus/evaluation"):
        rel = _rel(path)
        if rel.endswith("/service.py"):
            continue
        for m in imported_modules(ast.parse(path.read_text(), filename=str(path))):
            if m == f"{PKG}.data" or m.startswith(f"{PKG}.data."):
                found.add((RULE_PURE, rel, m))
    for path in _py_files("web", "scripts", "src/statsplusplus/web", "src/statsplusplus/cli"):
        tree = ast.parse(path.read_text(), filename=str(path))
        doc = _docstring_ids(tree)
        counts: dict[str, int] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc:
                for t in _TABLE_RE.findall(node.value):
                    counts[t] = counts.get(t, 0) + 1
        for t, n in counts.items():
            found.add((RULE_TABLES, _rel(path), f"{t}:{n}"))
    for path in _py_files("web", "scripts"):      # file names built outside src/
        rel = _rel(path)
        tree = ast.parse(path.read_text(), filename=str(path))
        doc = _docstring_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc:
                for f in WEIGHT_FILES:
                    if node.value == f or node.value.endswith("/" + f):
                        found.add((RULE_FILES, rel, f))
    return found


def test_no_new_violations() -> None:
    new = sorted(scan() - ALLOWLIST)
    assert not new, "new architecture violations (use the facades, see architecture.md §5):\n" + "\n".join(map(str, new))


def test_fixed_violations_leave_the_allowlist() -> None:
    stale = sorted(ALLOWLIST - scan())
    assert not stale, "remove fixed entries from tests/architecture_allowlist.py:\n" + "\n".join(map(str, stale))


def test_allowlist_never_grows() -> None:
    assert len(ALLOWLIST) <= ALLOWLIST_PIN, (
        f"allow-list has {len(ALLOWLIST)} entries, pin is {ALLOWLIST_PIN}; each Phase R step lowers the pin")


def test_stored_table_reads_never_grow() -> None:
    total = sum(int(d.split(":")[1]) for r, _, d in ALLOWLIST if r == RULE_TABLES)
    assert total <= TABLE_READS_PIN, f"{total} string constants name a stored evaluation table, pin is {TABLE_READS_PIN}"


def test_facade_modules_exist() -> None:
    for f in FACADES:
        assert (ROOT / "src" / (f.replace(".", "/") + ".py")).exists(), f


if __name__ == "__main__":      # regenerate: python tests/test_architecture.py > tests/architecture_allowlist.py
    rows = sorted(scan())
    print('"""Today\'s architecture violations (ratchet, see tests/test_architecture.py). Only ever shrinks."""')
    print("from __future__ import annotations\n")
    print("ALLOWLIST: set[tuple[str, str, str]] = {")
    for r in rows:
        print(f"    {r!r},")
    print("}\n")
    print(f"ALLOWLIST_PIN = {len(rows)}")
    print(f"TABLE_READS_PIN = {sum(int(d.split(':')[1]) for r, _, d in rows if r == RULE_TABLES)}")
