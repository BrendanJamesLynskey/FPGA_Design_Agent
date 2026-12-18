"""Power with a stated switching activity (brief 266): SAIF from the routed netlist, ``report_power`` by hierarchy, and the verdict on
the goals ``power@saif``, ``idle_power@saif`` and ``energy_per_op@saif`` (``flow/goals.py``).

Why a separate flow: ``report_power`` in the build (``flow/build.tcl``) is **vectorless**. Vivado propagates a default toggle rate from the
inputs through the design, so the figure says nothing about idle, about a block that is clock-gated, or about a design that is busy one
clock in 20,000. A goal that names an activity is judged only on a ``report_power`` that read a SAIF file written by simulating that
scenario, and only when the read annotated at least 90 % of the design's nets (``Design Nets Matched`` in the report's Summary).

The steps, each a script this module writes (``plan``) so that the heavy ones run in a heavy slot and the others anywhere:

1. ``netlist.tcl`` (Vivado): open ``post_route.dcp``; ``write_verilog -mode funcsim``; vectorless ``report_power`` in uW.
2. ``sim_<scenario>.sh`` (xsim): compile the netlist and the scenario bench, elaborate with ``-timescale 1ns/1ps`` against ``unisims_ver``,
   run with ``log_saif`` on the block under test after the warm-up. The bench needs the port connection include (``net_conn.svh``, written
   by :func:`netlist_conn_include`): a funcsim netlist escapes each element of a vector port (``\\x_in[63]``).
3. ``power.tcl`` (Vivado): per scenario ``reset_switching_activity -all``, ``read_saif -strip_path <bench>/<dut>``, ``report_power`` (and
   ``-hier all``), in uW (``set_units -power uW``: the default rounds to 1 mW).
4. ``collect`` parses the reports into ``power_saif.json`` (this module's record, schema 1), which the digest and the closure loop read.

What a SAIF read can silently get wrong (each is checked or recorded; measured numbers in ``results/266_low_power/``):

- **names**: the SAIF hierarchy must start where ``-strip_path`` cuts it; a wrong path matches nothing (coverage near 0, caught by the 90 %
  rule). A flattened netlist keeps hierarchical instance names as escaped identifiers; they match.
- **a different clock**: toggle counts are per simulated time, so the clock the bench runs at must be the clock the power report is made at.
  The record holds the bench clock and the goal's ``clock_mhz`` must equal it (:func:`evaluate`).
- **RTL SAIF instead of netlist SAIF**: SAIF from RTL simulation names registers and nets the optimised netlist no longer has; it matches
  far fewer nets than SAIF from the routed funcsim netlist. The figure that decides a goal is netlist SAIF; an RTL SAIF may be recorded
  with ``basis: rtl`` and is shown beside it, never used to pass.
- Not applicable to FPGA fabric (found in ASIC flows): nets behind inverters after QN-only flip-flops, and name-keyed lookups that collide
  with tie cells. Vivado reads SAIF by net name against its own database, with no such flop type and no tie cells in the power model.

``python -m flow.power_saif plan|collect|evaluate --help``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from flow import goals as G

MIN_COVERAGE = 0.90          # a figure from a SAIF read below this is reported, never used to pass a goal (Arm lane, 2026-12-02)
SCHEMA = 1
_UNIT_W = {"W": 1.0, "mW": 1e-3, "uW": 1e-6, "nW": 1e-9}


# --- parsing report_power --------------------------------------------------------------------------------------------

def _val(text: str, unit: float) -> float | None:
    t = text.strip()
    try:
        return (float(t[1:]) / 2 if t.startswith("<") else float(t)) * unit
    except ValueError:
        return None


def parse_report(text: str) -> dict[str, Any]:
    """The Summary of a ``report_power`` text report, in watts whatever ``set_units -power`` was: total, dynamic, static, junction,
    confidence, the simulation activity file, ``Design Nets Matched`` (``{pct, matched, total}`` or None when the report says NA), the
    confidence rows, the on-chip components and the by-hierarchy rows. Raises ValueError when the text is not a report_power summary."""
    m = re.search(r"^\|\s*Total On-Chip Power \((\w+)\)\s*\|", text, re.M)
    if not m or m.group(1) not in _UNIT_W:
        raise ValueError("no 'Total On-Chip Power (<unit>)' row: not a report_power summary")
    u = _UNIT_W[m.group(1)]

    def row(label: str) -> str | None:
        r = re.search(r"^\|\s*" + re.escape(label) + r"[^|]*\|\s*(.*?)\s*\|", text, re.M)
        return r.group(1) if r else None

    def power(label: str) -> float | None:
        v = row(label)
        return _val(v, u) if v else None

    out: dict[str, Any] = {"unit": m.group(1), "total_w": power("Total On-Chip Power"), "dynamic_w": power("Dynamic"),
                           "static_w": power("Device Static"), "junction_c": None, "confidence": row("Confidence Level"),
                           "activity_file": None, "nets_matched": None}
    j = row("Junction Temperature (C)")
    out["junction_c"] = float(j) if j and re.fullmatch(r"[0-9.]+", j) else None
    af = row("Simulation Activity File")
    out["activity_file"] = af if af and af != "---" else None
    nm = row("Design Nets Matched")
    mm = re.match(r"(\d+)%\s*\((\d+)/(\d+)\)", nm or "")
    if mm:
        out["nets_matched"] = {"pct": int(mm[1]), "matched": int(mm[2]), "total": int(mm[3]),
                               "fraction": (int(mm[2]) / int(mm[3])) if int(mm[3]) else 0.0}
    out["design_state"] = (re.search(r"^\|\s*Design State\s*:\s*(\S+)", text, re.M) or [None, None])[1]
    out["confidence_rows"] = _confidence_rows(text)
    out["components"] = _components(text, u)
    out["hierarchy"] = parse_hierarchy(text)
    return out


def _confidence_rows(text: str) -> dict[str, dict[str, str]]:
    sec = text.split("1.3 Confidence Level", 2)[-1].split("\n2. Settings", 1)[0]
    rows = {}
    for l in sec.splitlines():
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if l.startswith("|") and len(c) >= 3 and c[0] and c[0] != "User Input Data":
            rows[c[0]] = {"confidence": c[1], "details": c[2]}
    return rows


def _components(text: str, u: float) -> dict[str, float]:
    sec = text.split("1.1 On-Chip Components", 2)[-1].split("1.2 Power Supply", 1)[0]
    out = {}
    for r in re.finditer(r"^\|( *)([A-Za-z/ ]+?)\s*\|\s*([<0-9.]+)\s*\|", sec, re.M):
        v = _val(r[3], u)
        if len(r[1]) <= 1 and v is not None and r[2] != "On-Chip":
            out[r[2].strip()] = v
    return out


def parse_hierarchy(text: str) -> list[dict[str, Any]]:
    """The 'By Hierarchy' table, the two-column form of a plain report and the many-column form of ``-hier all``; power in watts."""
    sec = text.split("3.1 By Hierarchy")[-1]
    lines = [l for l in sec.splitlines() if l.startswith("|")]
    if not lines:
        return []
    head = [c.strip() for c in lines[0].strip().strip("|").split("|")]
    if not head or head[0] != "Name":
        return []
    units = [re.search(r"\((\w+)\)", h) for h in head]
    rows = []
    for l in lines[1:]:
        raw = l.strip().strip("|").split("|")
        if len(raw) != len(head):
            continue
        name = raw[0]
        depth = max((len(name) - len(name.lstrip(" ")) - 1) // 2, 0)
        r: dict[str, Any] = {"name": name.strip(), "depth": depth}
        for h, uu, c in zip(head[1:], units[1:], raw[1:]):
            if uu and uu.group(1) in _UNIT_W and h.split(" (")[0]:
                v = _val(c, _UNIT_W[uu.group(1)])
                if v is not None:
                    r[h.split(" (")[0].strip().lower().replace(" ", "_") + "_w"] = v
        if "power_w" in r:
            rows.append(r)
    return rows


# --- the record ------------------------------------------------------------------------------------------------------

def run_entry(report_text: str, *, scenario: str = "", basis: str = "netlist", clock_mhz: float | None = None,
              clk_per_op: float | None = None, sim_clocks: int | None = None, hier_text: str | None = None,
              report_file: str = "") -> dict[str, Any]:
    """One scenario's evidence: the parsed report (and the by-hierarchy report) plus what the bench did. ``basis``: ``netlist`` (SAIF from
    the routed funcsim netlist; the only kind that passes a goal) or ``rtl`` (shown, never used to pass)."""
    s = parse_report(report_text)
    if hier_text:
        h = parse_report(hier_text)
        s["hierarchy"] = h["hierarchy"]
    return {"scenario": scenario, "basis": basis, "clock_mhz": clock_mhz, "clk_per_op": clk_per_op, "sim_clocks": sim_clocks,
            "report": report_file, "summary": s}


def record(design: str, part: str, runs: dict[str, dict[str, Any]], vectorless_text: str | None = None) -> dict[str, Any]:
    """The ``power_saif.json`` record: ``runs`` (name -> :func:`run_entry`; the names ``active`` and ``idle`` are what an unnamed goal
    reads) and the vectorless report of the same routed design."""
    rec: dict[str, Any] = {"schema": SCHEMA, "design": design, "part": part, "runs": runs}
    if vectorless_text:
        v = parse_report(vectorless_text)
        rec["vectorless"] = {k: v[k] for k in ("total_w", "dynamic_w", "static_w", "confidence", "design_state", "hierarchy")}
    return rec


# --- the verdict -----------------------------------------------------------------------------------------------------

def _pick_hier(rows: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    n = name.strip().lower()
    hit = [r for r in rows if r["name"].lower() == n]
    return hit[0] if len(hit) == 1 else None


def evaluate(goal: G.Goal, rec: dict[str, Any] | None) -> dict[str, Any]:
    """The verdict of one SAIF goal on a record: ``{goal, met, value, bound, unit, run, coverage, confidence, vectorless, reason}``.
    ``met`` is True or False only when the figure may be used: a netlist-basis run, the SAIF read annotated at least 90 % of the nets, the
    bench ran at the goal's clock and at the goal's operation period. Anything else is ``met: None`` with the reason and the figure shown
    (a figure under 90 % is reported but never passes or fails a goal)."""
    at = goal.at_dict
    key = goal.name or ("idle" if goal.metric == "idle_power_w" else "active")
    v: dict[str, Any] = {"goal": goal.text(), "met": None, "value": None, "bound": goal.bound, "unit": goal.unit, "run": key,
                         "coverage": None, "confidence": None, "vectorless": None, "reason": ""}
    if rec is not None and rec.get("vectorless"):
        v["vectorless"] = {"total_w": rec["vectorless"].get("total_w"), "dynamic_w": rec["vectorless"].get("dynamic_w")}
    if rec is None or not (rec.get("runs") or {}):
        v["reason"] = (f"no SAIF evidence: a goal for {goal.activity or 'a stated'} activity is never judged on the vectorless number; "
                       "run python -m flow.power_saif")
        return v
    vl = (rec.get("vectorless") or {})
    v["vectorless"] = {"total_w": vl.get("total_w"), "dynamic_w": vl.get("dynamic_w")}
    run = rec["runs"].get(key)
    if run is None:
        v["reason"] = f"no SAIF run named {key!r} in the record (it has {', '.join(sorted(rec['runs'])) or 'none'})"
        return v
    s = run["summary"]
    cov = (s.get("nets_matched") or {}).get("fraction")
    v["coverage"] = None if cov is None else round(cov, 4)
    v["confidence"] = s.get("confidence")
    scope = at.get("scope", "dynamic")
    if at.get("hier"):
        row = _pick_hier(s.get("hierarchy") or [], at["hier"])
        if row is None:
            v["reason"] = f"the hierarchy table has no single row named {at['hier']!r}"
            return v
        p = row["power_w"]
    else:
        p = s.get("dynamic_w") if scope == "dynamic" else s.get("total_w")
    if p is None:
        v["reason"] = "the report has no power row for the scope"
        return v
    if goal.metric == "energy_per_op_j":
        p = p * float(at["clk_per_op"]) / (float(at["clock_mhz"]) * 1e6)
    v["value"] = p
    why = []
    if not s.get("activity_file"):
        why.append("the report read no simulation activity file")
    if run.get("basis") != "netlist":
        why.append(f"the SAIF is from {run.get('basis')} simulation, not the routed netlist")
    if cov is None:
        why.append("the report gives no 'Design Nets Matched'")
    elif cov < MIN_COVERAGE:
        why.append(f"annotation coverage {cov:.0%} is under {MIN_COVERAGE:.0%}")
    ck = at.get("clock_mhz")
    if ck is not None and run.get("clock_mhz") is not None and abs(float(ck) - float(run["clock_mhz"])) > 1e-6:
        why.append(f"the bench ran at {run['clock_mhz']:g} MHz, the goal states {float(ck):g} MHz")
    if ck is not None and run.get("clock_mhz") is None:
        why.append("the run does not record its clock")
    cpo = at.get("clk_per_op")
    if cpo is not None and run.get("clk_per_op") is not None and abs(float(cpo) - float(run["clk_per_op"])) > 1e-6:
        why.append(f"the scenario does one operation per {run['clk_per_op']:g} clocks, the goal states {float(cpo):g}")
    if why:
        v["reason"] = "figure reported, not used to judge the goal: " + "; ".join(why)
        return v
    v["met"] = goal.met_by(p)
    v["reason"] = f"{p:.6g} {goal.unit} on {s['unit']}-unit report {run.get('report') or key}, coverage {cov:.0%}, confidence {s.get('confidence')}"
    return v


def saif_goals(goals: list[G.Goal]) -> list[G.Goal]:
    """The ``must`` goals that need a SAIF run."""
    return [g for g in goals if g.needs_saif and g.priority == "must"]


def evaluate_all(goals: list[G.Goal], rec: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [evaluate(g, rec) for g in saif_goals(goals)]


# --- the scripts -----------------------------------------------------------------------------------------------------

_SAIF_DBL = re.compile(r"^(\s*)\(\\\\(\S+?)\\(\s)", re.M)


def normalise_saif(text: str, variant: str = "strip") -> str:
    """Rewrite the net names xsim writes as ``(\\\\br\\[0\\]_i_29_n_0\\  (T0 ...`` (a doubled leading backslash and a trailing one, seen on nets whose
    name holds a bracket before its end, such as a LUT output named after the register it feeds) into the form ``read_saif`` matched on the
    other nets. ``strip``: ``(br\\[0\\]_i_29_n_0  (T0``; ``single``: ``(\\br\\[0\\]_i_29_n_0  (T0``. Whether either raises the annotation
    coverage is measured, not assumed (results/266_low_power/README.md)."""
    if variant == "strip":
        return _SAIF_DBL.sub(lambda m: f"{m.group(1)}({m.group(2)}{m.group(3)}", text)
    if variant == "single":
        return _SAIF_DBL.sub(lambda m: f"{m.group(1)}(\\{m.group(2)}{m.group(3)}", text)
    raise ValueError("variant is strip or single")


def normalise_files(paths: list[Path]) -> list[str]:
    """For each SAIF file: keep the xsim original as ``<name>.orig.saif`` and rewrite the file with :func:`normalise_saif`. Returns, per file, how
    many net names were rewritten."""
    out = []
    for p in paths:
        text = p.read_text()
        new = normalise_saif(text)
        orig = p.with_name(p.stem + ".orig.saif")
        if not orig.exists():
            orig.write_text(text)
        p.write_text(new)
        out.append(f"{p.name}: {len(_SAIF_DBL.findall(text))} net names rewritten")
    return out


def netlist_conn_include(netlist_text: str, top: str) -> str:
    """A port-connection list for the instance of ``top`` in a bench. A funcsim netlist declares each element of a vector port as its own
    escaped scalar (``\\x_in[63]``); the bench has ordinary vectors of the same base name, so connect ``.\\x_in[63] (x_in[63])``. Use it as
    ``top dut (\\`include "net_conn.svh");`` under ``ifdef NETLIST``."""
    m = re.search(r"^module\s+" + re.escape(top) + r"\s*\((.*?)\);", netlist_text, re.M | re.S)
    if not m:
        raise ValueError(f"no 'module {top}' header in the netlist")
    ports = [p.strip() for p in m.group(1).replace("\n", " ").split(",") if p.strip()]
    conns = []
    for p in ports:
        if p.startswith("\\"):
            name = p[1:].split()[0]
            conns.append("    .\\" + name + " (" + name + ")")
        else:
            conns.append("    ." + p + "(" + p + ")")
    return ",\n".join(conns) + "\n"


def netlist_tcl(dcp: str, netlist: str, vectorless_rpt: str, env_tcl: str = "") -> str:
    return (f"open_checkpoint {dcp}\nwrite_verilog -force -mode funcsim {netlist}\nset_units -power uW\n"
            + (env_tcl + "\n" if env_tcl else "") + f"reset_switching_activity -all\nreport_power -file {vectorless_rpt}\n"
            f"report_power -hier all -file {vectorless_rpt.rsplit('.', 1)[0]}_hier.rpt\nexit\n")


def sim_tcl(saif: str, scope: str, warmup_ns: float = 0.0) -> str:
    """xsim Tcl: run the warm-up (reset, loading), then record switching activity of everything under ``scope`` for the rest of the run."""
    pre = f"run {warmup_ns:g} ns\n" if warmup_ns else ""
    return f"{pre}open_saif {saif}\nlog_saif [get_objects -r {scope}/*]\nrun all\nclose_saif\nquit\n"


def power_tcl(dcp: str, scenarios: dict[str, dict[str, str]], strip_path: str, env_tcl: str = "") -> str:
    """Vivado Tcl: for each scenario ``{saif, report}``, read the SAIF into the routed design (``-strip_path`` cuts the bench and instance
    off the SAIF hierarchy) and report power plain and by hierarchy, in uW."""
    t = [f"open_checkpoint {dcp}", "set_units -power uW"]
    if env_tcl:
        t.append(env_tcl)
    for name, sc in scenarios.items():
        raw = sc["report"].rsplit(".", 1)[0] + "_rawnames"
        t += ["reset_switching_activity -all", f"puts \"FDA-SAIF-READ {name} (names as xsim wrote them)\"",
              f"read_saif -out_file {raw}_unmatched.txt -strip_path {strip_path} {sc['saif'].rsplit('.', 1)[0]}.orig.saif",
              f"report_power -file {raw}.rpt",
              "reset_switching_activity -all", f"puts \"FDA-SAIF-READ {name}\"",
              f"read_saif -out_file {sc['report'].rsplit('.', 1)[0]}_unmatched.txt -strip_path {strip_path} {sc['saif']}",
              f"report_power -file {sc['report']}",
              f"report_power -hier all -file {sc['report'].rsplit('.', 1)[0]}_hier.rpt"]
    t.append("exit")
    return "\n".join(t) + "\n"


def plan(out: Path, *, dcp: str, top: str, bench: str, dut_path: str, scenarios: dict[str, dict[str, Any]], bench_files: list[str],
         clock_mhz: float, env_tcl: str = "", netlist_name: str = "funcsim.v") -> dict[str, str]:
    """Write ``netlist.tcl``, ``sim_<name>.tcl``, ``power.tcl`` and ``manifest.json`` (the steps, in order, and the scenario facts that
    ``collect`` copies into the record). ``scenarios``: name -> ``{plusargs, warmup_ns, clk_per_op, scenario}``."""
    out.mkdir(parents=True, exist_ok=True)
    files = {"netlist.tcl": netlist_tcl(dcp, netlist_name, "vectorless.rpt", env_tcl)}
    sc_rep = {}
    for n, sc in scenarios.items():
        files[f"sim_{n}.tcl"] = sim_tcl(f"{n}.saif", f"/{bench}/{dut_path}", float(sc.get("warmup_ns") or 0))
        sc_rep[n] = {"saif": f"{n}.saif", "report": f"power_{n}.rpt"}
    files["power.tcl"] = power_tcl(dcp, sc_rep, f"{bench}/{dut_path}", env_tcl)
    for f, t in files.items():
        (out / f).write_text(t)
    man = {"schema": SCHEMA, "top": top, "bench": bench, "dut_path": dut_path, "clock_mhz": clock_mhz, "bench_files": bench_files,
           "netlist": netlist_name, "scenarios": scenarios,
           # brief 330: the xsim and Vivado steps go through flow.call_hints (a hint before, the actuals after, in call_hints.jsonl; docs/call_hints.md)
           "steps": [f"python -m flow.call_hints run --tool vivado --key vivado:{top}:power_saif_netlist -- vivado -mode batch -nojournal -source netlist.tcl",
                     f"xvlog {netlist_name} $XILINX_VIVADO/data/verilog/src/glbl.v; xvlog -sv -d NETLIST -i . <bench files>",
                     f"xelab -debug typical -timescale 1ns/1ps -L unisims_ver {bench} glbl -s pwr",
                     *[f"python -m flow.call_hints run --tool xsim --key xsim:{top}:power_saif_{n} -- xsim pwr -tclbatch sim_{n}.tcl -testplusarg SCENARIO={n}"
                       for n in scenarios],
                     "python -m flow.power_saif normalise " + " ".join(f"{n}.saif" for n in scenarios),
                     f"python -m flow.call_hints run --tool vivado --key vivado:{top}:power_saif_power -- vivado -mode batch -nojournal -source power.tcl",
                     "python -m flow.power_saif collect <dir>"]}
    (out / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    return files


def collect(d: Path, design: str = "", part: str = "") -> dict[str, Any]:
    """Build ``power_saif.json`` in ``d`` from ``manifest.json`` and the reports the steps wrote. A scenario whose report is missing is
    left out (and named in ``missing``); the report files' timestamps are not trusted: each is parsed, and one that is not a report_power
    summary raises."""
    man = json.loads((d / "manifest.json").read_text())
    runs, missing = {}, []
    for n, sc in man["scenarios"].items():
        rp, hp = d / f"power_{n}.rpt", d / f"power_{n}_hier.rpt"
        if not rp.is_file():
            missing.append(n)
            continue
        runs[n] = run_entry(rp.read_text(), scenario=sc.get("scenario", ""), basis=sc.get("basis", "netlist"),
                            clock_mhz=man["clock_mhz"], clk_per_op=sc.get("clk_per_op"), sim_clocks=sc.get("sim_clocks"),
                            hier_text=hp.read_text() if hp.is_file() else None, report_file=rp.name)
        rw = d / f"power_{n}_rawnames.rpt"
        if rw.is_file():                      # the same SAIF with the names as xsim wrote them: shown beside the figure, never used to pass
            r0 = parse_report(rw.read_text())
            runs[n]["raw_names"] = {k: r0[k] for k in ("dynamic_w", "total_w", "nets_matched", "confidence")}
    vl = d / "vectorless.rpt"
    rec = record(design or man["top"], part, runs, vl.read_text() if vl.is_file() else None)
    if missing:
        rec["missing"] = missing
    (d / "power_saif.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def load(build_dir: Path) -> dict[str, Any] | None:
    f = build_dir / "power_saif.json"
    return json.loads(f.read_text()) if f.is_file() else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m flow.power_saif", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="write the Tcl scripts and manifest.json for a routed checkpoint")
    p.add_argument("out", type=Path)
    p.add_argument("--dcp", required=True)
    p.add_argument("--top", required=True)
    p.add_argument("--bench", required=True, help="the bench's top module")
    p.add_argument("--dut-path", required=True, help="the instance path of the block under test inside the bench, e.g. dut")
    p.add_argument("--clock-mhz", type=float, required=True)
    p.add_argument("--scenario", action="append", required=True, metavar="NAME:CLK_PER_OP:WARMUP_NS:TEXT",
                   help="one per scenario (active, idle, or a goal's name); TEXT is what the bench drives")
    p.add_argument("--bench-file", action="append", default=[])
    c = sub.add_parser("collect", help="parse the reports in a directory into power_saif.json")
    c.add_argument("dir", type=Path)
    c.add_argument("--design", default="")
    c.add_argument("--part", default="")
    nm = sub.add_parser("normalise", help="rewrite the doubly escaped net names of xsim SAIF files (keeps <name>.orig.saif)")
    nm.add_argument("files", nargs="+", type=Path)
    e = sub.add_parser("evaluate", help="judge the SAIF goals of a spec.yaml on power_saif.json")
    e.add_argument("spec", type=Path)
    e.add_argument("record", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        sc = {}
        for s in a.scenario:
            n, cpo, wu, txt = (s.split(":", 3) + ["", "", ""])[:4]
            sc[n] = {"clk_per_op": float(cpo) if cpo else None, "warmup_ns": float(wu) if wu else 0.0, "scenario": txt}
        plan(a.out, dcp=a.dcp, top=a.top, bench=a.bench, dut_path=a.dut_path, scenarios=sc, bench_files=a.bench_file,
             clock_mhz=a.clock_mhz)
        print(f"wrote {a.out}/manifest.json and the scripts")
    elif a.cmd == "normalise":
        print("\n".join(normalise_files(a.files)))
    elif a.cmd == "collect":
        rec = collect(a.dir, a.design, a.part)
        print(json.dumps({k: rec[k] for k in ("design", "runs") if k in rec} | {"runs": sorted(rec["runs"])}, indent=1))
    else:
        import yaml
        gs = G.load(yaml.safe_load(a.spec.read_text()))
        rec = json.loads(a.record.read_text())
        res = evaluate_all(gs, rec)
        print(json.dumps(res, indent=1))
        return 0 if res and all(r["met"] for r in res) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
