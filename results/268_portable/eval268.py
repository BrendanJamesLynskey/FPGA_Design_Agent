#!/usr/bin/env python3
"""Brief 268: judge each run's RTL with the portable rules and Yosys generic synthesis (the same scan for both arms), from the files in records/<label>/.

    python results/268_portable/eval268.py [label ...]

Writes records/<label>/portable_eval.json: the blocking findings of the portable check under ``rtl.target: portable`` (by code, with the file and line), the
generic-synthesis status, cell counts and the gate-equivalent estimate (illustrative weights), and the netlist part's status. No model."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from flow.checks import portable as P  # noqa: E402

TOP = {"sync_fifo": "sync_fifo", "uart_rx": "uart_rx", "async_fifo": "async_fifo", "fir4": "fir4"}


def evaluate(rec: Path) -> dict:
    m = json.loads((rec / "metrics.json").read_text())
    files = sorted((rec / "rtl").glob("*.sv"))
    top = TOP[m["design"]]
    parts: dict[str, str] = {}
    fs = P.scan(rec, files, top, ROOT, {"rtl.target": "portable"}, True, parts)
    syn = P.generic_synth(files, top, ROOT)
    codes: dict[str, int] = {}
    for f in fs:
        codes[f["code"]] = codes.get(f["code"], 0) + 1
    return {"design": m["design"], "arm": m["arm"], "files": [f.name for f in files], "top": top, "parts": parts,
            "portable_blocking": len(fs), "portable_codes": dict(sorted(codes.items())),
            "findings": [{k: f[k] for k in ("code", "file", "line", "message")} for f in fs],
            "generic_synthesis": {"status": syn["status"], "why": syn.get("why", ""), "findings": syn.get("findings"), "ge": syn.get("ge"), "cells": syn.get("cells"),
                                  "memories": syn.get("memories"), "memory_bits": syn.get("memory_bits_before_mapping"), "yosys": syn.get("yosys")}}


if __name__ == "__main__":
    labels = sys.argv[1:] or [p.parent.name for p in sorted((HERE / "records").glob("*/metrics.json"))]
    for lab in labels:
        r = evaluate(HERE / "records" / lab)
        (HERE / "records" / lab / "portable_eval.json").write_text(json.dumps(r, indent=1, sort_keys=True) + "\n")
        print(lab, r["design"], r["arm"], "portable findings:", r["portable_blocking"], r["portable_codes"], "| synth:", r["generic_synthesis"]["status"])
