"""``--reuse on`` (brief 386): the graph's side of reusing a verified library block. The record, the copy and the stage-2 checks are
``flow/reuse.py``, the frozen policy ``agent/core/reuse_policy.py``; this file holds the refusals, the prompt notes and what the run records. Nothing here runs when
the switch is off. docs/reuse.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent.core.prompts import load as _p
from agent.core.reuse_policy import policy as frozen_policy
from flow import reuse

PROMPTS = ("graph/reuse/architect_note", "graph/reuse/rtl_note")
GATE = Path("build") / "reuse" / "gate.json"


def on(cfg: Any) -> bool:
    return getattr(cfg, "reuse", "off") == "on"


def refusals(cfg: Any, scored: bool, vendor: str, design: Path | None = None) -> list[str]:
    """Why a run cannot start with ``--reuse on`` (empty: it can). ``scored``: the run is one the library lookup is withheld from."""
    if not on(cfg):
        return []
    why = []
    if scored:
        why.append("--reuse on is refused in a scored or benchmark run: the library is withheld there, as ip_lookup is")
    if getattr(cfg, "hier", "off") != "off":
        why.append("--reuse on cannot run with --hier on (a frozen block would still need a contract and a block bench)")
    if tuple(cfg.services) != ("req", "design", "verif"):
        why.append("--reuse on needs all three services")
    if cfg.hdl != "sv":
        why.append("--reuse on supports SystemVerilog only")
    if vendor == "quartus":
        why.append("--reuse on is for AMD boards only (the library's entries were built for AMD parts)")
    if design is not None and (design / "project.yaml").is_file():
        why.append("--reuse on cannot run on a managed project (project.yaml)")
    try:
        for name in PROMPTS:
            _p(name)
    except Exception as e:                                   # noqa: BLE001
        why.append(f"--reuse on needs its private prompts: {e}")
    return why


def architect_note() -> str:
    return _p("graph/reuse/architect_note") + "\n" + reuse.catalogue() + "\n" + _exceptions_note(reuse.recorded_entries())


def _exceptions_note(entries: list[str]) -> str:
    notes = reuse.constraint_notes(entries)
    return "\nTiming exceptions of the library's blocks (this holds where another note says otherwise):\n" + "".join(f"- {x}\n" for x in notes) if notes else ""


def stage_note(design: Path, n: int) -> str:
    """What the Designer is told at stage 1 (the entries and how to name one) and, once blocks are copied in, at the stages that write constraints."""
    if n == 1:
        return architect_note()
    return _exceptions_note([b["entry"] for b in reuse.load_record(design).get("blocks") or []])


def rtl_note(design: Path) -> str:
    rec = reuse.load_record(design)
    if not rec:
        return ""
    lines = [f"- {b['block']}: module {b['top']} (library entry {b['entry']}), parameters "
             + ", ".join(f"{k}={v}" for k, v in b["parameters"].items()) for b in rec["blocks"]]
    return _p("graph/reuse/rtl_note") + "\n" + "\n".join(lines) + "\nFrozen files: " + ", ".join(rec["files"]) + "\n" + _exceptions_note([b["entry"] for b in rec["blocks"]])


def approve(rt: Any, n: int, stage_name: str, visit_key: str) -> str | None:
    """After the architecture is approved: copy the declared blocks in, freeze them, and snapshot them with stage 1 so that a rewind
    keeps them. Returns why it could not (the run stops), else None."""
    from agent.core.security import SecurityError
    try:
        rec = reuse.apply(rt.design, rt.session.root)
    except (ValueError, OSError, SecurityError) as e:
        return f"reuse: the approved block could not be copied in: {e}"
    install(rt)
    if rec:
        rt.snaps.take(n, stage_name, note="reused library blocks copied in", key=f"reuse:{visit_key}")
    return None


def copied(design: Path) -> set[str]:
    """The design-relative paths of the copied blocks (empty without the switch)."""
    return set(reuse.load_record(design).get("files") or {})


def install(rt: Any) -> None:
    """Put the frozen-file policy of the design's copies on the session's path jail (or take it off when there are none)."""
    jail = rt.session.jail
    jail.policy = frozen_policy(rt.design)
    if hasattr(rt.session.runner, "ro_paths"):
        rt.session.runner.ro_paths = jail.policy.mounts if jail.policy is not None else None


def stage2_gate(rt: Any, copies_only: bool = False) -> dict:
    """The stage-2 checks; run again at each later stage's gate (the re-tests are then cached, the digests are read anew)."""
    res = reuse.gate(rt.design, rt.session.runner, rt.session.root, copies_only=copies_only)
    (rt.design / GATE).parent.mkdir(parents=True, exist_ok=True)
    (rt.design / GATE).write_text(json.dumps(res, indent=1) + "\n")
    return res


def later_gate(rt: Any, build: dict | None, passed: bool = True) -> dict:
    """Brief 465, stages 3 to 9: the stage-2 checks again, and the timing exceptions the reused blocks need, read from this stage's build. An exception
    that is missing stops the run: the build writes them, so no role can put it right. A build that failed is the stage's own failure (``passed``
    false) and is repaired as ever; only a stage that would pass is stopped for want of the report."""
    res = stage2_gate(rt)
    if not res["ok"] or not (build or {}).get("stages"):
        return res
    base = rt.design / "build" / "base"
    synth = ((build or {})["stages"].get("post_synth") or {}).get("ran") and (base / "exceptions_synth.rpt").is_file()
    if synth or passed:
        missing = reuse.constraints_gate(rt.design, base, root=rt.session.root)
        if missing:
            res = {**res, "ok": False, "fatal": True, "problems": missing}
            (rt.design / GATE).write_text(json.dumps(res, indent=1) + "\n")
    return res


def lines(res: dict) -> list[str]:
    return [f"{p['check']}: {p['block']}: {p['why']}" for p in res.get("problems") or []]


def summary(design: Path) -> dict:
    return reuse.summary(design)


def write_report(design: Path) -> None:
    with (design / "BUILD_NOTE.md").open("a") as f:
        f.write("\n## reused library blocks\n\n" + reuse.summary_text(reuse.summary(design)))
