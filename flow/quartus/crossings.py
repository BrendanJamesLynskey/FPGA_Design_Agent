"""Clock crossings, synchroniser failure rate, exceptions and the analyser's own constraint checks on a routed Quartus build (brief 458).

``constraint_checks.tcl`` writes the files read here, on the design's own netlist: ``crossings.txt`` (every register-to-register path between two clocks, cut or
timed, with the fan-out and fan-in of the node it ends at), ``metastability.rpt``, ``clock_transfers.rpt``, ``exceptions.rpt`` and ``check_timing.rpt``. Five gates:

    crossings_have_synchronisers  a crossing between clocks of different sources goes straight from one register to the first register of a chain that the design marked
                                  as a synchroniser, and that register feeds only the next one
    synchroniser_mtbf_met         every identified chain has an MTBF of at least the limit
    clock_transfers_declared      clocks from different sources are not timed against each other, and clocks from one source are not cut
    exceptions_effective          no false path or multicycle is without a path or fully overridden
    timing_checks_clean           no finding of the check_timing items in ``JUDGED_CHECKS``

A report that is missing, empty or cut off fails every gate that reads it. What cannot be told from the reports is returned in ``not_judged`` with the reason: a gate with
nothing to judge, or with a chain the analyser gave no figure for, is there and not in ``gates``.

``report_metastability`` also lists chains nobody marked: any register that is fed from another clock and feeds one more register. So a listed chain is a synchroniser only
when its own section says "User Specified" (brief 471). A chain whose section does not say how it was found leaves the gate not judged.

The MTBF limit is the one the Vivado flow uses (``flow/cdc_margin.py`` ``MTBF_TARGET_YEARS``, or the spec's ``mtbf_requirement``). The analyser's figure stops at
"Greater than 1 Billion" years, which is that default limit, so a longer requirement cannot be judged here.

``judge`` also says, for every register that launches a path to another clock, what these gates made of each path (``answers``). ``structure.settle`` uses it to answer the
crossings that Design Assistant's rules named on the RTL's structure (brief 460).
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

from flow import cdc_margin
from flow.quartus import held_data as H
from flow.quartus import reports as R
from flow.quartus import structure as S

CROSSINGS, MTBF, TRANSFERS, EXCEPTIONS, CHECKS = ("crossings_have_synchronisers", "synchroniser_mtbf_met", "clock_transfers_declared",
                                                  "exceptions_effective", "timing_checks_clean")
GATES = (CROSSINGS, MTBF, TRANSFERS, EXCEPTIONS, CHECKS)
PIN_PATHS = "pins timed by another clock"
UNREAD_MARK = "metastability.rpt does not say whether the design marked the register as a synchroniser"
HELD_LIMIT = "held data beyond the cases simulated"
RESET_MTBF = "failure rate of a reset synchroniser"
STAGES = 2                         # registers of a synchroniser: the flow's convention (flow/cdc_margin.py bounds)
MTBF_LIMIT_YEARS = cdc_margin.MTBF_TARGET_YEARS
REPORT_CAP_YEARS = 1e9             # "Greater than 1 Billion": the largest figure report_metastability prints
MARK = '(* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)'

#: check_timing items that fail a build, each with what to do. The others are recorded (``ADVISORY_CHECKS`` says why).
JUDGED_CHECKS = {
    "multiple_clock": "two clocks reach the same registers: delete one, or say how they relate with set_clock_groups -logically_exclusive",
    "io_min_max_delay_consistency": "a minimum delay is larger than the maximum: correct the two values",
    "partial_input_delay": "an input delay has only -max or only -min: give both, from the data sheet",
    "partial_output_delay": "an output delay has only -max or only -min: give both, from the data sheet",
    "partial_multicycle": "a multicycle has only -setup or only -hold: a setup multicycle of N needs a hold multicycle of N-1",
    "multicycle_consistency": "a hold multicycle is not one less than its setup multicycle: a setup multicycle of N needs a hold multicycle of N-1",
}


def _table(text: str) -> dict[str, list[list[str]]]:
    """``crossings.txt`` by its first column."""
    out: dict[str, list[list[str]]] = {}
    for line in text.splitlines():
        f = line.split("\t")
        out.setdefault(f[0], []).append(f[1:])
    return out


def parse_chains(text: str, corners: int) -> dict[str, Any] | None:
    """``{chains: {first register: {years, text, source, blank, marked, stages}}}`` over every operating condition of ``metastability.rpt`` (``years``: the shortest MTBF; ``blank``:
    some condition gave none; ``marked``: the design marked it, None when a section does not say; ``stages``: its registers, None likewise), or None when the report does not
    hold ``corners`` whole sections."""
    parts = re.split(r"(?m)^; (?:MTBF|Metastability) Summary ;\s*$", text)[1:]
    if not corners or len(parts) != corners:
        return None
    chains: dict[str, dict[str, Any]] = {}
    for p in parts:
        if "No synchronizer chains to report" in p:
            continue
        got = cdc_margin.parse_quartus_metastability(p)
        details = len(re.findall(r"(?m)^Synchronizer Chain #\d+:", p))
        if got["n_chains"] is None and "doesn't meet its timing requirements" in p:
            got["n_chains"] = details                         # a design that misses timing gets the tables and no count line
        if not got["n_chains"] or not len(got["chains"]) == details == got["n_chains"]:
            return None                                       # a cut-off report, or more chains than were asked for
        said = chain_sections(p)
        for c in got["chains"]:
            y = chain_years(c["worst_mtbf"])
            old = chains.setdefault(c["sync"], {"years": None, "text": "", "source": c["source"], "blank": False, "marked": True, "stages": 99})
            for marked, stages in said.get(c["sync"]) or [(None, None)]:
                old["marked"] = None if None in (marked, old["marked"]) else marked and old["marked"]
                old["stages"] = None if None in (stages, old["stages"]) else min(stages, old["stages"])
            if y is None:
                old["blank"] = True
            elif old["years"] is None or y < old["years"]:
                old.update(years=y, text=c["worst_mtbf"])
    return {"chains": chains}


def chain_sections(text: str) -> dict[str, list[tuple[bool | None, int | None]]]:
    """``{first register: [(marked by the design, registers in the chain)]}`` from the chains' own sections; None for what a section does not say."""
    out: dict[str, list[tuple[bool | None, int | None]]] = {}
    for part in re.split(r"(?m)^Synchronizer Chain #\d+:", text)[1:]:
        node, how, n = (re.search(rf"(?m)^; *{k} *; *([^;]*?) *;", part) for k in
                        ("Synchronization Node", "Method of Synchronizer Identification", "Number of Synchronization Registers in Chain"))
        if node:
            out.setdefault(node[1], []).append(({"User Specified": True, "Automatic": False}.get(how[1]) if how else None, int(n[1]) if n and n[1].isdigit() else None))
    return out


def chain_years(text: str) -> float | None:
    """A chain's MTBF in years: the table's column is in years. None for "Not Calculated" and for anything that is not a figure."""
    if re.fullmatch(r"Greater than 1 Billion", text):
        return REPORT_CAP_YEARS
    m = re.fullmatch(r"(?:Less than )?([\d.]+(?:[eE][+-]?\d+)?)", text.replace(",", ""))
    return float(m.group(1)) if m else None


def parse_checks(text: str) -> dict[str, int] | None:
    """``{check: issues}`` from ``check_timing.rpt``'s summary; None when a judged item is not in it."""
    if not R.report_complete(text, "Summary"):
        return None
    rows = {r[0]: int(r[1]) for t in R._table(text, "Summary") for r in t[1:] if len(r) >= 2 and r[1].isdigit()}
    return rows if set(JUDGED_CHECKS) <= set(rows) else None


def check_rows(text: str, item: str) -> list[str]:
    """The detail rows of one check_timing item (its table is headed by the item's name, with or without words before it)."""
    title = item.replace("_", " ").lower()
    out = []
    for m in re.finditer(r"(?m)^; ([^;\n]+?)\s*;\s*$", text):
        if (" " + m.group(1).lower().replace("/", " ")).endswith(" " + title):       # "Setup/Hold Multicycle Consistency"
            out += [" ".join(x for x in r if x) for t in R._table(text, m.group(1)) for r in t[1:]]
            break
    return out


def roots(clocks: list[list[str]]) -> dict[str, str]:
    """``{clock: what it comes from}``: a generated clock's master, followed to a base clock; a base clock's own pin, so two clocks on one pin have one root."""
    info = {c[0]: (c[2] if len(c) > 2 else "", c[3:]) for c in clocks}

    def root(name: str, seen: tuple[str, ...] = ()) -> str:
        master, targets = info.get(name, ("", []))
        if master and master != name and master in info and master not in seen:
            return root(master, (*seen, name))
        return " ".join(sorted(targets)) or name
    return {n: root(n) for n in info}


def _side(cmd: str, flag: str) -> list[str] | None:
    """The names after ``-from`` or ``-to`` in one SDC command; None when the command has no such option, ``[]`` when they cannot be read (a variable, a nested list)."""
    m = re.search(rf"\s-(?:rise_|fall_)?{flag}\s+", cmd)
    if not m:
        return None
    rest = cmd[m.end():]
    g = (re.match(r"\[\s*get_\w+\s+(?:-\w+\s+)*\{([^}]*)\}\s*\]", rest) or re.match(r"\[\s*get_\w+\s+(?:-\w+\s+)*([^\s\[\]{}$]+(?:\[[\w*:]+\])?)\s*\]", rest)
         or re.match(r"\{([^}]*)\}", rest) or re.match(r"([^\s\[\]{}$]+(?:\[[\w*:]+\])?)(?=\s|$)", rest))
    names = g.group(1).split() if g else []
    return [] if any("$" in n for n in names) else names


def _hit(names: list[str] | None, node: str, clock: str) -> bool:
    """A name or wildcard of the SDC matches the node, with or without the ``entity:`` parts of its path, or its clock."""
    plain = "|".join(p.split(":", 1)[-1] for p in node.split("|"))
    return names is None or any(x == clock or re.fullmatch(re.escape(x).replace(r"\*", ".*").replace(r"\?", "."), n) for x in names for n in (node, plain))


def bounded(cmds: list[str], x: dict[str, str]) -> bool | None:
    """A ``set_max_delay`` of the SDC covers this crossing, so its delay is judged for what the crossing needs. None when one is there that cannot be read here."""
    unread = False
    for c in cmds:
        if not c.startswith("set_max_delay "):
            continue
        a, b = _side(c, "from"), _side(c, "to")
        if a == [] or b == [] or " -through" in c:
            unread = True
        elif (a is not None or b is not None) and _hit(a, x["src"], x["from"]) and _hit(b, x["dst"], x["to"]):
            return True
    return None if unread else False


def exclusive(cmds: list[str], a: str, b: str) -> bool:
    """The SDC says that the two clocks never run at the same time (``set_clock_groups -logically_exclusive`` or ``-physically_exclusive``), so a cut is right."""
    for c in cmds:
        if c.startswith("set_clock_groups ") and re.search(r"-(?:logically|physically)_exclusive", c):
            names = re.findall(r"[^\s{}\[\]]+", c)
            if all(any(fnmatch.fnmatchcase(k, n) for n in names) for k in (a, b)):
                return True
    return False


def synchronised_control(dst: str, srcs: list[str], fin: dict[str, list[str]], seconds: set[str]) -> bool:
    """One of the receiving side's registers that reach ``dst`` is, or follows within three registers, the second stage of a synchroniser on a crossing."""
    todo, seen = {n for n in fin.get(dst, []) if n != dst and n not in srcs}, {dst, *srcs}
    for _ in range(4):
        if todo & seconds:
            return True
        seen |= todo
        todo = {m for n in todo for m in fin.get(n, [])} - seen
    return False


def transfer_pairs(text: str) -> set[tuple[str, str]] | None:
    """The pairs of different clocks that have paths, timed or cut, in ``clock_transfers.rpt``; None when either of its two tables is not whole."""
    if not (R.report_complete(text, "Setup Transfers") and R.report_complete(text, "Hold Transfers")):     # the last table too, so a report cut anywhere is seen
        return None
    return {(r[0], r[1]) for r in (R._table(text, "Setup Transfers") or [[]])[0][1:] if len(r) > 2 and r[0] != r[1] and any(c not in ("", "0") for c in r[2:])}


def _spec_limit(d: Path, prep: dict[str, Any]) -> tuple[float, str]:
    from flow.gates import _mtbf_requirement
    r = _mtbf_requirement(d, prep)
    return (r["years"], "the spec's mtbf_requirement") if r else (MTBF_LIMIT_YEARS, "the flow's default, as on the Vivado side")


def judge(d: Path, prep: dict[str, Any], cmds: list[str]) -> dict[str, Any]:
    """``{gates, findings, not_judged, record, answers, unread}`` for the five gates of a build directory. ``answers``: ``{register: [{verdict, gate, text}]}`` for every path between
    two clocks, or None when a report it needs cannot be read (``unread`` says which). A register whose clock launches more paths than are listed has the verdict ``none``."""
    texts = {n: (d / n).read_text(errors="replace") if (d / n).is_file() else "" for n in
             ("crossings.txt", "metastability.rpt", "clock_transfers.rpt", "check_timing.rpt", "exceptions.rpt", "constraint_checks.txt", S.NET_FILE)}
    findings: dict[str, list[str]] = {g: [] for g in GATES}
    dark: dict[str, str] = {}
    record: dict[str, Any] = {}

    def missing(name: str, *gates: str) -> None:
        for g in gates:
            findings[g].append(f"{name} is missing, empty or cut off: rebuild")

    m = re.search(r"(?m)^corners (\d+)$", texts["constraint_checks.txt"])
    mt = parse_chains(texts["metastability.rpt"], int(m.group(1)) if m else 0)
    whole = texts["crossings.txt"].rstrip().rsplit("\n", 1)[-1] == "END"
    tab = _table(texts["crossings.txt"]) if whole else {}
    if whole and not tab.get("CLOCK"):
        whole = False
    pairs = transfer_pairs(texts["clock_transfers.rpt"])
    if mt is None:
        missing("metastability.rpt", CROSSINGS, MTBF)
    if not whole:
        missing("crossings.txt", CROSSINGS, MTBF, TRANSFERS)
    if pairs is None:
        missing("clock_transfers.rpt", TRANSFERS)
    chains = (mt or {}).get("chains", {})
    unsure = {n for n, c in chains.items() if None in (c["marked"], c["stages"])}      # listed, and the report does not say whether the design marked it
    syncs = {n for n, c in chains.items() if c["marked"]} - unsure
    every = [dict(zip(("from", "to", "how", "src", "dst", "levels"), r)) for r in tab.get("XING", [])]
    ports = {r[0] for k in ("IN", "OUT") for r in tab.get(k, [])}
    xs = [x for x in every if x["src"] not in ports and x["dst"] not in ports]          # a path to or from a pin is I/O timing, not a crossing
    if len(xs) < len(every):
        dark[PIN_PATHS] = "I/O timing against another clock is not a crossing: whether the two clocks are related is not judged: " + "; ".join(
            sorted({f"{x['from']} to {x['to']}" for x in every if x not in xs})[:12])
    full = [" to ".join(f) for f in tab.get("FULL", [])]
    answers: dict[str, list[dict[str, str]]] = {}

    def answer(src: str, verdict: str, gate: str, text: str) -> None:
        answers.setdefault(src, []).append({"verdict": verdict, "gate": gate, "text": text})

    heads: set[str] = set()                                    # first registers that should have an MTBF
    values: set[str] = set()                                   # listed registers that take a value of several bits, or held data: they need no mark and no MTBF

    root = roots(tab.get("CLOCK", []))
    if whole and mt is not None:
        fan, fin = ({r[0]: r[1:] for r in tab.get(k, [])} for k in ("FAN", "FIN"))
        outs = {r[0] for r in tab.get("OUT", [])}
        held: list[str] = []
        shown, told = H.answers(d, prep), set()                # what a simulation with monitors said of each (brief 460)
        seconds = {u for x in xs if x["dst"] in syncs | unsure and root.get(x["from"]) != root.get(x["to"]) for u in fan.get(x["dst"], [])}
        by_end: dict[str, list[dict[str, str]]] = {}
        # what else reaches a first stage at any moment: an input pin with no timing, and a register of a related clock whose path is cut
        loose: dict[str, set[str]] = {}
        pins, _, _ = S.parse_net(texts[S.NET_FILE])
        for p in S.async_inputs_of(prep, pins):
            for r in pins.get(p, []):
                loose.setdefault(r, set()).add(p)
        for x in every:
            unrelated = root.get(x["from"]) != root.get(x["to"])
            if (x["src"] in ports and (unrelated or x["how"] == "cut")) or (x["src"] not in ports and not unrelated and x["how"] == "cut" and not exclusive(cmds, x["from"], x["to"])):
                loose.setdefault(x["dst"], set()).add(x["src"])
        for x in xs:                                           # clocks of one source: clock_transfers_declared judges a cut between them
            if root.get(x["from"]) != root.get(x["to"]):
                by_end.setdefault(x["dst"], []).append(x)
        widths: dict[tuple, set[str]] = {}                     # the bits of one register that go from one clock to another into one register
        whole_value = lambda x: tuple(re.sub(r"(\[\d+\]|~\w+)+$", "", x[k]) for k in ("src", "dst")) + (x["from"], x["to"])     # noqa: E731
        for x in (g for group in by_end.values() for g in group):
            widths.setdefault(whole_value(x), set()).add(x["dst"])
        unread_marks: list[str] = []
        for dst, group in sorted(by_end.items()):
            x = group[0]
            what = f"the crossing from {x['src']} ({x['from']}) to {dst} ({x['to']})"
            users = [u for u in fan.get(dst, []) if u != dst]
            srcs = sorted({g["src"] for g in group})
            depth = max(int(g["levels"] or 0) for g in group)     # a direct path counts 0 or 1
            before = len(findings[CROSSINGS])
            bits = len(widths[whole_value(x)])
            if dst in syncs | unsure:
                heads.add(dst)
                unread_marks += [dst] if dst in unsure else []
                if len(users) != 1 or users[0] in outs:
                    findings[CROSSINGS].append(f"{what}: {dst} is the first stage of a synchroniser and feeds {len(users)} registers or pins ({', '.join(users[:4])}); it may feed only the second stage")
                also = sorted(loose.get(dst, set()) - set(srcs))
                if len(srcs) > 1 or depth > 1 or also:
                    findings[CROSSINGS].append(f"{what}: logic stands before the synchroniser, so {dst} can catch a pulse while its inputs change ({', '.join([*srcs, *also][:4])}): "
                                               "register the result on the sending clock and synchronise that register")
                if len(findings[CROSSINGS]) == before and dst in syncs and chains[dst]["stages"] < STAGES:
                    findings[CROSSINGS].append(f"{what}: the synchroniser that starts at {dst} has {chains[dst]['stages']} register and needs {STAGES}, with nothing between them")
            elif len(srcs) == 1 and depth <= 1 and synchronised_control(dst, srcs, fin, seconds):
                held.append(f"{x['src']} to {dst}")
                values.add(dst)
                said, text = shown.get(held[-1], H.NO_EVIDENCE)
                if said != "held":
                    before = -1
                    if text not in told:                       # one finding stands for every bit of a value
                        told.add(text)
                        findings[CROSSINGS].append(f"{what} has no synchroniser of its own, beside a synchronised control: {text}" if said == "none" else text)
            elif bits > 1:
                values.add(dst)
                before = -1
                if whole_value(x) not in told:                 # one finding stands for every bit of a value
                    told.add(whole_value(x))
                    findings[CROSSINGS].append(f"{what} is one of {bits} bits of a value that is not taken straight from one register on a synchronised control. Do not mark its registers as synchronisers: bits that "
                                               "are synchronised one by one arrive in different clock cycles. Keep the value still and take it on a synchronised request (a handshake), or use an "
                                               "asynchronous FIFO. Only a Gray-coded value, or signals that are never read together, may pass bit by bit, and then both registers carry the mark")
            elif dst in chains:
                findings[CROSSINGS].append(f"{what} ends at a register that the design does not mark as a synchroniser; the timing analyser only lists it because it feeds one more register. "
                                           f"If {dst} and the register after it are a synchroniser for this one bit, mark both with {MARK}")
            else:
                several = f" ({dst} feeds {len(users)} registers or pins; a first stage feeds only the second)" if len(users) > 1 else ""
                findings[CROSSINGS].append(f"{what} ends at no synchroniser the timing analyser can identify{several}: pass it through two registers with nothing between them and "
                                           f"mark both with {MARK}; move a multi-bit value by Gray code, a handshake or an asynchronous FIFO")
            verdict = "fails" if len(findings[CROSSINGS]) > before else "none" if dst in unsure else "good"
            for s in srcs:
                answer(s, verdict, CROSSINGS, f"{s} to {dst}" + (f": {UNREAD_MARK}" if dst in unsure else ""))
        if not by_end and not findings[CROSSINGS]:
            dark[CROSSINGS] = "the design has no path between two clocks of different sources, so there is no crossing to judge"
        elif unread_marks:
            dark[CROSSINGS] = f"{UNREAD_MARK}: {', '.join(unread_marks[:12])}"
        elif full:
            dark[CROSSINGS] = f"more crossings than are read ({'; '.join(full)}): only part of them was judged"
        findings[CROSSINGS].sort(key=lambda f: f.startswith(H.BENCH))     # the test author's last: agent/graph reads the first
        if held and not findings[CROSSINGS]:
            dark[HELD_LIMIT] = (f"{H.LIMIT}. {CROSSINGS} rests on such a simulation for these paths, which end at no synchroniser and share their destination with a "
                                f"synchronised control: {'; '.join(held[:12])}" + (f" and {len(held) - 12} more" if len(held) > 12 else ""))
        record["crossings"] = {"asynchronous": len(by_end), "held": held, "timed": sum(x["how"] == "timed" for x in xs),
                               "marked": len(syncs & set(by_end)), "listed_only": sorted(set(chains) - syncs - unsure)}

        net = texts[S.NET_FILE]
        no_pins = net.rstrip().rsplit("\n", 1)[-1] != "END" or bool(re.search(r"(?m)^ERR\b", net))
        for p in S.async_inputs_of(prep, pins):
            heads.update(r for r in pins.get(p, []))
        # a reset pin's synchroniser is judged by post_synth_async_inputs_synchronised; the analyser may give it no chain, and then nothing is known of its failure rate
        _, clears, regs = S.parse_net(net)
        no_rate = sorted({f"{p} into {r}" for p in S.async_inputs_of(prep, pins) for r in clears.get(p, []) if r not in chains and not any(r in regs.get(q, []) for q in clears[p] if q != r)})
        if no_rate:
            dark[RESET_MTBF] = f"metastability.rpt has no chain for {'; '.join(no_rate[:12])}: that the synchroniser is there is judged, its MTBF is not known"
        limit, whose = _spec_limit(d, prep)
        low = [f"the synchroniser that starts at {n} has an MTBF of {c['text']} years, below the limit of {limit:g} years ({whose}): give it more time to settle "
               "(nothing between its stages, a third stage, or a slower clock)"
               for n, c in sorted(chains.items()) if c["years"] is not None and c["years"] < min(limit, REPORT_CAP_YEARS)]
        findings[MTBF] += low
        blank = sorted(n for n, c in chains.items() if c["blank"] and n not in values)
        lost = sorted(heads - set(chains))
        if not low:
            why = [f"{S.NET_FILE} is missing or cut off, so the input pins' synchronisers are not known"] if no_pins else []
            if blank:
                why.append(f"identified but Not Calculated (not marked, or the design misses timing): {', '.join(blank[:12])}")
            if lost:
                why.append(f"not identified as a chain (not marked): {', '.join(lost[:12])}")
            if not why and limit > REPORT_CAP_YEARS:
                why.append(f"the limit is {limit:g} years ({whose}) and the analyser's figure stops at {REPORT_CAP_YEARS:g} years")
            if not set(chains) - values and not lost and not no_pins:
                why.append("the design has no synchroniser on a crossing or an asynchronous input")
            if why:
                dark[MTBF] = "; ".join(why)
        record["mtbf"] = {"chains": len(chains), "uncomputed": blank, "not_identified": lost, "resets_without_chain": no_rate, "limit_years": limit, "limit_from": whose}

    if whole and pairs is not None:
        seen: set[tuple[str, str]] = set()
        for a, b in sorted(pairs - {(x["from"], x["to"]) for x in every}):
            findings[TRANSFERS].append(f"crossings.txt has no path from {a} to {b} and clock_transfers.rpt has some: rebuild")
        unread: set[str] = set()
        unmarked: set[str] = set()                             # cut between clocks of one source, into a chain whose mark cannot be read
        for x in xs:
            p = (x["from"], x["to"])
            if p in seen:
                continue
            same = root.get(p[0]) == root.get(p[1])
            bound = bounded(cmds, x) if x["how"] == "timed" and not same else True
            if bound is None:
                unread.add(f"{p[0]} to {p[1]}")
            elif not bound:
                seen.add(p)
                findings[TRANSFERS].append(f"design.sdc: {p[0]} and {p[1]} come from different sources and are timed against each other as if their phase were fixed (for example "
                                           f"{x['src']} to {x['dst']}): add set_clock_groups -asynchronous for the two clocks, and synchronise every crossing")
            elif x["how"] == "cut" and same and x["dst"] in unsure:
                unmarked.add(x["dst"])
            elif x["how"] == "cut" and same and x["dst"] not in syncs and not exclusive(cmds, *p):
                seen.add(p)
                findings[TRANSFERS].append(f"design.sdc: {p[0]} and {p[1]} come from one source ({root[p[0]]}) and are cut from each other, so {x['src']} to {x['dst']} is neither timed nor synchronised: "
                                           "remove the set_clock_groups or false path between them")
        for x in xs:                                           # clocks of one source: timed is the timing gates' to judge; cut is a fault of the SDC, or not judged at all
            p = (x["from"], x["to"])
            if root.get(p[0]) == root.get(p[1]):
                verdict = "good" if x["how"] == "timed" or exclusive(cmds, *p) else "fails" if p in seen else "none"
                answer(x["src"], verdict, TRANSFERS, f"{x['src']} to {x['dst']} is cut between two clocks of one source, where no gate judges a synchroniser")
        if len(root) < 2:
            dark[TRANSFERS] = "the design has one clock"
        elif unread or full or unmarked:
            dark[TRANSFERS] = "; ".join(([f"a set_max_delay that cannot be read here may cover {', '.join(sorted(unread))}"] if unread else [])
                                        + ([f"{UNREAD_MARK}: {', '.join(sorted(unmarked)[:12])}"] if unmarked else [])
                                        + ([f"more paths than are read: {'; '.join(full)}"] if full else []))

    if not R.report_complete(texts["exceptions.rpt"], "Report Exceptions Summary"):
        missing("exceptions.rpt", EXCEPTIONS)
    else:
        rows = [e for e in R.parse_exceptions(texts["exceptions.rpt"]) if e["command"] in ("set_false_path", "set_multicycle_path")]
        for e in rows:
            # a false path on a port alone is the flow's own line for a slow or unused pin, whose path may not exist
            ends = [x for x in (e["from"], e["to"]) if x]
            if e["command"] == "set_false_path" and all("get_ports" in x for x in ends):
                continue
            if e["status"].lower().startswith(("invalid", "fully")):
                findings[EXCEPTIONS].append(f"design.sdc: {e['command']} {e['value']} from {e['from'] or 'anything'} to {e['to'] or 'anything'} is {e['status'].lower()}: it changes no path. "
                                            "Correct its names, or delete it")
        if not rows:
            dark[EXCEPTIONS] = "the design has no false path or multicycle"

    ct = parse_checks(texts["check_timing.rpt"])
    if ct is None:
        missing("check_timing.rpt", CHECKS)
    else:
        for item, fix in JUDGED_CHECKS.items():
            rows_ = check_rows(texts["check_timing.rpt"], item) if ct[item] else []
            if ct[item] and not rows_:
                findings[CHECKS].append(f"check_timing.rpt counts {ct[item]} for {item} and has no table for it: rebuild")
            bad = [x for x in rows_ if item != "io_min_max_delay_consistency" or not re.search(r"\bis equal to\b", x)]     # one value for both is how a slow pin is written
            if bad:
                findings[CHECKS].append(f"design.sdc: check_timing {item} ({len(bad)}): {fix}. {'; '.join(bad[:4])}")
        record["check_timing"] = {k: v for k, v in ct.items() if v}
    unread_ = [n for n, bad in (("crossings.txt", not whole), ("metastability.rpt", mt is None), ("clock_transfers.rpt", pairs is None)) if bad]
    unread_why = f"{', '.join(unread_)} is missing, empty or cut off: rebuild" if unread_ else ""
    for a, b in ((f[0], f[-1]) for f in tab.get("FULL", [])):
        for s in {x["src"] for x in xs if x["from"] == a}:
            answer(s, "none", CROSSINGS, f"there are more crossings from {a} to {b} than are listed, so another path of {s} may be missing")
    return {"answers": None if unread_why else answers, "unread": unread_why, "gates": {g: not findings[g] for g in GATES if findings[g] or g not in dark}, "findings": {k: v for k, v in findings.items() if v},
            "not_judged": {k: v for k, v in dark.items() if not findings.get(k)}, "record": record}
