"""Which low-power levers a design uses (brief 266, item 3): an inspection list generated from the routed design and the RTL, advisory.

A spec that states a power goal (``flow/goals.py``: ``power``, ``idle_power`` or ``energy_per_op``) gets the ranked levers for its family
as a knowledge-bank skill (``low-power`` and ``power-analysis`` sections, routed by ``agent/graph/router.py``). This module records what
the finished design actually does, so that a review and the closure step can see which levers are unused. **Advisory**: no gate reads it,
and an unused lever is not a failure (a design with nothing idle has nothing to enable).

Inputs: ``power_levers.txt`` (``flow/power_levers.tcl``, written by the build when ``FDA_POWER_LEVERS=1``), ``dsp_cells.txt``
(``flow/dsp_cells.tcl``) and the RTL source files. ``python -m flow.power_levers <build_dir> [rtl files...]`` writes ``power_levers.json``.

Items, in the order the knowledge bank ranks the levers (the rank is a documented-effect rank, not a measurement of this design):

``clock_gating``    BUFGCE / BUFHCE with a signal on CE (the one clock-gating element a fabric clock tree allows); an enable tied high gates nothing.
``register_enable`` flip-flops whose CE pin is driven by a signal, by first-level block; a block with many registers and none enabled toggles
                    its clock-driven load every clock.
``bram_enable``     block RAMs whose enable pins are driven by a signal (a RAM enabled every clock reads every clock) and output registers.
``dsp_registers``   DSP48 cells with the input, multiplier and output registers used (a registered DSP switches less and runs faster).
``rtl_gated_clock`` a clock built from logic in the RTL (``assign gclk = clk & en``): forbidden unless the spec allows it (glitches, skew).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = 1
BIG_BLOCK_FF = 64          # a block of at least this many registers with no enabled register is listed


def _kv(parts: list[str]) -> dict[str, str]:
    return dict(p.split("=", 1) for p in parts if "=" in p)


def parse_levers_txt(text: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {"BUF": [], "BRAM": [], "FF": []}
    for l in text.splitlines():
        p = l.split()
        if not p or p[0] not in out:
            continue
        if p[0] == "FF":
            kv = _kv(p[2:])
            out["FF"].append({"block": p[1], "total": int(kv.get("total", 0)), "ce_signal": int(kv.get("ce_signal", 0)),
                              "ce_const1": int(kv.get("ce_const1", 0))})
        else:
            out[p[0]].append({"cell": p[1], "ref": p[2], **_kv(p[3:])})
    return out


def parse_dsp(text: str) -> list[dict[str, Any]]:
    rows = []
    for l in text.splitlines():
        p = l.split()
        if len(p) >= 2:
            rows.append({"cell": p[0], "ref": p[1], **_kv(p[2:])})
    return rows


_GATED = re.compile(r"\bassign\s+(\w*(?:clk|clock)\w*)\s*=\s*[^;]*\b\w*(?:clk|clock)\w*\b\s*(?:&|\|)", re.I)
_GATED_ALWAYS = re.compile(r"always\s*(?:@\s*\(\s*(?:posedge|negedge)\s+\w*(?:gclk|gated|clk_g)\w*)", re.I)


def rtl_scan(files: dict[str, str]) -> dict[str, Any]:
    gated, bufgce = [], []
    for name, t in files.items():
        t = re.sub(r"//[^\n]*", "", t)
        gated += [f"{name}: {m.group(0)[:80]}" for m in _GATED.finditer(t)]
        gated += [f"{name}: {m.group(0)[:80]}" for m in _GATED_ALWAYS.finditer(t)]
        bufgce += [name for _ in re.finditer(r"\bBUFGCE\w*\s*(?:#\s*\([^)]*\)\s*)?\w+\s*\(", t)]
    return {"gated_clock_logic": gated, "bufgce_instances": bufgce}


def inspect(levers_txt: str | None, dsp_txt: str | None, rtl: dict[str, str] | None, allows_clock_gating: bool = True) -> dict[str, Any]:
    """The inspection list. Each item: ``{id, status, evidence, advice}``; ``status`` is ``used``, ``partly``, ``not_used``, ``n/a`` (nothing
    of that kind in the design) or ``unknown`` (the source file was not given)."""
    items: list[dict[str, Any]] = []
    lv = parse_levers_txt(levers_txt) if levers_txt is not None else None
    rs = rtl_scan(rtl) if rtl is not None else None

    def add(i: str, status: str, evidence: str, advice: str = "") -> None:
        items.append({"id": i, "status": status, "evidence": evidence, "advice": advice})

    if lv is None:
        add("clock_gating", "unknown", "no power_levers.txt (build with FDA_POWER_LEVERS=1)")
    else:
        bufs = lv["BUF"]
        gated = [b for b in bufs if b.get("CE") == "signal"]
        if gated:
            add("clock_gating", "used", f"{len(gated)} of {len(bufs)} BUFGCE/BUFHCE have a signal on CE: " + ", ".join(b["cell"] for b in gated[:4]))
        elif bufs:
            add("clock_gating", "not_used", f"{len(bufs)} BUFGCE/BUFHCE, every CE tied high",
                "drive CE from a registered enable if a whole block is idle for long stretches (only if the spec allows gating)" if allows_clock_gating else "")
        else:
            add("clock_gating", "not_used", "no BUFGCE or BUFHCE in the design",
                "a block idle for long stretches can sit behind a BUFGCE whose CE is a registered enable (only if the spec allows gating)"
                if allows_clock_gating else "the spec does not allow clock gating")
        ffs = lv["FF"]
        tot = sum(b["total"] for b in ffs)
        en = sum(b["ce_signal"] for b in ffs)
        if not tot:
            add("register_enable", "n/a", "no flip-flops")
        else:
            idle_big = [b["block"] for b in ffs if b["total"] >= BIG_BLOCK_FF and b["ce_signal"] == 0]
            st = "used" if en and not idle_big else "partly" if en else "not_used"
            add("register_enable", st, f"{en} of {tot} flip-flops have a signal on CE; {tot - en - sum(b['ce_const1'] for b in ffs)} have no CE pin driven"
                f"; blocks of {BIG_BLOCK_FF}+ registers with no enabled register: {', '.join(idle_big) or 'none'}",
                "give the registers of a block that can sit idle a registered clock enable (a CE pin costs no LUT)" if idle_big or not en else "")
        br = lv["BRAM"]
        if not br:
            add("bram_enable", "n/a", "no block RAM")
        else:
            tied = [b for b in br if b.get("ENA") == "const1" or b.get("ENB") == "const1"]
            reg = [b for b in br if b.get("DOA_REG") == "1" or b.get("DOB_REG") == "1"]
            st = "used" if not tied else "not_used" if len(tied) == len(br) else "partly"
            add("bram_enable", st, f"{len(br) - len(tied)} of {len(br)} block RAMs have enables driven by a signal; {len(reg)} use the output register",
                "enable a RAM only when it is read or written (EN from the access strobe); a RAM enabled every clock reads every clock" if tied else "")
    if dsp_txt is None:
        add("dsp_registers", "unknown", "no dsp_cells.txt")
    else:
        ds = parse_dsp(dsp_txt)
        if not ds:
            add("dsp_registers", "n/a", "no DSP48")
        else:
            full = [d for d in ds if d.get("AREG", "0") not in ("0",) and d.get("MREG") == "1" and d.get("PREG") == "1"]
            add("dsp_registers", "used" if len(full) == len(ds) else "partly" if full else "not_used",
                f"{len(full)} of {len(ds)} DSP48 use input, multiplier and output registers",
                "use the DSP48 input (AREG/BREG), multiplier (MREG) and output (PREG) registers; they cost no fabric" if len(full) < len(ds) else "")
    if rs is None:
        add("rtl_gated_clock", "unknown", "no RTL given")
    elif rs["gated_clock_logic"]:
        add("rtl_gated_clock", "not_used", "clock built from logic: " + "; ".join(rs["gated_clock_logic"][:3]),
            "replace the logic gate by a clock enable on the registers, or by a BUFGCE when the spec allows gating")
    else:
        add("rtl_gated_clock", "used", "no clock built from logic in the RTL given")
    return {"schema": SCHEMA, "advisory": True, "items": items}


def main(argv: list[str] | None = None) -> int:
    a = sys.argv[1:] if argv is None else argv
    if not a:
        print(__doc__)
        return 2
    d = Path(a[0])
    f = lambda n: (d / n).read_text() if (d / n).is_file() else None          # noqa: E731
    rtl = {p: Path(p).read_text() for p in a[1:]} or None
    res = inspect(f("power_levers.txt"), f("dsp_cells.txt"), rtl)
    (d / "power_levers.json").write_text(json.dumps(res, indent=1) + "\n")
    for i in res["items"]:
        print(f"{i['id']:16} {i['status']:9} {i['evidence']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
