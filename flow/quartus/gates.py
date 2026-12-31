#!/usr/bin/env python3
"""Pass or fail a Quartus build from its reports, in the ``gates.json`` schema flow/gates.py writes (brief 351).

    python3 -m flow.quartus.gates designs/<name>/build/base [--json gates.json]

Exit status 0 = every gate passed. The stages are flow/gates.py's (rtl, post_synth, post_place, post_route, bitstream) so a reader of
gates.json, and the agent's stage gates, see the same shape from either vendor. ``vendor`` is ``quartus``. The Quartus compile flow
has no separate placement stage, so ``post_place`` is ``ran: false`` (``no_counterpart_stages`` says why); ``rtl`` ran only when a build stopped after
analysis and elaboration (``FDA_STOP_AFTER=rtl``).

Gates (``MAPPING`` below is the table in docs/quartus_back_end.md; a test keeps it complete):

    rtl         rtl_elaboration_ok          Analysis & Elaboration Status is Successful (a build that stopped there)
    post_synth  post_synth_analysis_ok      Analysis & Synthesis Status is Successful (<top>.map.rpt)
                post_synth_no_unconstrained_endpoints       the Unconstrained Paths Summary on the synthesised netlist is all 0
                post_synth_cdc_synchronised, post_synth_reset_synchronised, post_synth_structure_rules_clean
                                            Design Assistant's rules on a stand-in family (flow/quartus/structure.py, brief 352). What D101 and D103 find is
                                            open (not judged, by name) until the routed netlist answers it, and fails if it does not (brief 460)
                post_synth_async_inputs_synchronised        every asynchronous input ends in a synchroniser chain
                post_synth_attributes_honoured              no attribute of LOST_ATTRIBUTES was ignored (warning 10335)
    post_route  setup                       worst setup and recovery slack >= 0 and TNS 0 over every corner (<top>.sta.summary)
                hold                        worst hold and removal slack >= 0 and TNS 0 over every corner
                pulse_width                 worst minimum-pulse-width slack >= 0
                no_unconstrained_endpoints  every count of the Unconstrained Paths Summary is 0, every corner (<top>.sta.rpt)
                post_route_clocks_defined   at least one user clock, none found without a clock assignment (332060), no default
                                            1 GHz clocks (332142), an SDC was read (not 332012)
                pins_assigned               no pin placed without a location (169085/169086 in <top>.fit.rpt) and no top-level
                                            port the project generator could not find in the board's pin list
                io_rules_clean              the fitter's I/O Rules Summary has no failed rule
                utilisation_within_device   Fitter Status Successful and every "used / available" row within the device
                no_critical_warnings        no Critical Warning in the map, fit, sta or asm report
                constraints_honoured        no SDC command or filter was ignored (332049, 332174) (brief 368)
                skew_and_net_delay_met      every set_max_skew and set_net_delay slack >= 0 (their own reports, every operating condition)
                delay_bounds_not_cut        no false path or clock group removes a set_max_delay (report_exceptions) or a set_max_skew (332182)
                crossings_have_synchronisers, synchroniser_mtbf_met, clock_transfers_declared, exceptions_effective, timing_checks_clean
                                            the routed netlist's clock crossings and the analyser's own checks (flow/quartus/crossings.py, brief 458)
    bitstream   assembler_ok                Assembler Status is Successful (<top>.asm.rpt)
                bitstream_present           <top>.sof present and non-empty; its SHA-256 is recorded
``errors`` lists every Error line of the reports, so a flow that stopped early names its cause.

Every Vivado gate that has no Quartus counterpart is in ``not_judged`` with the reason (and in its stage's ``not_judged``), never in
``gates``: a not-judged check is not a pass. As in flow/gates.py, a build made by the runner (run.json present) whose report is
missing fails the gate that reads it, and a build that stopped early has its later stages ``ran: false``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from flow.quartus import crossings as X
    from flow.quartus import reports as R
    from flow.quartus import structure as S
except ImportError:                      # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from flow.quartus import crossings as X
    from flow.quartus import reports as R
    from flow.quartus import structure as S

STAGES = ("rtl", "post_synth", "post_place", "post_route", "bitstream")

#: The gate mapping (docs/quartus_back_end.md). ``vivado``: the gate flow/gates.py writes (None: a Quartus-only gate); ``quartus``: the gate
#: here (None: not judged); ``same_meaning``: yes / partly / no / n/a; ``quartus_source``: what is read, or why nothing can be.
MAPPING: list[dict[str, Any]] = [
    {"vivado": "rtl_methodology_no_critical", "quartus": None, "same_meaning": "n/a", "stage": "rtl",
     "quartus_source": "none: Quartus Prime Standard/Lite has no methodology check on the elaborated RTL"},
    {"vivado": None, "quartus": "post_synth_analysis_ok", "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "<top>.map.rpt Analysis & Synthesis Status (Vivado: synthesis failing stops the flow, no gate)"},
    {"vivado": "post_synth_no_unconstrained_endpoints", "quartus": "post_synth_no_unconstrained_endpoints", "same_meaning": "partly", "stage": "post_synth",
     "quartus_source": "report_ucp on the synthesised netlist (post_map.sta.rpt), every count 0; not judged on a build without that report"},
    {"vivado": None, "quartus": "rtl_elaboration_ok", "same_meaning": "n/a", "stage": "rtl",
     "quartus_source": "Analysis & Elaboration Status, on a build that stops there"},
    {"vivado": None, "quartus": S.CDC, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "Design Assistant rules D101 and D103 on the sources mapped to a stand-in family (it does not support MAX 10); each finding is open until the routed netlist answers it, and fails when it gives no answer"},
    {"vivado": None, "quartus": S.RESET, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "Design Assistant rules R101 to R105 on the stand-in; R102 counts only when the design's own netlist shows no synchroniser"},
    {"vivado": None, "quartus": S.STRUCTURE, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "Design Assistant rules C101, C102 (gated and inverted clocks), A101, A103, A104, A107, A108 (loops, delay chains, ripple clocks, latches) on the stand-in"},
    {"vivado": "post_synth_async_inputs_synchronised", "quartus": S.INPUTS, "same_meaning": "partly", "stage": "post_synth",
     "quartus_source": "the registers each asynchronous input reaches on the synthesised netlist (get_fanouts in quartus_sta)"},
    {"vivado": None, "quartus": "post_synth_attributes_honoured", "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "<top>.map.rpt warning 10335 for an attribute on the named list (LOST_ATTRIBUTES); Vivado reads these attributes, so it has no such case"},
    {"vivado": "post_synth_methodology_no_critical", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: no report_methodology counterpart"},
    {"vivado": "post_synth_drc_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none with this meaning: Vivado's DRC covers device rules; clock, loop and latch structure alone is judged by " + S.STRUCTURE},
    {"vivado": "post_synth_cdc_no_critical", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none with this meaning: missing synchronisers alone are judged by " + S.CDC + "; multi-bit, reconvergent and enable crossings are not"},
    {"vivado": "post_synth_cdc_structure_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/cdc_structure.py reads Vivado's cdc_paths report; see " + S.CDC + " for the part that is judged"},
    {"vivado": "post_synth_crossing_resets_paired", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/edge_checks.py runs with flow/run_vivado.sh only"},
    {"vivado": "post_synth_serial_reads_in_time", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/pin_checks.py runs with flow/run_vivado.sh only"},
    {"vivado": "post_synth_pins_driven_cleanly", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/pin_checks.py runs with flow/run_vivado.sh only"},
    {"vivado": "post_synth_clock_mux_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/clock_mux_check.py reads a dump of Vivado's netlist"},
    {"vivado": "post_synth_exceptions_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/exceptions_check.py reads Vivado reports"},
    {"vivado": "post_synth_io_constraints_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_synth",
     "quartus_source": "none: flow/io_check.py reads Vivado reports"},
    {"vivado": "post_place_hold", "quartus": None, "same_meaning": "n/a", "stage": "post_place",
     "quartus_source": "none: the fitter places and routes in one step; hold is judged after it (hold)"},
    {"vivado": "setup", "quartus": "setup", "same_meaning": "yes", "stage": "post_route",
     "quartus_source": "<top>.sta.summary Setup and Recovery rows, every corner: worst slack >= 0 and TNS 0"},
    {"vivado": "hold", "quartus": "hold", "same_meaning": "yes", "stage": "post_route",
     "quartus_source": "<top>.sta.summary Hold and Removal rows, every corner"},
    {"vivado": "pulse_width", "quartus": "pulse_width", "same_meaning": "yes", "stage": "post_route",
     "quartus_source": "<top>.sta.summary Minimum Pulse Width rows, every corner"},
    {"vivado": "no_unconstrained_endpoints", "quartus": "no_unconstrained_endpoints", "same_meaning": "partly", "stage": "post_route",
     "quartus_source": "<top>.sta.rpt Unconstrained Paths Summary (clocks, input and output ports and paths), every count 0; Vivado's "
                       "check_timing also has waivers (forwarded clocks, unloaded pins) that this gate does not"},
    {"vivado": None, "quartus": "post_route_clocks_defined", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "<top>.sta.rpt Clocks table and messages 332060, 332142, 332012 (in Vivado a missing clock shows as no_clock in check_timing)"},
    {"vivado": None, "quartus": "pins_assigned", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "<top>.fit.rpt messages 169085/169086 and the generator's unassigned_ports (in Vivado UCIO-1/NSTD-1 are part of drc_clean)"},
    {"vivado": None, "quartus": "io_rules_clean", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "<top>.fit.rpt I/O Rules Summary: Number of I/O Rules Failed is 0 (bank, standard and placement rules; in Vivado "
                       "the I/O standard and bank rules are part of drc_clean)"},
    {"vivado": None, "quartus": "utilisation_within_device", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "<top>.fit.summary Fitter Status and every 'used / available' row"},
    {"vivado": None, "quartus": "constraints_honoured", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "<top>.sta.rpt warnings 332049 and 332174: an SDC command or filter that was ignored"},
    {"vivado": None, "quartus": "skew_and_net_delay_met", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "report_max_skew and report_net_delay after the fit, every operating condition (in Vivado, bus skew is post_route_bus_skew_met)"},
    {"vivado": None, "quartus": "delay_bounds_not_cut", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "report_exceptions (a set_max_delay a false path or clock group overrides) and <top>.sta.rpt warning 332182 (a set_max_skew with no path left)"},
    {"vivado": None, "quartus": X.CROSSINGS, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "every register path between clocks of different sources, cut or timed (get_timing_paths), must go straight to a chain report_metastability lists, whose first register feeds one other"},
    {"vivado": None, "quartus": X.MTBF, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "report_metastability, every operating condition: each chain's worst-case MTBF against the limit; a chain with no figure makes it not judged (on the Vivado side, the MTBF findings of flow/cdc_margin.py)"},
    {"vivado": None, "quartus": X.TRANSFERS, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "report_clock_transfers and the clocks' sources: unrelated clocks timed together, related clocks cut (in Vivado, TIMING-6, TIMING-7 and TIMING-47)"},
    {"vivado": None, "quartus": X.EXCEPTIONS, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "report_exceptions: a false path or multicycle that is Invalid (no path) or Fully overridden (the EXC-IGNORED and EXC-NO-PATH part of exceptions_clean)"},
    {"vivado": None, "quartus": X.CHECKS, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "check_timing items of JUDGED_CHECKS: multicycle pairs, clocks that share a pin, incomplete or swapped I/O delays"},
    {"vivado": "drc_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none with this meaning: critical warnings are judged by no_critical_warnings, pins by pins_assigned, clock and latch structure by " + S.STRUCTURE},
    {"vivado": None, "quartus": "no_critical_warnings", "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "Critical Warning lines of <top>.map.rpt, .fit.rpt, .sta.rpt, .asm.rpt (Vivado judges critical warnings per report: drc, methodology)"},
    {"vivado": "methodology_no_critical", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none: no report_methodology counterpart"},
    {"vivado": "cdc_no_critical", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none with this meaning: missing synchronisers alone are judged, after synthesis, by " + S.CDC},
    {"vivado": "post_route_qor_assessment", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none: no report_qor_assessment counterpart"},
    {"vivado": "power_junction_ok", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none run: the Power Analyzer (quartus_pow) is not in this flow yet"},
    {"vivado": "serial_reads_in_time", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none: flow/pin_checks.py runs with flow/run_vivado.sh, and reads the pin delays of Vivado's routed design"},
    {"vivado": "clock_mux_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none: flow/clock_mux_check.py reads a dump of Vivado's netlist"},
    {"vivado": "exceptions_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none: flow/exceptions_check.py reads Vivado reports (ignored SDC filters are judged by constraints_honoured, cut bounds by delay_bounds_not_cut)"},
    {"vivado": "io_timing_clean", "quartus": None, "same_meaning": "n/a", "stage": "post_route",
     "quartus_source": "none: flow/io_check.py reads Vivado reports"},
    {"vivado": None, "quartus": "assembler_ok", "same_meaning": "n/a", "stage": "bitstream",
     "quartus_source": "<top>.asm.rpt Assembler Status is Successful (Vivado: write_bitstream failing stops the flow, no gate)"},
    {"vivado": "bitstream_present", "quartus": "bitstream_present", "same_meaning": "yes", "stage": "bitstream",
     "quartus_source": "<top>.sof present and non-empty (Vivado: <top>.bit); SHA-256 recorded"},
]

#: brief 368: warnings that say a constraint was dropped. 332049: a whole command ignored (empty collection); 332174: a filter matched nothing
IGNORED_SDC_IDS = ("332049", "332174")
#: brief 368: message 332182, "No path is found satisfying assignment set_max_skew": the skew bound was cut (a false path or clock group) or names no pair
SKEW_DROPPED_ID = "332182"
#: brief 368: attributes that ask for protection or preservation and that Quartus does not know (warning 10335). ASYNC_REG is left out on
#: purpose (the shared shell's synchronisers carry it, so every build would fail; see "What is not covered"), as are implementation hints (ram_style).
LOST_ATTRIBUTES = ("dont_touch", "keep_hierarchy", "fsm_safe_state", "fsm_encoding")
ATTRS, HONOURED, BOUNDS_MET, BOUNDS_KEPT = ("post_synth_attributes_honoured", "constraints_honoured",
                                            "skew_and_net_delay_met", "delay_bounds_not_cut")

REPORT_TITLES = {"max_skew": "Report Max Skew", "net_delay": "Net Delay", "exceptions": "Report Exceptions Summary"}

CLOCK_MSG_IDS = {"332060": "a node acts as a clock with no clock assignment",
                 "332142": "no user base clocks: the analyser made default 1 GHz clocks",
                 "332012": "no SDC file was read"}


def _read(d: Path, name: str) -> str | None:
    f = d / name
    return f.read_text(errors="replace") if f.is_file() else None


def _sdc_text(prep: dict[str, Any]) -> str:
    return "\n".join(f.read_text(errors="replace") for f in map(Path, prep.get("sdc") or []) if f.is_file())


def lost_attributes(map_rpt: str) -> list[str]:
    """One line per ignored attribute of ``LOST_ATTRIBUTES``: the attribute, the file and line."""
    out = []
    for m in R.messages(map_rpt, "Warning"):
        k = re.match(r'Unrecognized synthesis attribute "(\w+)" at (\S+?)\((\d+)\)', m["text"]) if m["id"] == "10335" else None
        if k and k.group(1).lower() in LOST_ATTRIBUTES:
            out.append(f"attribute {k.group(1)} at {Path(k.group(2)).name} line {k.group(3)} is not read by Quartus, so what it asks for is not done: "
                       "use (* preserve *) or (* keep *) to keep logic, (* syn_encoding = \"safe\" *) for a state machine's recovery")
    return list(dict.fromkeys(out))


def constraint_findings(d: Path, top: str, sta_rpt: str | None, sdc: str) -> dict[str, list[str]]:
    """Brief 368: ``{gate: [finding]}`` for the three post-route constraint gates, from the timing report's warnings and constraint_checks.tcl's reports."""
    found: dict[str, list[str]] = {HONOURED: [], BOUNDS_MET: [], BOUNDS_KEPT: []}
    if sta_rpt is None:
        return {g: [f"{top}.sta.rpt is missing"] for g in found}
    warns = R.messages(sta_rpt, "Warning")
    found[HONOURED] = list(dict.fromkeys(f"design.sdc: {m['id']} {m['text']}: correct the name in the SDC, or remove the command" for m in warns if m["id"] in IGNORED_SDC_IDS))
    cmds = R.sdc_commands(sdc)
    # 332182 is written by whichever tool meets it: on the seeded fault it is in map.rpt and not in sta.rpt
    dropped = dict.fromkeys(m["text"] for rep in ("map", "fit", "sta") for m in R.messages(_read(d, f"{top}.{rep}.rpt") or "", "Warning") if m["id"] == SKEW_DROPPED_ID)
    for text in dropped:
        found[BOUNDS_KEPT].append(f"design.sdc: {text} A set_false_path or set_clock_groups over the same registers removes a skew bound: "
                                      "delete the cut, or delete the bound if the path needs none")
    done = _read(d, "constraint_checks.txt")
    reports = {n: _read(d, f"{n}.rpt") for n in ("max_skew", "net_delay", "exceptions")}
    missing = [f"{n}.rpt" for n, t in reports.items() if t is None]
    # a report is read only if it holds its table or says it has nothing: an empty or cut-off file is a missing one
    missing += [f"{n}.rpt" for n, t in reports.items() if t is not None and not R.report_complete(t, REPORT_TITLES[n])]
    if done is None or not done.rstrip().endswith("END") or missing:
        why = "the post-fit constraint reports are missing or incomplete (" + (", ".join(missing) or "no END line in constraint_checks.txt") + "): rebuild"
        found[BOUNDS_MET].append(why)
        found[BOUNDS_KEPT].append(why)
    else:
        for cmd, rep, title, unit in (("set_max_skew", "max_skew", "Report Max Skew", "skew"), ("set_net_delay", "net_delay", "Net Delay", "net delay")):
            rows = R.parse_bound_slacks(reports[rep], title)
            bad = sorted((r for r in rows if r["slack"] < 0), key=lambda r: r["slack"])
            seen: set[tuple[str, str]] = set()
            for r in bad:
                if (r["from"], r["to"]) not in seen:
                    seen.add((r["from"], r["to"]))
                    found[BOUNDS_MET].append(f"design.sdc: {cmd} from {r['from']} to {r['to']} is violated: required {r['required']} ns, actual {unit} {r['actual']} ns: "
                                             "relax the bound to what the crossing needs, or shorten the path in the RTL")
            if not rows and any(c.startswith(cmd + " ") for c in cmds) and not found[BOUNDS_KEPT] and not found[HONOURED]:
                found[BOUNDS_MET].append(f"design.sdc: {cmd} is in the SDC and the analyser reported no result for it: it judges nothing")
        cuts = [c for c in cmds if c.startswith("set_clock_groups") or (c.startswith("set_false_path") and re.search(r"-(from|to|through)\s+\[\s*get_(?!ports)", c))]
        rows_e = R.parse_exceptions(reports["exceptions"])
        for cmd in ("set_max_delay", "set_min_delay"):
            if any(c.startswith(cmd + " ") for c in cmds) and not any(e["command"] == cmd for e in rows_e) and not found[HONOURED]:
                found[BOUNDS_KEPT].append(f"design.sdc: {cmd} is in the SDC and report_exceptions does not list it: check its names, or remove it")
        for e in rows_e:
            if e["command"] not in ("set_max_delay", "set_min_delay"):
                continue
            st = e["status"].lower()
            # "partially" alone is also what a tighter bound on some of the same bits does, so it counts only when the SDC cuts something
            if st.startswith(("fully", "invalid")) or (st.startswith("partially") and cuts):
                found[BOUNDS_KEPT].append(f"design.sdc: {e['command']} {e['value']} from {e['from']} to {e['to']} is {st}: a set_false_path or set_clock_groups "
                                          "over the same paths removes the bound" + (f" ({'; '.join(cuts)[:240]})" if cuts else "") + ": delete the cut, or the bound")
    return found


def evaluate(build_dir: Path) -> dict[str, Any]:
    d = Path(build_dir)
    prep = json.loads((d / "prepare.json").read_text()) if (d / "prepare.json").is_file() else {}
    run = json.loads((d / "run.json").read_text()) if (d / "run.json").is_file() else None
    strict = run is not None
    top = prep.get("top") or next((p.stem for p in d.glob("*.sof")), "")
    not_judged = {m["vivado"]: m["quartus_source"] for m in MAPPING if m["vivado"] and not m["quartus"]}
    stages: dict[str, dict[str, Any]] = {}
    for s in STAGES:
        stages[s] = {"ran": False, "gates": {}, "not_judged": {m["vivado"]: m["quartus_source"] for m in MAPPING
                                                              if m["stage"] == s and m["vivado"] and not m["quartus"]}}
    crit: list[dict[str, str]] = []
    stop = (run or {}).get("stop_after") or "bitstream"
    waiting: list[dict[str, Any]] = []         # brief 460: crossings Design Assistant named, to be answered by the routed netlist

    def dark(stage: str, gate: str, why: str) -> None:
        not_judged[gate] = stages[stage]["not_judged"][gate] = why

    # --- rtl: analysis and elaboration, only on a build that stopped there ---
    elab = _read(d, S.ELAB_RPT)
    if elab is not None or stop == "rtl":
        st = R.status_of(elab or "", "Analysis & Elaboration Status") or ""
        stages["rtl"].update(ran=True, status=st, gates={"rtl_elaboration_ok": st.startswith("Successful")})

    # --- post_synth: Analysis & Synthesis ---
    map_rpt = _read(d, f"{top}.map.rpt")
    if map_rpt is not None:
        st = R.status_of(map_rpt, "Analysis & Synthesis Status") or ""
        stages["post_synth"].update(ran=True, status=st)
        stages["post_synth"]["gates"]["post_synth_analysis_ok"] = st.startswith("Successful")
        crit += [{**m, "report": "map"} for m in R.messages(map_rpt, "Critical Warning")]
        pm = _read(d, S.POST_MAP_STA)
        ucp = R.parse_unconstrained(pm) if pm is not None else {}
        if ucp:
            stages["post_synth"]["gates"]["post_synth_no_unconstrained_endpoints"] = all(s == 0 and h == 0 for s, h in ucp.values())
            stages["post_synth"]["unconstrained_paths"] = {k: list(v) for k, v in ucp.items()}
        else:
            dark("post_synth", "post_synth_no_unconstrained_endpoints", "the timing analyser was not run on the synthesised netlist of this build; no_unconstrained_endpoints judges it after the fitter")
        sx = S.from_build(d, prep)
        waiting = sx["open"]
        stages["post_synth"]["gates"].update(sx["gates"])
        lost = lost_attributes(map_rpt)
        stages["post_synth"]["gates"][ATTRS] = not lost
        if lost:
            sx["findings"] = {**sx["findings"], ATTRS: lost}
        stages["post_synth"]["structure"] = {"findings": sx["findings"], "advisories": sx["advisories"], **({"open": waiting} if waiting else {})}
        for g_, why in sx["not_judged"].items():
            dark("post_synth", g_, why)
    elif strict and stop != "rtl":
        stages["post_synth"].update(ran=True, missing_report=f"{top}.map.rpt")
        stages["post_synth"]["gates"]["post_synth_analysis_ok"] = False

    # --- post_route: fitter and timing analyser ---
    fit_sum = _read(d, f"{top}.fit.summary")
    timing = util = None
    if fit_sum is not None:
        g: dict[str, bool] = {}
        fit = R.parse_fit_summary(fit_sum)
        util = R.utilization(fit)
        g_util = (fit["status"] or "").startswith("Successful") and all(r["used"] <= r["available"] for r in fit["resources"].values())
        fit_rpt = _read(d, f"{top}.fit.rpt")
        sta_sum = _read(d, f"{top}.sta.summary")
        sta_rpt = _read(d, f"{top}.sta.rpt")
        asm_rpt = _read(d, f"{top}.asm.rpt")
        # timing
        if sta_sum is not None:
            rows = R.parse_sta_summary(sta_sum)
            timing = R.timing_summary(rows)
            ok = lambda s, t: s is not None and s >= 0 and (t or 0) >= 0     # noqa: E731
            g["setup"] = ok(timing["wns_ns"], timing["tns_ns"])
            g["hold"] = ok(timing["whs_ns"], timing["ths_ns"])
            g["pulse_width"] = ok(timing["wpws_ns"], timing["tpws_ns"])
        else:
            g["setup"] = g["hold"] = g["pulse_width"] = False
        # unconstrained paths and clocks
        clocks_info: dict[str, Any] = {"defined": [], "undefined": [], "messages": []}
        if sta_rpt is not None:
            unc = R.parse_unconstrained(sta_rpt)
            g["no_unconstrained_endpoints"] = bool(unc) and all(s == 0 and h == 0 for s, h in unc.values())
            clocks_info["defined"] = R.parse_clocks(sta_rpt)
            msgs = [m for sev in ("Critical Warning", "Warning", "Info") for m in R.messages(sta_rpt, sev) if m["id"] in CLOCK_MSG_IDS]
            clocks_info["messages"] = [{"id": m["id"], "meaning": CLOCK_MSG_IDS[m["id"]], "text": m["text"]} for m in msgs]
            clocks_info["undefined"] = sorted({m["text"].split("Node: ", 1)[1].split(" was determined", 1)[0]
                                               for m in msgs if m["id"] == "332060" and "Node: " in m["text"]})
            g["post_route_clocks_defined"] = bool(clocks_info["defined"]) and not msgs and unc.get("Unconstrained Clocks", (0, 0)) == (0, 0)
            crit += [{**m, "report": "sta"} for m in R.messages(sta_rpt, "Critical Warning")]
            stages["post_route"]["unconstrained_paths"] = {k: list(v) for k, v in unc.items()}
        else:
            g["no_unconstrained_endpoints"] = g["post_route_clocks_defined"] = False
        # pins
        pins_info = {"unplaced": [], "unassigned_ports": list(prep.get("unassigned_ports") or []), "messages": []}
        if fit_rpt is not None:
            pins_info["unplaced"] = R.unplaced_pins(fit_rpt)
            pins_info["messages"] = [m for m in R.messages(fit_rpt, "Critical Warning") if m["id"] == "169085"]
            g["pins_assigned"] = not pins_info["unplaced"] and not pins_info["messages"] and not pins_info["unassigned_ports"]
            crit += [{**m, "report": "fit"} for m in R.messages(fit_rpt, "Critical Warning")]
            io_rules = R.parse_io_rules(fit_rpt)
            g["io_rules_clean"] = bool(io_rules) and io_rules.get("Number of I/O Rules Failed", 1) == 0
            pins_info["io_rules"] = io_rules
            pins_info["io_assignment_warnings"] = R.io_assignment_warnings(fit_rpt)
        else:
            g["pins_assigned"] = g["io_rules_clean"] = False
        g["utilisation_within_device"] = g_util
        if asm_rpt is not None:
            crit += [{**m, "report": "asm"} for m in R.messages(asm_rpt, "Critical Warning")]
        missing = [n for n, t in ((f"{top}.fit.rpt", fit_rpt), (f"{top}.sta.summary", sta_sum), (f"{top}.sta.rpt", sta_rpt)) if t is None]
        g["no_critical_warnings"] = not crit and not missing
        meta = None
        answers, unread = None, "this build has no constraint reports"
        if strict or (d / "constraint_checks.txt").is_file():
            cf = constraint_findings(d, top, sta_rpt, _sdc_text(prep))
            g.update({name: not v for name, v in cf.items()})
            cx = X.judge(d, prep, R.sdc_commands(_sdc_text(prep)))
            g.update(cx["gates"])
            answers, unread = cx["answers"], cx["unread"]
            for name, why in cx["not_judged"].items():
                dark("post_route", name, why)
            stages["post_route"]["findings"] = {**{k: v for k, v in cf.items() if v}, **cx["findings"]}
            stages["post_route"]["crossings"] = cx["record"]
            meta = R.parse_metastability(_read(d, "metastability.rpt") or "")
            if meta:
                stages["post_route"]["metastability"] = meta
        else:
            for name in (HONOURED, BOUNDS_MET, BOUNDS_KEPT, *X.GATES):
                dark("post_route", name, "this build was not made by the runner and has no constraint reports")
        if waiting and not (fit["status"] or "").startswith("Successful"):
            dark("post_synth", S.CDC, not_judged[S.CDC].replace("open until the design is routed", "open, and the fitter did not finish, so there is no routed netlist to answer", 1))
        elif waiting:
            ps = stages["post_synth"]
            done = S.settle(waiting, answers, unread)
            not_judged.pop(S.CDC, None)
            ps["not_judged"].pop(S.CDC, None)
            ps["structure"].pop("open", None)
            if done["ok"] is None:
                dark("post_synth", S.CDC, done["not_judged"])
            else:
                ps["gates"][S.CDC] = done["ok"]
            if done["findings"]:
                ps["structure"]["findings"] = {**ps["structure"]["findings"], S.CDC: done["findings"]}
                g[S.CDC] = False                          # in the routed stage too: it became known there, and stages 5 and 6 read only that one
                stages["post_route"].setdefault("findings", {})[S.CDC] = done["findings"]
            ps["structure"]["advisories"] = [*ps["structure"]["advisories"], *({**v, "note": n} for v, n in zip(waiting, done["notes"]))]
        stages["post_route"].update(ran=True, gates=g, timing=timing, utilization=util, fit_status=fit["status"], clocks=clocks_info,
                                    pins=pins_info, critical_warnings=crit, resources=fit["resources"],
                                    **({"missing_reports": missing} if missing else {}))
    elif strict and stop == "bitstream" and map_rpt is not None and (R.status_of(map_rpt, "Analysis & Synthesis Status") or "").startswith("Successful"):
        # synthesis passed in a runner build but the fitter wrote no summary: the fitter failed
        stages["post_route"].update(ran=True, gates={"utilisation_within_device": False}, missing_report=f"{top}.fit.summary")

    # --- bitstream ---
    sof = d / f"{top}.sof"
    bitstream = None
    asm = _read(d, f"{top}.asm.rpt")
    if stages["post_route"]["ran"]:
        present = sof.is_file() and sof.stat().st_size > 0
        bitstream = {"file": sof.name, "bytes": sof.stat().st_size if sof.is_file() else 0,
                     "sha256": hashlib.sha256(sof.read_bytes()).hexdigest() if present else None}
        bg = {"bitstream_present": present}
        if asm is not None or strict:
            bg["assembler_ok"] = (R.status_of(asm or "", "Assembler Status") or "").startswith("Successful")
        stages["bitstream"].update(ran=True, gates=bg)
    # every Error line of the reports, so a stopped flow names its cause (the compile flow stops at the first failing tool: a failed
    # assembler leaves no timing reports, whose gates then fail as missing)
    errors = [{**m, "report": rep} for rep, txt in (("elaboration", elab), ("map", map_rpt), ("fit", _read(d, f"{top}.fit.rpt")), ("asm", asm),
                                                    ("sta", _read(d, f"{top}.sta.rpt"))) if txt for m in R.messages(txt, "Error")]

    gates: dict[str, bool] = {}
    warnings: list[dict[str, Any]] = []
    first_failed = None
    for name in STAGES:
        st = stages[name]
        st["pass"] = all(st["gates"].values()) if st["ran"] else None
        gates.update(st["gates"])
        if st["ran"] and not st["pass"] and first_failed is None:
            first_failed = name
    io_warn = ((stages["post_route"].get("pins") or {}).get("io_assignment_warnings")) or []
    if io_warn:            # recorded, not a gate: Quartus flags outputs with no drive strength assigned (the board file sets none yet)
        reasons = sorted({w["reason"] for w in io_warn})
        warnings.append({"name": "io_assignment_incomplete", "stage": "post_route",
                         "note": f"{len(io_warn)} pin(s) with an incomplete I/O assignment ({', '.join(reasons)}): "
                                 + ", ".join(w["pin"] for w in io_warn[:12]) + (" ..." if len(io_warn) > 12 else "")})
    meta = stages["post_route"].get("metastability") or {}
    if meta.get("uncomputed_fraction"):        # brief 368: recorded here; the gate is synchroniser_mtbf_met (brief 458)
        warnings.append({"name": "synchroniser_mtbf_not_computed", "stage": "post_route",
                         "note": f"{meta.get('chains')} synchroniser chain(s) found, no MTBF for a fraction {meta['uncomputed_fraction']} of them (not marked Forced If Asynchronous)"})
    for c in crit:
        warnings.append({"name": f"quartus_{c['id'] or 'critical'}", "stage": "post_route", "note": c["text"], "report": c["report"]})
    return {
        "build_dir": str(d),
        "vendor": "quartus",
        "quartus_version": (run or {}).get("quartus_version"),
        "vivado_version": None, "kb_measured_version": None, "kb_version_match": None,
        "top": top,
        "variant": prep.get("variant", "base"),
        "pass": bool(gates) and all(gates.values()),
        "first_failed_stage": first_failed,
        "gates": gates,
        "not_judged": not_judged,
        "no_counterpart_stages": {"post_place": "the Quartus fitter places and routes in one step; its result is judged after routing"},
        "errors": errors,
        "warnings": warnings,
        "stages": stages,
        "timing": timing,
        "utilization": util,
        "bitstream": bitstream,
        "build_stamp": prep.get("build_stamp"),
        "sources_sha256": prep.get("sources_sha256"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("build_dir", type=Path)
    ap.add_argument("--json", type=Path, help="write the result here")
    a = ap.parse_args(argv)
    try:
        r = evaluate(a.build_dir)
    except (OSError, KeyError, ValueError, TypeError) as e:
        print(f"gates: {a.build_dir.name}: FAIL: no usable Quartus reports ({type(e).__name__}: {e})")
        if a.json:
            a.json.write_text(json.dumps({"vendor": "quartus", "pass": False, "stages": {}, "first_failed_stage": None,
                                          "error": f"{type(e).__name__}: {e}"}, indent=2) + "\n")
        return 1
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(r, indent=2) + "\n")
    t, u = r["timing"] or {}, r["utilization"] or {}
    print(f"gates: {r['top']} (quartus): {'PASS' if r['pass'] else 'FAIL'}  setup WNS {t.get('wns_ns')} ns, TNS {t.get('tns_ns')}, "
          f"hold WHS {t.get('whs_ns')} ns, THS {t.get('ths_ns')}; LE {u.get('le')}, FF {u.get('ff')}, pins {u.get('iob')}")
    for name in STAGES:
        st = r["stages"][name]
        if not st["ran"]:
            print(f"  {name}: not run" + (" (no Quartus counterpart)" if name in r["no_counterpart_stages"] else ""))
        else:
            print(f"  {name}: {'pass' if st['pass'] else 'FAIL'}")
            for g, ok in st["gates"].items():
                print(f"    {'ok  ' if ok else 'FAIL'} {g}")
        for g in st.get("not_judged", {}):
            print(f"    n/a  {g} " + (f"({st['not_judged'][g][:400]})" if g in (S.CDC, X.CROSSINGS, X.HELD_LIMIT) else "(not judged by the Quartus back end)"))
    for w in r["warnings"]:
        what = f"critical warning ({w['report']})" if w.get("report") else f"warning {w['name']}"
        print(f"  {what}: {w['note'][:160]} (recorded)" if not w.get("report") else f"  {what}: {w['note'][:160]}")
    for g, fs in {**((r["stages"]["post_synth"].get("structure") or {}).get("findings") or {}), **(r["stages"]["post_route"].get("findings") or {})}.items():
        for f in fs[:6]:
            print(f"  {g}: {f[:400]}")
    for e in r["errors"][:10]:
        print(f"  error ({e['report']}) {e['id']}: {e['text'][:160]}")
    if r["first_failed_stage"]:
        print(f"first failed stage: {r['first_failed_stage']}")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
