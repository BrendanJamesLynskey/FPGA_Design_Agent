#!/usr/bin/env python3
"""Brief 267: generate or check the three documents of a design folder with no model call (``python -m flow.gendocs <design> [--check]``).

Kept in ``flow/`` (like ``flow/doccheck.py``): it runs no agent, so it needs no access key; the agent's own entry points are in ``agent/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.graph.gendocs import FILES, KINDS, gate, generate  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m flow.gendocs", description="Generate or check the three documents of a design folder (no model call).")
    ap.add_argument("design", type=Path)
    ap.add_argument("--kind", choices=KINDS + ("all",), default="all")
    ap.add_argument("--check", action="store_true", help="run the doc gate on the committed documents; exit 1 on a problem")
    a = ap.parse_args(argv)
    kinds = KINDS if a.kind == "all" else (a.kind,)
    bad = 0
    for k in kinds:
        if a.check:
            why = gate(a.design, k)
            print(f"{FILES[k]}: " + ("ok" if not why else "; ".join(why)))
            bad += bool(why)
        else:
            r = generate(a.design, k)
            print(f"{r['file']}: version {r['version']}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
