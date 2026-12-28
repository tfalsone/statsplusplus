"""Architecture rules for the evaluation model (docs: .kiro/specs/evaluation-model-finalization/architecture.md §5).

Rules (imports found with ``ast``, including in-function imports):
  1. ``web/`` and ``scripts/`` reach evaluation only through ``evaluation.service``,
     ``data.evaluation_store`` and ``config.evaluation_context``. Exempt: the research tier
     ``scripts/research/`` (model research, calibration and validation tools, which work on
     model internals by design).
  2. ``web/`` and ``src/statsplusplus/web/`` never import ``scripts/`` modules.
  7. Nothing outside ``scripts/research/`` (``web/``, production ``scripts/``, ``src/``) imports a
     research-tier module.
  3. Nothing in ``src/`` outside ``statsplusplus.web`` imports ``flask``.
  6. Stored evaluation access from ``web/``, ``scripts/``, ``statsplusplus.cli`` and ``statsplusplus.draft``: (a) the base
     tables (``BASE_TABLES``; the ``evaluated_player`` view is the population view pages join and is exempt) are
     read only through ``data.evaluation_store`` (their SQL never names them);
     (b) the views ``prospect_fv`` and ``player_surplus`` may appear in their own SQL (they are the single
     definition of each population); (c) evaluation dates come only from the store's date helpers (no
     hand-written ``MAX(eval_date)``); (d) nothing but the batch writes any of the four tables.
     Entries carry the number of string constants matching (``name:count``); counts only go down.
  8. Arbitration salaries are projected in one place (finalization Phase 4): nothing outside
     ``statsplusplus.evaluation``, the evaluation data modules and ``scripts/research/`` imports or calls
     ``arb_salary``, ``arb_salary_perpetual`` or ``ArbFit``; pages, payroll, projections and production CLIs call
     ``evaluation.service.projected_arb_salary``. Also covers ``arb_fit`` as a stored table (rule 6).
  5. Nothing under ``src/statsplusplus/evaluation/`` except ``service.py`` (the package's one I/O edge)
     imports ``statsplusplus.data``; and nothing there touches the database (``sqlite3``, ``.execute``) outside
     ``EVAL_DB_ALLOWED``.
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
    # Pitcher evaluation (step 9): the batch's value pass, the spine's inputs, the performance populations and the
    # arbitration fit are model computation too; pages and production CLIs reach them through evaluation.service.
    "statsplusplus.data.evaluation_run",
    "statsplusplus.data.pitcher_spine_data",
    "statsplusplus.data.pitcher_perf_data",
    "statsplusplus.data.hitter_perf_data",
    "statsplusplus.data.arb_fit",
    "statsplusplus.data.usage_factor",
    "statsplusplus.data.service_time",
    "statsplusplus.data.stat_history",
}
# The pitcher model's pure modules (step 9): covered by rules 1 and 5 through the ``evaluation`` package; listed so a
# rename or move out of the package fails a test instead of dropping out of the rules silently.
PITCHER_MODEL_MODULES = (
    "statsplusplus.evaluation.pitcher_runs", "statsplusplus.evaluation.pitcher_dist",
    "statsplusplus.evaluation.pitcher_perf", "statsplusplus.evaluation.pitcher_role",
    "statsplusplus.evaluation.development_paths", "statsplusplus.evaluation.development_tools",
)
WEIGHT_FILES = ("model_weights.json", "tool_weights.json", "development_rates.json")
LOADER = "src/statsplusplus/config/evaluation_context.py"

RULE_EVAL, RULE_SCRIPTS, RULE_FLASK, RULE_FILES = "eval-import", "web-imports-scripts", "src-imports-flask", "weights-file"
RULE_PURE = "evaluation-imports-data"
RULE_RESEARCH = "imports-research"
RESEARCH_DIR = "scripts/research/"
RULE_ARB = "arb-salary-outside-service"
RULE_TABLES, RULE_DATES, RULE_WRITES = "store-table-read", "store-date-read", "store-write"
BASE_TABLES = ("player_evaluation", "player_value_path", "player_outcome_points", "player_outcome_view", "arb_fit")   # read only through the store
STORED_TABLES = BASE_TABLES + ("prospect_fv", "player_surplus")           # written only by the batch
_TABLE_RE = re.compile(r"\b(" + "|".join(BASE_TABLES) + r")\b(?!\.py)")
_DATE_RE = re.compile(r"MAX\s*\(\s*(?:\w+\.)?eval_date\s*\)", re.I)
_WRITE_RE = re.compile(r"\b(?:INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|CREATE)\b[^;]*?\b(" + "|".join(STORED_TABLES) + r")\b", re.I)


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
    research_stems = {p.stem for p in (ROOT / RESEARCH_DIR).glob("*.py")}
    for path in _py_files("web", "scripts", "src"):
        rel = _rel(path)
        if rel.startswith(RESEARCH_DIR):
            continue
        for m in imported_modules(ast.parse(path.read_text(), filename=str(path))):
            if m.split(".")[0] in research_stems or m.startswith(("scripts.research", "research.")):
                found.add((RULE_RESEARCH, rel, m))
    consumers = _py_files("web", "scripts", "src/statsplusplus/web")
    for path in consumers:
        tree = ast.parse(path.read_text(), filename=str(path))
        mods = imported_modules(tree)
        rel = _rel(path)
        for m in mods:
            if _eval_target(m, mods) and not rel.startswith(RESEARCH_DIR):
                found.add((RULE_EVAL, rel, m))
            if rel.startswith(("web/", "src/statsplusplus/web/")) and (m.split(".")[0] in script_stems or m.startswith("scripts.")):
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
    for path in _py_files("web", "scripts", "src/statsplusplus/web", "src/statsplusplus/cli", "src/statsplusplus/draft"):
        tree = ast.parse(path.read_text(), filename=str(path))
        doc = _docstring_ids(tree)
        counts: dict[str, int] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc:
                for t in _TABLE_RE.findall(node.value):
                    counts[t] = counts.get(t, 0) + 1
                for _ in _DATE_RE.findall(node.value):
                    counts["MAX(eval_date)"] = counts.get("MAX(eval_date)", 0) + 1
                for t in _WRITE_RE.findall(node.value):
                    counts["write " + t] = counts.get("write " + t, 0) + 1
        for t, n in counts.items():
            rule = RULE_DATES if t == "MAX(eval_date)" else RULE_WRITES if t.startswith("write ") else RULE_TABLES
            found.add((rule, _rel(path), f"{t}:{n}"))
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


ARB_NAMES = {"arb_salary", "arb_salary_perpetual", "ArbFit"}


def _arb_consumers() -> list[Path]:
    """Every production module that must reach arbitration salaries through ``evaluation.service``."""
    skip = {m.replace(".", "/") + ".py" for m in EVAL_DATA_MODULES} | {"statsplusplus/data/evaluation_store.py"}   # the store builds the fit it reads
    return [p for p in _py_files("web", "scripts", "src")
            if not _rel(p).startswith((RESEARCH_DIR, "src/statsplusplus/evaluation/", "src/statsplusplus/models/"))
            and _rel(p).removeprefix("src/") not in skip]


def scan_arb() -> set[tuple[str, str, str]]:
    found: set[tuple[str, str, str]] = set()
    for path in _arb_consumers():
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                found |= {(RULE_ARB, _rel(path), a.name) for a in node.names if a.name in ARB_NAMES}
            elif isinstance(node, ast.Attribute) and node.attr in ARB_NAMES:
                found.add((RULE_ARB, _rel(path), node.attr))
            elif isinstance(node, ast.Name) and node.id in ARB_NAMES:
                found.add((RULE_ARB, _rel(path), node.id))
    return found


def test_arbitration_salaries_come_from_the_service() -> None:
    assert not scan_arb(), "price arbitration through evaluation.service.projected_arb_salary:\n" + "\n".join(
        map(str, sorted(scan_arb())))


def _calls(path: Path, name: str) -> bool:
    """True when the module calls ``name`` (``name(...)`` or ``x.name(...)``), not only names or imports it."""
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Name) and f.id == name) or (isinstance(f, ast.Attribute) and f.attr == name):
                return True
    return False


def test_arbitration_consumers_use_the_service() -> None:
    """The rule is not vacuous: the two pricing consumers (the arbitration board and the payroll / roster pages) call
    the service reader."""
    for rel in ("web/offseason_queries.py", "web/team_queries.py"):
        assert _calls(ROOT / rel, "projected_arb_salary"), rel


# Modules of ``statsplusplus.evaluation`` allowed to touch the database. Everything else in the package is pure
# (no ``sqlite3`` import, no ``.execute`` / ``.executemany`` call).
EVAL_DB_ALLOWED = {
    "src/statsplusplus/evaluation/service.py": "the package's one I/O edge (the facade web and CLI call)",
}


def evaluation_db_users() -> set[str]:
    out: set[str] = set()
    for path in _py_files("src/statsplusplus/evaluation"):
        tree = ast.parse(path.read_text(), filename=str(path))
        if "sqlite3" in imported_modules(tree) or any(
                isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("execute", "executemany")
                for n in ast.walk(tree)):
            out.add(_rel(path))
    return out


def test_evaluation_is_pure_outside_the_allow_list() -> None:
    bad = sorted(evaluation_db_users() - set(EVAL_DB_ALLOWED))
    assert not bad, "statsplusplus.evaluation must not touch the database (move the reader to data/):\n" + "\n".join(bad)


def test_the_evaluation_db_allow_list_only_shrinks() -> None:
    stale = sorted(set(EVAL_DB_ALLOWED) - evaluation_db_users())
    assert not stale, "remove from EVAL_DB_ALLOWED (no database use left):\n" + "\n".join(stale)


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
    total = sum(int(d.split(":")[1]) for r, _, d in ALLOWLIST if r in (RULE_TABLES, RULE_DATES, RULE_WRITES))
    assert total <= TABLE_READS_PIN, f"{total} constants break the stored-evaluation access rules, pin is {TABLE_READS_PIN}"


def test_facade_modules_exist() -> None:
    for f in FACADES:
        assert (ROOT / "src" / (f.replace(".", "/") + ".py")).exists(), f


def test_rule_scripts_covers_src_statsplusplus_web(tmp_path: Path, monkeypatch) -> None:
    """Rule 2 (A2-3): src/statsplusplus/web/ modules are also barred from importing scripts/."""
    import sys

    (tmp_path / "scripts").mkdir(parents=True)
    (tmp_path / "scripts" / "sample_tool.py").write_text("X = 1\n")
    pkg_web = tmp_path / "src" / "statsplusplus" / "web" / "routes"
    pkg_web.mkdir(parents=True)
    (pkg_web / "bad_route.py").write_text("import sample_tool\nimport scripts.other_tool\n")

    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    violations = scan()
    assert (RULE_SCRIPTS, "src/statsplusplus/web/routes/bad_route.py", "sample_tool") in violations
    assert (RULE_SCRIPTS, "src/statsplusplus/web/routes/bad_route.py", "scripts.other_tool") in violations


if __name__ == "__main__":      # regenerate: python tests/test_architecture.py > tests/architecture_allowlist.py
    rows = sorted(scan())
    print('"""Today\'s architecture violations (ratchet, see tests/test_architecture.py). Only ever shrinks."""')
    print("from __future__ import annotations\n")
    if rows:
        print("ALLOWLIST: set[tuple[str, str, str]] = {")
        for r in rows:
            print(f"    {r!r},")
        print("}\n")
    else:
        print("ALLOWLIST: set[tuple[str, str, str]] = set()\n")
    print(f"ALLOWLIST_PIN = {len(rows)}")
    print(f"TABLE_READS_PIN = {sum(int(d.split(':')[1]) for r, _, d in rows if r in (RULE_TABLES, RULE_DATES, RULE_WRITES))}")


def test_pitcher_model_modules_are_inside_the_rules() -> None:
    """Pitcher evaluation step 9: the pitcher model's pure modules live in ``statsplusplus.evaluation`` (rules 1 and 5
    apply), and its data-layer modules are model computation (rule 1 applies) and exist."""
    for mod in PITCHER_MODEL_MODULES:
        assert _is_eval(mod) and not _is_facade(mod), mod
        assert (ROOT / "src" / (mod.replace(".", "/") + ".py")).exists(), mod
    for mod in ("statsplusplus.data.evaluation_run", "statsplusplus.data.pitcher_spine_data",
                "statsplusplus.data.pitcher_perf_data", "statsplusplus.data.hitter_perf_data",
                "statsplusplus.data.arb_fit"):
        assert mod in EVAL_DATA_MODULES and (ROOT / "src" / (mod.replace(".", "/") + ".py")).exists(), mod


def test_pitcher_model_modules_do_not_import_the_data_layer() -> None:
    """Rule 5 for the pitcher model in particular: the spine, the distribution, the performance fit, the role rule and
    the development paths are pure (no ``statsplusplus.data``, no sqlite)."""
    for mod in PITCHER_MODEL_MODULES:
        tree = ast.parse((ROOT / "src" / (mod.replace(".", "/") + ".py")).read_text())
        bad = [m for m in imported_modules(tree) if m.startswith(f"{PKG}.data") or m == "sqlite3"]
        assert not bad, (mod, bad)
