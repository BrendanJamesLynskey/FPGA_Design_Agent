"""The stage machine of docs/methodology.md ("The agent's stage machine") plus the V-stages of
docs/verification.md, as data and pure functions. The graph moves on only when :func:`exit_check` passes on
the flow's own gate output (never on the model's judgement); a failure goes to :func:`route_failure`, the
earliest stage that owns the cause.

No model calls here: everything is decided from tool results (``gates.json``, ``verif_gates.json``, the tools'
``ok`` flags), so CI tests it with recorded results.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from typing import Any

from agent.core import cut
from agent.core.session import STAGES
from agent.graph.repair import verif_failures


@dataclass(frozen=True)
class Stage:
    n: int
    name: str
    tools: tuple[str, ...]            # core tools the stage's sub-agent may call (plus read/write/list/search)
    gates: tuple[str, ...]            # what exit_check requires (names below)
    loops_to: tuple[int, ...]         # stages a failure here may route to, earliest first
    limits: dict[str, float] = field(default_factory=dict)   # turns, seconds, usd per visit


FILES = ("read_file", "write_file", "list_files", "search_docs", "load_skill")
_L = {"turns": 30, "seconds": 1800, "usd": 0.40}

MACHINE: tuple[Stage, ...] = (
    Stage(0, "clarify", FILES, ("spec_signed",), (), {"turns": 20, "seconds": 900, "usd": 0.20}),
    Stage(1, "board-and-device-planning", (*FILES, "board_constraints", "check_constraints", "gates", "check", "gt_plan", "ip_lookup"),
          ("arch_note", "arch_yaml", "inventory"), (0,), _L),
    Stage(2, "rtl-design-creation", (*FILES, "lint", "simulate", "formal", "gates", "check", "gt_plan"),
          ("arch_approved", "lint", "model_contract", "simulate", "standards_rtl", "constants", "verif_v3", "stage_rtl", "customer_reqs", "report_gates"), (0, 1, 3),   # brief 309: 3, a report-gate finding the XDC fixes
          {"turns": 80, "seconds": 3600, "usd": 0.80}),      # 05g: 60 -> 80, the tests role keeps a reserve (run.ROLE_TURN_RESERVE)
    # brief 329 (D): 30 -> 40 turns. 326's p5 r4 used 30 of 30 and passed on its last turn; p6 r4 used 31 of 30 and ended with "I'll build again". Both were a constraints
    # visit that was converging, not looping; turns, not seconds or dollars, ended them. Seconds and dollars are unchanged.
    Stage(3, "constraints", (*FILES, "board_constraints", "check_constraints", "build", "gates", "report", "check", "gt_plan"), ("constants", "constraints_post_synth", "report_gates"), (2,),
          {**_L, "turns": 40}),   # f2-stage3-io: + report
    Stage(4, "synthesis", (*FILES, "build", "gates", "report", "check"), ("stage_post_synth", "standards_post_synth", "report_gates"), (1, 2, 3), _L),
    Stage(5, "implementation", (*FILES, "build", "gates", "report", "check"), ("stage_post_place", "stage_post_route", "report_gates"), (6,), _L),
    Stage(6, "timing-closure", (*FILES, "build", "gates", "report", "check"), ("timing", "report_gates"), (3, 2, 5), _L),
    Stage(7, "power-closure", (*FILES, "build", "gates", "report", "check"), ("power", "report_gates"), (2, 0), _L),
    Stage(8, "drc-closure", (*FILES, "build", "gates", "report", "check"), ("drc", "report_gates"), (3, 2), _L),
    Stage(9, "configuration-and-debug", (*FILES, "build", "gates", "report", "check", "program", "bringup"),
          ("bitstream_base", "bitstream_ila", "bringup_ready", "bringup", "signoff", "customer_reqs", "report_gates"), (6, 2, 0), {"turns": 45, "seconds": 3600, "usd": 0.40}),   # 05g: 30 -> 45, 15 held for the tests role
)
assert tuple(s.name for s in MACHINE) == STAGES

#: Brief 334: turns kept for the last stage, on top of the run's turn cap. 331's p6 r5 had used 343 of its 360 turns when it reached stage 9; the stage's role was
#: allowed 2 turns, then 0 four times, and no bring-up guide was written. Stages 0 to 8 may use the cap and not a turn of the reserve; stage 9 may use what is
#: left of the cap and the reserve. The size is from the runs that reached the stage-9 pause (307, 310, 326: 11 to 22 turns there, the largest 22 for p6 r2) plus
#: about a third: 30. An approved architecture change request adds no turns (decision in reports/334): r5 spent two and still reached stage 9 with 17 of its cap left.
FINAL_STAGE = 9
FINAL_STAGE_TURN_RESERVE = 30

RUN_LIMITS = {"turns": 300, "seconds": 6 * 3600, "usd": 3.00, "visits_per_stage": 4}

# 07a2 fix 4: stage 2 (verification) is the one stage whose single visit can spend many minutes in the simulator, and it
# repairs three roles (model, tests, RTL), so it gets more visits than the rest. Run 4's Icarus runs took ~6 min each and
# used up four visits while every repair was converging. Chosen over "count tool-error visits separately": a visit that
# ends in a tool error is not reliably told from one that ends in the agent's own failure, and a per-stage number is
# plain, testable, and bounded by the stage's turn and USD limits anyway.
STAGE_VISITS = {0: 5, 2: 6}

# brief 329 (C): one of stage 2's visits is held in reserve for a cause that a LATER stage sends back to it. 326's p6 r4 spent all six on its own loop (it passed on the
# sixth); the constraints stage then found a real problem the RTL owned, sent it back, and the router refused it ("stage 2 has no visits left (6 of 6 used)") although the
# change the later stage made was right. Stage 2's own loop (its failure sends it to stage 2 again) may use ``visit_limit - reserve``; only an entry routed in from another
# stage may use the last one. The router still refuses a route to a stage whose total is used (``run.route_exhausted_stop``), so the reserve is spent once.
# Brief 339: stage 0 (clarify) has the same reserve (5 in all, its own loop 4). 333's p1, p2 and p4 spent the four on the Clarifier's own spec checks (compound
# requirements), then stage 2's customer gate named interview answers that were not linked, and the router refused the route ("4 of 4 used").
STAGE_RESERVED_VISITS = {0: 1, 2: 1}


def visit_limit(stage: int, run_limits: dict) -> int:
    """How many times ``stage`` may be entered: the run's ``visits_per_stage``, or the stage's own number when larger."""
    base = int(run_limits["visits_per_stage"])
    return max(base, STAGE_VISITS.get(stage, 0)) if base >= RUN_LIMITS["visits_per_stage"] else base

def entry_limit(stage: int, run_limits: dict, routed_in: bool) -> int:
    """The number of entries ``stage`` allows for this entry: the whole :func:`visit_limit` for an entry routed in from another stage, and the limit less the stage's reserve
    (``STAGE_RESERVED_VISITS``) for an entry from the stage's own loop. A run with an explicit lower cap (``visits_per_stage`` below the default) has no reserve inside it."""
    total = visit_limit(stage, run_limits)
    if routed_in or int(run_limits["visits_per_stage"]) < RUN_LIMITS["visits_per_stage"]:
        return total
    return max(1, total - STAGE_RESERVED_VISITS.get(stage, 0))


#: Brief 234: the run turn cap scales with the design's size, measured in architecture blocks. A turn is one model call. From the 224 arm
#: (small designs of 4 to 6 blocks): the clean pass to stage 9 took 183 turns for 5 blocks (p4 run 2, 37 per block); runs that looped
#: used 169 to 300 (49 to 60 per block). So 60 per block covers a looping run and the floor stays the old 300. The ceiling is 15
#: blocks; the USD cap (not this one) is what limits a big design's spend.
TURNS_PER_BLOCK = 60
MAX_RUN_TURNS = 900


def run_turn_cap(blocks: int) -> int:
    """The run's turn cap for a design of ``blocks`` architecture blocks: ``max(300, 60 * blocks)``, at most 900."""
    return min(MAX_RUN_TURNS, max(int(RUN_LIMITS["turns"]), TURNS_PER_BLOCK * int(blocks)))


def visits_after_route(visits: dict, n: int, target: int) -> dict:
    """Brief 234: the visit counts after stage ``n`` failed and was routed back to ``target`` (< n).

    The stages the loop passes again (``target`` + 1 .. ``n`` - 1) start from zero: their earlier visits were spent repairing a
    failure the later stage's change has now replaced, and entering them again is a re-check, not another repair attempt (p4 run 1,
    20261125-174731-a2e5: stage 3 used its four visits on constraints, passed, then stage 4 sent the run back through stage 3 and the
    fifth entry was refused before any gate ran). The two stages that are the loop itself keep their counts: ``n`` (the one that
    failed) and ``target`` (the one asked to change what failed). So a loop that does not converge still ends: the highest stage in
    any cycle is only reset by a failure of a still higher stage, which is not in the cycle, so its count only grows, and a route
    back to one stage (brief 213's run, stage 2 to stage 1 four times) still stops on that stage's limit. A forward move or a retry
    of the same stage changes nothing."""
    if target >= n:
        return dict(visits)
    return {k: v for k, v in visits.items() if not target < int(k) < n}


def visits_after_arch_change(visits: dict, n: int) -> dict:
    """Brief 319: the visit counts after stage ``n`` (2 or later) asked for a change to the approved architecture and the run went back to stage 1. As for a
    route back (:func:`visits_after_route`), the stages in between start from zero; and stage 1 itself starts from zero too: its earlier visits repaired the
    architecture and constraints as they were, the request replaces that plan, and the re-entry (the change, its approval, the repairs the changed plan needs)
    gets the stage's whole limit (310's p6 run 2 spent two visits before the request and stopped on the fifth, three entries after it). Stage ``n`` keeps its count, and
    a loop of requests is ended by their own cap (``flow.architecture.ARCH_CHANGE_CAP``), not by stage 1's limit."""
    out = visits_after_route(visits, n, 1)
    out.pop("1", None)
    return out


def visits_after_spec_return(visits: dict, n: int, target: int) -> dict:
    """Brief 229: the visit counts after a spec return from stage ``n`` (rewound to ``target``). A spec return is not a failure: the visit it happened in
    is given back (stage ``n`` loses that one count), and the stages the rewind passes again start from zero as in :func:`visits_after_route`; so does the stage it
    rewinds to (live planted run of brief 253: stage 1 had used two visits before the return and was refused on its fifth, three entries after it). The cap on
    spec returns (``agent.graph.specreturn``) is what ends a loop of returns, never a stage's visit limit."""
    out = visits_after_route(visits, n, target) if target < n else dict(visits)
    if target < n:
        out.pop(str(target), None)     # brief 253: the stage rewound to also starts from zero: its earlier visits repaired failures of the requirements as they were
    k = str(n)
    if out.get(k, 0) > 0:
        out[k] = out[k] - 1
    return out


# gate name -> the stage names in flow/gates.py output it reads
_FLOW_STAGES = {"stage_rtl": ["rtl"], "stage_post_synth": ["post_synth"], "stage_post_place": ["post_place"],
                "stage_post_route": ["post_route"], "constraints_post_synth": ["post_synth"],
                "bitstream_base": ["bitstream"]}
_ROUTE_RULES = {"setup", "hold", "pulse_width"}
# brief 20: the exception check (flow/exceptions_check.py) joins the constraints and timing gates where the build has it
_EDGE_GATES = ("post_synth_async_inputs_synchronised", "post_synth_crossing_resets_paired")      # flow/edge_checks.py: both are mended in the RTL, whatever names the text holds
#: brief 515: the pin checks (flow/pin_checks.py): a read taken too early and a pin that can glitch or fight are mended in the RTL
_PIN_GATES = ("post_synth_serial_reads_in_time", "post_synth_pins_driven_cleanly", "serial_reads_in_time")
#: brief 514: the clock-mux check (flow/clock_mux_check.py) after synthesis and after routing; a LUT on a clock or a chain past the cascade ring is mended in the RTL,
#: every other blocking code in the constraints
_MUX_GATES = {"post_synth": "post_synth_clock_mux_clean", "post_route": "clock_mux_clean"}
_EXC_GATES = {"post_synth": "post_synth_exceptions_clean", "post_route": "exceptions_clean"}
# brief 20 part B: the I/O check (flow/io_check.py) likewise
_IO_GATES = {"post_synth": "post_synth_io_constraints_clean", "post_route": "io_timing_clean"}


def _with_exceptions(gates: dict | None, flow_stage: str, only: set[str]) -> set[str]:
    st = ((gates or {}).get("stages") or {}).get(flow_stage) or {}
    have = st.get("gates") or {}
    return only | {n for n in (_EXC_GATES[flow_stage], _IO_GATES[flow_stage], _MUX_GATES[flow_stage]) if n in have}


def io_text(st: dict) -> str:
    """The failing findings of a stage's I/O check, one clause each (rule, XDC file:line, the finding)."""
    fails = ((st.get("io_timing") or {}).get("failures") or [])
    out = []
    for f in fails:
        where = f"{f['file']}:{f['line']}" if f.get("file") else ""
        out.append(" ".join(x for x in (f["rule"], where, (f.get("text") or ""), cut.clip(f.get("message") or "", cut.FIELD_CHARS)) if x))
    return cut.listed(out, cut.INNER_CHARS, "; ")


def exceptions_text(st: dict) -> str:
    """The failing exceptions of a stage's exception check, one clause each (rule, XDC file:line, Vivado's text)."""
    fails = ((st.get("exceptions") or {}).get("failures") or [])
    out = []
    for f in fails:
        where = f"{f['file']}:{f['line']}" if f.get("file") else (f"position {f['position']}" if f.get("position") else "")
        viv = f.get("vivado") or {}
        msg = viv.get("message") or viv.get("detail") or " ".join(f"{k}={v}" for k, v in viv.items() if v)
        out.append(" ".join(x for x in (f["rule"], where, (f.get("text") or ""), cut.clip(msg, cut.FIELD_CHARS)) if x))
    return cut.listed(out, cut.INNER_CHARS, "; ")
_POWER_RULES = {"power_junction_ok"}
_DRC_RULES = {"drc_clean", "cdc_no_critical", "methodology_no_critical"}


def _stage_pass(gates: dict | None, flow_stage: str, only: set[str] | None = None,
                skip: set[str] | None = None, label: str | None = None) -> tuple[bool, list[str]]:
    """``label`` names the build when it is not the base one (68F: "bitstream: did not run" alone did not say which
    build; the base build's own record had passed). The wording keeps "did not run": ``classify`` reads it."""
    st = ((gates or {}).get("stages") or {}).get(flow_stage) or {}
    if (gates or {}).get("vendor") == "quartus":
        q = _quartus_view(gates, flow_stage, st, only)
        if isinstance(q, tuple):
            return q
        only = q
    if not st.get("ran"):
        who = f"{flow_stage} ({label})" if label else flow_stage
        err = (gates or {}).get("error")
        return False, [f"{who}: did not run" + (f" (its gates record is unreadable: {str(err)[:160]})" if err else
                                                 " (no gates record)" if not gates else
                                                 f" (the gates record has no {flow_stage} stage: that build was not run, or it was refused)" if flow_stage not in ((gates or {}).get("stages") or {}) else
                                                 f" (the {flow_stage} stage is in the gates record but not marked as run)")]
    g = st.get("gates") or {}
    if only is not None and not only <= set(g):
        return False, [f"{flow_stage}:{n} missing" for n in sorted(only - set(g))]
    bad = [f"{flow_stage}:{n}" for n, ok in g.items()
           if (only is None or n in only) and not (skip and n in skip) and not ok]
    if (gates or {}).get("vendor") == "quartus":
        bad = [b + _quartus_why(gates, st, b.split(":", 1)[1]) for b in bad]
    if st.get("unconstrained_ports"):          # 05g follow-up: the repair visit sees WHICH ports, not only the gate's name
        from flow.gates import unconstrained_text
        why = "".join(f"; {p} has a false path and no input delay: {w}" for p, w in (st.get("false_path_inputs") or {}).items())      # brief 519: what each lacks
        why += "".join(f"; {p} has a false path and no output delay: {w}" for p, w in (st.get("false_path_outputs") or {}).items())      # brief 531: the declaration that answers it
        bad = [b + (f" ({unconstrained_text(st['unconstrained_ports'])}{cut.clip(why, cut.INNER_CHARS)})" if "unconstrained" in b else "") for b in bad]
    if st.get("exceptions"):                   # brief 20: which exception, where in the XDC, and Vivado's words
        bad = [b + (f" ({exceptions_text(st)})" if b.endswith("exceptions_clean") else "") for b in bad]
    if st.get("resets"):                       # brief 71: which reset rule, where, and the one-line fix
        rs_ = st["resets"]
        txt = cut.listed([f"{f['rule']} {f['code']} {f['where']}: {f['message']}" + (f"; fix: {f['fix']}" if f.get("fix") else "") for f in rs_.get("findings") or []], cut.INNER_CHARS, "; ") \
            or str(rs_.get("why", ""))[:200]
        bad = [b + (f" ({txt})" if b.endswith("resets_clean") else "") for b in bad]
    edge = st.get("edge") or {}                # brief 500: which input or crossing, and what is wrong with it
    bad = [b + (f" ({edge.get('error') or cut.listed([f['code'] + ' ' + f['message'] for f in (edge.get(b.split(':', 1)[1]) or {}).get('findings') or []], cut.INNER_CHARS, '; ')})"
                if edge and b.endswith(_EDGE_GATES) else "") for b in bad]
    pins = st.get("pins") or {}                # brief 515: which pin, what is wrong with it, and with what numbers
    bad = [b + (f" ({pins.get('error') or cut.listed([f['code'] + ' ' + f['message'] for f in (pins.get(b.split(':', 1)[1]) or {}).get('findings') or []], cut.INNER_CHARS, '; ')})"
                if pins and b.endswith(_PIN_GATES) else "") for b in bad]
    mux = (st.get("clock_mux") or {}).get("findings") or []       # brief 514: which mux, which clocks, what is hidden, and the constraint to write
    if mux:
        bad = [b + (f" ({cut.listed([f['code'] + ' ' + f['where'] + ': ' + f['message'] for f in mux], cut.INNER_CHARS, '; ')}; rule {mux[0]['rule']}: {mux[0]['fix']})"
                    if b.endswith("clock_mux_clean") else "") for b in bad]
    if st.get("io_timing"):                    # brief 20 part B: which delay, where in the XDC, and why
        bad = [b + (f" ({io_text(st)})" if b.endswith(("io_timing_clean", "io_constraints_clean")) else "") for b in bad]
    xp = (gates or {}).get("xprobe")           # brief 18: present only for a build run with FDA_XPROBE=1
    if xp and not xp.get("error"):
        for b in list(bad):
            kind = {"post_route:setup": "setup", "post_route:hold": "hold"}.get(b)
            bad += [f"cross-probe: {p['text']}" for p in xp.get("paths", []) if kind and p["kind"] == kind][:2]
    return not bad, bad


# --- brief 352: a gates record of the Quartus back end (``vendor: quartus``) -------------------------------------------------------------------
# A check that vendor cannot make is in the record's ``not_judged`` with the reason. It is neither a pass nor a failure: the stage is judged on the gates that exist,
# and ``not_judged_lines`` puts every such check in the run summary and on the stage 9 page. A Vivado record has no ``vendor`` key and takes none of these paths.

_CURRENT = "build_matches_design"         # agent/core/tools.py CURRENT_GATE: every stage that reads a Quartus build needs it
#: Quartus critical warnings whose fix is a constraint or a port name: no location for a pin, no SDC read, a clock with no constraint
_CONSTRAINT_WARNINGS = {"169085", "332012", "332060"}


def _quartus_view(gates: dict, flow_stage: str, st: dict, only: set[str] | None) -> "tuple[bool, list[str]] | set[str] | None":
    """The gates of ``only`` this record can judge, or the stage's whole result when the vendor has no such stage: the RTL stage is judged by the synthesis
    that includes the elaboration, a separate placement stage by the routed result (stage 5 judges both)."""
    stages = gates.get("stages") or {}
    if not st.get("ran"):
        ps = stages.get("post_synth") or {}
        if flow_stage == "rtl" and ps.get("ran"):
            ok = bool((ps.get("gates") or {}).get("post_synth_analysis_ok"))
            return ok, [] if ok else ["rtl: synthesis failed" + _quartus_why(gates, ps, "post_synth_analysis_ok")]
        if flow_stage in (gates.get("no_counterpart_stages") or {}) and (stages.get("post_route") or {}).get("ran"):
            return True, []
    dark = set(gates.get("not_judged") or {})
    have = st.get("gates") or {}
    return only if only is None else {n for n in only if n not in dark or n in have} | ({_CURRENT} & set(have))


def _quartus_why(gates: dict, st: dict, gate: str) -> str:
    """What the record says about a failed gate, for the repair visit."""
    found = ((st.get("structure") or {}).get("findings") or {}).get(gate) or (st.get("findings") or {}).get(gate)
    if gate == _CURRENT:
        found = st.get("not_current")
    if found:
        return " (" + cut.listed([cut.clip(str(x), cut.FIELD_CHARS) for x in found], cut.INNER_CHARS, "; ") + ")"
    pins = st.get("pins") or {}
    text = {"post_synth_analysis_ok": [f"{e.get('id')}: {e.get('text')}" for e in gates.get("errors") or []],
            "no_critical_warnings": [f"{c.get('id')}: {c.get('text')}" for c in st.get("critical_warnings") or []],
            "pins_assigned": ["not in the board's pin list: " + cut.listed(pins["unassigned_ports"], cut.FIELD_CHARS, ", ")] if pins.get("unassigned_ports") else list(pins.get("unplaced") or []),
            "post_route_clocks_defined": [m.get("text") for m in (st.get("clocks") or {}).get("messages") or []]}.get(gate)
    if text is None and "unconstrained" in gate:
        text = [f"{k} {v[0]}" for k, v in (st.get("unconstrained_paths") or {}).items() if any(v)]
    return " (" + cut.listed([cut.clip(str(x), cut.FIELD_CHARS) for x in text], cut.INNER_CHARS, "; ") + ")" if text else ""


def not_judged_lines(ev: dict[str, Any]) -> list[dict[str, str]]:
    """``[{check, why}]``: every check a Vivado run is judged on that this run was not, by name; empty for a Vivado run."""
    g = ev.get("gates_base") or {}
    if g.get("vendor") != "quartus":
        return []
    rows = [{"check": k, "why": str(v)} for k, v in (g.get("not_judged") or {}).items()]
    rows += [{"check": r["id"], "why": str(r.get("why_not_run") or "")} for r in (ev.get("standards") or {}).get("rules") or [] if r.get("status") == "not_judged"]
    br = ev.get("bringup") or {}
    if not br:
        rows.append({"check": "board bring-up", "why": "not run: it starts only after a person approves programming this .sof"})
    elif br.get("pass") is not True:
        rows.append({"check": "board bring-up", "why": f"did not pass at {br.get('failed_step')}: see the bring-up record"})
    return rows + [
        {"check": "power and operating conditions on the board", "why": "no power estimate is made on this back end, and its bring-up reads no temperature or voltage"},
        {"check": "debug build (ILA)", "why": "not available: the Quartus back end has no debug build (no Signal Tap variant), so nothing inside the FPGA can be captured"},
        {"check": "resource use against the architecture's prediction", "why": "the predictions are in Vivado's units (LUTs, block RAM tiles); not compared with logic elements and M9K blocks"},
        {"check": "synthesis report rules (RPT-LL-02, RPT-CS-02, RPT-LOG-03)", "why": "they read Vivado's timing, control-set and synthesis reports"},
    ]


def rtl_record_line(rec: dict) -> str:
    """Brief 325: the failing line of a stage 2 that has no RTL-stage record: why, and the tool call that makes it. 324's runs read the bare "did not run" as
    a clock problem and edited constraints for six visits; the record needs no constraints and has nothing to do with clocks."""
    return (f"rtl: did not run: {rec.get('why')}. This record is made by the RTL elaboration, the tool call build(until=\"rtl\") (the harness runs it itself "
            f"once lint passes); it is not a clock, constraint or simulation problem, and lint, simulate and check do not fill it")


def standards_stage(res: dict | None, stage: str) -> tuple[bool, list[str]]:
    """The failing rules of the design-standards checker (flow/standards_check.py) for one stage, one line per finding.
    A checkable rule that did not run counts as failed."""
    if not res or "rules" not in res:
        return False, ["standards: the checker produced no result"]
    why = []
    for r in res["rules"]:
        if r.get("stage") != stage:
            continue
        if r["status"] == "fail":
            why += [x if x.startswith("standards ") else f"standards {r['id']}: {x}" for x in
                    cut.capped([f"standards {r['id']}: {f['file']}:{f['line']}: {f['message']}" for f in r["findings"]])]
        elif r["status"] == "not_run":
            why.append(f"standards {r['id']}: not checked ({r.get('why_not_run')})")
    return not why, why


def signoff_failures(v: dict | None) -> tuple[bool, list[str]]:
    """Sign-off: every proof method has passing evidence (flow/verif_gates.py traceability table)."""
    so = ((v or {}).get("stages") or {}).get("SIGNOFF")
    if not so:
        return False, ["sign-off: the verification gates produced no traceability table"]
    if so.get("pass"):
        return True, []
    rows = [r for r in (v.get("traceability") or []) if r.get("replacement_result", r["result"]) != "pass"]
    return False, cut.capped([f"sign-off: {r['requirement']} {r['method']} {r['artefact']}: {r.get('replacement_result', r['result'])} ({r['detail']})" for r in rows])


def constants_stage(c: dict | None) -> tuple[bool, list[str]]:
    """The derived-constants gate (brief 82P4; flow/derived_constants.py, rule HDL-ORC-01). A blocking finding (a design ID
    bound to a value that contradicts the spec's quoted ID, a ``create_clock`` period that contradicts the board file) fails
    the stage. Advice findings (an unresolved binding, a spec identity word with no matching literal) never fail it. An
    evidence record with no ``constants`` key (the check was not run, or errored) does not fail: the check is a gate on a
    contradiction it found, not on its own availability; the run record says whether it ran."""
    if not c:
        return True, []
    fs = [f for f in (c.get("findings") or []) if f.get("blocking")]
    return not fs, [f"constants {f['code']} {f.get('where', '')}: {f['message']}" + _spec_holder_tag(c, f) for f in fs]


def portable_stage(p: dict | None) -> tuple[bool, list[str]]:
    """The portable gate (brief 268, rules HDL-PORT-01 to HDL-PORT-06, flow/checks/portable.py): with ``rtl.target: portable`` a blocking finding of the
    ``portable`` or ``portable_synth`` check fails stage 2. ``ev["portable"]`` exists only for a portable run, so a default run has no such gate."""
    if not p:
        return True, []
    fs = [f for f in (p.get("findings") or []) if f.get("blocking") and "waived" not in f]
    return not fs, [f"portable {f['code']} {f.get('where', '')}: {f['message']}" + (f" Fix: {f['fix']}" if f.get("fix") else "") for f in fs]


def _spec_holder_tag(c: dict, f: dict) -> str:
    """Brief 82P6: a CONST-ID-01 that persisted into a later visit, whose wrong value is also in spec.yaml, is the clarify stage's
    to fix (spec.yaml is its output): the failure text says so and ``classify`` routes it to stage 0."""
    if (f.get("code") == "CONST-ID-01" and c.get("persisted")
            and any(h.get("role") == "spec" for h in (f.get("holders") or []))):
        return " [the wrong value is also held by spec.yaml, which the clarify stage owns]"
    return ""


#: brief 209a: the report checks (brief 204a) that block. Their findings are the check suite's own (``flow.checks``); every other
#: finding of those checks is an advisory and never blocks.
REPORT_GATE_CODES = ("RPT-LL-02", "RPT-CS-02", "RPT-LOG-03")


def report_gates_stage(r: dict | None) -> tuple[bool, list[str]]:
    """The report gate (brief 209a): a blocking RPT-LL-02 (a setup path that fails even with no net delay: the design cannot close at
    this clock), RPT-CS-02 (control sets over 15 % of capacity) or RPT-LOG-03 (a generic the build sets that the top lacks) sends
    the run back to the Designer, with the finding's own text as the failure. ``r`` is ``agent.graph.run.report_gates_eval``'s
    record; ``None`` (the checks did not run, or the build wrote no synthesis report) is not a failure: like the constants gate it
    is a gate on a finding, not on its own availability. Advisories are in ``r['advisories']`` for the Designer's feedback only."""
    if not r:
        return True, []
    fs = [f for f in (r.get("findings") or []) if f.get("blocking") and f.get("code") in REPORT_GATE_CODES]
    return not fs, [f"report gate {f['code']} {f.get('where', '')}: {f.get('message', '')}" + (f" Fix: {f['fix']}" if f.get("fix") else "")
                    for f in fs]


def failed_gates(stage: Stage, ev: dict[str, Any]) -> list[str]:
    """Brief 246: the names of the gates of ``stage`` that fail on ``ev`` (each gate checked on its own), in the stage's order. For a standards gate the
    failing rule ids are appended (``standards_rtl:STD-RST-01``), so two different rules do not look like the same failure. Used for the failure signature."""
    names: list[str] = []
    for g in stage.gates:
        try:
            ok, why = exit_check(dataclasses.replace(stage, gates=(g,)), ev)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if ok:
            continue
        ids = sorted({m for w in why for m in re.findall(r"\bstandards (STD-[A-Z]+-\d+)", str(w))}) if g in ("standards_rtl", "standards_post_synth") else []
        names.append(g + (":" + ",".join(ids) if ids else ""))
    return names


def exit_check(stage: Stage, ev: dict[str, Any]) -> tuple[bool, list[str]]:
    """``ev`` holds the latest tool results the graph collected in this stage: ``spec`` (parsed spec.yaml),
    ``signed_off`` (bool, from the review/interview), ``lint``/``simulate`` (tool results), ``gates_base`` /
    ``gates_ila`` (flow/gates.py JSON), ``verif`` (verif_gates JSON), ``bringup`` (bring-up JSON), ``arch`` (bool,
    the architecture note exists), ``inventory`` (check_constraints result). Returns (pass, failures)."""
    fails: list[str] = []
    for g in stage.gates:
        ok, why = True, []
        if g == "spec_signed":
            spec = ev.get("spec") or {}
            errs = list(ev.get("spec_errors") or [])
            ok = bool(spec) and not spec.get("open_questions") and bool(ev.get("signed_off")) and not errs
            why = [] if ok else (errs or ["spec.yaml missing, has open questions, or not signed off"])
        elif g == "arch_note":
            ok, why = bool(ev.get("arch")), ["no architecture note (ARCHITECTURE.md)"]
        elif g == "arch_yaml":
            r = ev.get("arch_check") or {}
            ok, why = bool(r.get("ok")), ["architecture.yaml: " + e for e in (r.get("errors") or ["not checked"])]
        elif g == "arch_approved":
            a = ev.get("arch_approval") or {}
            ok, why = bool(a.get("ok")), ["architecture not approved: " + str(a.get("why") or "no approval record")]
        elif g in ("standards_rtl", "standards_post_synth"):
            ok, why = standards_stage(ev.get("standards"), "rtl" if g == "standards_rtl" else "post_synth")
        elif g == "signoff":
            ok, why = signoff_failures(ev.get("signoff"))
        elif g == "constants":
            ok, why = constants_stage(ev.get("constants"))
        elif g == "customer_reqs":                       # brief 332: every customer requirement reaches the spec and a test, or the run says so
            c = ev.get("customer_reqs") or {}
            ok, why = bool(c.get("ok", True)), list(c.get("problems") or [])
        elif g == "report_gates":
            ok, why = report_gates_stage(ev.get("report_gates"))
        elif g == "inventory":
            r = ev.get("inventory") or {}
            ok, why = bool(r.get("ok")), ["check_constraints failed"]
        elif g == "model_contract":
            c = ev.get("contract") or {}
            ok, why = bool(c.get("ok")), ["model contract: " + cut.log(str(c.get("error") or "not checked"), cut.FIELD_CHARS)]
        elif g in ("lint", "simulate"):
            ok, why = bool((ev.get(g) or {}).get("ok")), [f"{g} not passing"]
            if g == "simulate" and (ev.get(g) or {}).get("kind") == "time_limit":     # brief 355: say what it was; nothing disagreed
                from agent.core.cross_check import line
                why = ["simulate: " + line(ev[g].get("cross_check"))]
                if c := ev[g].get("cut"):                                    # brief 463: the first simulator's run, or one with failures, was cut
                    why = [f"simulate: cut at its {c.get('limit_s', 0):.0f} s wall-clock limit with {len(c.get('failed') or [])} test(s) failed"]
            elif g == "simulate" and (ev.get(g) or {}).get("not_run"):       # brief 412
                why = [f"simulate: did not run: {ev[g]['not_run']}"]
        elif g == "verif_v3":
            v = ev.get("verif") or {}
            need = ev.get("verif_level") or "V3"
            ok = (v.get("reached") or "") >= need and v.get("reached") is not None
            why = verif_failures(v, need) or [f"verification at {v.get('reached')!r}, needs {need}"]
        elif g == "constraints_post_synth":
            ok, why = _stage_pass(ev.get("gates_base"), "post_synth",
                                  only=_with_exceptions(ev.get("gates_base"), "post_synth",
                                                        {"post_synth_no_unconstrained_endpoints",
                                                         "post_synth_methodology_no_critical"}))
        elif g == "timing":
            # brief 308: stage 5 sends every post-route gate failure here (classify: "timing"), so this stage reads every post-route gate except the
            # ones stages 7 (power) and 8 (drc) own. It read only _ROUTE_RULES and the exception/I-O gates before, so a stage-5 failure on another
            # gate (post_route_bus_skew_met) passed here untouched and the run went on to the programming pause.
            ok, why = _stage_pass(ev.get("gates_base"), "post_route", skip=_POWER_RULES | _DRC_RULES)
        elif g == "power":
            ok, why = _stage_pass(ev.get("gates_base"), "post_route", only=_POWER_RULES)
            if ok and ev.get("power_ok") is False:
                ok, why = False, ["power_ok failed for the board's power source"]
        elif g == "drc":
            ok1, w1 = _stage_pass(ev.get("gates_base"), "post_synth", only={"post_synth_drc_clean"})
            ok2, w2 = _stage_pass(ev.get("gates_base"), "post_route", only=_DRC_RULES)
            ok, why = ok1 and ok2, w1 + w2
            gb = ev.get("gates_base") or {}
            if gb.get("vendor") == "quartus":            # brief 352: the clock, reset and structure rules that vendor has are judged here too
                from flow.quartus.structure import GATES as _QS
                have = set(((gb.get("stages") or {}).get("post_synth") or {}).get("gates") or {})
                ok3, w3 = _stage_pass(gb, "post_synth", only=set(_QS) & have)
                ok, why = ok and ok3, why + w3
                if not ((gb.get("stages") or {}).get("post_route") or {}).get("ran"):
                    ok, why = False, why + ["post_route: did not run"]
        elif g == "bitstream_ila":
            ok, why = _stage_pass(ev.get("gates_ila"), "bitstream", label="debug build with the ILA")
        elif g == "bringup_ready":
            r = ev.get("bringup_ready") or {}
            ok = bool(r.get("ok"))
            why = ["bring-up artefacts: " + p for p in (r.get("problems") or ["not checked"])]
        elif g == "bringup":
            b = ev.get("bringup") or {}
            ok = b.get("pass") is True
            why = [f"bring-up failed at {b.get('failed_step')!r}" + (f": {b['why']}" if b.get("why") else "")]
        elif g in _FLOW_STAGES:
            ok, why = _stage_pass(ev.get("gates_base"), _FLOW_STAGES[g][0])
            if g == "stage_rtl" and not ok and ev.get("rtl_record") and any(w.startswith("rtl: did not run") for w in why):
                why = [rtl_record_line(ev["rtl_record"])] + [w for w in why if not w.startswith("rtl: did not run")]       # brief 325
            if g == "stage_post_synth" and not ok:
                st = ((ev.get("gates_base") or {}).get("stages") or {}).get("post_synth") or {}
                if st.get("resource_sanity") and not st["resource_sanity"]["pass"]:
                    from flow.architecture import resource_failures
                    why = why + resource_failures(st["resource_sanity"])
            if g == "stage_post_synth" and ev.get("plan_fails"):      # closure-loop hook: a planned DSP/BRAM not inferred
                ok, why = False, why + list(ev["plan_fails"])
        else:
            raise KeyError(g)
        if not ok:
            fails += why
    if stage.n == 2 and ev.get("portable"):              # brief 268: only a portable run has the evidence, so a default run is unchanged
        ok, why = portable_stage(ev["portable"])
        if not ok:
            fails += why
    if stage.n in (1, 2):                                  # brief 382: only a --hier on run has this evidence
        from agent.graph.hier import gate_lines
        fails += gate_lines(ev) if stage.n == 2 else gate_lines({"contracts": ev.get("contracts")})
    return not fails, fails


def route_failure(stage: Stage, cause: str | None) -> int:
    """Where a failed stage goes back to. ``cause`` is a classification taken from tool output (never the
    model's choice): ``spec`` -> 0, ``rtl`` -> 2, ``constraints`` -> 3, ``impl`` -> 5, ``timing`` -> 6, else the
    stage itself (another attempt). The target must be one the stage machine allows, else the stage retries."""
    target = {"spec": 0, "arch": 1, "rtl": 2, "constraints": 3, "impl": 5, "timing": 6, "bringup": 9}.get(cause or "", stage.n)
    return target if target in stage.loops_to or target == stage.n else stage.n


# What a pytest harness or test-file failure looks like in a bring-up step's "why" (never a hardware result).
_HARNESS_MARKERS = ("ModuleNotFoundError", "ImportError", "SyntaxError", "NameError", "ERROR collecting",
                    "unrecognized arguments", "Labtools 27-3239", "Labtools 27-3241",
                    "too many comparators", "no tests/test_", "cannot load", "fixture '")


def _classify_text(stage: Stage, fails: list[str]) -> str | None:
    """Map one group of gate failure lines to the owning cause, following methodology.md's "Loops back to" column. :func:`classify` calls it per line
    (or per group of lines that only make sense together); it is never given a mixed failure."""
    text = " ".join(fails)
    if text.startswith("block test: ") or (stage.n == 2 and text.startswith("interface contract: ")):
        return "rtl"                     # brief 382: the owner is already decided (agent/graph/hier.py); the stage is stage 2's
    if stage.n == 2 and text.startswith(("omission: ", "bench cannot fail: ")):
        return "rtl"                     # brief 396: stage 2's; agent/graph/repair.py names the role
    if stage.n == 2 and text.startswith(("simulate: did not run: ", "V2 seeds_run: ")):
        return None                      # brief 412: stage 2's, whatever words the reason holds (a refusal quotes the design's own files)
    if "portable PORT-" in text:
        return "rtl"                     # brief 268: the portable target's rules are the RTL's
    if ":" + _CURRENT in text:
        # brief 352: an XDC, a wrong board clock, or a build refused since: stage 3's; a stage with no way back to it goes through the one that has
        return "timing" if stage.n in (5, 9) else "rtl" if stage.n == 7 else "constraints"
    if "snapshot verification:" in text:
        return "rtl"                     # brief 265: the simulation of the RTL snapshot being built fails: the RTL's (stage 2's repair loop)
    if "report gate RPT-" in text:
        return report_gate_cause(fails)   # brief 209a: a path that cannot close, too many control sets or an unused generic is the RTL's; brief 309: unless the XDC fixes it
    if "has no spec requirement and is not declined" in text or "declined without a reason" in text or "in the customer ledger" in text or ("customer convention" in text and "is not in the spec" in text):
        return "spec"                    # brief 332: a customer requirement the spec dropped is the clarify stage's to add or decline
    if "constants CONST-CLK" in text:
        return "constraints"             # a clock period against the board file is the constraints' to fix
    if "constants CONST-ID-01" in text and "held by spec.yaml" in text:
        return "spec"                    # 82P6: the wrong value persisted and spec.yaml carries it: the clarify stage's to correct
    if "constants CONST-" in text:
        return "rtl"                     # a constant the RTL binds against the spec: the RTL's (the spec text is not at fault)
    if "architecture not approved" in text:
        return "arch"                    # an approval is the owner's (or auto): back to the architecture stage
    if stage.n == 4 and "plan: " in text:
        return "rtl"                     # closure loop: the RTL did not follow the design-time plan's templates
    if stage.n == 4 and "resources:" in text:
        return resource_cause(fails)
    if stage.n == 4 and "standards STD-" in text:
        return "constraints"             # CDC and clock-network findings after synthesis are constraint-shaped
    if stage.n == 2 and "standards STD-" in text:
        # a finding in the (frozen) architecture.yaml is the architecture's to fix, not the Designer's; brief 309: so is a declaration the finding says
        # architecture.yaml lacks (a clock mux the spec asks for, a clock gate), which the Designer can never write there
        return "arch" if all("architecture.yaml:" in f or _ARCH_DECLARATION.search(f) for f in fails if "standards STD-" in f) else "rtl"
    if stage.n == 2 and "model" in text and "spec" in text and not text.startswith("model contract:"):
        return "spec"                    # brief 317: a model.py contract finding is never the clarifier's, whatever words it holds
    if stage.n in (3, 4, 6, 8) and "clock_mux_clean" in text:
        return "rtl" if re.search(r"CLKMUX-(LUT|CASCADE)\b", text.split("; rule HDL-")[0]) else "constraints"        # brief 514
    if stage.n in (4, 6, 8) and any(f"post_synth:{k}" in text for k in _EDGE_GATES):
        return "rtl"
    if stage.n in (4, 6, 8) and any(f":{k}" in text for k in _PIN_GATES):
        return "rtl"                                               # brief 515
    if stage.n in (4, 8) and any(k in text for k in ("unconstrained", "TIMING", "XDC", "methodology")):
        return "constraints"
    if stage.n == 4:
        return "rtl"
    if stage.n == 5:
        return "timing"
    if stage.n == 6:
        if fails and all("missing, empty or cut off: rebuild" in f for f in fails):
            return None                      # brief 458: a report the build did not write is no role's to mend: another attempt here
        if any(k in text for k in ("crossings_have_synchronisers", "synchroniser_mtbf_met", "post_synth_cdc_synchronised")):
            return "rtl"                     # briefs 458, 460: a missing or slow synchroniser is mended in the RTL
        if any(k in text for k in ("post_route_clocks_defined", "pins_assigned", "io_rules_clean",
                                   "constraints_honoured", "skew_and_net_delay_met", "delay_bounds_not_cut",
                                   "clock_transfers_declared", "exceptions_effective", "timing_checks_clean")):
            return "constraints"             # briefs 352, 368, 458: gates only the Quartus back end writes, all fixed in design.sdc
        if "no_critical_warnings (" in text and {m for m in re.findall(r"[(;] ?(\d{4,6}): ", text)} and set(re.findall(r"[(;] ?(\d{4,6}): ", text)) <= _CONSTRAINT_WARNINGS:
            return "constraints"             # the same fault told again as a critical warning
        return "constraints" if "unconstrained" in text or "cdc" in text or "bus_skew" in text else "rtl"   # brief 308: a skew or MTBF finding is the constraints' (set_bus_skew, max_delay, async groups)
    if stage.n == 8 and "post_synth:post_synth_" in text and any(k in text for k in ("_synchronised", "structure_rules_clean")):
        return "rtl"                         # brief 352: a missing synchroniser, a gated clock or a latch is the RTL's
    if stage.n == 7:
        return "rtl"
    if stage.n == 9:
        if "bring-up artefacts" in text or "hardware-bringup" in text:
            return "bringup"             # missing or malformed bring-up files: their own writer fixes them, not stage 2
        if "bring-up failed at" in text and any(k in text for k in _HARNESS_MARKERS):
            return "bringup"             # an import/collection error in the UART tests is the tests role's, not hardware's
        if "did not run" in text:       # a build that produced nothing (for example no probes.yaml): another attempt here
            return None
        return "timing" if "bitstream" in text else ("rtl" if "bring-up" in text else None)
    return None


def _groups(stage: Stage, fails: list[str]) -> list[list[str]]:
    """Brief 317: the lines of a failure grouped for routing. A line stands alone, except the lines that are one finding told in several rows: the report-gate rows
    (one cause for the set, :func:`report_gate_cause`) and the resource-sanity rows (stage 4, :func:`resource_cause`, which reads them together)."""
    if stage.n == 9:                       # the stage 9 rules read the lines together (a missing bring-up file also makes the later bring-up and sign-off lines fail)
        return [list(fails)] if fails else []
    out: list[list[str]] = []
    rep: list[str] = []
    res: list[str] = []
    for f in fails:
        if "report gate RPT-" in f:
            if not rep:
                out.append(rep)
            rep.append(f)
        elif stage.n == 4 and f.startswith("resources:"):
            if not res:
                out.append(res)
            res.append(f)
        else:
            out.append([f])
    return out


def route_lines(stage: Stage, fails: list[str]) -> list[dict]:
    """Brief 317 (review 315 F4): where each failing line goes on its own. One row per line, in the gate's order: ``line``, ``cause`` (``None``: the stage
    itself repairs it), ``target`` (the stage :func:`route_failure` names for that cause). The report-gate rows and the resource rows are one finding each
    and share a cause. Before this, one ``report gate RPT-`` row decided the owner of the whole failure (310 p6 r3: three constraint lines and one
    constraint-shaped RPT-LL-02 went to the RTL stage, which had no visits left)."""
    rows: list[dict] = []
    for g in _groups(stage, fails):
        cause = _classify_text(stage, g)
        target = route_failure(stage, cause)
        rows += [{"line": x, "cause": cause, "target": target} for x in g]
    return rows


def classify(stage: Stage, fails: list[str]) -> str | None:
    """The cause that decides where a failure goes: the cause of the earliest stage that owns any of its lines (brief 317). One line: that line's cause. A
    mixed failure goes to the earliest owner and keeps every line (the next visit is shown them all; :func:`route_lines` says who owns which). Of two lines
    that go to the same stage, the one that names a cause is the cause. ``None`` when every line stays with this stage and none names a cause."""
    rows = route_lines(stage, fails)
    if not rows:
        return None
    return min(rows, key=lambda r: (r["target"], r["cause"] is None))["cause"]


#: brief 309: a standards finding that names a missing declaration in architecture.yaml as what it needs ("a clock mux not declared in architecture.yaml clock_muxes")
_ARCH_DECLARATION = re.compile(r"\bnot declared in architecture\.yaml\b")
#: brief 309: the constraint-side RPT-LL-02 findings. A path with a requirement of 0 ns is two clocks that Vivado times as one (they meet in a mux or a
#: generated clock's source): no pipelining of the RTL changes a requirement, the clock groups, clock sense or false path in the XDC do. An endpoint on an
#: asynchronous set or clear pin is a reset path into a synchroniser (recovery is a constraint matter: false path or max delay on the reset). A path
#: from or to a Gray-coded pointer is a crossing the XDC bounds (set_max_delay -datapath_only, set_bus_skew, asynchronous clock groups).
_RPT_ZERO_REQ = re.compile(r"requirement 0(?:\.0+)? ns")
_RPT_ASYNC_PIN = re.compile(r"/(?:PRE|CLR|ACLR|ARST|SET|RST)\b[:\s]")
_RPT_GRAY = re.compile(r"(?:gray|gry|_gc_|_g2b|_b2g)", re.I)


def report_gate_cause(fails: list[str]) -> str:
    """Brief 309: where a report-gate failure (RPT-LL-02, RPT-CS-02, RPT-LOG-03) goes. ``constraints`` only when every blocking finding is an RPT-LL-02
    whose cause the XDC owns (a 0 ns requirement, an asynchronous reset pin, a Gray-coded crossing), and nothing else failed; one logic finding, any other code or
    any other failing gate keeps the
    run with the RTL (``rtl``), which is repaired first. 307's p6 run 3 sent such a failure to the RTL stage three times; the fix was in the XDC."""
    rows = [f for f in fails if "report gate RPT-" in f]
    if len(rows) == len(fails) and rows and all("report gate RPT-LL-02" in f and (_RPT_ZERO_REQ.search(f) or _RPT_ASYNC_PIN.search(f) or _RPT_GRAY.search(f)) for f in rows):
        return "constraints"
    return "rtl"


def resource_cause(fails: list[str]) -> str:
    """Where a resource-sanity failure goes (brief 05d): ``rtl`` when the result looks like unintended logic - a RAM or
    DSP the architecture predicted that did not map while LUTs/FFs are over (a RAM that became LUTs), or a latch was
    named; otherwise ``arch``: the prediction was wrong."""
    rows = [f for f in fails if f.startswith("resources:")]
    below_hard = any(("bram_tile" in f or "dsp" in f) and "(below" in f for f in rows)
    above_logic = any(("lut" in f or "ff" in f) and "(above" in f for f in rows)
    if (below_hard and above_logic) or any("latch" in f.lower() for f in fails):
        return "rtl"
    return "arch"
