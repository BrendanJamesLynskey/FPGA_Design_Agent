#!/usr/bin/env python3
"""Held data shown by simulation (brief 460): a value that crosses between two clocks without a synchroniser of its own, beside a synchronised control.

    python3 flow/quartus/held_data.py designs/<d> [--build designs/<d>/build/base] [--timeout-s 1800]

The routed netlist (``crossings.py``) says which paths these are and cannot say whether the sending side keeps the value still while it is taken. This runner simulates the design's
own ``tests/test_*_rtl.py`` once more (Icarus) with a monitor on each such pair of registers, attached by ``flow/cocotb_run.py`` in the way of the contract monitors
(``flow/contracts.py``), and writes ``held_data.json`` in the build directory, which ``gates.py`` reads. At each receiving edge where the receiving register loads (its value
changes: its enable is not in the lists), the sending register must not have changed within the last receiving period and must not change before the next edge.

What it cannot see: a load of the value that is already there, and every case the bench does not run (:data:`LIMIT`, printed beside the pass).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from flow import contracts  # noqa: E402

ENV, EVIDENCE = "FDA_HELD_DATA", "held_data.json"
NO_EVIDENCE = ("none", f"no simulation of this build has looked at it: {EVIDENCE} is missing, empty or cut off: rebuild (an agent run then makes it itself; by hand: flow/quartus/held_data.py)")
LIMIT = "a simulation shows the held data for the cases run, no more"
#: how a finding that the test author mends starts; agent/graph routes on it
BENCH = "the bench does not show held data"
NEED = ("at least 4 loads of at least 2 different values, each at a moment when both clocks have run for 8 edges and their periods are in no ratio of small whole numbers "
        "(20 ns and 13.7 ns will do, 20 ns and 30 ns will not)")

_MONITOR = """\
module fda_held_mon #(parameter W = 1, parameter I = 0) (input wire rclk, input wire sclk, input wire [W-1:0] d, input wire [W-1:0] q);
  // times in ps: chg the last change of d and was the one before; e1, e2 the last two receiving edges; se, sp the last sending edge and its period
  // pr, ps the last 8 phases at which each clock met the other; vr, vs edges in a row at a phase that is not among them
  time now, chg = 0, was = 0, e1 = 0, e2 = 0, se = 0, sp = 0, pr [0:7], ps [0:7];
  integer vr = 0, vs = 0, loads = 0, k;
  reg [W-1:0] d0, q0, clr, first;
  reg known = 1'b0, other = 1'b0;
  initial begin for (k = 0; k < 8; k = k + 1) begin pr[k] = 0; ps[k] = 0; end $display("FDA_HELD on %0d", I); end
  always @(d) begin was = chg; chg = $time; end
  always @(posedge sclk) begin : sending
    integer i;
    vs = vs + 1;
    for (i = 0; i < 8; i = i + 1) if (ps[i] == $time - e1) vs = 0;
    for (i = 7; i > 0; i = i - 1) ps[i] = ps[i-1];
    ps[0] = $time - e1; sp = $time - se; se = $time;
  end
  always @(posedge rclk) begin : receiving
    integer i;
    now = $time;
    vr = vr + 1;
    for (i = 0; i < 8; i = i + 1) if (pr[i] == now - se) vr = 0;
    for (i = 7; i > 0; i = i - 1) pr[i] = pr[i-1];
    pr[0] = now - se;
    if (now - se > 2 * sp) vs = 0;                           // the sending clock stands still
    if (chg == now) chg = was;                               // a change at this edge comes after it
    if (!known) begin known = ((^q) !== 1'bx); clr = q; end
    else if (q !== q0) begin                                 // it loaded at e1; a return to its first value may be a clear, so it can neither fail nor (but for one bit) count
      if (chg > e2 && chg < now) begin if (q !== clr) $display("FDA_HELD moved %0d %0d %0d", I, e1, chg); end
      else if (vr < 8 || vs < 8) $display("FDA_HELD fixed %0d %0d", I, e1);
      else if (q !== clr || (W == 1 && q === d0)) begin
        if (loads == 0) first = q; else if (q !== first) other = 1'b1;
        loads = loads + 1;
        if (loads <= 4) $display("FDA_HELD load %0d %0d", I, e1);
        if (loads >= 4 && other) $display("FDA_HELD enough %0d", I);
      end
    end
    d0 = d; q0 = q; e2 = e1; e1 = now;
  end
endmodule
"""


def _path(node: str, top: str) -> str | None:
    """A Quartus register name as the RTL's hierarchical name below ``top``, or None when ``top`` is not on its path. ``~reg0`` is a register behind an output port
    and ``~DUPLICATE`` a copy of one: both stand for the register of that name."""
    parts = [p.split(":", 1) for p in re.sub(r"(~reg0|~DUPLICATE)+$", "", node).split("|")]
    at = next((i for i, p in enumerate(parts) if len(p) == 2 and p[0] == top), None)
    return None if at is None else ".".join(p[-1] for p in parts[at + 1:])


def _clock(node: str, top: str, text: str) -> tuple[str, str] | None:
    """``(clock, "" or "~")``: the clock of the always block that writes the register, named as Quartus would, and ``~`` for a falling edge. None when none can be read."""
    parts = node.split("|")
    module = parts[-2].split(":", 1)[0] if len(parts) > 1 else top
    names = re.sub(r"(\[\d+\]|~\w+)+$", "", parts[-1]).split(".")
    reg = "|".join(re.escape(".".join(names[i:])) for i in range(len(names))) + "|" + re.escape(names[0])     # r.val, val inside a generate block, or the whole of r
    body = re.search(rf"\bmodule\s+(?:automatic\s+|static\s+)?{re.escape(module)}\b(.*?)\bendmodule\b", text, re.S)
    for m in re.finditer(r"\balways(?:_ff)?\s*@\s*\(([^)]*)\)(.*?)(?=\balways|\Z)", body[1] if body else "", re.S):
        if re.search(rf"\{{[^{{}};]*(?<![\w.])(?:{reg})\b[^{{}};]*\}}\s*<=|(?:[;)]|\bbegin(?:\s*:\s*\w+)?|\belse|\bend|\s[\w']+\s*:)\s*(?:#\s*\S+\s+)?(?:{reg})\s*(?:\[[^;=<]*\]\s*)*<=", ";" + m[2]):
            edges = re.findall(r"(pos|neg)edge\s+(\w+)", m[1])
            asked = re.search(r"\bif\s*\(([^)]*)\)", m[2])
            edges = sorted(edges, key=lambda e: bool(asked and re.search(rf"\b{e[1]}\b", asked[1])))      # the first "if" asks for the reset, never for the clock
            if edges:
                return "|".join([*parts[:-1], edges[0][1]]), "~" if edges[0][0] == "neg" else ""
    return None


def groups(held: list[str], top: str, sources: list[Path]) -> tuple[list[dict[str, Any]], list[str]]:
    """``(groups, unnamed)``: the pairs ("src to dst") by sending and receiving register; and the pairs with no clock in the RTL."""
    from flow.sources import strip_comments
    text = "\n".join(strip_comments(Path(p).read_text(errors="replace")) for p in sources if Path(p).suffix in (".v", ".sv"))
    out: dict[tuple, dict[str, Any]] = {}
    lost = []
    for pair in held:
        src, dst = pair.split(" to ")
        cs, cd = _clock(src, top, text), _clock(dst, top, text)
        if not cs or not cd:
            lost.append(pair)
            continue
        g = out.setdefault((*(re.sub(r"\[\d+\](~\w+)?$", "", n) for n in (src, dst)), cs, cd), {"pairs": [], "sclk": cs, "rclk": cd})
        g["pairs"].append(pair)
    return list(out.values()), lost


def monitor_sources(sources: list[Path], toplevel: str, simulator: str, out_dir: Path) -> tuple[list[Path], list[str]]:
    """For ``flow/cocotb_run.py``: (extra source, extra root module); nothing unless this runner started the run."""
    if not os.environ.get(ENV) or simulator != "icarus":
        return [], []
    cfg = json.loads(Path(os.environ[ENV]).read_text())

    def ref(node: str) -> str | None:                                 # a bench may simulate a module below the top
        p = _path(f"{cfg['top']}:|{node}", toplevel)
        return p and f"{toplevel}.{p}"
    inst = []
    for i, g in enumerate(cfg["groups"]):
        d, q = ([ref(p.split(" to ")[k]) for p in g["pairs"]] for k in (0, 1))
        sclk, rclk = ref(g["sclk"][0]), ref(g["rclk"][0])
        if None not in (*d, *q, sclk, rclk):
            inst.append(f"  fda_held_mon #(.W({len(d)}), .I({i})) u_{i} (.rclk({g['rclk'][1]}{rclk}), .sclk({g['sclk'][1]}{sclk}), .d({{{', '.join(d)}}}), .q({{{', '.join(q)}}}));")
    if not inst:
        return [], []
    out_dir.mkdir(parents=True, exist_ok=True)
    f = out_dir / "fda_held_monitors.sv"
    f.write_text("`timescale 1ps/1ps\n" + contracts._no_coverage([_MONITOR.replace("FDA_HELD", cfg["mark"]), "module fda_held_root;", *inst, "endmodule"]))
    return [f], ["fda_held_root"]


def collect(log: Path) -> None:
    """Keep the monitors' lines of one finished run for the runner."""
    if os.environ.get(ENV) and log.is_file():
        mark = json.loads(Path(os.environ[ENV]).read_text())["mark"]             # new for every run, so that no text of the design's or the bench's is taken for a monitor's
        with Path(os.environ[ENV]).with_suffix(".log").open("a") as f:
            f.writelines("FDA_HELD" + x.split(mark, 1)[1] + "\n" for x in log.read_text(errors="replace").splitlines() if mark in x)


def _verdict(g: dict[str, Any], i: int, log: str) -> tuple[str, str]:
    """``(verdict, text)`` of one group from the kept lines: ``held``, ``moved`` (the RTL's), ``few`` (the bench's)."""
    src, dst = (", ".join(dict.fromkeys(re.sub(r"\[\d+\]$", "[]", p.split(" to ")[k]) for p in g["pairs"])) for k in (0, 1))
    said = lambda what: re.findall(rf"(?m)^FDA_HELD {what} {i}\b ?(.*)$", log)     # noqa: E731
    if moved := said("moved"):
        at, chg = (int(x) / 1000 for x in moved[0].split())
        return "moved", (f"the value is not held while it is taken: {dst} loads at {at:g} ns of the simulation and {src} changes at {chg:g} ns, less than one receiving clock period "
                         "before or after it: change the value only after the receiving side has taken it (an acknowledge through a synchroniser, or enough clocks)")
    if said("enough"):
        return "held", f"{src} to {dst}"
    n, fixed = len(said("load")), said("fixed")
    seen = "no test has as its simulation top the design's top module, or one below it that holds both registers" if not said("on") else f"{n} load(s) of {dst} counted" + (
        f", and {len(fixed)} not counted because one clock stood still or the two ran in a ratio of small whole numbers" if fixed else "")
    return "few", f"{BENCH}: {src} to {dst}: {seen}; it must run {NEED}"


def tests_of(design: Path) -> list[Path]:
    return sorted((design / "tests").glob("test_*_rtl.py"))


def check(held: list[str], prep: dict[str, Any], tests: list[Path], timeout_s: int) -> dict[str, Any]:
    """The evidence: ``{held, sources_sha256, rows: [{pairs, verdict, text}]}`` with the verdicts of :func:`_verdict`, and ``none`` where nothing could be watched."""
    from flow.quartus.project import sources_sha256
    out: dict[str, Any] = {"held": held, "sources_sha256": prep["sources_sha256"], "rows": []}
    none = lambda pairs, why: {**out, "rows": out["rows"] + [{"pairs": pairs, "verdict": "none", "text": why}]}     # noqa: E731
    files = [ROOT / f for f in prep["files"]]
    if sources_sha256(files) != prep["sources_sha256"]:
        return none(held, f"the design's files are not those of this build, so {EVIDENCE} is missing, empty or cut off: rebuild")
    gs, lost = groups(held, prep["top"], files)
    if lost:
        out = none(lost, "no monitor can be put on this path: its registers, or the always block that clocks them, are not in the RTL under these names. Write each in one "
                         "always_ff block with its own clock")
    if gs and not tests:
        out["rows"].append({"pairs": [p for g in gs for p in g["pairs"]], "verdict": "few", "text": f"{BENCH}: the design has no tests/test_*_rtl.py; one must run {NEED}"})
        return out
    with tempfile.TemporaryDirectory() as t:
        cfg = Path(t) / "held.json"
        cfg.write_text(json.dumps({"top": prep["top"], "groups": gs, "mark": "FDA_HELD_" + secrets.token_hex(8)}))
        env = {**os.environ, ENV: str(cfg), "SIM": "icarus", "FDA_SIM_BUILD_ROOT": t + "/sim"}
        env.pop("FDA_COVERAGE", None)
        try:
            p = subprocess.run([os.environ.get("MUTATE_PYTHON", sys.executable), "-m", "pytest", "-q", "-p", "no:cacheprovider", *map(str, tests)], cwd=ROOT, env=env,
                               capture_output=True, text=True, timeout=timeout_s)
            rc, said = p.returncode, p.stdout + p.stderr
        except subprocess.TimeoutExpired:
            rc, said = -9, f"stopped after {timeout_s} s"
        log = cfg.with_suffix(".log").read_text() if cfg.with_suffix(".log").is_file() else ""
    unbound = sorted(set(re.findall(r"Unable to bind [^`']*[`']([^`']+)'", said)))
    for i, g in enumerate(gs):
        v, text = _verdict(g, i, log)
        if v != "moved" and unbound:
            v, text = "none", f"no monitor can be put on this path: the RTL has no register or clock of the name {', '.join(unbound[:4])}"
        elif v != "moved" and rc == -9:
            v, text = "few", f"{BENCH}: with the monitors attached the tests did not end within {timeout_s} s: make them shorter"
        elif v != "moved" and rc:
            v, text = "none", "the design's own tests do not pass with the monitors attached: " + " ".join(said.split())[-300:]
        out["rows"].append({"pairs": g["pairs"], "verdict": v, "text": text})
    return out


def answers(d: Path, prep: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """``{pair: (verdict, text)}`` from the evidence in the build directory ``d``; empty when there is none, or it is of another build's files."""
    try:
        e = json.loads((d / EVIDENCE).read_text())
        return {p: (r["verdict"], r["text"]) for r in e["rows"] for p in r["pairs"]} if e["sources_sha256"] == prep["sources_sha256"] else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--build", type=Path)
    ap.add_argument("--timeout-s", type=int, default=1800)
    a = ap.parse_args(argv)
    from flow.quartus import crossings as X
    d = (a.build or a.design / "build" / "base").resolve()
    prep = json.loads((d / "prepare.json").read_text())
    held = X.judge(d, prep, [])["record"].get("crossings", {}).get("held") or []
    e = check(held, prep, tests_of(a.design.resolve()), a.timeout_s)
    (d / EVIDENCE).write_text(json.dumps(e, indent=1) + "\n")
    for r in e["rows"]:
        print(f"held data: {r['verdict']}: {r['text'][:500]}")
    return 0 if all(r["verdict"] == "held" for r in e["rows"]) else 1


if __name__ == "__main__":
    sys.exit(main())
