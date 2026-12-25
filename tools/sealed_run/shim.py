#!/usr/bin/env python3
"""The sealed process: ``python shim.py <plan.json> -- <args>``. Reads the files the run's own process needs but no tool may (the interview
customer's full spec and the task's bench.yaml) into memory, restricts itself (landlock.py), then runs ``python -m <module> <args>`` from the run tree.
Every tool the agent starts inherits the restriction and has no copy of what was read.

plan.json: ``{"tree", "ro": [...], "rw": [...], "preload": [...], "module": "agent"}``."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import runpy
import sys

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"_sealed_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def preload(paths: list[str]) -> None:
    """``Path.read_text`` and ``Path.read_bytes`` of these files answer from memory from now on; any other way of opening them is refused."""
    kept = {os.path.realpath(p): pathlib.Path(p).read_bytes() for p in paths if os.path.isfile(p)}
    real_bytes, real_text = pathlib.Path.read_bytes, pathlib.Path.read_text

    def read_bytes(self):
        k = kept.get(os.path.realpath(self))
        return real_bytes(self) if k is None else k

    def read_text(self, encoding=None, errors=None, **kw):
        k = kept.get(os.path.realpath(self))
        return real_text(self, encoding, errors, **kw) if k is None else k.decode(encoding or "utf-8", errors or "strict")

    pathlib.Path.read_bytes, pathlib.Path.read_text = read_bytes, read_text


def main() -> None:
    plan = json.loads(pathlib.Path(sys.argv[1]).read_text())
    args = sys.argv[sys.argv.index("--") + 1:]
    landlock = _load("landlock")
    preload(plan.get("preload", []))
    landlock.restrict(plan["ro"], plan["rw"])
    os.chdir(plan["tree"])
    sys.path = [plan["tree"]] + [p for p in sys.path if pathlib.Path(p or ".").resolve() != HERE]
    module = plan.get("module", "agent")
    sys.argv = [module, *args]
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
