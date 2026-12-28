"""Clock-crossing, reset and structure checks on a Quartus build (brief 352): what Quartus Lite can be made to say about the things Vivado's
``report_cdc``, ``report_drc`` and ``report_methodology`` judge on the other vendor.

Two sources, both made by ``run_quartus.sh`` after synthesis:

1. **Design Assistant** (``quartus_drc``). It refuses the MAX 10 family ("does not support current family", 12595), so the runner maps the same sources
   and the same SDC once more to a family it supports (``STAND_IN``) and runs it on that netlist. Its clock-crossing, reset and structure rules
   read the register-to-register structure the RTL asks for, not the device, so the stand-in answers them; it says nothing about MAX 10
   placement, timing or primitives, and a design with a MAX 10-only primitive does not map, which leaves these gates **not judged** with that reason.
2. **The input pins' register fan-outs** on the design's own MAX 10 netlist (``async_inputs.tcl`` in ``quartus_sta``), because Design Assistant does not
   report a switch or a button that reaches the logic with no synchroniser. Each asynchronous input must meet chains of at least two registers whose
   first stage feeds only the second.

Rules D101 and D103 (a crossing with no synchroniser, or with logic before it) also fire on right designs: clocks of one source that are timed, and data held still
behind a synchronised enable. After synthesis their findings are therefore ``open``: in ``not_judged`` by name, neither a pass nor a failure. :func:`settle` answers each one
from the design's own routed netlist (``crossings.py``, brief 460) and fails those the netlist gives no answer for.

Rule R102 (an external reset with no synchroniser) is about the same question as source 2, which reads the design's own netlist. It therefore counts only when
source 2 does not show the pin ending in synchroniser chains.

Which rules fail a gate and which are only recorded is in ``JUDGED`` and ``ADVISORY``; the seeded faults behind the choice are described (without
measured values) in docs/quartus_back_end.md.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

STAND_IN = "Cyclone IV E"          # the closest relative Design Assistant supports: the same 4-input logic element and M9K memory
CDC, RESET, STRUCTURE, INPUTS = "post_synth_cdc_synchronised", "post_synth_reset_synchronised", "post_synth_structure_rules_clean", "post_synth_async_inputs_synchronised"
GATES = (CDC, RESET, STRUCTURE, INPUTS)
DA_LOG, NET_FILE, POST_MAP_STA, ELAB_RPT = "design_assistant.log", "async_inputs.txt", "post_map.sta.rpt", "elaboration.map.rpt"
MESSAGE_LIMIT = 10000              # Design Assistant names at most 10 nodes of a finding by default: a finding with fewer names than it counts cannot be settled
MAX_RESET_CHAIN = 4                # stages of one reset synchroniser; a longer row of registers cleared by the pin is the design's own state

JUDGED = {"D101": CDC, "D103": CDC, "R101": RESET, "R102": RESET, "R103": RESET, "R104": RESET, "R105": RESET,
          "C101": STRUCTURE, "C102": STRUCTURE, "A101": STRUCTURE, "A102": STRUCTURE, "A105": STRUCTURE, "A103": STRUCTURE, "A104": STRUCTURE, "A107": STRUCTURE, "A108": STRUCTURE}
#: A102 and A105 are judged since brief 368 (a seeded fault each, and no finding on a kept passing design). A106 is recorded: every structure its definition
#: names is a gate fed back to itself, which is a combinational loop and fails as A101; its own seeded fault did not make it fire.
#: recorded, never failing: D102 cannot tell a Gray-coded pointer (right) from a binary bus synchronised bit by bit (wrong); the others are about power or fan-out
ADVISORY = {"D102": "a bus synchronised bit by bit: right for a Gray-coded pointer, wrong for a binary value", "C103": "small gated clock", "C104": "a clock also used as data",
            "C105": "clock not on a global net", "C106": "both clock edges used"}

_RULE = re.compile(r"\((Critical|High|Medium)\) Rule ([A-Z]\d+): (.*)")
_NODE = re.compile(r'Node\s+"([^"]+)"')


def parse_design_assistant(log: str) -> dict[str, Any]:
    """``{analysed, why, violations: [{rule, severity, text, nodes}]}`` from ``quartus_drc``'s messages (the stand-in's synthesis errors come first in the log)."""
    out: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in log.splitlines():
        m = _RULE.search(line)
        if m:
            cur = {"rule": m.group(2), "severity": m.group(1), "text": m.group(3).strip(), "nodes": []}
            out.append(cur)
        elif cur is not None and (n := _NODE.search(line)):
            cur["nodes"].append(n.group(1))
        elif not line.startswith("    "):
            cur = None
    done = "308006" in log or "finished post-synthesis analysis" in log
    err = next((x.strip() for x in log.splitlines() if re.match(r"\s*Error( \(\d+\))?:", x)), "")
    return {"analysed": done and not err, "why": "" if done and not err else (err[:300] or "Design Assistant did not finish"), "violations": out}


def parse_net(text: str) -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, list[str]]]:
    """``(pins, clears, regs)``: the registers each input pin reaches through logic, those it clears asynchronously, and each such register's fan-out."""
    out: dict[str, dict[str, list[str]]] = {"PIN": {}, "CLR": {}, "REG": {}}
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) >= 2 and f[0] in out:
            out[f[0]][f[1]] = [x for x in f[2:] if x]
    return out["PIN"], out["CLR"], out["REG"]


def async_ports(sdc: str, inputs: list[str], slow_ports: list[str]) -> list[str]:
    """The input port bits that have no timing relation to a clock: the board's slow ports, and those the SDC takes out of timing (``set_false_path -from``)."""
    cut: list[str] = []
    held: dict[str, str] = {}                                  # set NAME [get_ports ...]: the allow-list lets an SDC name a collection
    for raw in sdc.splitlines():
        code = re.sub(r"\$(\w+)", lambda m: held.get(m.group(1), m.group(0)), raw.split("#", 1)[0])
        m = re.match(r"\s*set\s+(\w+)\s+(\[.*\])\s*;?\s*$", code)
        if m:
            held[m.group(1)] = m.group(2)
        if re.search(r"\bset_false_path\b.*-from\b", code):
            for m in re.finditer(r"get_ports\s+(\{[^}]*\}|\S+)", code.split("-from", 1)[1].split("-to", 1)[0]):
                cut += m.group(1).strip("{}").rstrip("]" if m.group(1)[0] != "{" and m.group(1).count("[") < m.group(1).count("]") else "").split()

    def hit(p: str) -> bool:
        return any(p == c or p.split("[")[0] == c or fnmatch.fnmatchcase(p, c.replace("[", "[[]", 1)) for c in cut)
    return [p for p in inputs if hit(p) or any(re.fullmatch(rx, p) for rx in slow_ports)]


def input_problem(data: list[str], clears: list[str], regs: dict[str, list[str]], outputs: list[str]) -> str | None:
    """Why the registers an asynchronous input reaches are not synchronisers, or None.

    ``data``: registers it reaches through logic: each is a first stage, so it feeds exactly one other register (itself apart: an enable holds it) and
    no output pin. ``clears``: registers it clears or presets asynchronously: they must form reset synchronisers, rows of 2 to ``MAX_RESET_CHAIN``
    registers each feeding the next, whose last stage may feed anything."""
    for r in data:
        users = [x for x in regs.get(r, []) if x != r]
        if len(users) != 1:
            return f"is sampled by {r}, which feeds {len(users)} other registers or pins; a synchroniser's first stage feeds only its second"
        if users[0] in outputs:
            return f"is sampled by {r}, which drives the pin {users[0]} with no second stage"
        if users[0] in data:
            return f"reaches both {r} and {users[0]}, the register behind it, so the second stage does not protect anything"
    group = set(clears)
    heads = [r for r in clears if not any(r in regs.get(x, []) for x in clears if x != r)]
    if clears and not heads:
        return f"asynchronously clears {len(clears)} registers that feed each other ({', '.join(clears[:4])}) with no reset synchroniser"
    left = set(clears)
    for h in heads:
        row = [h]
        while True:
            users = [x for x in regs.get(row[-1], []) if x != row[-1]]
            if len(users) == 1 and users[0] in group and users[0] not in row:
                row.append(users[0])
            else:
                break
        left -= set(row)
        if not 2 <= len(row) <= MAX_RESET_CHAIN:
            return f"asynchronously clears {h} directly" + (f" (a row of {len(row)} registers)" if len(row) > 1 else "") + ", which is not a reset synchroniser"
    return f"asynchronously clears {sorted(left)[0]} directly, beside its reset synchroniser" if left else None


def judge(da_log: str | None, net_text: str | None, asyncs: list[str], outputs: list[str] | None = None) -> dict[str, Any]:
    """``{gates, findings: {gate: [text]}, advisories, not_judged: {gate: why}, open: [violation]}``. A source that is missing or refused leaves its gates not judged.
    ``open``: what D101 and D103 found, for :func:`settle` once the design is routed."""
    gates: dict[str, bool] = {}
    findings: dict[str, list[str]] = {g: [] for g in GATES}
    advisories: list[dict[str, Any]] = []
    dark: dict[str, str] = {}
    pins, clears, regs = parse_net(net_text) if net_text is not None else ({}, {}, {})
    failed = [x.split("\t") for x in (net_text or "").splitlines() if x.startswith("ERR\t")]
    if net_text is None:
        dark[INPUTS] = "the input fan-out query did not run on this build"
    elif net_text.rstrip().rsplit("\n", 1)[-1] != "END":
        dark[INPUTS] = "the input fan-out query stopped part-way on this build"
    elif failed:
        dark[INPUTS] = "the input fan-out query failed for " + "; ".join(" ".join(x[1:3])[:200] for x in failed[:4])
    else:
        for p in asyncs:
            why = input_problem(pins.get(p, []), clears.get(p, []), regs, outputs or [])
            if why:
                findings[INPUTS].append(f"input {p} {why}")
        gates[INPUTS] = not findings[INPUTS]
    da = parse_design_assistant(da_log) if da_log is not None else {"analysed": False, "why": "Design Assistant did not run on this build", "violations": []}
    if not da["analysed"]:
        dark.update({g: f"Design Assistant (on {STAND_IN}, since it does not support this device's family): {da['why']}" for g in (CDC, RESET, STRUCTURE)})
        return {"gates": gates, "findings": {k: v for k, v in findings.items() if v}, "advisories": [], "not_judged": dark, "open": []}
    waiting: list[dict[str, Any]] = []
    for v in da["violations"]:
        gate = JUDGED.get(v["rule"])
        what = f"rule {v['rule']} ({v['severity']}): {v['text']}" + (f" Nodes: {', '.join(v['nodes'][:8])}" if v["nodes"] else "")
        if v["rule"] == "R102" and v["nodes"] and all(
                (pins.get(n) or clears.get(n)) and input_problem(pins.get(n, []), clears.get(n, []), regs, outputs or []) is None for n in v["nodes"]):
            advisories.append({**v, "note": "not counted: on the design's own netlist the pin ends in synchroniser chains"})
        elif gate == CDC:
            waiting.append(v)
        elif gate:
            findings[gate].append(what)
        else:
            advisories.append({**v, "note": ADVISORY.get(v["rule"], "recorded only")})
    gates.update({g: not findings[g] for g in (RESET, STRUCTURE)})
    if waiting:
        dark[CDC] = "open until the design is routed, when its own netlist answers: " + "; ".join(f"rule {v['rule']} names {_names(v['nodes'])}" for v in waiting)
    else:
        gates[CDC] = True
    return {"gates": gates, "findings": {k: v for k, v in findings.items() if v}, "advisories": advisories, "not_judged": dark, "open": waiting}


def _names(names: list[str], most: int = 12) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "") if names else "no register"


def settle(waiting: list[dict[str, Any]], answers: dict[str, list[dict[str, str]]] | None, why_none: str = "") -> dict[str, Any]:
    """Each register D101 or D103 named, answered from the routed netlist: ``{ok: bool | None, findings, not_judged, notes}``, one note per finding.

    ``answers`` is ``crossings.judge``'s: for each register that launches a path to another clock, one ``{verdict, gate, text}`` per path, with the verdict ``good``, ``fails``
    (``gate`` fails the build), ``held`` or ``none`` (no gate judged it). None: the netlist's reports cannot be read, and then nothing is settled. A register with no path in the
    list, or with one that no gate judged, fails here: the rule found something and nothing else looked at it. ``ok`` is None when every register is answered and at
    least one answer is not "good"; the gate that fails, or the reason it is not judged, is then in ``not_judged``."""
    findings: list[str] = []
    fails, held, notes = [], [], []
    for v in waiting:
        good: list[str] = []
        before = len(findings), len(fails), len(held)
        head = f"rule {v['rule']} ({v['severity']}) on the RTL's structure"
        m = re.search(r"Found (\d+) ", v["text"])
        if not v["nodes"] or (m and int(m.group(1)) > len(v["nodes"])):
            findings.append(f"{head} counts {m.group(1) if m else 'some'} crossings and names {len(v['nodes'])}: those it does not name cannot be looked up in the routed netlist")
        for n in v["nodes"]:
            if answers is None:
                findings.append(f"{head} names {n} as a crossing with no right synchroniser, and the routed netlist cannot answer: {why_none}")
                continue
            got = answers.get(n, [])                   # a name that stands for a whole bus has no answer: which of its bits cross cannot be told from it
            blank = [a["text"] for a in got if a["verdict"] == "none"]
            if not got or blank:
                findings.append(f"{head} names {n} as a crossing with no right synchroniser, and no check of the routed netlist answers it: "
                                + (blank[0] if blank else "it lists no path from this register to a register's data on another clock (a path into an asynchronous clear is not listed)")
                                + ". Pass the signal through a marked two-register synchroniser")
            elif any(a["verdict"] == "fails" for a in got):
                fails.append((n, sorted({a["gate"] for a in got if a["verdict"] == "fails"})))
            elif any(a["verdict"] == "held" for a in got):
                held.append(n)
            else:
                good.append(n)
        rest = [w for w, b, now in zip(("fails: no answer", "fails in another gate", "not judged"), before, (len(findings), len(fails), len(held))) if now > b]
        if good:
            rest.insert(0, f"not counted: on the routed netlist every path from {_names(good)} is timed between clocks of one source or ends at a right synchroniser")
        notes.append("; ".join(rest))
    why = []
    if fails:
        why.append("answered on the routed netlist, where " + ", ".join(sorted({g for _, gs in fails for g in gs})) + f" fails for it: {_names([n for n, _ in fails])}")
    if held:
        why.append(f"not judged by any check: data that crosses with no synchroniser of its own, beside a synchronised control: {_names(held)}")
    return {"ok": False if findings else None if why else True, "findings": findings, "not_judged": "; ".join(why), "notes": notes}


def async_inputs_of(prep: dict[str, Any], inputs: Any) -> list[str]:
    """:func:`async_ports` for a build: the SDC and the board's slow ports from its ``prepare.json``."""
    import yaml
    sdc = "\n".join(f.read_text(errors="replace") for f in map(Path, prep.get("sdc") or []) if f.is_file())
    bf = Path(__file__).resolve().parents[2] / "boards" / str(prep.get("board")) / "board.yaml"
    slow = list((yaml.safe_load(bf.read_text()) or {}).get("slow_ports") or []) if bf.is_file() else []
    slow += [s.replace(r"\[", "").replace(r"\]", "") for s in slow]           # the scalar spelling of a connector bit
    return async_ports(sdc, list(inputs), slow)


def from_build(d: Path, prep: dict[str, Any]) -> dict[str, Any]:
    """:func:`judge` over a build directory's files."""
    da, net = d / DA_LOG, d / NET_FILE
    net_text = net.read_text(errors="replace") if net.is_file() else None
    outputs = [x.split("\t")[1] for x in (net_text or "").splitlines() if x.startswith("OUT\t")]
    return judge(da.read_text(errors="replace") if da.is_file() else None, net_text, async_inputs_of(prep, parse_net(net_text or "")[0]), outputs)


def stand_in_qsf(qsf: str) -> str:
    """The project's settings file for the family Design Assistant supports: the same sources, SDC and parameters; no pins, no device settings."""
    keep = [x for x in qsf.splitlines() if not re.search(r"set_(location|instance)_assignment|-name (FAMILY|DEVICE|INTERNAL_FLASH_UPDATE_MODE|PROJECT_OUTPUT_DIRECTORY)\b", x)]
    return "\n".join([f'set_global_assignment -name FAMILY "{STAND_IN}"', "set_global_assignment -name DEVICE AUTO", *keep,
                      *(f"set_global_assignment -name {x} {MESSAGE_LIMIT}" for x in ("DRC_DETAIL_MESSAGE_LIMIT", "DRC_VIOLATION_MESSAGE_LIMIT"))]) + "\n"


def main(argv: list[str] | None = None) -> int:
    """``python3 -m flow.quartus.structure <build dir> <top>``: write the stand-in project into ``<build dir>/design_assistant/``."""
    import sys
    d, top = Path((argv or sys.argv[1:])[0]), (argv or sys.argv[1:])[1]
    o = d / "design_assistant"
    o.mkdir(exist_ok=True)
    (o / f"{top}.qsf").write_text(stand_in_qsf((d / f"{top}.qsf").read_text()))
    (o / f"{top}.qpf").write_text(f'PROJECT_REVISION = "{top}"\n')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
