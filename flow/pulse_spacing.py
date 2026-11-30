#!/usr/bin/env python3
"""Closest safe spacing of pulses across a clock-domain crossing (brief 252; Edwards 2026 ch. 5.4, AMD UG974 v2026.1).

A pulse that crosses between unrelated clocks as a pulse (``xpm_cdc_pulse``, or a toggle synchroniser built by hand) turns into a level change in the source
domain, crosses through a synchroniser, and turns back into a pulse. Two source pulses that follow each other too closely merge in the synchroniser and the second
is lost, silently, and only under some phase relations: a zero-delay simulation does not show it (flow/cdc_inject.py's delay model does).

The minimum spacing, from the two clock periods Ts (source) and Td (destination), as two numbers:

    ug974_ns  = width + 2 x max(Ts, Td)       the rule that fails a design. Source: AMD UG974 v2026.1 (the xpm_cdc_pulse src_pulse port): the gap from the
                                              FALLING edge of one src_pulse to the RISING edge of the next is at least 2 x the larger of the two clock periods.
                                              The spacing used here is start of one pulse to start of the next, so the pulse width (``width_src_cycles`` x Ts,
                                              default one source cycle) is added.
    book_ns   = 3 x Td                        advisory: the textbook rule of thumb, "at least 2 to 3 destination cycles" (Edwards 2026 ch. 5.4, whose worked example
                                              is 322.27 MHz into 156.25 MHz, 19.2 ns). It exceeds ug974_ns only when the destination is slower than the source by
                                              more than the pulse width; then a spacing between the two is allowed by AMD and flagged as tight.

There is no further percentage margin on ug974_ns: AMD's figure already carries a factor of two over the one larger period that the synchroniser physically needs, and a
clock tolerance of a few hundred ppm is far below it. A spacing equal to ug974_ns passes.

``min_spacing`` per crossing (architecture.yaml ``crossings``): ``min_spacing_ns`` (a number), ``min_spacing_src_cycles`` (source clock cycles) or ``min_spacing: unknown``.
The design's spec.yaml ``pulse_spacing`` (the interview's answer, agent/graph/interview.py) applies to every pulse crossing that states none. ``unknown`` means no pulse synchroniser:
a counter (the source counts events, the destination sees the difference) or an asynchronous FIFO, which have no spacing limit.

Findings (``level`` fail blocks, warn is advisory; flow/standards_check.py STD-CDC-04):
    unknown   fail   a pulse crossing whose closest spacing is unknown
    short     fail   the stated spacing is below ug974_ns
    tight     warn   the stated spacing is between ug974_ns and book_ns
    unstated  warn   no spacing is stated for a pulse crossing (every design committed before brief 252)
    noclock   warn   a clock's frequency is not declared, so the minimum cannot be computed
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

PULSE_PRIMITIVES = ("xpm_cdc_pulse", "pulse_cdc")
BOOK_CYCLES = 3.0


def min_spacing_ns(src_mhz: float, dst_mhz: float, width_src_cycles: float = 1.0) -> dict[str, float]:
    """The two minimum spacings, start of pulse to start of next, in ns. Raises ValueError for a non-positive frequency."""
    if src_mhz <= 0 or dst_mhz <= 0:
        raise ValueError("clock frequencies must be positive")
    ts, td = 1000.0 / src_mhz, 1000.0 / dst_mhz
    return {"src_period_ns": round(ts, 4), "dst_period_ns": round(td, 4),
            "ug974_ns": round(width_src_cycles * ts + 2.0 * max(ts, td), 4), "book_ns": round(BOOK_CYCLES * td, 4)}


def _freq(arch: dict[str, Any], name: str) -> float | None:
    for d in arch.get("clock_domains") or []:
        if isinstance(d, dict) and d.get("name") == name:
            try:
                return float(d["freq_mhz"]) if d.get("freq_mhz") else None
            except (TypeError, ValueError):
                return None
    return None


def _stated(x: dict[str, Any], spec_ps: dict[str, Any] | None, ts: float | None) -> tuple[str, float | None, str]:
    """(kind, spacing in ns or None, where it came from): kind is unknown, value or none."""
    for src, d in (("the crossing", x), ("spec.yaml pulse_spacing", spec_ps or {})):
        if str(d.get("min_spacing", "")).lower() == "unknown" or d.get("unknown") is True:
            return "unknown", None, src
        if d.get("min_spacing_ns") is not None:
            return "value", float(d["min_spacing_ns"]), src
        if d.get("min_spacing_src_cycles") is not None and ts is not None:
            return "value", float(d["min_spacing_src_cycles"]) * ts, src
    return "none", None, ""


def evaluate(arch: dict[str, Any], spec: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Findings for every pulse crossing of an architecture mapping (see the module text)."""
    out: list[dict[str, Any]] = []
    ps = (spec or {}).get("pulse_spacing") if isinstance((spec or {}).get("pulse_spacing"), dict) else None
    for i, x in enumerate(arch.get("crossings") or []):
        if not isinstance(x, dict) or x.get("primitive") not in PULSE_PRIMITIVES:
            continue
        sig = str(x.get("signal", ""))[:80]
        fs, fd = _freq(arch, str(x.get("from"))), _freq(arch, str(x.get("to")))
        ts = 1000.0 / fs if fs else None
        kind, val, where = _stated(x, ps, ts)
        base = {"crossing": i, "signal": sig, "from": x.get("from"), "to": x.get("to")}
        if kind == "unknown":
            out.append({**base, "code": "unknown", "level": "fail", "text": f"the closest spacing of pulses on this crossing is unknown ({where}): a pulse synchroniser "
                        "loses a pulse that follows another too soon; cross by a counter or an asynchronous FIFO instead"})
            continue
        if kind == "none":
            out.append({**base, "code": "unstated", "level": "warn", "text": "no closest pulse spacing is stated (min_spacing_ns, min_spacing_src_cycles or min_spacing: unknown); "
                        "a pulse synchroniser needs it"})
            continue
        if not fs or not fd:
            out.append({**base, "code": "noclock", "level": "warn", "text": f"a spacing of {val:g} ns is stated but the clock frequency of "
                        f"{x.get('from') if not fs else x.get('to')} is not declared (freq_mhz), so the minimum cannot be computed"})
            continue
        m = min_spacing_ns(fs, fd, float(x.get("pulse_width_src_cycles", 1)))
        if val < m["ug974_ns"] - 1e-9:
            out.append({**base, "code": "short", "level": "fail", "spacing_ns": val, **m,
                        "text": f"the stated closest spacing {val:g} ns is below the minimum {m['ug974_ns']:g} ns (pulse width + 2 x the larger clock period, AMD UG974 v2026.1; "
                                f"source {m['src_period_ns']:g} ns, destination {m['dst_period_ns']:g} ns); two pulses that close are merged and one is lost"})
        elif val < m["book_ns"] - 1e-9:
            out.append({**base, "code": "tight", "level": "warn", "spacing_ns": val, **m,
                        "text": f"the stated closest spacing {val:g} ns meets AMD's minimum {m['ug974_ns']:g} ns but is under 3 destination cycles ({m['book_ns']:g} ns, the textbook rule of thumb)"})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("design", type=Path, help="a design directory with architecture.yaml (and spec.yaml)")
    a = ap.parse_args(argv)
    arch = yaml.safe_load((a.design / "architecture.yaml").read_text()) or {}
    sp = a.design / "spec.yaml"
    spec = yaml.safe_load(sp.read_text()) if sp.is_file() else {}
    fs = evaluate(arch, spec if isinstance(spec, dict) else {})
    for f in fs:
        print(f"{f['level']:4s} {f['code']:8s} {f['signal']}: {f['text']}")
    print("FAIL" if any(f["level"] == "fail" for f in fs) else "PASS", f"({len(fs)} findings)")
    return 1 if any(f["level"] == "fail" for f in fs) else 0


if __name__ == "__main__":
    sys.exit(main())
