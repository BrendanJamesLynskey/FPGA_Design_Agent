"""Data for site/src/traceability.html (brief 116): the specification-to-evidence matrices, computed by flow/trace_v1.py.

    site/data/traceability.json   what the page reads (written by site/export.py)

Nothing is typed here. Every status, count and bound is read by flow/trace_v1.py from the testplans (designs/*/verif/testplan.yaml) and the
committed evidence files they name. The page's own prose holds no number.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


#: the private workflow's working names, in words a visitor can follow (brief 409). Longest first.
PLAIN = [("planner (Session A)", "the project's planning agent"),
         ("the planner accepted", "the project's planning agent accepted"), ("The floor is the planner's", "The floor is the planning agent's"),
         ("queued in _handoff/fpga_agent/vivado_later_queue.md", "queued for later"),
         ("_handoff/fpga_agent/fpga_agent_house_rules.md", "the project's house rules (not public)")]


def plain(value):
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, str):
        for a, b in PLAIN:
            value = value.replace(a, b)
    return value


def build() -> dict:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from flow import trace_v1
    all_ = trace_v1.collect_all()
    for d in all_["designs"]:
        for i in d["items"]:
            i.pop("checks", None)
    import verified                                    # brief 144: each design's verification label, for its panel
    import rationale                                    # brief 264: a rationale for every requirement shown
    for d in all_["designs"]:
        rationale.attach(d["design"], d["requirements"])
    all_["verified"] = {r["path"]: r for r in verified.records()}
    all_ = plain(all_)
    return {"content": all_, "check": all_}
