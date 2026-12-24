"""Parsers for the reports the Quartus tools write (briefs 351, 352: ``flow/quartus/steps.sh`` runs them one by one). Raw tool messages and numbers only, no judgement: the gates
are in flow/quartus/gates.py.

* ``<top>.sta.summary``: one block per corner, check and clock (``Type : Slow 1200mV 85C Model Setup 'clk50'``, ``Slack``, ``TNS``);
* ``<top>.sta.rpt``: the ``Clocks`` table and the ``Unconstrained Paths Summary`` table (one per corner; the worst count is kept);
* ``<top>.fit.summary``: status, device and ``used / available`` resource rows;
* every report's message lines (``Critical Warning (332148): ...``), and the fitter's ``Pin <name> not assigned to an exact location``.

Checked against real Quartus Prime Lite 25.1std reports locally; the committed test fixtures are synthetic (licence).
"""

from __future__ import annotations

import re
from typing import Any

_TYPE = re.compile(r"^Type\s*:\s*(.+?Model)\s+(Setup|Hold|Recovery|Removal|Minimum Pulse Width)\s+'(.*)'\s*$")


def _num(s: str) -> float:
    return float(s.replace(",", "").strip())


def parse_sta_summary(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in text.splitlines():
        line = line.strip()
        m = _TYPE.match(line)
        if m:
            cur = {"corner": m.group(1), "check": m.group(2), "clock": m.group(3), "slack": None, "tns": None}
            rows.append(cur)
            continue
        if cur is None:
            continue
        k = re.match(r"^(Slack|TNS)\s*:\s*(\S+)", line)
        if k:
            cur["slack" if k.group(1) == "Slack" else "tns"] = _num(k.group(2))
    return rows


def _worst(rows: list[dict[str, Any]], checks: tuple[str, ...]) -> tuple[float | None, float | None]:
    sel = [r for r in rows if r["check"] in checks and r["slack"] is not None]
    if not sel:
        return None, None
    return min(r["slack"] for r in sel), min((r["tns"] or 0.0) for r in sel)


def timing_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The Vivado timing keys from the multicorner summary: setup with recovery, hold with removal (Vivado's report_timing_summary counts
    recovery and removal checks in its setup and hold columns), pulse width; the worst slack and the most negative TNS over every corner."""
    wns, tns = _worst(rows, ("Setup", "Recovery"))
    whs, ths = _worst(rows, ("Hold", "Removal"))
    wpws, tpws = _worst(rows, ("Minimum Pulse Width",))
    out = {"wns_ns": wns, "tns_ns": tns, "whs_ns": whs, "ths_ns": ths, "wpws_ns": wpws, "tpws_ns": tpws,
           "corners": sorted({r["corner"] for r in rows}), "clocks": sorted({r["clock"] for r in rows})}
    vals = [v for v in (wns, whs, wpws) if v is not None]
    out["timing_met"] = bool(rows) and all(v >= 0 for v in vals) and all((t or 0) >= 0 for t in (tns, ths, tpws))
    return out


def parse_fit_summary(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {"status": None, "device": None, "family": None, "version": None, "resources": {}, "counts": {}}
    for line in text.splitlines():
        if " : " not in line:
            continue
        key, val = (s.strip() for s in line.split(" : ", 1))
        if key == "Fitter Status":
            out["status"] = val
        elif key == "Device":
            out["device"] = val
        elif key == "Family":
            out["family"] = val
        elif key == "Quartus Prime Version":
            out["version"] = val
        m = re.match(r"^([\d,]+)\s*/\s*([\d,]+)", val)
        if m:
            out["resources"][key] = {"used": int(_num(m.group(1))), "available": int(_num(m.group(2)))}
        elif re.fullmatch(r"[\d,]+", val):
            out["counts"][key] = int(_num(val))
    return out


_UTIL = {"Total logic elements": "le", "Total pins": "iob", "Total memory bits": "memory_bits",
         "Embedded Multiplier 9-bit elements": "dsp9", "Total PLLs": "pll", "UFM blocks": "ufm", "ADC blocks": "adc"}


def utilization(fit: dict[str, Any]) -> dict[str, Any]:
    """Vivado-style keys (``le``, ``le_available``, ``ff``, ``iob``, ...) from the fitter summary."""
    u: dict[str, Any] = {}
    for label, key in _UTIL.items():
        r = fit["resources"].get(label)
        if r:
            u[key], u[f"{key}_available"] = r["used"], r["available"]
    if "Total registers" in fit["counts"]:
        u["ff"] = fit["counts"]["Total registers"]
    return u


def _table(text: str, title: str) -> list[list[list[str]]]:
    """Every ``; <title> ;`` table in a Quartus .rpt as rows of cells (header row first)."""
    out = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"^;\s*{re.escape(title)}\s*;\s*$", line):
            rows = []
            for l2 in lines[i + 1:]:
                if l2.startswith(";"):
                    rows.append([c.strip() for c in l2.strip().strip(";").split(";")])
                elif l2.startswith("+"):
                    continue
                else:
                    break
            out.append(rows)
    return out


def parse_unconstrained(text: str) -> dict[str, tuple[int, int]]:
    """``{property: (setup, hold)}`` from every Unconstrained Paths Summary table (one per corner), the largest count kept."""
    out: dict[str, tuple[int, int]] = {}
    for rows in _table(text, "Unconstrained Paths Summary"):
        for r in rows[1:]:
            if len(r) >= 3 and r[1].isdigit() and r[2].isdigit():
                s, h = int(r[1]), int(r[2])
                old = out.get(r[0], (0, 0))
                out[r[0]] = (max(old[0], s), max(old[1], h))
    return out


def parse_clocks(text: str) -> list[dict[str, Any]]:
    tabs = _table(text, "Clocks")
    if not tabs:
        return []
    rows = tabs[0]
    head = rows[0]
    out = []
    for r in rows[1:]:
        d = dict(zip(head, r))
        if not d.get("Clock Name"):
            continue
        out.append({"name": d["Clock Name"], "type": d.get("Type", ""),
                    "period_ns": _num(d["Period"]) if d.get("Period") else None,
                    "targets": d.get("Targets", "").strip("{} ").strip()})
    return out


_MSG = re.compile(r"^\s*(Critical Warning|Error|Warning|Info)(?: \((\d+)\))?: (.*)$")


def messages(text: str, severity: str) -> list[dict[str, str]]:
    """Message lines of one severity, top level and nested (``    Info (169086): ...``)."""
    out = []
    for line in text.splitlines():
        m = _MSG.match(line)
        if m and m.group(1) == severity:
            out.append({"id": m.group(2) or "", "text": m.group(3).strip()})
    return out


def unplaced_pins(text: str) -> list[str]:
    """Pins the fitter placed without a location assignment: the I/O Assignment Warnings table's "Missing location assignment" rows
    (how Quartus 25.1std names them) and message 169086 ("Pin <name> not assigned to an exact location"), in order, once each."""
    names = [w["pin"] for w in io_assignment_warnings(text) if w["reason"] == "Missing location assignment"]
    names += re.findall(r"Pin (\S+) not assigned to an exact location on the device", text)
    return list(dict.fromkeys(names))


def status_of(text: str, label: str) -> str | None:
    """The ``; <label> ; <value> ;`` row of a report's summary table (e.g. ``Analysis & Synthesis Status``)."""
    m = re.search(rf"^;\s*{re.escape(label)}\s*;\s*(.*?)\s*;\s*$", text, re.M)
    return m.group(1) if m else None


def parse_io_rules(text: str) -> dict[str, int]:
    """The fitter's I/O Rules Summary (``Number of I/O Rules Failed`` and the other counts)."""
    tabs = _table(text, "I/O Rules Summary")
    out: dict[str, int] = {}
    for r in (tabs[0][1:] if tabs else []):
        if len(r) >= 2 and r[1].isdigit():
            out[r[0]] = int(r[1])
    return out


def io_assignment_warnings(text: str) -> list[dict[str, str]]:
    """The fitter's I/O Assignment Warnings table: pins with an incomplete assignment (e.g. no drive strength)."""
    tabs = _table(text, "I/O Assignment Warnings")
    return [{"pin": r[0], "reason": r[1]} for r in (tabs[0][1:] if tabs else []) if len(r) >= 2]


# ---- brief 368: the reports of constraint_checks.tcl, and the SDC they answer -------------------------------------------------------------

def parse_bound_slacks(text: str, title: str) -> list[dict[str, Any]]:
    """The rows of ``report_max_skew`` (title ``Report Max Skew``) or ``report_net_delay`` (``Net Delay``): one table per operating condition.
    ``{name, slack, required, actual, from, to}``; rows with no numeric slack are left out."""
    out = []
    for rows in _table(text, title):
        head = rows[0] if rows else []
        for r in rows[1:]:
            d = dict(zip(head, r))
            try:
                slack = _num(d.get("Slack", ""))
            except ValueError:
                continue
            out.append({"name": d.get("Name", ""), "slack": slack, "required": d.get("Required Skew", d.get("Required", "")),
                        "actual": d.get("Actual Skew", d.get("Actual", "")), "from": d.get("From Node", d.get("From", "")),
                        "to": d.get("To Node", d.get("To", ""))})
    return out


def report_complete(text: str, title: str) -> bool:
    """Every section headed ``; <title> ;`` holds a closed table (three ruled lines) or says ``Nothing to report``, and there is at least one."""
    parts = re.split(rf"(?m)^; {re.escape(title)}\s*;\s*$", text)[1:]
    if not parts:
        return False
    for p in parts:
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        if lines and lines[0].startswith("-"):     # the ruled line that closes a title box of its own
            lines = lines[1:]
        if lines and lines[0].startswith("Nothing to report"):
            continue
        if sum(ln.startswith("+") and ln.endswith("+") for ln in lines) < 3:
            return False
    return True


def parse_exceptions(text: str) -> list[dict[str, str]]:
    """The ``Report Exceptions Summary`` rows: ``{status, command, from, to, value}``."""
    out = []
    for rows in _table(text, "Report Exceptions Summary"):
        head = rows[0] if rows else []
        for r in rows[1:]:
            d = dict(zip(head, r))
            if d.get("Exception Command"):
                out.append({"status": d.get("Status", ""), "command": d["Exception Command"], "from": d.get("From", ""),
                            "to": d.get("To", ""), "value": d.get("Value", "")})
    return out


def parse_metastability(text: str) -> dict[str, Any]:
    """``{chains, uncomputed}`` from the MTBF Summary; empty when the report holds none (no chain found)."""
    out: dict[str, Any] = {}
    m = re.search(r"Number of Synchronizer Chains Found: (\d+)", text)
    if m:
        out["chains"] = int(m.group(1))
    m = re.search(r"Fraction of Chains for which MTBFs Could Not be Calculated: ([\d.]+)", text)
    if m:
        out["uncomputed_fraction"] = float(m.group(1))
    return out


def sdc_commands(text: str) -> list[str]:
    """The commands of an SDC, one per statement, comments removed (a line continuation is not allowed in our SDCs)."""
    out = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        out += [c.strip() for c in re.split(r";\s*#", line, maxsplit=1)[0].split(";") if c.strip()]
    return out
