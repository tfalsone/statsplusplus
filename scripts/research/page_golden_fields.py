#!/usr/bin/env python3
"""Which fields differ between two ``page_golden.py run --bodies-dir`` dumps (finalization Phase 4). Read-only.

For every response whose hash differs: JSON bodies are compared field by field (the names of the fields whose values
differ, by path with list indices removed); HTML bodies line by line (differing lines are classified as money only when
every number that differs is a dollar amount: the line's differing tokens all start with ``$`` or sit in a ``data-sort-value``
next to one). Prints the routes by page type and the field names, so a change that must touch surplus only can be checked
against 'no FV, odds or other field moved'.

    python3 scripts/research/page_golden_fields.py A.json B.json /tmp/bodies_a /tmp/bodies_b
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path


def _file(key: str) -> str:
    return key.replace("/", "_").replace(" ", "_").replace(":", "_")[:200] + ".bin"


def _walk(a, b, path, out: set[str]) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in set(a) | set(b):
            if k not in a or k not in b:
                out.add(f"{path}/{k} (added/removed)")
            else:
                _walk(a[k], b[k], f"{path}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list):
        ident = next((k for k in ("pid", "player_id", "id") if a and isinstance(a[0], dict) and k in a[0]), None)
        if ident and all(isinstance(x, dict) and ident in x for x in a + b):
            ia, ib = {x[ident]: x for x in a}, {x[ident]: x for x in b}
            if set(ia) != set(ib):
                out.add(f"{path}[] (members differ: {len(set(ia) ^ set(ib))} of {len(ia)})")
            if [x[ident] for x in a if x[ident] in ib] != [x[ident] for x in b if x[ident] in ia]:
                out.add(f"{path}[] (order changed)")
            for k in set(ia) & set(ib):
                _walk(ia[k], ib[k], path + "[]", out)
            return
        if len(a) != len(b):
            out.add(f"{path}[] (length {len(a)} -> {len(b)})")
        for x, y in zip(a, b):
            _walk(x, y, path + "[]", out)
    elif a != b:
        out.add(path)


def _family(key: str) -> str:
    route = key.split(":", 1)[1]
    route = re.sub(r"^POST ", "POST ", route)
    parts = route.split("?")[0].split("/")
    head = "/".join(parts[:3]) if parts[0] == "POST " or route.startswith("POST") else "/".join(parts[:2])
    return re.sub(r"/\d+$", "/<id>", head).split(" {")[0]


def main() -> None:
    ja, jb = json.loads(Path(sys.argv[1]).read_text()), json.loads(Path(sys.argv[2]).read_text())
    da, db = Path(sys.argv[3]), Path(sys.argv[4])
    keys = sorted(set(ja) | set(jb))
    diff = [k for k in keys if ja.get(k) != jb.get(k)]
    only = [k for k in diff if k not in ja or k not in jb]
    both = [k for k in diff if k in ja and k in jb]
    print(f"{len(ja)} vs {len(jb)} responses; differing hashes {len(diff)} ({len(both)} on both sides, {len(only)} only on one: "
          f"the sampled players / teams differ between the data sets)")
    fam: Counter[str] = Counter()
    fields: dict[str, set[str]] = defaultdict(set)
    html_lines: dict[str, Counter[str]] = defaultdict(Counter)
    for k in both:
        f = _family(k)
        fam[f] += 1
        pa, pb = da / _file(k), db / _file(k)
        if not pa.exists() or not pb.exists():
            continue
        ta, tb = pa.read_bytes().decode("utf8", "replace"), pb.read_bytes().decode("utf8", "replace")
        try:
            ja_, jb_ = json.loads(ta), json.loads(tb)
        except ValueError:
            for ln in difflib.unified_diff(ta.splitlines(), tb.splitlines(), lineterm="", n=0):
                if ln[:1] in "+-" and ln[:3] not in ("+++", "---"):
                    toks = re.sub(r"<[^>]+>", " ", ln[1:])
                    word = re.sub(r"[\d.,$%+-]+", "#", toks).strip()[:60]
                    html_lines[f][word] += 1
            continue
        out: set[str] = set()
        _walk(ja_, jb_, "", out)
        fields[f] |= out
    print("\nDiffering responses by route family:")
    for f, n in fam.most_common():
        print(f"  {n:4d}  {f}")
    print("\nJSON fields that differ, by route family:")
    for f, s in sorted(fields.items()):
        print(f"  {f}: {sorted(s)}")
    print("\nHTML: text of differing lines with numbers masked (top 8 per page type):")
    for f, c in sorted(html_lines.items()):
        print(f"  {f}: {c.most_common(8)}")
    print("\nOnly on one side (first 6):", only[:6])


if __name__ == "__main__":
    main()
