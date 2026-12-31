"""The reset check (brief 71): the house reset rules, from AMD's reports first and our own netlist scan for the rest.

House rule (owner, 2026-11-13; fpga_agent_house_rules.md): resets are synchronous. An asynchronous reset appears only in
a reset or CDC synchroniser (asynchronous assert, synchronous release, as XPM does) or where an external device's reset is
asynchronous. The rules, their rationale and the waiver policy are in ``flow/hdl_rules.yaml`` (HDL-RST-01 to HDL-RST-05);
the background and the fixes are in the KB skills ``reset-strategy`` and ``control-sets-resets-and-enables``.

Three parts, each reported separately (a part that cannot run says why; the check is never a pass on a part that did not
run):

- **source**: the sources of build.yaml, elaborated by Yosys with the slang (SystemVerilog) and ghdl (VHDL) plugins (brief
  71B; ``flow/checks/elab.py``: no text scanner, and a design the tool cannot read is PARTIAL, never a pass). RST-ASYNC-01: a
  flip-flop or latch with an asynchronous control, outside a recognised synchroniser module and not reset by a declared
  external input. RST-POL-02: one root reset signal used in both polarities.
- **amd**: AMD's own rule rows from the stage's ``report_methodology``, ``report_drc`` and ``report_cdc`` (Vivado 2026.1
  ids, verified against ``get_methodology_checks``/``get_drc_checks``: results/71_check_suite/rule_catalogue_2026_1.tsv):
  LUTAR-1 (a LUT drives an asynchronous reset), DPIR-1/-2 and DPIR-3/DPOR-1..3 (asynchronous registers next to a DSP),
  RMIR-1, RMOR-1, RROR-1 (multiplier and RAM registers with an asynchronous reset; Advisory, so reported, not counted by
  the lint ruleset), REQP-1840 (a block-RAM control pin driven by a register with an asynchronous set or reset: a second
  form of HDL-RST-03, brief 70; seen on a reset synchroniser's output feeding a RAM's reset pin), ROAS-1 (both asynchronous
  set and reset), and report_cdc's asynchronous-reset rows.
- **netlist**: ``reset_scan.tsv`` (flow/checks/vivado_checks.tcl: one row per register with a reset pin that is not
  tied off, its root driver traced through buffers and LUT1 cells). RST-ASYNC-01 (an FDCE/FDPE outside a recognised
  synchroniser, not reset by a declared external asynchronous input), RST-POL-01 (one root reset used in both
  polarities), RST-DSPRAM-01 (an FDCE/FDPE whose D comes from, or whose Q feeds, a DSP or block RAM), RST-CDC-01 (a
  reset made by a register on one clock resets registers on another, or a device pin resets registers through no
  synchroniser), RST-LUT-01 (a LUT drives an asynchronous reset pin).

Recognised synchronisers: ``xpm_cdc_async_rst``, ``xpm_cdc_sync_rst``, the shell's ``reset_sync``, and the modules in
``architecture.yaml`` ``reset.synchronisers``. Declared external asynchronous inputs: ``architecture.yaml``
``reset.async_inputs`` (top-level port names). Vendor IP internals (cells under an IP core, a debug core or any
``xpm_`` macro other than the reset synchronisers) are not ours to change and are left out, except for RST-LUT-01 when
the LUT itself is outside the IP.

A reset synchroniser is also recognised by its shape, wherever it is written (brief 518): two or more ``ASYNC_REG`` stages on one clock with one
asynchronous control, a constant into the first that is the opposite of what the control sets, each stage's D the Q of the one before, and nothing but the
second stage reading the first. Only those stages are exempt, from RST-ASYNC-01 and RST-CDC-01; a register they reset is judged as ever, and so is
logic in front of the control (RST-LUT-01, LUTAR-1).

One signal used at both levels (RST-POL-01, RST-POL-02) is a warning when the elaborated source shows that it is no reset (brief 519, :func:`measured_level`): the
level of a pin that starts one stopwatch when it rises and another when it falls. What cannot be shown counts against it.

Inside a recognised synchroniser only the marked registers are exempt: ``ASYNC_REG``, and on a board that Quartus builds also Altera's
``SYNCHRONIZER_IDENTIFICATION`` attribute (brief 471).
"""

from __future__ import annotations

import csv
import os
import re
import shutil
from pathlib import Path
from typing import Any

from flow.checks.elab import ASYNC_PRIMS, DDR_PRIMS

RECOGNISED = ("xpm_cdc_async_rst", "xpm_cdc_sync_rst", "reset_sync")
#: vendor hierarchy: AMD's XPM macros by their exact names, and the build's IP cores (build/<variant>/ip/<name>, passed in as
#: ``ip_names``) and everything generated under them. A user module is never vendor by its name alone (review fix).
XPM = re.compile(r"^xpm_(cdc_(single|array_single|gray|handshake|pulse|sync_rst|async_rst|low_latency_handshake)|"
                 r"fifo_(sync|async|axis|axif|axil|base|rst|reg_bit|reg_vec|counter_updn)|memory_\w+)$")
#: the AMD rule ids the reset check reads (verified on Vivado 2026.1, see the module docstring)
AMD_METHODOLOGY = ("LUTAR-1", "DPIR-1", "DPIR-2", "RMIR-1", "RMOR-1", "RROR-1", "ROAS-1")
AMD_DRC = ("DPIR-3", "DPOR-1", "DPOR-2", "DPOR-3", "REQP-1840")
AMD_CDC = ("CDC-7", "CDC-8")
FIX = {
    "RST-ASYNC-01": "make the register's reset synchronous (if (rst) inside always_ff @(posedge clk)); keep asynchronous "
                    "resets only inside a reset synchroniser, or declare the external input in architecture.yaml reset.async_inputs",
    "RST-POL-01": "use one polarity for each reset inside the design (active high, inverted once at the port or synchroniser)",
    "RST-POL-02": "test the reset in one polarity only; invert it once where it enters the module. If it is no reset but a level the design measures, make "
                  "a second register that holds its inverse (level_n <= !level) and clear one of the two groups from that, one clock later",
    "RST-DSPRAM-01": "give the DSP or block-RAM registers a synchronous reset (or none), so they pack into the primitive",
    "RST-CDC-01": "synchronise the reset into each clock domain (xpm_cdc_async_rst or reset_sync per domain)",
    "RST-LUT-01": "drive asynchronous resets only from a register (a synchroniser output) or a pin, never from logic",
}
CODE_RULE = {"RST-ASYNC-01": "HDL-RST-01", "RST-POL-01": "HDL-RST-02", "RST-POL-02": "HDL-RST-02",
             "RST-DSPRAM-01": "HDL-RST-03", "RST-CDC-01": "HDL-RST-04", "RST-LUT-01": "HDL-RST-05"}
#: every code the reset check can raise, by the hdl_rules.yaml tool key it belongs to
CODES = {"resets": tuple(CODE_RULE), "vivado": AMD_METHODOLOGY + AMD_DRC + AMD_CDC}


# ---- measured costs (brief 70) -------------------------------------------------------------------------------------------------
#: ``reset_costs.json`` is written by results/70_resets/summary.py from the committed matrix records (Vivado 2026.1, one run each,
#: xc7a100tcsg324-1 and xck26-sfvc784-2LV-c); flow/tests/test_70_resets.py fails if it differs from what the records give.
COSTS_FILE = Path(__file__).with_name("reset_costs.json")
_PARTS = (("xc7", "xc7a100tcsg324-1"), ("xck26", "xck26-sfvc784-2LV-c"), ("xczu", "xck26-sfvc784-2LV-c"))


def _costs() -> dict[str, Any]:
    try:
        import json
        return json.loads(COSTS_FILE.read_text())
    except (OSError, ValueError):
        return {}


def cost_note(code: str, part: str | None) -> str:
    """One line with the measured cost behind a finding (what the same fault cost on the bench, on the design's family), or ''."""
    c = _costs().get("parts", {})
    key = next((v for k, v in _PARTS if (part or "").startswith(k)), "xc7a100tcsg324-1")
    m = c.get(key)
    if not m:
        return ""
    fam = "UltraScale+" if key.startswith("xck") else "7-series"
    a = m.get("async_vs_sync_all") or {}
    if code == "RST-ASYNC-01" and a:
        return (f"measured, Vivado 2026.1 {fam} bench: an asynchronous reset on every register costs {a['luts']:+d} LUTs and "
                f"{a['ffs']:+d} flip-flops against a synchronous one (results/70_resets)")
    if code == "RST-DSPRAM-01" and a:
        return (f"measured, {fam}: with an asynchronous reset the DSP block's A, B and M registers stay in fabric "
                f"({a['dsp_block_ffs_async']} flip-flops against {a['dsp_block_ffs_sync']}) and the RAM's output register too "
                f"({a['ram_block_ffs_async']} against {a['ram_block_ffs_sync']}); results/70_resets")
    if code in ("RST-POL-01", "RST-POL-02"):
        p, t = m.get("active_low_vs_active_high_sync_all") or {}, m.get("two_levels_sync_vs_active_low") or {}
        if p:
            if key.startswith("xck"):
                absorbed = "place and route removes the inverter (UG574: the slice inputs have programmable polarity)"
                two = (f"; one signal tested at both levels adds {t['control_sets']:+d} control set after synthesis and "
                       f"{t['after_route_control_sets']:+d} after place and route" if t else "")
            else:
                absorbed = (f"the inverter stays and reset-pin slack fell from {p['wns_to_reset_pin_active_high']} to "
                            f"{p['wns_to_reset_pin_active_low']} ns on a 692-load net")
                two = f"; one signal tested at both levels adds {t['control_sets']:+d} control set" if t else ""
            return (f"measured, {fam}: an active-low reset is one LUT1 inverter ({p['luts']:+d} LUT, {p['control_sets']:+d} control sets "
                    f"after synthesis); {absorbed}{two}")
    return ""


def reset_config(design: Path) -> dict[str, Any]:
    import yaml
    try:
        arch = yaml.safe_load((design / "architecture.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        arch = {}
    r = arch.get("reset") or {}
    try:
        spec_reset = (yaml.safe_load((design / "spec.yaml").read_text()) or {}).get("reset") or {}
    except (OSError, yaml.YAMLError, AttributeError):
        spec_reset = {}
    resets = {str(x["port"]) for x in (spec_reset if isinstance(spec_reset, list) else [spec_reset]) if isinstance(x, dict) and x.get("port")}
    try:
        from flow import vendor
        altera = vendor.vendor_for_design(design) == "quartus"
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError):
        altera = False                    # no readable build.yaml: AMD's mark only, as before brief 471
    return {"altera": altera, "synchronisers": set(RECOGNISED) | set(r.get("synchronisers") or []),
            "declared": set(r.get("synchronisers") or []), "async_inputs": set(r.get("async_inputs") or []), "reset_ports": resets}


def _f(file: str, line: int, code: str, msg: str, where: str | None = None, count: int = 1) -> dict[str, Any]:
    return {"tool": "resets", "code": code, "rule": CODE_RULE[code], "severity": "error", "file": file, "line": line,
            "where": where or f"{file}:{line}", "message": msg, "count": count, "fix": FIX[code]}


# ---- source (by elaboration, brief 71B) ----------------------------------------------------------------------------
#: the shell's own synchroniser, exempt by its file (not by its module name: review round 2)
SHELL_SYNCS = ("shell/rtl/reset_sync.sv",)
_RSTNAME = re.compile(r"(?i)rst|reset|clr|clear")
ASYNC_CELLS = ("$adff", "$adffe", "$aldff", "$aldffe", "$dffsr", "$dffsre", "$adlatch", "$dlatchsr")
SYNC_CELLS = ("$sdff", "$sdffe", "$sdffce")
_NOT = ("$not", "$_NOT_", "$logic_not")
_PASS = ("$buf", "$pos", "$_BUF_")


def _f(file: str, line: int, code: str, msg: str, where: str | None = None, count: int = 1) -> dict[str, Any]:
    return {"tool": "resets", "code": code, "rule": CODE_RULE[code], "severity": "error", "file": file, "line": line,
            "where": where or f"{file}:{line}", "message": msg, "count": count, "fix": FIX[code]}


def _str(v: Any) -> str:
    """A yosys JSON string parameter (an ASCII bit string) decoded, or the string itself."""
    v = str(v)
    if v and set(v) <= {"0", "1"} and len(v) % 8 == 0:
        return bytes(int(v[i:i + 8], 2) for i in range(0, len(v), 8)).decode("latin1")
    return v


def _bit(v: Any) -> int:
    """A yosys JSON parameter value (a binary string or an int) as an int."""
    if isinstance(v, int):
        return v
    try:
        return int(str(v), 2)
    except ValueError:
        return 0


class _Net:
    """The elaborated hierarchy (yosys JSON): drivers, names, and a root-signal trace through the hierarchy."""

    def __init__(self, modules: dict[str, Any], top: str):
        self.m, self.top = modules, top
        self._drv: dict[str, dict[Any, tuple[str, str, int]]] = {}
        self._nm: dict[str, dict[Any, str]] = {}

    def is_inst(self, cell: dict[str, Any]) -> bool:
        t = cell["type"]
        return t in self.m and "blackbox" not in self.m[t].get("attributes", {})

    def drivers(self, mod: str) -> dict[Any, tuple[str, str, int]]:
        if mod not in self._drv:
            d = {}
            for cn, c in self.m[mod]["cells"].items():
                pd = c.get("port_directions", {})
                for port, bits in c["connections"].items():
                    if pd.get(port) == "output":
                        for i, b in enumerate(bits):
                            if isinstance(b, int):
                                d[b] = (cn, port, i)
            self._drv[mod] = d
        return self._drv[mod]

    def name(self, mod: str, bit: Any) -> str:
        return self._name(mod, bit) or "<unnamed net>"

    def _name(self, mod: str, bit: Any) -> str:
        if mod not in self._nm:
            nm: dict[Any, str] = {}
            for n, v in self.m[mod]["netnames"].items():
                if n.startswith("$"):
                    continue
                for i, b in enumerate(v["bits"]):
                    if isinstance(b, int) and (b not in nm or len(n) < len(nm[b].split("[")[0])):
                        nm[b] = n if len(v["bits"]) == 1 else f"{n}[{i}]"
            self._nm[mod] = nm
        return self._nm[mod].get(bit, "")

    def root(self, frames: list[tuple[str, str]], bit: Any) -> tuple[str, str, int]:
        """(kind, name, inverted) of the signal that ultimately drives ``bit`` seen from the module at frames[-1]
        (frames: (module, instance name in the parent)): kind is const, port (a top-level port), reg (a storage cell's
        output), blackbox, logic or undriven. Buffers and inverters are looked through, and so are module ports."""
        frames = list(frames)
        inv = 0
        for _ in range(400):
            if not isinstance(bit, int):
                return "const", str(bit), inv
            mod = frames[-1][0]
            d = self.drivers(mod).get(bit)
            path = ".".join(f[1] for f in frames[1:])
            if d:
                cn, port, idx = d
                c = self.m[mod]["cells"][cn]
                t = c["type"]
                a = c["connections"].get("A", [])
                if t in _PASS + _NOT and idx < len(a) and (t != "$logic_not" or len(a) == 1):
                    inv ^= int(t in _NOT)
                    bit = a[idx]
                    continue
                if t in ("$reduce_or", "$reduce_and", "$reduce_bool", "$reduce_xor") and len(a) == 1:
                    bit = a[0]
                    continue
                if t in ("$eq", "$eqx", "$ne", "$nex"):          # r == 1'b0, r === 1'b1, r != 1'b0 ... on a one-bit signal
                    ab, bb = c["connections"].get("A", []), c["connections"].get("B", [])
                    for sig, k in ((ab, bb), (bb, ab)):
                        if len(sig) == 1 and len(k) == 1 and k[0] in ("0", "1") and isinstance(sig[0], int):
                            inv ^= int((k[0] == "0") == (t in ("$eq", "$eqx")))
                            bit = sig[0]
                            break
                    else:
                        return "logic", (path + "." if path else "") + self.name(mod, bit), inv
                    continue
                if self.is_inst(c):
                    cm = self.m[t]
                    frames.append((t, cn))
                    bit = cm["ports"][port]["bits"][idx]
                    continue
                nm = (path + "." if path else "") + self.name(mod, bit)
                kind = "reg" if (t.startswith("$") and ("dff" in t or "latch" in t)) or t in ASYNC_PRIMS else \
                    "logic" if t.startswith("$") else "blackbox"
                return kind, nm, inv
            ports = self.m[mod]["ports"]
            hit = next(((p, i) for p, pv in ports.items() if pv["direction"] != "output"
                        for i, b in enumerate(pv["bits"]) if b == bit), None)
            if hit is None:
                return "undriven", (path + "." if path else "") + self.name(mod, bit), inv
            if len(frames) == 1:
                pn = hit[0]
                return "port", pn if len(ports[pn]["bits"]) == 1 else f"{pn}[{hit[1]}]", inv
            inst = self.m[frames[-2][0]]["cells"][frames[-1][1]]
            frames.pop()
            cb = inst["connections"].get(hit[0], [])
            if hit[1] >= len(cb):                    # the port is left unconnected at this instance
                return "undriven", (path + "." if path else "") + self.name(mod, bit), inv
            bit = cb[hit[1]]
        return "logic", "?", inv

    def leaves(self, mod: str, bits: list[Any], depth: int = 12) -> set[str]:
        """Names of the signals in the combinational cone of ``bits`` (stops at registers, ports and instances)."""
        seen: set[Any] = set()
        names: set[str] = set()
        stack = [(b, 0) for b in bits]
        drv = self.drivers(mod)
        while stack:
            b, k = stack.pop()
            if not isinstance(b, int) or b in seen:
                continue
            seen.add(b)
            names.add(self.name(mod, b))
            d = drv.get(b)
            if not d or k > depth:
                continue
            c = self.m[mod]["cells"][d[0]]
            if c["type"].startswith("$") and "dff" not in c["type"] and "latch" not in c["type"]:
                pd = c.get("port_directions", {})
                for port, bs in c["connections"].items():
                    if pd.get(port) == "input":
                        stack += [(x, k + 1) for x in bs]
        return names


_YOSYS_CWD = [Path.cwd()]      # the folder the front end ran in: its src paths are relative to it (set by source_findings)


def _src(attrs: dict[str, Any]) -> tuple[str, int]:
    """(absolute file, first line) of a yosys src attribute ('a.sv:3.2-3.9|b.sv:1.1')."""
    s = str(attrs.get("src", "")).split("|")[0]
    m = re.match(r"^(.*?):(\d+)(?:\.\d+)?(?:-\d+(?:\.\d+)?)?$", s)
    f, ln = (m.group(1), int(m.group(2))) if m else (s, 0)
    if f and not Path(f).is_absolute():
        f = os.path.normpath(_YOSYS_CWD[0] / f)
    return f, ln


def _modname(m: str) -> str:
    return m.split("$")[0]


def _altera_mark(attrs: dict[str, Any]) -> bool:
    """Altera's synchroniser mark, ``(* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED..." *)`` (brief 471): counts on a Quartus board only."""
    return bool(re.search(r'-name\s+SYNCHRONIZER_IDENTIFICATION\s+"?FORCED(_IF_ASYNCHRONOUS)?\b', _str(attrs.get("altera_attribute", "")), re.I))


def _async_reg_marked(mod: dict[str, Any], c: dict[str, Any], altera: bool = False) -> bool:
    """True when the storage cell is a marked synchroniser stage: ASYNC_REG (or, with ``altera``, Altera's mark) on the cell, or on the net its Q output drives."""
    def on(attrs: dict[str, Any]) -> bool:
        return "ASYNC_REG" in attrs and "FALSE" not in _str(attrs["ASYNC_REG"]).upper() or altera and _altera_mark(attrs)
    if on(c.get("attributes", {})):
        return True
    qbits = {b for p in ("Q", "O") for b in c["connections"].get(p, []) if isinstance(b, int)}
    return any(on(v.get("attributes", {})) and qbits & {b for b in v["bits"] if isinstance(b, int)}
               for v in mod["netnames"].values())


#: the front end writes a constant asynchronous value as $adff or, before optimisation, as $aldff with a constant AD
_CHAIN_CELLS = ("$adff", "$aldff")


def reset_chain_bits(mod: dict[str, Any], altera: bool = False) -> set[Any]:
    """The Q bits of a module that are stages of a reset synchroniser by shape (brief 518, module docstring)."""
    ff: dict[Any, tuple[Any, tuple[Any, ...]]] = {}                      # Q bit -> (D bit, what all stages must share)
    used: dict[Any, int] = {}
    for c in mod["cells"].values():
        pd, cc, pars = c.get("port_directions", {}), c["connections"], c.get("parameters", {})
        for p, bits in cc.items():
            if pd.get(p) != "output":
                for b in bits:
                    used[b] = used.get(b, 0) + 1
        if c["type"] not in _CHAIN_CELLS or not _async_reg_marked(mod, c, altera):
            continue
        ctl, pol = ("ALOAD", "ALOAD_POLARITY") if c["type"] == "$aldff" else ("ARST", "ARST_POLARITY")
        if c["type"] == "$aldff":
            val = cc["AD"]
        else:
            val = str(pars["ARST_VALUE"]) if not isinstance(pars.get("ARST_VALUE"), int) else format(pars["ARST_VALUE"], "b")
            val = val.rjust(len(cc["Q"]), "0")[::-1]
        for i, (d, q) in enumerate(zip(cc["D"], cc["Q"])):
            ff[q] = (d, (cc["CLK"][0], _bit(pars.get("CLK_POLARITY", "1")), cc[ctl][0], _bit(pars.get(pol, "1")), val[i]))
    for v in mod["ports"].values():
        if v["direction"] != "input":
            for b in v["bits"]:
                used[b] = used.get(b, 0) + 1
    after = {d: q for q, (d, k) in ff.items() if d in ff and ff[d][1] == k}
    out: set[Any] = set()
    for q, (d, k) in ff.items():
        if d not in ("0", "1") or k[4] not in ("0", "1") or d == k[4] or q not in after or used.get(q, 0) != 1:
            continue
        while q is not None and q not in out:
            out.add(q)
            q = after.get(q)
    return out


# ---- a level that is no reset (brief 519) --------------------------------------------------------------------------
_BIT0, _BIT1, _ANY = 0, 1, None


def _evaluate(mod: dict[str, Any], drv: dict[Any, tuple[str, str, int]], bit: Any, known: dict[Any, int], seen: frozenset = frozenset(), memo: dict[Any, int | None] | None = None) -> int | None:
    """:func:`_value` of a bit, each bit worked out once."""
    memo = {} if memo is None else memo
    if bit not in memo:
        memo[bit] = _value(mod, drv, bit, known, seen, memo)
    return memo[bit]


def _value(mod: dict[str, Any], drv: dict[Any, tuple[str, str, int]], bit: Any, known: dict[Any, int], seen: frozenset, memo: dict[Any, int | None]) -> int | None:
    """The value of a bit when only ``known`` bits are given: 0, 1, or None (it depends on something else). Raises KeyError on a cell it cannot read."""
    if bit in ("0", "1"):
        return int(bit)
    if bit in known:
        return known[bit]
    if not isinstance(bit, int) or bit not in drv or bit in seen:
        return _ANY
    cn, port, idx = drv[bit]
    c = mod["cells"][cn]
    t, cc = c["type"], c["connections"]
    if "dff" in t or "latch" in t or port != "Y":
        return _ANY
    seen = seen | {bit}

    def v(p: str, i: int | None = None) -> Any:
        return [_evaluate(mod, drv, b, known, seen, memo) for b in cc[p]] if i is None else _evaluate(mod, drv, cc[p][i], known, seen, memo) if i < len(cc[p]) else _BIT0

    def any_(xs: list[int | None]) -> int | None:
        return _BIT1 if 1 in xs else _ANY if None in xs else _BIT0

    def all_(xs: list[int | None]) -> int | None:
        return _BIT0 if 0 in xs else _ANY if None in xs else _BIT1

    def no(x: int | None) -> int | None:
        return None if x is None else 1 - x
    if t in ("$buf", "$pos"):
        return v("A", idx)
    if t == "$not":
        return no(v("A", idx))
    if t in ("$and", "$or"):
        return (all_ if t == "$and" else any_)([v("A", idx), v("B", idx)])
    if t in ("$xor", "$xnor"):
        a, b = v("A", idx), v("B", idx)
        return None if a is None or b is None else a ^ b ^ int(t == "$xnor")
    if t == "$mux":
        s, a, b = v("S", 0), v("A", idx), v("B", idx)
        return a if s == 0 else b if s == 1 else a if a == b else None
    if t in ("$add", "$sub", "$lt", "$le", "$gt", "$ge", "$neg", "$mul", "$shl", "$shr", "$sshl", "$sshr", "$shiftx", "$shift", "$pmux", "$reduce_xor", "$reduce_xnor"):
        xs = [x for p in cc if p != "Y" for x in v(p)]
        if None not in xs:
            raise KeyError(t)                                     # every input is fixed by the level, and this reader does not do the sum
        return _ANY
    if idx:                                                       # the rest have one meaningful output bit
        return _BIT0
    if t == "$logic_not":
        return no(any_(v("A")))
    if t in ("$logic_and", "$logic_or"):
        return (all_ if t == "$logic_and" else any_)([any_(v("A")), any_(v("B"))])
    if t in ("$reduce_or", "$reduce_bool", "$reduce_and"):
        return (all_ if t == "$reduce_and" else any_)(v("A"))
    if t in ("$eq", "$ne", "$eqx", "$nex"):
        pairs = [(v("A", i), v("B", i)) for i in range(max(len(cc["A"]), len(cc["B"])))]
        same = _BIT0 if any(None not in p and p[0] != p[1] for p in pairs) else _ANY if any(None in p for p in pairs) else _BIT1
        return same if t in ("$eq", "$eqx") else no(same)
    raise KeyError(t)


def _reads(mod: dict[str, Any], drv: dict[Any, tuple[str, str, int]], bits: list[Any]) -> set[Any]:
    """The register outputs, ports and instance outputs that a set of bits depends on through logic."""
    out: set[Any] = set()
    todo, seen = [b for b in bits if isinstance(b, int)], set()
    while todo:
        b = todo.pop()
        if b in seen:
            continue
        seen.add(b)
        d = drv.get(b)
        c = mod["cells"][d[0]] if d else None
        if c is None or not c["type"].startswith("$") or "dff" in c["type"] or "latch" in c["type"] or c["type"].startswith("$mem"):
            out.add(b)
            continue
        todo += [x for p, bs in c["connections"].items() if c["port_directions"].get(p) != "output" for x in bs if isinstance(x, int)]
    return out


def _called_reset(mod: dict[str, Any], bit: Any) -> bool:
    """True when any name the source gives this bit is a reset's, or when it has no name at all."""
    names = [n for n, v in mod["netnames"].items() if not n.startswith("$") and bit in v["bits"]]
    return not names or any(_RSTNAME.search(n) for n in names)


def measured_level(net: _Net, frames: list[tuple[str, str]], uses: list[tuple[str, int]], cfg: dict[str, Any]) -> set[str] | None:
    """The names of the registers a signal clears, when the source shows that the signal is no reset; else None. ``net`` is the design after ``opt_dff``, ``frames``
    the module instance, ``uses`` its (cell, level) pairs. ALL of this must be seen:

    1. behind the signal there is nothing but registers in a row back to one top-level pin, which is no declared reset, and nothing on the way is named like a reset
       (a name may keep the gate, never open it);
    2. it stays in the module that holds its register;
    3. at each level it clears exactly one register word, and each word is a stopwatch: what it takes next depends on itself and the signal alone, and it stops by
       itself (its enable depends on its own bits). A reset puts the state of a design in order; it does not merely start two stopwatches;
    4. another register of the module reads it as plain data, always together with one of the stopwatches, and no register that it reaches is forced to a constant by
       either level;
    5. what the stopwatches alone decide clears nothing and does not leave the module: a counter that holds a design in reset for a while is a reset too."""
    mname = frames[-1][0]
    mod, drv = net.m[mname], net.drivers(mname)
    cells = mod["cells"]
    if len(uses) != 2 or {lv for _, lv in uses} != {0, 1} or uses[0][0] == uses[1][0]:
        return None
    # the register that makes the signal, in this module
    roots = set()
    for cn, _ in uses:
        b = cells[cn]["connections"]["SRST"][0]
        for _ in range(50):
            d = drv.get(b)
            if d is None:
                return None
            c = cells[d[0]]
            if c["type"] in _NOT + _PASS and len(c["connections"]["A"]) == 1:
                b = c["connections"]["A"][0]
                continue
            break
        roots.add(b)
    if len(roots) != 1:
        return None
    sig = roots.pop()
    # 1. back to a pin, through plain registers only
    at, b = list(frames), sig
    for _ in range(16):
        m = at[-1][0]
        d = net.drivers(m).get(b)
        if _called_reset(net.m[m], b):
            return None
        if d is None:
            p = next(((p, i) for p, pv in net.m[m]["ports"].items() if pv["direction"] == "input" for i, x in enumerate(pv["bits"]) if x == b), None)
            if p is None or _RSTNAME.search(p[0]):
                return None
            if len(at) == 1:
                if p[0] in cfg.get("reset_ports", set()) | cfg["async_inputs"]:
                    return None
                break
            inst = net.m[at[-2][0]]["cells"][at[-1][1]]
            at.pop()
            b = inst["connections"].get(p[0], [None] * (p[1] + 1))[p[1]]
            continue
        c = net.m[m]["cells"][d[0]]
        if c["type"] in _PASS:
            b = c["connections"]["A"][d[2]]
            continue
        if c["type"] != "$dff":                       # logic, a reset of its own, an enable, an instance: not a level taken as it is
            return None
        b = c["connections"]["D"][d[2]]
    else:
        return None
    # 2. it stays in the module
    if any(sig in pv["bits"] for pv in mod["ports"].values()) or any(sig in bs for c in cells.values() if not c["type"].startswith("$") for bs in c["connections"].values()):
        return None
    # 3. one stopwatch at each level
    words = {cn for cn, _ in uses}
    counts = {q for cn in words for q in cells[cn]["connections"]["Q"] if isinstance(q, int)}
    for cn in words:
        c = cells[cn]
        own = {q for q in c["connections"]["Q"] if isinstance(q, int)}
        if c["type"] not in ("$sdffe", "$sdffce") or not own:
            return None
        en = _reads(mod, drv, c["connections"]["EN"])
        if not en & own or (en | _reads(mod, drv, c["connections"]["D"])) - own - {sig}:
            return None
    # 4. read as data, and never a reset written as logic
    data = False
    for cn, c in cells.items():
        if not c["type"].startswith("$") or cn in words:
            continue
        cc = c["connections"]
        ins = [p for p in cc if c["port_directions"].get(p) != "output"]
        if "dff" not in c["type"] and "latch" not in c["type"]:
            if c["type"].startswith(("$mem", "$print", "$check", "$assert", "$assume", "$cover")) and sig in _reads(mod, drv, [x for p in ins for x in cc[p]]):
                return None
            continue
        if not any(sig in _reads(mod, drv, cc[p]) for p in ins):
            continue
        if c["type"] not in ("$dff", "$dffe", "$sdff", "$sdffe") or sig in _reads(mod, drv, cc["CLK"]) or not counts & _reads(mod, drv, [x for p in ins for x in cc[p]]):
            return None
        pol = c["parameters"]
        for level in (0, 1):
            try:
                en = _evaluate(mod, drv, cc["EN"][0], {sig: level}) if "EN" in cc else _bit(pol.get("EN_POLARITY", "1"))
                clear = _evaluate(mod, drv, cc["SRST"][0], {sig: level}) if "SRST" in cc else None
                if clear is not None and "SRST" in cc and clear == _bit(pol.get("SRST_POLARITY", "1")):
                    return None
                on = _bit(pol.get("EN_POLARITY", "1"))
                fixed = [x for x in cc["D"] if _evaluate(mod, drv, x, {sig: level}) is not None]
                # it loads a constant for certain, or it may load one that only this level makes constant
                if en == on and fixed or en is None and any(_evaluate(mod, drv, x, {}) is None for x in fixed):
                    return None
            except (KeyError, RecursionError):
                return None
        data = True
    # 5. what the stopwatches alone decide: their bits, and the registers that take nothing else and keep nothing of their own
    decided = counts | {sig}
    regs = [(cn, c) for cn, c in cells.items() if c["type"].startswith("$") and ("dff" in c["type"] or "latch" in c["type"]) and cn not in words]
    took = {cn: _reads(mod, drv, [x for p, bs in c["connections"].items() if c["port_directions"].get(p) != "output" and p != "CLK" for x in bs]) for cn, c in regs}
    grew = True
    while grew:
        more = {q for cn, c in regs if took[cn] and took[cn] <= decided for q in c["connections"]["Q"] if isinstance(q, int)} - decided
        decided |= more
        grew = bool(more)
    controls = [c["connections"][p] for _, c in regs for p in ("SRST", "ARST", "ALOAD", "SET", "CLR") if p in c["connections"]]
    leaving = [[x] for v in mod["ports"].values() if v["direction"] != "input" for x in v["bits"]]
    leaving += [[x] for c in cells.values() if not c["type"].startswith("$") for p, bs in c["connections"].items() if c.get("port_directions", {}).get(p) != "output" for x in bs]
    for bits in controls + leaving:
        r = _reads(mod, drv, bits)
        if r and r <= decided or bits in leaving and sig in r:
            return None
    path = ".".join(f[1] for f in frames[1:])
    return {(path + "." if path else "") + net.name(mname, q) for cn in words for q in cells[cn]["connections"]["Q"]} if data else None


def _comb_loops(mod: dict[str, Any]) -> list[dict[str, Any]]:
    """Cells of a module that drive a bit on a combinational feedback loop (a cycle through $-cells that are not storage cells and
    not module instances). Such a loop is stored state with no storage cell (``assign q = rst ? 0 : (en ? d : q)``), an
    asynchronous latch whatever it is called. The graph is per bit: a bitwise cell ($and, $or, $mux ...) links input bit i to
    output bit i only (its select to every output bit), any other cell every input bit to every output bit, so a ripple chain
    ``c[N:1] = a & c[N-1:0]`` is not a loop. Loops through a module instance are not followed (each module is judged alone)."""
    skip = ("dff", "latch", "$ff", "$sr", "$anyinit", "$mem", "$meminit", "$print", "$assert", "$assume", "$cover", "$check", "$paramod")
    bitwise = ("$and", "$or", "$xor", "$xnor", "$not", "$mux", "$pmux", "$_AND_", "$_OR_", "$_XOR_", "$_NOT_", "$_MUX_", "$buf", "$pos")
    comb = {cn: c for cn, c in mod["cells"].items() if c["type"].startswith("$") and not any(k in c["type"] for k in skip)}
    succ: dict[Any, set[Any]] = {}
    drv: dict[Any, str] = {}
    for cn, c in comb.items():
        pd = c.get("port_directions", {})
        outs = [(p, bits) for p, bits in c["connections"].items() if pd.get(p) == "output"]
        for p, bits in c["connections"].items():
            if pd.get(p) != "input":
                continue
            for i, b in enumerate(bits):
                if not isinstance(b, int):
                    continue
                for _, ob in outs:
                    tgt = [ob[i]] if c["type"] in bitwise and p != "S" and i < len(ob) else ob
                    for o in tgt:
                        if isinstance(o, int):
                            succ.setdefault(b, set()).add(o)
        for _, ob in outs:
            for o in ob:
                if isinstance(o, int):
                    drv[o] = cn
    index: dict[Any, int] = {}
    low: dict[Any, int] = {}
    on: set[Any] = set()
    stack: list[Any] = []
    loops: set[str] = set()
    n = 0
    for root in list(succ):
        if root in index:
            continue
        work = [(root, iter(succ.get(root, ())))]
        index[root] = low[root] = n
        n += 1
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            for w in it:
                if w not in index:
                    index[w] = low[w] = n
                    n += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(succ.get(w, ()))))
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == index[v]:
                    comp = []
                    while True:
                        w = stack.pop()
                        on.discard(w)
                        comp.append(w)
                        if w == v:
                            break
                    if len(comp) > 1 or v in succ.get(v, ()):
                        loops |= {drv[x] for x in comp if x in drv}
    return [comb[cn] for cn in sorted(loops)]


def elab_findings(el: Any, design: Path, cfg: dict[str, Any], root: Path, parts: dict[str, str]) -> list[dict[str, Any]]:
    """The findings of the elaborated design (the source part): every storage cell with an asynchronous control, a latch with
    a reset in its cone, and one root reset signal used in both polarities, outside a recognised synchroniser."""
    net = _Net(el.modules, el.top)
    out: dict[tuple[str, int, str], dict[str, Any]] = {}
    declared = cfg.get("declared", set())
    altera = bool(cfg.get("altera"))
    mark = "ASYNC_REG or SYNCHRONIZER_IDENTIFICATION" if altera else "ASYNC_REG"
    shell = {(root / x).resolve() for x in SHELL_SYNCS}
    top = net.top

    def add(rel: str, ln: int, code: str, msg: str) -> None:
        k = (rel, ln, code)
        if k in out:
            out[k]["count"] += 1
        else:
            out[k] = _f(rel, ln, code, msg)

    pol: dict[tuple[str, str], dict[int, tuple[str, int]]] = {}
    uses: dict[tuple[str, str], list[tuple[Any, str, int, str]]] = {}      # brief 519: every register a signal clears: (instance, cell, level, kind of control)
    for mname, mod in net.m.items():
        if "blackbox" in mod.get("attributes", {}):
            continue
        base = _modname(mname)
        if base in el.stubbed:
            continue                              # a module the tool declared for a blackbox (XPM, IP): not user source
        mfile = _src(mod.get("attributes", {}))[0] or cfg.get("vhdl_files", {}).get(base.lower(), "")
        mfile_abs = (Path(mfile) if Path(mfile).is_absolute() else root / mfile).resolve() if mfile else None
        if (base in RECOGNISED or XPM.match(base)) and base not in declared and mfile_abs not in shell:
            cfg.setdefault("impostors", set()).add(base)
            out[(mfile, _src(mod["attributes"])[1], "impostor")] = _f(
                _rel(Path(mfile), design), _src(mod["attributes"])[1], "RST-ASYNC-01",
                f"{'entity' if mfile.lower().endswith(('.vhd', '.vhdl')) else 'module'} {base} takes the name of a recognised synchroniser or XPM macro; the "
                "netlist rules would exempt it: rename it, or declare it in architecture.yaml reset.synchronisers")
        if base in declared and not _has_sync_content(net, mname, altera=altera):
            out[(mfile, 0, "declared")] = _f(_rel(Path(mfile), design) if mfile else base, _src(mod["attributes"])[1],
                                             "RST-ASYNC-01", f"module {base} is declared a reset synchroniser but has no "
                                             f"{mark} register and no xpm_cdc instance: a synchroniser exempts its whole "
                                             "subtree, so it must be one")
    # walk the instance tree from the top (a module may be reached more than once)
    visited: set[tuple[str, tuple[str, ...], bool]] = set()

    def walk(net: _Net, mname: str, frames: list[tuple[str, str]], exempt: bool, post: bool) -> None:
        key = (mname, tuple(f[1] for f in frames), post)
        if key in visited or len(frames) > 60:
            return
        visited.add(key)
        mod = net.m[mname]
        base = _modname(mname)
        mfile = _src(mod.get("attributes", {}))[0]
        mfile_abs = (Path(mfile) if Path(mfile).is_absolute() else root / mfile).resolve() if mfile else None
        here = exempt or (base in cfg["synchronisers"] and (base in declared or mfile_abs in shell)
                          and base not in cfg.get("impostors", set()) - declared)
        if not post:                                          # a loop is never part of a synchroniser either
            for c in _comb_loops(mod)[:1]:                   # one finding per module: the first cell on a loop
                rel_f, ln = _src(c.get("attributes", {}))
                add(_rel(Path(rel_f), design) if rel_f else mname, ln, "RST-ASYNC-01",
                    f"module {base}: a combinational feedback loop ({len(_comb_loops(mod))} cell(s)) holds state with no storage "
                    "cell: an asynchronous latch whatever its signals are called")
        chain = reset_chain_bits(mod, altera) if not post else set()
        for cn, c in mod["cells"].items():
            t = c["type"]
            if net.is_inst(c):
                walk(net, t, frames + [(t, cn)], here, post)
                continue
            if (t in SYNC_CELLS) != post:
                continue                    # asynchronous pins from the netlist before opt_dff, synchronous ones after it
            rel_f, ln = _src(c.get("attributes", {}))
            if not rel_f:
                rel_f, ln = _src(mod.get("attributes", {}))
            if not rel_f:
                rel_f = cfg.get("vhdl_files", {}).get(base.lower(), "")
            rel = _rel(Path(rel_f), design) if rel_f else mname
            cc = c["connections"]
            pars = c.get("parameters", {})
            pins: list[tuple[str, Any, int]] = []        # (kind, bit, active-high polarity)
            what = "latch" if "latch" in t else "flip-flop"
            if t in ASYNC_CELLS:
                if t in ("$adff", "$adffe", "$adlatch"):
                    pins = [("async", b, _bit(pars.get("ARST_POLARITY", "1"))) for b in cc.get("ARST", [])]
                elif t in ("$aldff", "$aldffe"):
                    pins = [("async", b, _bit(pars.get("ALOAD_POLARITY", "1"))) for b in cc.get("ALOAD", [])]
                else:                                      # $dffsr, $dffsre, $dlatchsr
                    pins = [("async", b, _bit(pars.get("SET_POLARITY", "1"))) for b in cc.get("SET", [])]
                    pins += [("async", b, _bit(pars.get("CLR_POLARITY", "1"))) for b in cc.get("CLR", [])]
            elif t in SYNC_CELLS:
                pins = [("sync", b, _bit(pars.get("SRST_POLARITY", "1"))) for b in cc.get("SRST", [])]
            elif t in ASYNC_PRIMS:
                for p in ASYNC_PRIMS[t]:
                    inv = _bit(pars.get(f"IS_{p}_INVERTED", "0"))
                    pins += [("async", b, 0 if inv else 1) for b in cc.get(p, [])]
                what = f"{t} primitive ({cn})"
            elif t == "$dlatch":
                if not here or not _async_reg_marked(mod, c, altera):
                    add(rel, ln, "RST-ASYNC-01", f"module {base}: a latch (an LDCE/LDPE-style cell: its enable and data are "
                        "asynchronous controls): treated as an asynchronous element whatever its signals are called")
                continue
            elif t in DDR_PRIMS:
                sr = c.get("parameters", {}).get("SRTYPE")
                if sr is not None and "SYNC" in _str(sr) and "ASYNC" not in _str(sr):
                    continue
                pins = [("async", b, 1) for p_ in DDR_PRIMS[t] for b in cc.get(p_, [])]
                what = f"{t} primitive ({cn})"
            else:
                continue
            for kind, b, hi in pins:
                kd, nm, inv = net.root(frames, b)
                if kd == "const" and nm in ("0", "1"):
                    continue                              # tied off
                if kd == "const":                         # x or z: an undriven signal reaching a reset pin
                    kd, nm = "undriven", "(an undriven signal)"
                eff = hi ^ inv
                decoy = here and kind == "async" and not _async_reg_marked(mod, c, altera)   # inside a synchroniser, only its marked stages are exempt
                if kind == "async" and (not here or decoy) and not (t in _CHAIN_CELLS and set(cc["Q"]) <= chain):
                    if kd == "port" and re.sub(r"\[\d+\]$", "", nm) in cfg["async_inputs"] and len(frames) >= 1:
                        pass                                  # a declared external asynchronous input (top-level port)
                    else:
                        add(rel, ln, "RST-ASYNC-01", f"module {base}: {what} has an asynchronous reset or set from {kd} "
                            f"{nm}: an asynchronous reset outside a recognised synchroniser"
                            + (f" (this one is inside a declared synchroniser but is not an {mark} stage)" if decoy else ""))
                if not here and kd != "undriven" and not nm.endswith("<unnamed net>"):
                    # an unnamed net is a different signal at every place, so two of them say nothing about one reset (brief
                    # 70: b59a's data mux `sel < N ? x : 0` became a synchronous-reset flop that shared the unnamed key
                    # with the real reset)
                    pol.setdefault((kd, nm), {}).setdefault(eff, (rel, ln))
                    uses.setdefault((kd, nm), []).append((tuple(frames), cn, eff, kind if t in SYNC_CELLS else "async"))
    for nt, post in ((net, False), (_Net(el.sync_modules, el.top), True)):
        inst = {c["type"] for mod in nt.m.values() for c in mod["cells"].values() if nt.is_inst(c)}
        roots = el.tops or sorted(m for m, v in nt.m.items() if "blackbox" not in v.get("attributes", {}) and m not in inst)
        for r_ in roots:
            if r_ in nt.m:
                walk(nt, r_, [(r_, "")], False, post)
    post_net = _Net(el.sync_modules, el.top)
    for (kd, nm), p in sorted(pol.items()):
        if len(p) == 2:
            (r1, l1), (r0, l0) = p[1], p[0]
            u = uses[(kd, nm)]
            words = measured_level(post_net, list(u[0][0]), [(c, e) for _, c, e, _ in u], cfg) if kd == "reg" and len({x[0] for x in u}) == 1 and all(x[3] == "sync" for x in u) else None
            if words:
                cfg.setdefault("levels", {})[nm] = words
                out[(r0, l0, "pol" + nm)] = {**_f(r0, l0, "RST-POL-02", f"{nm} clears a register at each of its two levels ({r1}:{l1} high, {r0}:{l0} low). The source shows a measured "
                                                  "level, not a reset (it starts one stopwatch per level and is read as data), so this is no failure. It costs a second control set"),
                                             "severity": "warning", "blocking": False}
                continue
            out[(r0, l0, "pol" + nm)] = _f(r0, l0, "RST-POL-02", f"{nm} is used as an active-high reset ({r1}:{l1}) and as an "
                                                               f"active-low reset ({r0}:{l0})")
    return list(out.values())


def _has_sync_content(net: _Net, mname: str, depth: int = 0, altera: bool = False) -> bool:
    mod = net.m[mname]
    if any("ASYNC_REG" in v.get("attributes", {}) or altera and _altera_mark(v.get("attributes", {})) for v in mod["netnames"].values()):
        return True
    for c in mod["cells"].values():
        if _modname(c["type"]) in ("xpm_cdc_async_rst", "xpm_cdc_sync_rst") or "ASYNC_REG" in c.get("attributes", {}) or altera and _altera_mark(c.get("attributes", {})):
            return True
        if net.is_inst(c) and depth < 8 and _has_sync_content(net, c["type"], depth + 1, altera):
            return True
    return False


def source_findings(design: Path, files: list[Path], cfg: dict[str, Any], root: Path | None = None,
                    top: str | None = None, parts: dict[str, str] | None = None,
                    defines: list[str] | None = None, unmatched: list[str] | None = None, ip_names: set[str] | None = None) -> list[dict[str, Any]]:
    """The source part by elaboration (brief 71B): Yosys + slang (SystemVerilog) and ghdl (VHDL) read every file of the build's
    source list, ``proc`` lowers the processes, and the storage cells are judged (see ``elab_findings``). Fails closed:
    ``parts['source']`` says "not run: ..." with the tool's message when the tool is missing, a file is not read, or the
    elaboration fails, and the check is then PARTIAL, never a clean pass. There is no text-scanner fallback."""
    from flow.checks import elab
    parts = parts if parts is not None else {}
    root = root or Path(__file__).resolve().parents[2]
    sv, vh, hdr, other = elab.classify(files)
    problems: list[str] = [f"no file matches build.yaml sources entry '{g}'" for g in unmatched or []]
    problems += [f"{_rel(f, design)} is not a file" for f in files if not f.is_file()]
    sv, vh, hdr = ([f for f in g if f.is_file()] for g in (sv, vh, hdr))
    if other:
        problems.append("file(s) of a kind the front end does not read: " + ", ".join(_rel(f, design) for f in other[:3]))
    if elab.find_tool() is None:
        problems.append("yosys (OSS CAD Suite) not found; set FDA_OSS_CAD or install it under ~/.local/opt/oss-cad-suite "
                        "(the sign-off netlist part is unaffected)")
        parts["source"] = "not run: " + "; ".join(problems)
        return []
    if not (sv or vh):
        parts["source"] = "not run: " + (problems[0] if problems else "no HDL source file in the build list")
        return []
    cfg["vhdl_files"] = {}
    for f in vh:
        for e in elab._vhdl_entities([f]):
            cfg["vhdl_files"][e.lower()] = str(f)
    _YOSYS_CWD[0] = root.resolve()       # brief 519: the front end runs there (cwd=root), so its relative paths mean the same from whatever folder this check is started
    work = elab.workdir()
    out: list[dict[str, Any]] = []
    try:
        els = []
        vh_tops = {m for m in elab._vhdl_entities(vh)} if vh else set()
        if sv:
            els.append(elab.run_sv(sv, hdr, top if top and top not in vh_tops else None, defines or [], work, cwd=root, ip_names=set(ip_names or ()) | vh_tops))
        if vh:
            els.append(elab.run_vhdl(vh, top, work, cwd=root))
        for el in els:
            problems += el.errors[:3]
            if el.ok:
                out += elab_findings(el, design, cfg, root, parts)
        if hdr and not sv:
            problems.append("header file(s) listed without any module source: " + ", ".join(_rel(f, design) for f in hdr[:3]))
        stubbed = sorted(set().union(*(e.stubbed for e in els)))
        cfg["blackboxes"] = stubbed                  # read as empty blackboxes (XPM, IP, unisims): not a part status
    finally:
        shutil.rmtree(work, ignore_errors=True)
    parts["source"] = ("not run: " + "; ".join(problems[:4]) + (f"; {len(problems) - 4} more" if len(problems) > 4 else "")) \
        if problems else "ran"
    return out


def _rel(f: Path, design: Path) -> str:
    try:
        return f.resolve().relative_to(design.resolve()).as_posix()
    except ValueError:
        try:
            return f.resolve().relative_to(Path(__file__).resolve().parents[2]).as_posix()
        except ValueError:
            return f.name


# ---- netlist (reset_scan.tsv) -----------------------------------------------------------------------------------------
def read_scan(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def _parts(hier: str) -> list[str]:
    return [p for p in (hier or "").split("/") if p]


def _in(hier: str, names: set[str]) -> bool:
    return any(p in names for p in _parts(hier))


#: AMD's debug IP library modules, by their versioned library names (xsdbm_v3_0_6_icon, ila_v6_2_..., ltlib_v1_0_...): what the scan's module
#: chain shows for the debug hub and the ILA. Brief 140: once the flow implements the hub at the synthesis stage the scan sees its
#: cross-clock FIFO resets; the hub is AMD's, as the module docstring says ("a debug core"). The version-qualified name is not one a user module has.
DEBUG_IP = re.compile(r"^(xsdbm|ila|ltlib)_v\d+_\d+(_\d+)?_")


def _vendor(hier: str, ip_names: set[str]) -> bool:
    parts = _parts(hier)
    return any((XPM.match(p) and p not in RECOGNISED) or p in ip_names or DEBUG_IP.match(p) for p in parts)   # exact names (review round 2)


def _source_name(cell: str) -> str:
    """The source's name of a register cell of the netlist: ``u_a/x_reg[3]`` is ``u_a.x[3]``."""
    return re.sub(r"_reg(?=(\[\d+\])?$)", "", cell).replace("/", ".")


def _clocks(s: str) -> set[str]:
    return {c for c in (s or "").split(",") if c}


def netlist_findings(rows: list[dict[str, str]], cfg: dict[str, Any], ip_names: set[str] = frozenset()) -> list[dict[str, Any]]:
    """Group the scan's rows into findings (one per rule and root/module, with a register count)."""
    syncs = cfg["synchronisers"] - cfg.get("impostors", set())     # a user module or entity named like one is not one
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    def add(code: str, key: str, where: str, msg: str, cell: str) -> None:
        g = groups.setdefault((code, key), {"where": where, "msg": msg, "cells": []})
        g["cells"].append(cell)

    pol: dict[str, dict[int, list[str]]] = {}
    unknown: set[str] = set()
    for r in rows:
        hier, cell, ref = r.get("hier", ""), r["cell"], r["ref"]
        is_async = ref in ("FDCE", "FDPE", "LDCE", "LDPE", "IDDR", "ODDR")   # IDDR/ODDR rows are only written for SRTYPE ASYNC
        vendor = _vendor(hier, ip_names)
        # a module counts as a synchroniser by its name AND its structure (an xpm_cdc_*_rst instance or ASYNC_REG registers inside
        # it, column sync_struct, brief 71B); scans made before that column existed are judged by name alone
        in_sync = _in(hier, syncs if "sync_struct" not in r else syncs & set(_parts(r["sync_struct"])))
        root, kind, rref = r.get("root", ""), r.get("root_kind", ""), r.get("root_ref", "")
        mod = (_parts(hier) or ["<top>"])[0]
        if is_async and kind == "cell" and re.match(r"^LUT(?!1$)", rref) and not _vendor(r.get("root_hier", ""), ip_names):
            add("RST-LUT-01", root, root, f"{rref} {root} drives the {r['pin']} pin of registers", cell)
        if vendor:
            continue
        port_base = re.sub(r"\[\d+\]$", "", root)
        chain = r.get("sync_chain") == "1"           # brief 518: a stage of a reset synchroniser by its shape
        if is_async and not in_sync and not chain and not (kind == "port" and port_base in cfg["async_inputs"]):
            add("RST-ASYNC-01", f"{mod}|{root}", cell, f"asynchronous {r['pin']} from {kind} {root or '?'} on registers in "
                                                         f"{mod if mod != '<top>' else 'the top module'}", cell)
        if is_async and not in_sync and (re.match(r"^(DSP48|RAMB)", r.get("d_ref", "")) or
                                         re.search(r"(^|,)(DSP48|RAMB)", r.get("q_refs", ""))):
            add("RST-DSPRAM-01", f"{mod}|{root}", cell, f"registers next to a DSP or block RAM (D from {r.get('d_ref') or '-'}, "
                                                        f"Q to {r.get('q_refs') or '-'}) have an asynchronous {r['pin']}", cell)
        if not in_sync:
            rclk, clk = _clocks(r.get("root_clock", "")), _clocks(r.get("clock", ""))
            if kind == "cell" and rref.startswith("FD") and (not rclk or not clk):
                unknown.add(cell)
            if kind == "cell" and rref.startswith("FD") and rclk and clk and not (rclk & clk) and not chain:
                add("RST-CDC-01", f"{root}|{','.join(sorted(clk))}", root,
                    f"reset made by {root} on {','.join(sorted(rclk))} resets registers on {','.join(sorted(clk))} "
                    f"without a synchroniser", cell)
            elif kind == "port" and "IBUF" in r.get("path", "") and not is_async:
                add("RST-CDC-01", f"{root}|pin", root, f"device pin {root} resets registers on {','.join(sorted(clk)) or '?'} "
                                                       f"without a synchroniser", cell)
        if kind in ("cell", "port"):
            eff = int(r.get("root_inverted", "0") in ("1", "true")) ^ int(r.get("pin_inverted", "0") in ("1", "true"))
            pol.setdefault(f"{kind}:{root}", {}).setdefault(eff, []).append(cell)
    levels = {k: v for k, v in (cfg.get("levels") or {}).items()}
    advice: set[str] = set()
    for rid, p in pol.items():
        if len(p) == 2:
            words = levels.get(_source_name(rid.split(":", 1)[1])) if rid.startswith("cell:") else None
            if words and all(_source_name(c) in words for cs in p.values() for c in cs):
                advice.add(rid)           # brief 519: the source shows it is no reset, and the netlist shows it clearing nothing else
            add("RST-POL-01", rid, rid.split(":", 1)[1],
                f"reset {rid.split(':', 1)[1]} is used active high on {len(p[0])} and active low on {len(p[1])} registers "
                f"(two nets, two control sets)", p[1][0])
    out = []
    for (code, key), g in sorted(groups.items()):
        n = len(g["cells"])
        soft = code == "RST-POL-01" and key in advice
        if soft:
            g["msg"] = g["msg"].replace("reset ", "signal ", 1) + "; the source shows a measured level, not a reset, so this is no failure"
        out.append({"tool": "resets", "code": code, "rule": CODE_RULE[code], "severity": "warning" if soft else "error", "where": g["where"], **({"blocking": False} if soft else {}),
                    "message": g["msg"] + f" ({n} register{'s' if n != 1 else ''}, e.g. {g['cells'][0]})", "count": n,
                    "fix": FIX[code], "file": None, "line": None})
    if unknown:              # not a finding, but the clock-domain rule could not be judged for these registers
        out.append({"tool": "resets", "code": "RST-CDC-01", "rule": CODE_RULE["RST-CDC-01"], "severity": "unknown",
                    "where": "netlist", "message": f"{len(unknown)} register(s) whose reset comes from a register with no "
                    f"timed clock on one side (e.g. {sorted(unknown)[0]}): the clock-domain rule was not judged; constrain "
                    "every clock", "count": len(unknown), "fix": "create_clock on every clock", "file": None, "line": None,
                    "incomplete": True})
    return out


LUTAR_CELL = re.compile(r"^LUT cell (\S+?),? with ", re.M)


def _ip_internal(cell: str) -> bool:
    """A cell path inside AMD IP: below an instance's ``inst`` level (every generated IP wrapper puts its core there) or inside
    an XPM macro. Brief 70: the GT Wizard's own reset synchronisers show five LUTAR-1 rows that are not ours to change."""
    parts = [p for p in cell.split("/") if p]
    return "inst" in parts[:-1] or any(XPM.match(p) and p not in RECOGNISED for p in parts)


def amd_findings(meth: list[dict[str, Any]] | None, drc: list[dict[str, Any]] | None,
                 cdc: dict[str, Any] | None, stage: str, meth_text: str | None = None) -> list[dict[str, Any]]:
    """The reset-related rows of AMD's own reports (parsed by flow/gates.py's parsers). ``meth_text`` is the methodology
    report's text: when given, LUTAR-1 rows whose LUT is inside AMD IP are not counted (they are the vendor's, as in the
    netlist walk)."""
    out = []
    lut_cells = LUTAR_CELL.findall(meth_text or "")
    for src, ids, rows in (("report_methodology", AMD_METHODOLOGY, meth), ("report_drc", AMD_DRC, drc),
                           ("report_cdc", AMD_CDC, (cdc or {}).get("rules"))):
        for r in rows or []:
            if r.get("rule") in ids:
                if r["rule"] == "LUTAR-1" and lut_cells:
                    n_user = sum(1 for c in lut_cells if not _ip_internal(c))
                    if n_user == 0:
                        continue
                    r = {**r, "count": n_user}
                out.append({"tool": "vivado", "code": r["rule"], "severity": str(r.get("severity", "")),
                            "where": f"{src}@{stage}", "message": f"{r.get('description', '')} (x{r.get('count', 1)})",
                            "count": r.get("count", 1), "file": None, "line": None})
    return out
