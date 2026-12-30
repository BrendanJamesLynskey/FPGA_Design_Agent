#!/usr/bin/env python3
"""Two checks at the edges of a design, on its elaborated RTL (brief 500).

    python3 -m flow.edge_checks designs/<d>

**Asynchronous inputs** (gate ``post_synth_async_inputs_synchronised``, the name the Altera flow uses). An input port with no timing relation to a clock (the board's slow
ports, ``async: true`` in spec.yaml, a false path from it in the design's XDC, or a "clock" of the XDC that the RTL only samples as data) must reach, per clock, exactly one
synchroniser: one register with nothing in front of it, feeding one more register and nothing else. report_cdc does not say so once the port has the flow's own 0 ns
placeholder delay on the board clock: Vivado then takes the pin as synchronous (measured, 2026.1).

  EDGE-IN-NOSYNC    a register takes the pin and is not the first stage of a synchroniser, or an enable or reset pin takes it, or it clears a register asynchronously
                    without a reset synchroniser
  EDGE-IN-TWICE     two synchronisers on one clock take the same pin: their outputs can differ for a clock
  EDGE-IN-LOGIC     logic (another signal) in front of the first stage
  EDGE-IN-UNMARKED  (advice) a right chain without ASYNC_REG

**Resets on both sides of a crossing** (gate ``post_synth_crossing_resets_paired``). Where the receiver compares the synchronised bit with a register of its own (an event sent
as a toggle, a two-phase handshake, the pointers of an asynchronous FIFO), the two registers are one state kept in two places. A reset that reaches only one of them makes an
event, or a word, that nobody sent.

  EDGE-RST-ONESIDE  a reset source reaches one of the two registers and not the other
  EDGE-RST-VALUE    both are reset, to values that differ

A thing that cannot be judged is listed under ``not_judged`` with the reason, and then the check has no verdict unless it found a fault: never a pass.

What they cannot see: whether a sender really holds a bus while it is taken (listed as not judged when the enable is synchronised); whether an input marked as timed has the
right constraint (flow/io_check.py); a reset that the RTL applies as one case of its ordinary logic, below another condition; a reset too short for the other clock, or lost
because that clock has stopped; two resets that are different logic of the same more than ten signals; a request or an acknowledge
that is one bit of a wider register, answered through a state machine; crossings inside AMD's handshake and FIFO macros; VHDL.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from itertools import product
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

INPUTS, RESETS = "post_synth_async_inputs_synchronised", "post_synth_crossing_resets_paired"
GATES = (INPUTS, RESETS)
#: macro pins that may take an asynchronous signal: the macro is the synchroniser
SYNC_PINS = {("xpm_cdc_single", "src_in"), ("xpm_cdc_array_single", "src_in"), ("xpm_cdc_async_rst", "src_arst"), ("xpm_cdc_sync_rst", "src_rst")}
MEMORY = "a memory"
SYNC_OUT = {"xpm_cdc_single": ("dest_out", "src_in"), "xpm_cdc_array_single": ("dest_out", "src_in"), "xpm_cdc_async_rst": ("dest_arst", "src_arst"),
            "xpm_cdc_sync_rst": ("dest_rst", "src_rst")}
BUFFERS = ("IBUF", "IBUFG", "BUFG", "BUFGCE", "BUFG_GT", "BUFH", "BUFHCE", "BUFR", "BUFIO", "BUFMR")
_SAME = ("$not", "$pos", "$_NOT_", "$_BUF_")
_BITWISE = ("$and", "$or", "$xor", "$xnor", "$mux", "$bwmux")
_INPUTS_OF_FF = {"D": "data", "EN": "enable", "SRST": "reset", "ARST": "clear", "ALOAD": "clear", "SET": "clear", "CLR": "clear", "AD": "clear"}
#: what the evaluator of small logic knows: (A, B, all ones, width of A) -> the result
_KNOWN: dict[str, Any] = {
    "$mux": 0, "$bwmux": 0, "$pmux": 0, "$not": lambda a, b, m, w: a ^ m, "$_NOT_": lambda a, b, m, w: a ^ m, "$pos": lambda a, b, m, w: a, "$_BUF_": lambda a, b, m, w: a,
    "$and": lambda a, b, m, w: a & b, "$or": lambda a, b, m, w: a | b, "$xor": lambda a, b, m, w: a ^ b, "$xnor": lambda a, b, m, w: a ^ b ^ m,
    "$logic_not": lambda a, b, m, w: int(not a), "$logic_and": lambda a, b, m, w: int(bool(a and b)), "$logic_or": lambda a, b, m, w: int(bool(a or b)),
    "$reduce_or": lambda a, b, m, w: int(bool(a)), "$reduce_bool": lambda a, b, m, w: int(bool(a)), "$reduce_and": lambda a, b, m, w: int(a == (1 << w) - 1),
    "$reduce_xor": lambda a, b, m, w: bin(a).count("1") & 1, "$reduce_xnor": lambda a, b, m, w: 1 - (bin(a).count("1") & 1),
    "$eq": lambda a, b, m, w: int(a == b), "$eqx": lambda a, b, m, w: int(a == b), "$ne": lambda a, b, m, w: int(a != b), "$nex": lambda a, b, m, w: int(a != b),
    "$add": lambda a, b, m, w: a + b & m, "$sub": lambda a, b, m, w: a - b & m}
Ff = tuple[str, int]


class Graph:
    """The flat netlist of one top: flip-flop bits, what drives each net, and what each net feeds."""

    def __init__(self, modules: dict[str, Any], top: str):
        self.mods, m = modules, modules[top]
        self.ports, self.cells = m["ports"], {n: c for n, c in m["cells"].items() if c["type"] != "$scopeinfo"}
        self.names: dict[Any, str] = {}
        self.marked: set[int] = set()
        for n, v in m["netnames"].items():
            for i, b in enumerate(v["bits"]):
                if not isinstance(b, int):
                    continue
                if "ASYNC_REG" in v.get("attributes", {}):
                    self.marked.add(b)
                if not n.startswith("$") and (b not in self.names or n.count(".") < self.names[b].count(".")):
                    self.names[b] = n if len(v["bits"]) == 1 else f"{n}[{i}]"
        self.ff: dict[Ff, dict[str, Any]] = {}
        self.q: dict[int, Ff] = {}                                  # Q net -> flip-flop
        self.comb: dict[int, tuple[str, int]] = {}                  # net -> (cell, output bit) of ordinary logic
        self.box: dict[int, tuple[str, str, int]] = {}              # net -> (instance, port, bit) of a blackbox or memory
        self.loads: dict[int, list[tuple[str, str, int]]] = {}      # net -> (cell, port, bit)
        #: a memory whose read port has no clock is logic from its address to its data (a case table becomes a ROM)
        self.table = {n for n, c in self.cells.items() if c["type"].startswith("$memrd") and "1" not in str(c["parameters"].get("CLK_ENABLE", "1"))}
        for n, c in self.cells.items():
            con, t = c["connections"], c["type"]
            isff = t.startswith("$") and "dff" in t
            for p, bits in con.items():
                out = p == "Q" if isff else p in ("Y", "RD_DATA") or t.startswith("$memrd") and p == "DATA" if t.startswith("$") else self._out(t, p)
                for i, b in enumerate(bits):
                    if not isinstance(b, int):
                        continue
                    if not out:
                        self.loads.setdefault(b, []).append((n, p, i))
                    elif isff:
                        self.q[b] = (n, i)
                    elif n in self.table or t.startswith("$") and not t.startswith("$mem") and "latch" not in t:
                        self.comb[b] = (n, i)
                    else:
                        self.box[b] = (n, p, i)
            if isff:
                par = c.get("parameters", {})
                for i, b in enumerate(con["Q"]):
                    pin = {k: con[k][i if k in ("SET", "CLR", "AD") and len(con[k]) > 1 else 0] for k in ("CLK", "EN", "SRST", "ARST", "ALOAD", "SET", "CLR") if con.get(k)}
                    val = next((str(par[k])[::-1][i:i + 1] for k in ("ARST_VALUE", "SRST_VALUE") if k in par), "")
                    low = {k for k in pin if str(par.get(f"{k}_POLARITY", "1"))[-1:] == "0"}
                    self.ff[(n, i)] = {"D": con["D"][i], "Q": b, "value": val, "low": low, **pin}
        self._cone: dict[Any, frozenset] = {}
        self._same: dict[Any, str] = {}                             # a function of named signals -> the first signal found that carries it
        self.steered: set[str] = set()                              # reset sources that are a state or logic of the design, not a pin or a block's output
        self.crossed: set[int] = set()                              # outputs of synchronisers (judge_resets fills it)

    def _out(self, module: str, port: str) -> bool:
        return self.mods.get(module, {}).get("ports", {}).get(port, {}).get("direction") == "output"

    def kind(self, cell: str) -> str:
        """The name of a blackbox instance's module, without what the front end adds to it."""
        return re.split(r"[$#(]", self.cells[cell]["type"].lstrip("\\"))[0]

    def name(self, x: Any) -> str:
        if isinstance(x, tuple):
            x = self.ff[x]["Q"]
        return self.names.get(x, "an unnamed signal")

    def _back(self, cell: str, i: int) -> list[Any]:
        c = self.cells[cell]
        if cell in self.table:
            return list(c["connections"]["ADDR"])
        con, t = c["connections"], c["type"]
        if t in _SAME or t in _BITWISE:
            out = [con[p][i] for p in ("A", "B") if p in con and i < len(con[p])]
            return out + (list(con["S"]) if t == "$mux" else [con["S"][i]] if t == "$bwmux" else [])
        if t == "$pmux":
            w = len(con["Y"])
            return [con["A"][i], *con["B"][i::w], *con["S"]]
        return [b for p, bits in con.items() if p != "Y" for b in bits]

    def through(self, net: Any) -> Any:
        """The net before buffers and inverters."""
        for _ in range(200):
            if net in self.comb:
                c = self.cells[self.comb[net][0]]
                a = c["connections"].get("A", [])
                if c["type"] in _SAME and self.comb[net][1] < len(a):
                    net = a[self.comb[net][1]]
                    continue
                if c["type"] in ("$logic_not", "$reduce_or", "$reduce_and", "$reduce_bool") and len(a) == 1:
                    net = a[0]
                    continue
            elif net in self.box and self.kind(self.box[net][0]) in BUFFERS:
                net = self.cells[self.box[net][0]]["connections"]["I"][0]
                continue
            return net
        return net

    def cone(self, net: Any) -> frozenset:
        """The nets at which the logic behind ``net`` starts: registers' outputs, ports, outputs of blackboxes and memories."""
        if not isinstance(net, int):
            return frozenset()
        if net in self._cone:
            return self._cone[net]
        seen, out, todo = {net}, set(), [net]
        while todo:
            n = todo.pop()
            if n in self.comb:
                nxt = self._back(*self.comb[n])
            elif n in self.box and self.kind(self.box[n][0]) in BUFFERS:
                nxt = self.cells[self.box[n][0]]["connections"]["I"]
            else:
                out.add(n)
                continue
            for b in nxt:
                if isinstance(b, int) and b not in seen:
                    seen.add(b)
                    todo.append(b)
        self._cone[net] = frozenset(out)
        return self._cone[net]

    def ends(self, net: int) -> list[tuple[str, str, int]]:
        """Every register pin, blackbox pin or memory pin that ``net`` reaches through logic: (cell, port, bit)."""
        seen, out, todo = {net}, [], [net]
        while todo:
            for n, p, i in self.loads.get(todo.pop(), []):
                c = self.cells[n]
                t = c["type"]
                if n in self.table and p == "ADDR":
                    ys = c["connections"]["DATA"]
                elif t.startswith("$") and not t.startswith("$mem") and "dff" not in t and "latch" not in t:
                    ys = c["connections"].get("Y", [])
                    if t in _SAME or t in _BITWISE and p != "S" or t == "$bwmux":
                        ys = ys[i:i + 1]
                    elif t == "$pmux" and p != "S":
                        ys = [ys[i % len(ys)]]
                elif not t.startswith("$") and self.kind(n) in BUFFERS:
                    ys = c["connections"].get("O", [])
                else:
                    out.append((n, p, i))
                    continue
                for y in ys:
                    if isinstance(y, int) and y not in seen:
                        seen.add(y)
                        todo.append(y)
        return sorted(set(out))

    def clock(self, f: Ff) -> Any:
        return self.through(self.ff[f].get("CLK"))

    def driven(self, net: Any) -> bool:
        return net in self.box or net in self.q or net in self.comb or any(net in v["bits"] for v in self.ports.values())

    def alone(self, f: Ff) -> Ff | None:
        """The one register that takes this register's output with nothing in between, when it has no other load."""
        ld = [x for x in self.loads.get(self.ff[f]["Q"], [])]
        while len(ld) == 1 and self.cells[ld[0][0]]["type"] in _SAME:
            ld = self.loads.get(self.cells[ld[0][0]]["connections"]["Y"][ld[0][2]], [])
        g = (ld[0][0], ld[0][2]) if len(ld) == 1 and ld[0][1] == "D" else None
        return g if g in self.ff and g != f and self.clock(g) == self.clock(f) else None

    def first_stage(self, f: Ff) -> bool:
        return self.alone(f) is not None

    def chain(self, f: Ff) -> list[Ff]:
        out = [f]
        while (g := self.alone(out[-1])) and g not in out and len(out) < 12:
            out.append(g)
        return out

    # ---- what a small piece of logic computes ----------------------------------------------------------------------------------------
    def value(self, net: Any, env: dict[Any, int]) -> int:
        """The value of ``net`` with the nets of ``env`` given. KeyError: a cell or a net it does not know."""
        if not isinstance(net, int):
            return int(net == "1")
        if net in env:
            return env[net]
        if net in self.box and self.kind(self.box[net][0]) in BUFFERS:
            return self.value(self.cells[self.box[net][0]]["connections"]["I"][0], env)
        cell, i = self.comb[net]
        c = self.cells[cell]
        t, con, par = c["type"], c["connections"], c["parameters"]
        if cell in self.table or t not in _KNOWN:
            raise KeyError(t)
        get = lambda q: [self.value(x, env) for x in con[q]]  # noqa: E731
        if t == "$mux":
            v = self.value(con["B" if self.value(con["S"][0], env) else "A"][i], env)
        elif t == "$bwmux":
            v = self.value(con["B" if self.value(con["S"][i], env) else "A"][i], env)
        elif t == "$pmux":
            on, w = [k for k, x in enumerate(get("S")) if x], len(con["Y"])
            v = self.value(con["B"][on[0] * w + i] if on else con["A"][i], env)
        else:
            def num(q: str) -> int:
                bits = get(q)
                wide = max(len(con["A"]), len(con.get("B", [])), len(con["Y"]))
                fill = bits[-1] if str(par.get(f"{q}_SIGNED", "0"))[-1] == "1" and t[1:7] != "reduce" else 0
                return sum(x << k for k, x in enumerate(bits + [fill] * (wide - len(bits))))
            x, full = num("A"), (1 << max(len(con["A"]), len(con.get("B", [])), len(con["Y"]))) - 1
            y = num("B") if "B" in con else 0
            v = _KNOWN[t](x, y, full, len(con["A"])) >> i & 1
        env[net] = v
        return v

    def truth(self, net: Any, most: int = 10) -> tuple[list[int], list[int]] | None:
        """(the nets it starts from, its value for every combination of them, the first net counting fastest), or None."""
        if not isinstance(net, int):
            return None
        leaves = sorted(self.cone(net))
        if not 1 <= len(leaves) <= most:
            return None
        try:
            return leaves, [self.value(net, {n: k >> j & 1 for j, n in enumerate(leaves)}) for k in range(1 << len(leaves))]
        except (KeyError, RecursionError):
            return None

    # ---- where a reset comes from ----------------------------------------------------------------------------------------------------
    def sources(self, net: Any, active: int = 1, depth: int = 0) -> frozenset[str]:
        """The names of what drives a reset net in the end (``active``: the value that resets): a reset taken through a synchroniser, a register, a buffer or a
        stretcher is the same reset. Several resets that each act alone are several names; any other logic of several signals is one source of its own."""
        cone = self.cone(net)
        if not cone:
            return frozenset()
        if len(cone) == 1 and (one := self.truth(net)):
            if one[1][0] == one[1][1]:
                return frozenset()
            return self._leaf(one[0][0], active if one[1][1] else 1 - active, depth)
        t = self.truth(net)
        if t is None:                                              # too much logic to look through: the names behind it
            out = frozenset().union(*(self._leaf(n, 1, depth) for n in cone))
            self.steered |= out
            return out
        leaves, val = t
        off = [k for k, v in enumerate(val) if v != active]
        both, any1 = (1 << len(leaves)) - 1, 0
        for k in off:
            both &= k
            any1 |= k
        fixed = both | ~any1 & ((1 << len(leaves)) - 1)           # the inputs that have one value whenever the reset is off
        if off and len(off) == 1 << (len(leaves) - bin(fixed).count("1")):
            return frozenset().union(*(self._leaf(n, 1 - (both >> j & 1), depth) for j, n in enumerate(leaves) if fixed >> j & 1))
        named = sorted((("|".join(sorted(self._leaf(n, 1, depth))), j) for j, n in enumerate(leaves)))
        key = (tuple(x for x, _ in named), tuple(int(val[sum((k >> r & 1) << j for r, (_, j) in enumerate(named))] == active) for k in range(len(val))))
        mine = self.names.get(net) or next((self.names[self.ff[f]["Q"]] for f, x in self.ff.items() if x["D"] == net and x["Q"] in self.names), "logic of " + ", ".join(x for x in key[0] if x)[:120])
        self.steered.add(self._same.get(key, mine))
        return frozenset({self._same.setdefault(key, mine)})

    def _leaf(self, n: int, active: int, depth: int) -> frozenset[str]:
        low = "" if active else " low"
        f = self.q.get(n)
        if f is None and n in self.box:
            cell, port, i = self.box[n]
            k = SYNC_OUT.get(self.kind(cell))
            pin = self.cells[cell]["connections"].get(k[1], []) if k and k[0] == port else []
            return self.sources(pin[i if len(pin) > 1 else 0], active, depth + 1) if pin and depth < 12 else frozenset({f"{cell}.{port}{low}"})
        if f is None:
            return frozenset({self.name(n) + low})
        if self.at_configuration(f):
            return frozenset()                                      # a power-on counter: it acts once, when every register takes its start value anyway
        x = self.ff[f]
        if depth >= 12:
            return frozenset({self.name(f) + low})
        if x["Q"] in self.cone(x["D"]) or "EN" in x:
            pins = self._own_run(f)                                 # a stretcher: a counter that only its own reset starts again
            more = frozenset().union(*(self.sources(p, a, depth + 1) for p, a in pins)) if pins else frozenset()
            if not more:
                self.steered.add(self.name(f) + low)
            return more or frozenset({self.name(f) + low})        # else a register with a state of its own is itself a source
        more = self.sources(x["D"], active, depth + 1)
        for p in ("SRST", "ARST", "CLR", "SET", "ALOAD"):
            if p in x:
                more |= self.sources(x[p], int(p not in x["low"]), depth + 1)
        return more or frozenset({self.name(f) + low})

    def _own_run(self, f: Ff) -> list[tuple[Any, int]] | None:
        """The reset pins (net, active value) of a small group of registers that follow only each other between resets; None when something else steers them."""
        seen, todo, pins = {f}, [f], set()
        while todo:
            x = self.ff[todo.pop()]
            pins |= {(x[p], int(p not in x["low"])) for p in ("SRST", "ARST", "CLR", "SET", "ALOAD") if p in x}
            again = frozenset().union(*(self.cone(x[p]) for p in ("SRST", "ARST", "CLR", "SET", "ALOAD") if p in x))
            for n in (self.cone(x["D"]) | self.cone(x.get("EN"))) - again:     # the logic may name the reset too
                g = self.q.get(n)
                if g is None or len(seen) > 64:
                    return None
                if g not in seen:
                    seen.add(g)
                    todo.append(g)
        return sorted(pins, key=str)

    def at_configuration(self, f: Ff) -> bool:
        """Nothing outside its own few registers ever changes this register: it runs once, after configuration."""
        seen, todo = {f}, [f]
        while todo:
            x = self.ff[todo.pop()]
            for n in frozenset().union(*(self.cone(x[k]) for k in ("D", "EN", "SRST", "ARST", "SET", "CLR", "ALOAD") if k in x)):
                g = self.q.get(n)
                if g is None or len(seen) > 64:
                    return False
                if g not in seen:
                    seen.add(g)
                    todo.append(g)
        return True

    def resets(self, f: Ff, gates: bool = False) -> frozenset[str]:
        """The sources of this register's resets. ``gates``: also a signal that forces its next value whatever the rest does (a clear written as AND)."""
        x = self.ff[f]
        out = frozenset().union(*(self.sources(x[p], int(p not in x["low"])) for p in ("SRST", "ARST", "CLR", "SET", "ALOAD") if p in x))
        t = self.truth(x["D"]) if gates and "EN" not in x else None
        if t and len(t[0]) > 1:
            for j, n in enumerate(t[0]):
                if n in self.crossed or self.q.get(n, ("",))[0] == f[0]:
                    continue
                for v in (0, 1):
                    if len({y for k, y in enumerate(t[1]) if k >> j & 1 == v}) == 1:
                        out |= self._leaf(n, v, 0)
        return out

    def reset_bridge(self, f: Ff, pin: str) -> bool:
        """This register belongs to a chain of two or more that one asynchronous pin clears and a constant refills: the pin's release is taken across by it."""
        def same(h: Ff | None) -> bool:
            return h in self.ff and self.ff[h].get(pin) == self.ff[f].get(pin) and self.clock(h) == self.clock(f) and "EN" not in self.ff[h]
        back, n = f, 1
        while isinstance(self.ff[back]["D"], int):
            h = self.q.get(self.through(self.ff[back]["D"]))
            if not same(h) or n > 12:
                return False
            back, n = h, n + 1
        return n > 1 or any(same((c, i)) and p == "D" and self.reset_bridge((c, i), pin) for c, p, i in self.loads.get(self.ff[f]["Q"], []) if (c, i) != f and (c, i) in self.ff)


# ---- the inputs ------------------------------------------------------------------------------------------------------------------------------------------------------
def judge_inputs(g: Graph, asyncs: Iterable[str]) -> dict[str, Any]:
    """``{findings, notes, not_judged, judged}`` for the named port bits (``JA1``, ``SW[3]``; a bare vector name means every bit)."""
    bits: dict[str, int] = {}
    for p, v in g.ports.items():
        if v["direction"] != "output":
            for i, b in enumerate(v["bits"]):
                if isinstance(b, int):
                    bits[p if len(v["bits"]) == 1 else f"{p}[{i}]"] = b
    want = set(asyncs)
    out: dict[str, Any] = {"findings": [], "notes": [], "not_judged": [], "judged": []}
    asy = {b for n, b in bits.items() if n in want or n.split("[")[0] in want}
    synced = {g.ff[c[-1]]["Q"] for f, x in g.ff.items() if g.through(x["D"]) in asy and g.first_stage(f) for c in [g.chain(f)]}
    synced |= {n for n, (cell, port, _) in g.box.items() if SYNC_OUT.get(g.kind(cell), ("",))[0] == port}
    for name, b in sorted(bits.items()):
        if b not in asy:
            continue
        bad: list[tuple[str, str]] = []
        dark: list[str] = []
        firsts: dict[Any, list[str]] = {}
        bridged = False
        ends = g.ends(b)
        for cell, port, i in ends:
            c = g.cells[cell]
            t = c["type"]
            if not (t.startswith("$") and "dff" in t):
                k = g.kind(cell) if not t.startswith("$") else MEMORY if t.startswith("$mem") else "a latch"
                if (k, port) in SYNC_PINS:
                    if g.through(c["connections"][port][i]) != b:
                        bad.append(("EDGE-IN-LOGIC", f"passes through logic with another signal before the synchroniser {cell}"))
                    clk = g.through(c["connections"].get("dest_clk", [None])[0])
                    firsts.setdefault(clk, []).append(cell)
                else:
                    dark.append(f"it ends at {k}" + ("" if t.startswith("$") else f" ({cell}.{port})"))
                continue
            role = _INPUTS_OF_FF.get(port, port)
            if role == "CLK":
                continue                                        # a clock of the design
            if role == "clear":
                for h in [(cell, i)] if port in ("SET", "CLR", "AD") and len(c["connections"][port]) > 1 else [(cell, k) for k in range(len(c["connections"]["Q"]))]:
                    if g.reset_bridge(h, port):
                        bridged = True
                    else:
                        bad.append(("EDGE-IN-NOSYNC", f"clears {g.name(h)} asynchronously, so its release can fall on that register's clock edge (take it through a reset synchroniser)"))
                continue
            regs = [(cell, i)] if role == "data" else [(cell, k) for k in range(len(c["connections"]["Q"]))]
            f = regs[0]
            if role != "data":
                bad.append(("EDGE-IN-NOSYNC", f"drives the {role} of {g.name(f)} with no synchroniser"))
                continue
            x = g.ff[f]
            if g.through(x["D"]) == b and g.first_stage(f):
                second = g.alone(f)
                if any(n == second[0] and p == "D" and j == second[1] for n, p, j in ends):
                    bad.append(("EDGE-IN-NOSYNC", f"reaches both {g.name(f)} and {g.name(second)}, the register behind it"))
                firsts.setdefault(g.clock(f), []).append(g.name(f))
                if g.ff[f]["Q"] not in g.marked or g.ff[second]["Q"] not in g.marked:
                    out["notes"].append({"code": "EDGE-IN-UNMARKED", "where": name, "message": f"input {name}: the synchroniser {g.name(f)}, {g.name(second)} is not marked ASYNC_REG"})
                continue
            chain = g.first_stage(f)
            others = g.cone(x["D"]) - {b, x["Q"]}
            if chain and x["Q"] not in g.cone(x["D"]) and "EN" not in x and g.ff[g.alone(f)]["Q"] in g.marked and x["Q"] in g.marked:
                bad.append(("EDGE-IN-LOGIC", f"passes through logic with {', '.join(sorted(g.name(n) for n in others)[:3]) or 'itself'} before the first stage {g.name(f)}"))
                continue
            gate = g.cone(x["EN"]) if "EN" in x else others if x["Q"] in g.cone(x["D"]) else frozenset()
            if b not in gate and gate and _follows(g, gate, synced):
                dark.append(f"{g.name(f)} takes it when a synchronised signal says so: right only if the sender holds it still until then, which the netlist does not show")
                continue
            bad.append(("EDGE-IN-NOSYNC", f"is taken by {g.name(f)}, which is not the first stage of a synchroniser (one register with nothing in front, feeding only the next)"))
        for clk, first in firsts.items():
            if len(first) > 1:
                bad.append(("EDGE-IN-TWICE", f"goes into {len(first)} synchronisers on one clock ({', '.join(sorted(first)[:3])}): their outputs can differ for a clock; use one"))
        if bad:
            seen: dict[str, list[str]] = {}
            for code, why in bad:
                seen.setdefault(code, []).append(why)
            for code, whys in seen.items():
                out["findings"].append({"code": code, "where": name, "count": len(whys),
                                        "message": f"asynchronous input {name} {whys[0]}" + (f" (and {len(whys) - 1} more)" if len(whys) > 1 else "")})
        elif dark:
            out["not_judged"].append(f"input {name}: {dark[0]}" + (f" (and {len(dark) - 1} more)" if len(dark) > 1 else ""))
        elif firsts or bridged:
            out["judged"].append(name)
    return out


def _follows(g: Graph, nets: frozenset, synced: set[int], depth: int = 3) -> bool:
    """A synchroniser's output is among ``nets`` or in the logic of the registers behind them, a few registers back."""
    seen, now = set(nets), set(nets)
    for _ in range(depth):
        if now & synced:
            return True
        now = {n for q in now if q in g.q for n in g.cone(g.ff[g.q[q]]["D"]) | g.cone(g.ff[g.q[q]].get("EN"))} - seen
        seen |= now
    return bool(now & synced)


# ---- the resets of a crossing --------------------------------------------------------------------------------------------------------------------------------------
_COMPARE = ("$xor", "$xnor", "$ne", "$eq", "$nex", "$eqx", "$sub", "$lt", "$le", "$gt", "$ge")


def _crossings(g: Graph) -> dict[int, tuple[Ff, Any]]:
    """The output net of every synchroniser (a chain of registers, or xpm_cdc_single and xpm_cdc_array_single) -> (the register that sends, the receiving clock)."""
    out: dict[int, tuple[Ff, Any]] = {}
    for f, x in g.ff.items():
        a = g.q.get(g.through(x["D"]))
        if a is None or a == f or g.clock(a) == g.clock(f) or not isinstance(g.clock(a), int) or not isinstance(g.clock(f), int):
            continue
        ch = g.chain(f)
        for s in ch[-2:] if len(ch) > 2 else ch[-1:] if len(ch) == 2 else []:      # s[1] feeds only s[2]: the comparison may still sit on the last two
            out[g.ff[s]["Q"]] = (a, g.clock(f))
    for net, (cell, port, i) in g.box.items():
        if g.kind(cell) in ("xpm_cdc_single", "xpm_cdc_array_single", "xpm_cdc_gray") and port in ("dest_out", "dest_out_bin"):
            con = g.cells[cell]["connections"]
            src = con["src_in" if port == "dest_out" else "src_in_bin"][i]
            a = g.q.get(g.through(src))
            if a is None:                                           # logic in front of the macro (Gray coding, registered inside it): one register of one clock behind it
                own = {g.q[n] for n in g.cone(src) if n in g.q}       # an input timed by the sender's clock may be part of that logic (a counter's next value)
                if len({h[0] for h in own}) == 1:
                    a = min(own, key=lambda h: (abs(h[1] - i), h))
            if a:
                out[net] = (a, g.through(con["dest_clk"][0]))
    return out


def judge_resets(g: Graph) -> dict[str, Any]:
    """``{findings, notes, not_judged, judged}`` for every crossing whose receiver keeps a state that must agree with the sender's."""
    out: dict[str, Any] = {"findings": [], "notes": [], "not_judged": [], "judged": []}
    crossing = _crossings(g)
    g.crossed = set(crossing)
    pairs: dict[tuple[str, str], tuple[Ff, int, Ff]] = {}      # a comparison of the synchronised value with a register of the receiver
    met: set[int] = set()
    for c in g.cells.values():
        if c["type"] not in _COMPARE:
            continue
        con = c["connections"]
        size = max(len(con["A"]), len(con["B"]))
        for i in range(size):
            ab = [con[p][i] if i < len(con[p]) else None for p in ("A", "B")]
            for s, o in (ab, ab[::-1]):
                t = g.through(s)
                if t not in crossing:
                    continue
                sender, clk = crossing[t]
                o = g.through(o)
                if o in crossing and crossing[o][0][0] == sender[0]:
                    if g.q.get(o) and g.q.get(t) and crossing[o][0] == sender:
                        pairs.setdefault((sender[0], g.q[o][0]), (sender, t, g.q[o]))      # s[2] ^ s[1]: the later one is the receiver's copy
                        met.add(t)
                    continue                                    # two bits of one crossed word (Gray to binary)
                own = g.q.get(o)
                cand = [own] if own else [g.q[n] for n in g.cone(o) if n in g.q and len(g.cells[g.q[n][0]]["connections"]["Q"]) > 1] if size > 1 else []
                for m in cand:
                    if g.clock(m) == clk and m != g.q.get(t):
                        pairs.setdefault((sender[0], m[0]), (sender, t, m))
                        met.add(t)
    for t, (a, clk) in crossing.items():                           # the same comparison in any other form: logic that answers to a change in either sense
        if a[0] in {k[0] for k in pairs}:
            continue
        for m in sorted({(n, i) for n, p, i in g.loads.get(t, []) if p == "D"} & set(g.ff)):
            if g.clock(m) == clk and m not in met and _answers_to_change(g, t, g.ff[m]["Q"]):
                pairs.setdefault((a[0], m[0]), (a, t, m))
                met.add(t)
    for a, t, m in pairs.values():
        if not _one_state(g, a, t, m, list(pairs.values())):
            if g.resets(a) == g.resets(m):
                out["judged"].append(f"{g.name(a)} -> {g.name(m)}")
            else:
                out["not_judged"].append(f"{g.name(a)} is compared with {g.name(m)} on the other clock and their resets differ; whether they are two copies of one state was not recognised")
            continue
        ra, rm = g.resets(a, True), g.resets(m, True)
        what = f"{g.name(a)} (sent) and {g.name(m)} (compared with it on the other clock)"
        only_a, only_m = sorted(ra - rm), sorted(rm - ra)
        if only_a and not only_m and _masked(g, t, m, set(only_a)):
            out["notes"].append({"code": "EDGE-RST-MASKED", "where": g.name(a),
                                 "message": f"{what}: {', '.join(only_a)} resets only the sender; everything the comparison drives is held in the same reset"})
        elif only_a and only_m and g.steered & {*only_a, *only_m}:
            out["not_judged"].append(f"{what} are cleared by different signals of the design ({', '.join(only_a)[:120]}; {', '.join(only_m)[:120]}); whether one clear is sent across to be the other "
                                     "was not judged")
            continue
        elif only_a or only_m:
            side = f"{', '.join(only_a)} resets only {g.name(a)}" if only_a else ""
            side += ("; " if side and only_m else "") + (f"{', '.join(only_m)} resets only {g.name(m)}" if only_m else "")
            out["findings"].append({"code": "EDGE-RST-ONESIDE", "where": g.name(a), "count": 1,
                                    "message": f"{what} are one state in two places, and {side}: after it the receiver sees an event or a word that was not sent "
                                               "(reset both from the same sources, or let the receiver's copy follow the synchronised value during its reset)"})
            continue
        va, vm = g.ff[a]["value"], g.ff[m]["value"]
        if ra and rm and a[1] == m[1] and va and vm and va in "01" and vm in "01" and va != vm and not _inverted(g, t):
            out["findings"].append({"code": "EDGE-RST-VALUE", "where": g.name(a), "count": 1,
                                    "message": f"{what} are reset to {va} and {vm}: the receiver sees a change after every reset"})
            continue
        out["judged"].append(f"{g.name(a)} -> {g.name(m)}")
    done = {crossing[t][0][0] for t in met}
    told: set[tuple[str, str]] = set()
    # a request and its acknowledge, each a level held until the other answers
    for t, (req, clk) in sorted(crossing.items()):
        for u, (ack, back) in sorted(crossing.items()):
            if req[0] in done or ack[0] in done or req == ack or g.clock(req) != back or g.clock(ack) != clk:
                continue
            sees = {n for k in ("D", "EN", "SRST") if k in g.ff[ack] for n in g.cone(g.ff[ack][k])}
            seen = {n for k in ("D", "EN", "SRST") if k in g.ff[req] for n in g.cone(g.ff[req][k])}
            follows = t in sees and u in seen and not g.cone(g.ff[ack]["D"]) - {t, g.ff[ack]["Q"]}     # the acknowledge is only ever a copy of the request
            if not follows:                                         # through a state machine on either side, a few registers deep
                if (req[0], ack[0]) in told or any(len(g.cells[h[0]]["connections"]["Q"]) > 1 for h in (req, ack)) or not (_reaches(g, sees, t, clk) and _reaches(g, seen, u, back)):
                    continue
                told.add((req[0], ack[0]))
                told.add((ack[0], req[0]))
                rr, ra = g.resets(req), g.resets(ack)
                if rr != ra:
                    out["not_judged"].append(f"{g.name(req)} and {g.name(ack)} answer each other across the two clocks through more logic, and {', '.join(sorted(rr ^ ra))} resets only one of "
                                             "them: whether a request still up is then taken twice was not judged")
                    done |= {req[0], ack[0]}
                continue
            done |= {req[0], ack[0]}
            rr, ra = g.resets(req), g.resets(ack)
            if ra - rr:
                out["findings"].append({"code": "EDGE-RST-ONESIDE", "where": g.name(ack), "count": 1,
                                        "message": f"the acknowledge {g.name(ack)} is reset by {', '.join(sorted(ra - rr))} and the request {g.name(req)} on the other clock is not: a request "
                                                   "still up when that reset ends is taken a second time"})
            elif rr - ra:
                out["not_judged"].append(f"request {g.name(req)} and acknowledge {g.name(ack)}: {', '.join(sorted(rr - ra))} resets only the request; right only if the next request waits "
                                         "until the acknowledge is down, and if the word cut short may be lost")
            else:
                out["judged"].append(f"{g.name(req)} <-> {g.name(ack)}")
    dark = {g.clock(f) for f in g.ff if not g.driven(g.clock(f))}
    if dark:
        out["not_judged"].append(f"{sum(1 for f in g.ff if g.clock(f) in dark)} registers have a clock whose source was not found (a block with unknown ports): their crossings are not seen")
    words = {}
    for a, _ in crossing.values():
        words.setdefault(a[0], set()).add(a)
    for t, (a, clk) in sorted(crossing.items()):
        if a[0] in done:
            continue
        copies = [f for f in ({(n, i) for n, p, i in g.loads.get(t, []) if p == "D"} & set(g.ff)) if g.clock(f) == clk]
        if len(words[a[0]]) > 1:
            done.add(a[0])
            nets = {n for n, (b, _) in crossing.items() if b[0] == a[0]}
            mixed = any(c["type"] in _COMPARE + ("$add",) and any(nets & _nets(g, c, k) and any(n in g.q and n not in crossing for n in _nets(g, c, o)) for k, o in ("AB", "BA"))
                        for c in g.cells.values())
            if mixed:
                out["not_judged"].append(f"crossing of {g.name(a).split('[')[0]}: several bits, used in arithmetic with a register of the receiving side; whether that is a pointer was not recognised")
            else:
                out["judged"].append(f"{g.name(a).split('[')[0]} (a word: nothing is kept in two places)")
        elif copies and not _level_edge(g, t, copies):
            done.add(a[0])
            out["not_judged"].append(f"crossing of {g.name(a)}: the receiver keeps a delayed copy, and how it compares the two was not recognised")
        else:
            done.add(a[0])
            out["judged"].append(f"{g.name(a)} (a level: nothing is kept in two places)")
    for n, c in g.cells.items():
        k = "" if c["type"].startswith("$") else g.kind(n)
        if k in ("xpm_cdc_single", "xpm_cdc_array_single", "xpm_cdc_gray"):
            src = c["connections"].get("src_in_bin" if k == "xpm_cdc_gray" else "src_in", [])
            unknown = [b for i, b in enumerate(src) if any(x in g.q for x in g.cone(b)) and c["connections"]["dest_out_bin" if k == "xpm_cdc_gray" else "dest_out"][i] not in crossing]
            if unknown:
                out["not_judged"].append(f"{n} ({k}): the register that sends {g.name(unknown[0])} was not found")
        if k == "xpm_cdc_pulse":
            used = "".join(str(b) for b in g.mods[c["type"]].get("netnames", {}).get("fda_rst_used", {}).get("bits", []))
            s, d = (g.sources(c["connections"].get(p, ["0"])[0]) for p in ("src_rst", "dest_rst"))
            if used and "1" not in used:
                out["judged"].append(f"{n} (no reset)")
            elif s != d:
                out["findings"].append({"code": "EDGE-RST-ONESIDE", "where": n, "count": 1,
                                        "message": f"xpm_cdc_pulse {n} (RST_USED = 1): src_rst comes from {', '.join(sorted(s)) or 'nothing that acts after configuration'} and dest_rst from "
                                                   f"{', '.join(sorted(d)) or 'nothing that acts after configuration'}: reset both sides from the same sources, each on its own clock"})
            else:
                out["judged"].append(n)
        elif k == "xpm_cdc_handshake":
            con = c["connections"]
            send, ack = (frozenset().union(*(g.resets(g.q[x]) for x in g.cone(con.get(p, ["0"])[0]) if x in g.q)) for p in ("src_send", "dest_ack"))
            d = g.q.get(con.get("dest_ack", [None])[0])
            if send == ack or not ack and (not d or g.through(g.ff[d]["D"]) == con["dest_req"][0]):
                out["judged"].append(f"{n} ({k})")
            else:
                out["not_judged"].append(f"{n} ({k}): the logic of src_send and of dest_ack have different resets ({', '.join(sorted(send ^ ack))}); what a word cut short does was not judged")
        elif k in ("xpm_fifo_async", "xpm_fifo_axis"):
            out["judged"].append(f"{n} ({k}: one reset, taken across inside the macro)")
    return out


def _reaches(g: Graph, nets: Iterable[int], goal: int, clk: Any, depth: int = 3) -> bool:
    """``goal`` is among ``nets`` or in the logic of the registers behind them on the same clock, a few registers back."""
    seen, now = set(nets), set(nets)
    for _ in range(depth + 1):
        if goal in now:
            return True
        now = {n for q in now if q in g.q and g.clock(g.q[q]) == clk for k in ("D", "EN", "SRST") for n in g.cone(g.ff[g.q[q]].get(k))} - seen
        seen |= now
    return False


def _nets(g: Graph, cell: dict[str, Any], port: str) -> frozenset:
    return frozenset().union(*(g.cone(b) for b in cell["connections"].get(port, [])))


def _one_state(g: Graph, a: Ff, t: int, m: Ff, pairs: list[tuple[Ff, int, Ff]]) -> bool:
    """``m`` is the receiver's copy of ``a`` (it takes the synchronised bit, or turns over when it differs), or each side compares what the other sent (a FIFO, a handshake)."""
    x = g.ff[m]
    if (g.through(x["D"]) in (t, x["Q"]) or t in g.cone(x["D"]) and g.cone(x["D"]) - {t, x["Q"]} and _copies(g, x["D"], t, x["Q"])) and _turns_over(g, a):
        return True

    def related(p: Ff, q: Ff) -> bool:
        return p[0] == q[0] or any(n in g.q and g.q[n][0] == q[0] for n in g.cone(g.ff[p]["D"])) or any(n in g.q and g.q[n][0] == p[0] for n in g.cone(g.ff[q]["D"]))
    return any(g.clock(b) == g.clock(m) and g.clock(k) == g.clock(a) and related(b, m) and related(k, a) for b, _, k in pairs)


def _copies(g: Graph, d: int, t: int, q: int) -> bool:
    """The register takes ``t``, keeps itself or takes a constant, whatever the other signals say, and takes ``t`` for some of them."""
    tab = g.truth(d)
    if tab is None or t not in tab[0]:
        return False
    j, k = tab[0].index(t), tab[0].index(q) if q in tab[0] else None
    rest, takes = {}, False
    for x, v in enumerate(tab[1]):
        rest.setdefault(x & ~(1 << j | (1 << k if k is not None else 0)), []).append((x >> j & 1, x >> k & 1 if k is not None else 0, v))
    for rows in rest.values():
        if all(v == s for s, _, v in rows):
            takes = True
        elif not (all(v == o for _, o, v in rows) or len({v for *_, v in rows}) == 1):
            return False
    return takes


def _turns_over(g: Graph, f: Ff) -> bool:
    """The register's next value is made from its own inverse (a toggle or a counter): what it means is the change, not the level."""
    q, seen, todo = g.ff[f]["Q"], set(), [(g.ff[f]["D"], False)]
    while todo:
        n, turned = todo.pop()
        if n == q and turned:
            return True
        if n not in g.comb or (n, turned) in seen:
            continue
        seen.add((n, turned))
        k = g.cells[g.comb[n][0]]["type"]
        todo += [(b, turned or k in ("$not", "$logic_not", "$xor", "$xnor", "$add", "$sub", "$eq", "$ne")) for b in g._back(*g.comb[n]) if isinstance(b, int)]
    return False


def _inverted(g: Graph, t: int) -> bool:
    """An inverter somewhere in front of the synchroniser: its reset values cannot be compared bit for bit."""
    f = g.q.get(t)
    return any(x["D"] in g.comb for h, x in g.ff.items() if f and f in g.chain(h))


def _masked(g: Graph, t: int, m: Ff, only: set[str]) -> bool:
    """Every register that the comparison can reach is reset by the same sources, or is part of the synchroniser."""
    here = {(n, i if p == "D" else 0) for n, p, i in g.ends(t)}
    if any(x not in g.ff for x in here) or any(t in g.cone(b) for v in g.ports.values() if v["direction"] != "input" for b in v["bits"]):
        return False
    rest = here - {g.q.get(t), m}
    return bool(rest) and all(only <= g.resets(x) for x in rest)


def _answers_to_change(g: Graph, t: int, q: int) -> bool:
    """Some small piece of logic gives one value when the two nets agree and the other when they differ, whichever of them is high."""
    near = [n for n in g.comb if {t, q} <= g.cone(n) and len(g.cone(n)) <= 8]
    for n in sorted(near, key=lambda n: len(g.cone(n)))[:200]:
        tab = g.truth(n, 8)
        if tab is None:
            continue
        j, k, v = tab[0].index(t), tab[0].index(q), tab[1]
        for x in range(len(v)):
            if not x >> j & 1 and not x >> k & 1 and v[x] == v[x | 1 << j | 1 << k] != v[x | 1 << j] == v[x | 1 << k]:
                return True
    return False


def _level_edge(g: Graph, t: int, copies: list[Ff]) -> bool:
    """The synchronised bit and its delayed copy meet only in an AND of one with the other inverted, or never: a level, not a toggle."""
    near = {g.ff[d]["Q"] for d in copies}
    for c in g.cells.values():
        if c["type"].startswith("$") and "dff" not in c["type"] and c["type"] not in ("$and", "$logic_and"):
            ends = [{g.through(b) for b in c["connections"].get(p, []) if isinstance(b, int)} for p in ("A", "B")]
            if any(t in ends[k] and near & ends[1 - k] for k in (0, 1)):
                return False
    return True


def _library_modules(srcs: list[Path], root: Path) -> set[str]:
    """The modules of this build that are the supplied library's own files, unchanged (comments and spaces aside)."""
    def norm(p: Path) -> str:
        try:
            return re.sub(r"\s+", " ", re.sub(r"//[^\n]*|/\*.*?\*/", "", p.read_text(errors="replace"), flags=re.S))
        except OSError:
            return ""
    lib = {norm(p) for p in (root / "ip_lib").glob("*/rtl/*.sv")} - {""}
    return {m for s in srcs if (n := norm(s)) in lib for m in re.findall(r"\bmodule\s+(\w+)", n)}


def _supplied(name: str, modules: dict[str, Any], top: str, library: set[str]) -> str:
    """The library module that holds the signal ``u_a.u_b.x``, or ''."""
    at = top
    for part in name.split(".")[:-1]:
        c = modules.get(at, {}).get("cells", {}).get(part)
        if c is None:
            return ""
        at = c["type"]
        m = re.split(r"[$#(]", at.lstrip("\\"))[0]
        if m in library:
            return m
    return ""


# ---- a design ------------------------------------------------------------------------------------------------------------------------------------------------------------
def async_inputs(design: Path, root: Path, g: Graph) -> list[str]:
    """The input port bits with no timing relation to a clock, and the ports the XDC calls a clock although no register is clocked by them."""
    from flow import known_constraints as KC
    from flow.quartus.structure import async_ports
    ctx = KC.Ctx(design, root)
    xdc = "\n".join(t for _, t in KC.constraint_text(design, ctx.cfg, root))
    names = [p if len(v["bits"]) == 1 else f"{p}[{i}]" for p, v in g.ports.items() if v["direction"] != "output" for i in range(len(v["bits"]))]
    slow = [str(s) for s in ctx.board.get("slow_ports") or []]
    out = set(async_ports(xdc, names, slow)) | {n for n in names if n in ctx.async_ports or n.split("[")[0] in ctx.async_ports}
    for ln in xdc.splitlines():
        m = re.match(r"\s*create_clock\b.*get_ports\s+(?:\{\s*)*([\w\[\]]+)", ln.split("#", 1)[0])
        for n in names:
            if m and n in (m.group(1), m.group(1).rstrip("]"), m.group(1) + "]"):
                b = g.ports[n.split("[")[0]]["bits"][int(re.search(r"\[(\d+)\]", n).group(1)) if "[" in n else 0]
                e = g.ends(b)
                if e and not any(p == "CLK" or not g.cells[c]["type"].startswith("$") for c, p, _ in e):
                    out.add(n)
    return sorted(out)


def evaluate(design: Path, root: Path = ROOT) -> dict[str, Any]:
    """``{gates, checks: {gate: {verdict, findings, not_judged, judged, notes}}}``. A gate is in ``gates`` only when it is judged: a design with no
    asynchronous input, or no crossing, has "nothing to judge"."""
    from flow import checks as C
    from flow.checks import elab
    import yaml
    design = Path(design).resolve()
    ctx = C.Ctx(design, "rtl", "base", root)
    why, g, el, asy = "", None, elab.Elab(), []
    srcs = C.build_sources(design, root)
    sv, vh, hdr, _ = elab.classify(srcs or [])
    if not sv or vh:
        why = "VHDL is not read by this check" if vh else "no SystemVerilog source in build.yaml"
    elif elab.find_tool() is None:
        why = "yosys (OSS CAD Suite) not found"
    else:
        try:
            build = yaml.safe_load((design / "build.yaml").read_text()) or {}
            defines, generics = [str(x) for x in build.get("defines") or []], {str(k): str(v) for k, v in (build.get("generics") or {}).items()}
        except (OSError, yaml.YAMLError, AttributeError):
            defines, generics = [], {}
        work = elab.workdir()
        try:
            for memories in (True, False):
                el = elab.run_sv(sv + C._soc_stub(design, work), hdr, C.build_top(design), defines, work, cwd=root, ip_names=C._ip_names(ctx), flat=True, memories=memories, generics=generics)
                if not el.ok or el.top not in el.flat:
                    break
                g = Graph(el.flat, el.top)
                asy = async_inputs(design, root, g)
                if not any(MEMORY in x for x in judge_inputs(g, asy)["not_judged"]):
                    break                                           # else: once more with arrays as registers, for a synchroniser written as an array
            if g is None:
                why = "the design could not be elaborated: " + "; ".join(el.errors[:2])[:300]
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if g:
        res = {INPUTS: judge_inputs(g, asy), RESETS: judge_resets(g)}
        library = _library_modules(srcs, root)
        for f in list(res[RESETS]["findings"]) if library else []:       # not for the role that builds the design to mend
            m = _supplied(f["where"], el.modules, el.top, library)
            if m:
                res[RESETS]["findings"].remove(f)
                res[RESETS]["notes"].append({**f, "message": f"in the supplied library block {m}, unchanged: {f['message']}"})
    else:
        res = {k: {"findings": [], "notes": [], "not_judged": [why], "judged": []} for k in GATES}
    gates = {}
    for k, r in res.items():
        r["verdict"] = "fail" if r["findings"] else "not judged" if r["not_judged"] else "pass" if r["judged"] else "nothing to judge"
        if r["verdict"] in ("pass", "fail"):
            gates[k] = r["verdict"] == "pass"
    return {"gates": gates, "checks": res}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Asynchronous inputs, and the resets of both sides of a crossing, on a design's elaborated RTL")
    ap.add_argument("design")
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--json", action="store_true", help="print the whole record")
    ap.add_argument("--out", help="write the record here and exit 0 whatever it says: the gates (flow/gates.py) judge it")
    a = ap.parse_args(argv)
    try:
        r = evaluate(Path(a.design), Path(a.root))
    except Exception as e:                       # noqa: BLE001  a fault of the check is not a fault of the design, and not a pass
        if not a.out:
            raise
        why = f"the check itself failed ({type(e).__name__}: {str(e)[:200]})"
        r = {"gates": {}, "checks": {k: {"verdict": "not judged", "findings": [], "notes": [], "not_judged": [why], "judged": []} for k in GATES}}
    if a.out:
        Path(a.out).write_text(json.dumps(r, indent=1) + "\n")
        return 0
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        for k, v in r["checks"].items():
            print(f"{k}: {v['verdict']} ({len(v['judged'])} right)")
            for f in v["findings"]:
                print(f"  {f['code']} {f['message']}")
            for n in v["not_judged"]:
                print(f"  not judged: {n}")
            for n in v["notes"]:
                print(f"  note {n['code']}: {n['message']}")
    return 0 if all(r["gates"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
