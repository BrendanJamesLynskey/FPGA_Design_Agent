"""Brief 396: the parts of the independent check that the graph calls (docs/independent_check.md). Kept here so that ``run.py`` changes little.

The judge's two rules are in ``agent/graph/judge_settle.py``; the switches in ``agent/graph/switches.py``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent.core import cocotb_lint
from agent.graph import omission, requirement_record, switches

VACUOUS = "bench cannot fail: "


def _log(rt: Any, event: str, **kw: Any) -> None:
    from agent.graph.run import log_routing_event
    log_routing_event(rt, event, **kw)


def clarify_errors(rt: Any, spec: dict) -> list[str]:
    """Extra lines of the clarify gate. Never raises."""
    if not switches.on(rt.cfg, "omission"):
        return []
    try:
        return omission.spec_errors(rt.design, spec)
    except Exception as e:                                    # noqa: BLE001 (a fault of this check accuses nobody)
        _log(rt, "omission_error", error=f"{type(e).__name__}: {e}"[:300])
        return []


def write_record(rt: Any) -> None:
    """The requirements record, written afresh. Never raises."""
    if not switches.on(rt.cfg, "record"):
        return
    try:
        from agent.graph.spec_schema import load_spec
        rec = requirement_record.write(rt.run_dir, rt.design, load_spec(rt.design / "spec.yaml"))
        _log(rt, "requirements_record", **requirement_record.open_counts(rec))
    except Exception as e:                                    # noqa: BLE001
        _log(rt, "requirements_record_error", error=f"{type(e).__name__}: {e}"[:300])


def stage2_evidence(rt: Any, ev: dict, spec: dict, detail: list) -> None:
    """Puts ``omission`` and ``vacuous_bench`` into the stage-2 evidence."""
    ev.pop("omission", None)
    ev.pop("vacuous_bench", None)
    write_record(rt)
    if "verif" in rt.cfg.services and switches.on(rt.cfg, "vacuous_bench"):
        files = cocotb_lint.bench_cannot_fail(rt.design)
        if files:
            ev["vacuous_bench"] = files
            detail.append("[" + VACUOUS.strip(": ") + "] " + ", ".join(files))
    if not switches.on(rt.cfg, "omission") or not (ev.get("lint") or {}).get("ok"):
        return
    try:
        def run(argv: list[str]) -> tuple[int, str]:
            r = rt.session.runner.run("simulate", argv, rt.session.root, {}, timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        got = omission.design_check(rt.design, rt.session.root, rt.cfg.board, str(spec.get("top") or rt.cfg.name), run)
        ev["omission"] = got
        if "names" in got:                                   # brief 467: read by the requirements report
            from agent.graph import created
            empty = created.record(rt.run_dir, rt.design, got["names"])
            if empty:
                _log(rt, "created_names_not_counted", names=empty[:20])
        if got["not_checked"]:
            _log(rt, "omission_not_checked", why=got["not_checked"][:200])
        detail += [f"[{p}]" for p in got["problems"]]
    except Exception as e:                                    # noqa: BLE001
        _log(rt, "omission_error", error=f"{type(e).__name__}: {e}"[:300])


def stage2_fails(ev: dict) -> tuple[list[str], list[str]]:
    """``(failing lines, gate names)`` that these checks add to the stage-2 gate."""
    lines, gates = [], []
    if ev.get("vacuous_bench"):
        lines.append(VACUOUS + "no test of " + ", ".join(ev["vacuous_bench"]) + " can fail, whatever the design does")
        gates.append("vacuous_bench")
    if (ev.get("omission") or {}).get("problems"):
        lines += ev["omission"]["problems"]
        gates.append("omission")
    return lines, gates


def summary(rt: Any) -> dict:
    """``requirements_open``: what still waits for a person, for the run's summary."""
    rec = requirement_record.load(rt.run_dir) if switches.on(rt.cfg, "record") else None
    if rec is None:
        return {}
    return {"requirements_open": {**requirement_record.open_counts(rec), "record": str(Path(requirement_record.folder(rt.run_dir)) / "record.html")}}
