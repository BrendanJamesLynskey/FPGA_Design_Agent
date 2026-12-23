"""Brief 346: the pytest plugin ``flow/can_fail.py`` loads (``-p flow.can_fail_plugin``) while it runs a design's own test entry against a mutant. It records what
each ``flow.cocotb_run.run`` call builds into ``$FDA_CANFAIL_BUILDS`` and lets only the first call simulate (the first seed): the check needs one result per test."""
from __future__ import annotations

import inspect
import json
import os


def pytest_configure(config) -> None:
    from flow import cocotb_run
    real = cocotb_run.run
    sig = inspect.signature(real)
    calls = []

    def run(*args, **kw):
        calls.append(1)
        if len(calls) > 1:
            return None
        a = sig.bind(*args, **kw).arguments
        out = os.environ.get("FDA_CANFAIL_BUILDS")
        if out:
            with open(out, "a") as f:
                f.write(json.dumps({"name": a["name"], "toplevel": a["toplevel"], "sources": [str(s) for s in a["sources"]], "parameters": a.get("parameters") or {}}) + "\n")
        return real(*args, **kw)

    cocotb_run.run = run
