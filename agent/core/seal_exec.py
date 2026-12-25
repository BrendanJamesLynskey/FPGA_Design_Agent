#!/usr/bin/env python3
"""``python -I seal_exec.py <plan> <program> [args...]``: restrict this process to the plan's folders (tools/sealed_run/landlock.py), then become
the program. ``plan`` is JSON ``{"ro": [...], "rw": [...]}``. Exit 126 with one line when the restriction cannot be applied: the program never
runs unsealed from here. Stdlib only, and nothing is imported from the current folder or PYTHONPATH (``-I``)."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path


def main() -> None:
    try:
        plan = json.loads(sys.argv[1])
        f = Path(__file__).resolve().parents[2] / "tools" / "sealed_run" / "landlock.py"
        spec = importlib.util.spec_from_file_location("_fda_landlock", f)
        landlock = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(landlock)
        landlock.restrict(plan["ro"], plan["rw"], plan.get("list", ()))
    except Exception as e:                                      # noqa: BLE001
        sys.stderr.write(f"seal: could not restrict this process, so nothing was run: {type(e).__name__}: {e}\n")
        raise SystemExit(126) from None
    try:
        os.execvp(sys.argv[2], sys.argv[2:])
    except OSError as e:
        sys.stderr.write(f"seal: cannot start {sys.argv[2]} inside the seal: {e}\n")
        raise SystemExit(126) from None


if __name__ == "__main__":
    main()
