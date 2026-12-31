#!/usr/bin/env python3
"""Two checks at the pins of a design, on its elaborated RTL (brief 515).

    python3 -m flow.pin_checks designs/<d>

They ask what no gate asked before: flow/io_check.py judges an interface only when the design declares it, and takes ``async: true`` as true.

**Reads that answer a clock this FPGA sends** (gates ``post_synth_serial_reads_in_time`` and, with the routed delays, ``serial_reads_in_time``). A serial converter or memory
sends its data in answer to a clock the FPGA makes. The data pin is then no asynchronous input, whatever the specification calls it: it must be taken late enough after the clock
edge that sends it. The check finds such inputs itself: it runs the part of the netlist around the register that takes the pin, with random inputs, and counts the clocks from
each edge of every output to the moment the pin is sampled (a synchroniser samples earlier than the register behind it). An input that is taken once in every period of one
output answers that output (when nothing is declared, only outputs whose name, note or constraint says that they are a clock or a strobe are looked at). No relation found is
"nothing to judge" only if the clock ran in that simulation and the input was taken all the time, or at an even beat of its own; else it is not judged, with what was not seen. What the netlist cannot show is asked for by name (``io_interfaces:``, ``kind: sampled_read``), and until it is there the read is not judged.

  PIN-READ-EARLY   the pin is sampled before the bit can have arrived: clock-to-output delay of the device, traces and (after routing) the FPGA's own two pin delays
  PIN-READ-FIRST   the first bit of a transfer is taken before the device has sent one (the wrong clock edge for its mode)

**Pins that must not glitch or fight** (gate ``post_synth_pins_driven_cleanly``).

  PIN-GLITCH       a serial clock, a chip select or a strobe leaves from logic of several registers that change together, so it can give a short false pulse
  PIN-DRIVEN-HIGH  a line that the specification calls open drain (or I2C, SMBus, 1-Wire) is driven high instead of released

A thing that cannot be judged is listed under ``not_judged`` with the reason: never a pass, and never a failure by itself.

What they cannot see: a clock that runs on through an ODDR (flow/io_check.py judges such an interface when it is declared); the other side of a line that is read back, so
an I2C read may stay not judged; a transfer that does not start within the
simulated clocks; which of two whole bits is taken (a word shifted by one bit, except the first-bit case); the setup and hold of the data the FPGA sends; an open-drain line
nobody calls so; VHDL.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flow.edge_checks import BUFFERS, Ff, Graph  # noqa: E402

READS, PINS = "post_synth_serial_reads_in_time", "post_synth_pins_driven_cleanly"
READS_ROUTED = "serial_reads_in_time"
GATES = (READS, PINS)
KIND = "sampled_read"
LANES = 64
MOST_CLOCKS, MOST_SECONDS, ENOUGH = 20000, 12.0, 400
#: one design's search for reads stops here; the inputs left over are named as not looked at
SEARCH_SECONDS = 45.0
RESET_NAME = re.compile(r"(?:^|[_.])(?:a|s|sys|por|sync|async|soft|hard|n)?_?(?:rst|reset|arst|srst|resetn|rstn|por)(?:_?(?:n|b|s|q|i|r|sync|int|\d+))*(?:\[\d+\])?$", re.I)
#: synchroniser macros: (output, input, the parameter that says how many registers, its default)
MACROS = {"xpm_cdc_single": ("dest_out", "src_in", "DEST_SYNC_FF", 4), "xpm_cdc_array_single": ("dest_out", "src_in", "DEST_SYNC_FF", 4)}
TRISTATE = re.compile(r"(?:IOBUF|OBUFT)\w*$")
#: names and words that say what a pin is. A name is the customer's or the board's own
CLOCK_NAME = re.compile(r"(?:^|_)(?:s|b|m|d|spi|i2s|lr|bit|ser|shift|sr)?_?(?:clk|sck|sclk|scl|bclk|mclk|dclk|lrck)(?:_?(?:o|out|p))?\d*$", re.I)
SELECT_NAME = re.compile(r"(?:^|_)(?:n?cs|n?ss|n?ce|csb|sel_n|latch|le|f?sync|frame|strobe|stb|ldac|cnv|convst|wr|we|rd|wrn|wen|rdn|csn|ssn)(?:_?(?:n|b|o|l))?\d*$", re.I)
CLOCK_TEXT = re.compile(r"\b(?:serial|bit|shift|spi|i2s|i2c|word|sample|conversion|forwarded|output)[ -]clock\b|\bclock (?:of|for|to) (?:the|a|an)\b|\bsclk\b|\bsck\b", re.I)
SELECT_TEXT = re.compile(r"\b(?:chip|slave|device)[ -](?:select|enable)\b|\b(?:write|read|load|data|address)[ -](?:strobe|enable)\b|\blatch\b|\bframe[ -]sync\w*", re.I)
OPEN_TEXT = re.compile(r"\bopen[ -]?(?:drain|collector)\b|\b(?:i2c|i\u00b2c|smbus|pmbus)(?: serial| bus)? (?:data|clock|sda|scl|line)\b|\b1-?wire\b|\bwired[ -]?(?:and|or)\b", re.I)
PUSH_TEXT = re.compile(r"\bpush[ -]?pull\b|\bnot (?:an? )?open[ -]?drain\b|\b3-?wire\b", re.I)
OPEN_WORDS = re.compile(r"\bopen[ -]?(?:drain|collector)\b", re.I)
NOT_PUSH = re.compile(r"\b(?:never|not|no|must not|don't|do not)\b[^.;,]{0,40}\bpush[ -]?pull\b", re.I)
OPEN_NAME = re.compile(r"(?:^|_)(?:sda|scl)(?:_?(?:io|b))?\d*$", re.I)


# ---- a small simulator: many random runs at once, one bit of a Python integer each ------------------------------------------------------------------------------------
class Sim:
    """The registers ``regs`` (one clock) and the logic behind ``watch``, run from the reset values with everything else random. ``dark``: cells it does not know (their
    outputs are random too, so nothing that depends on them may be judged)."""

    def __init__(self, g: Graph, regs: set[Ff], watch: Iterable[Any], flips: Iterable[tuple[int, list[Ff]]] = (), cut: Iterable[int] = (), seed: int = 1):
        self.g, self.regs, self.rng, self.cut = g, regs, random.Random(seed), set(cut)
        self.code: list[str] = []
        self.free: set[int] = set()
        self.dark: set[str] = set()
        self.used: set[Ff] = set()
        self._done: dict[tuple[int, str], str] = {}
        self._sub: dict[tuple[int, str], str] = {}
        self._need: list[Ff] = []
        self.watch = [w for w in dict.fromkeys(watch)]
        self.saw: tuple[int, dict[str, int], int, bool] = (0, {}, 0, False)      # what _observe saw: the most takes in one run, each output's most edges, the clocks, whether the takes follow nothing but time or the input itself
        outs = [self.ref(w) for w in self.watch]
        takes = []
        for m, loads in flips:                                       # does this register's next value depend on net m now?
            terms = []
            for f in loads:
                a, b = (self._next(f, tag, m, val) for tag, val in ((f"h{m}", "M"), (f"l{m}", "0")))
                terms.append(f"({a}^{b})")
            takes.append("|".join(terms) or "0")
        while self._need:
            f = self._need.pop()
            self._sub[("next", f)] = self._next(f, "", None, "")      # type: ignore[index]
        order = sorted(self.used)
        self.state0 = [self._start(f) for f in order]
        self.order = order
        reads = [f"n{g.ff[f]['Q']}=s[{i}]" for i, f in enumerate(order)] + [f"n{n}=x[{i}]" for i, n in enumerate(sorted(self.free))]
        nxt = ",".join(self._sub[("next", f)] for f in order)       # type: ignore[index]
        body = "\n ".join([*reads, *self.code, f"return [{nxt}],[{','.join(outs)}],[{','.join(takes)}]"])
        env: dict[str, Any] = {}
        exec(compile(f"def step(s,x,M):\n {body}\n", "<netlist>", "exec"), env)      # noqa: S102  text made here from cell types and net numbers
        self.step = env["step"]
        self._plan()

    def _start(self, f: Ff) -> int:
        return (1 << LANES) - 1 if self.g.ff[f]["value"] == "1" else 0

    # ---- code for one net ----
    def ref(self, net: Any, tag: str = "", at: int | None = None, val: str = "") -> str:
        """The name of the variable with this net's value (``tag``: the copy in which net ``at`` has the value ``val``)."""
        if not isinstance(net, int):
            return "M" if net == "1" else "0"
        todo, opened = [net], set()
        while todo:
            n = todo[-1]
            if (n, tag) in self._done:
                todo.pop()
                continue
            if tag and n == at:
                self._done[(n, tag)] = val
                continue
            f = self.g.q.get(n)
            if n in self.cut:
                self.free.add(n)
                self._done[(n, tag)] = f"n{n}"
                continue
            if f in self.regs or n not in self.g.comb and n not in self.g.box or f is not None:
                if f in self.regs:
                    if f not in self.used:
                        self.used.add(f)
                        self._need.append(f)
                else:
                    self.free.add(n)
                self._done[(n, tag)] = f"n{n}"
                continue
            if n in self.g.box:
                cell = self.g.box[n][0]
                if self.g.kind(cell) in BUFFERS:
                    i = self.g.cells[cell]["connections"]["I"][0]
                    if isinstance(i, int) and (i, tag) not in self._done:
                        todo.append(i)
                        continue
                    self._done[(n, tag)] = self._done[(i, tag)] if isinstance(i, int) else "M" if i == "1" else "0"
                    continue
                self.free.add(n)
                self._done[(n, tag)] = f"n{n}"
                continue
            if tag and at not in self._reach(n):                     # nothing of this logic depends on it: the common copy
                self._done[(n, tag)] = self.ref(n)
                continue
            cell, _ = self.g.comb[n]
            c = self.g.cells[cell]
            ins = [b for p, bits in c["connections"].items() if p not in ("Y", "DATA") for b in bits if isinstance(b, int)]
            miss = [b for b in ins if (b, tag) not in self._done]
            if miss and not (cell in self.g.table or c["type"] == "$tribuf"):
                if n in opened:                                      # its inputs were all worked out once, and one still waits for it
                    raise ValueError("a loop in the logic")
                opened.add(n)
                todo += miss
                continue
            self._cell(cell, tag)
        return self._done[(net, tag)]

    def _reach(self, n: int) -> frozenset:
        """The nets where the logic of n starts, and the ones on the way (Graph.cone gives only the starts)."""
        memo = self.__dict__.setdefault("_ways", {})
        if n not in memo:
            seen, todo = {n}, [n]
            while todo:
                x = todo.pop()
                nxt = self.g._back(*self.g.comb[x]) if x in self.g.comb else self.g.cells[self.g.box[x][0]]["connections"].get("I", []) if x in self.g.box and self.g.kind(self.g.box[x][0]) in BUFFERS else []
                for b in nxt:
                    if isinstance(b, int) and b not in seen:
                        seen.add(b)
                        todo.append(b)
            memo[n] = frozenset(seen)
        return memo[n]

    def _cell(self, cell: str, tag: str) -> None:
        c = self.g.cells[cell]
        t, con, par = c["type"], c["connections"], c["parameters"]
        ys = con.get("Y", con.get("DATA", []))
        names = [f"n{y}{tag}" if isinstance(y, int) else "_" for y in ys]

        def bits(p: str, width: int = 0) -> list[str]:
            v = [self._done[(b, tag)] if isinstance(b, int) else "M" if b == "1" else "0" for b in con[p]]
            fill = v[-1] if str(par.get(f"{p}_SIGNED", "0"))[-1] == "1" and v else "0"
            return v + [fill] * (width - len(v)) if width else v
        w = len(ys)
        out: list[str] | None = None
        pre: list[str] = []
        if cell in self.g.table or t == "$tribuf":
            pass
        elif t in ("$not", "$_NOT_"):
            out = [f"{a}^M" for a in bits("A", w)]
        elif t in ("$pos", "$_BUF_"):
            out = bits("A", w)
        elif t in ("$and", "$or", "$xor", "$xnor"):
            op = {"$and": "&", "$or": "|"}.get(t, "^")
            out = [f"{a}{op}{b}" + ("^M" if t == "$xnor" else "") for a, b in zip(bits("A", w), bits("B", w))]
        elif t in ("$mux", "$bwmux"):
            s = bits("S")
            out = [f"({b}&{s[i if t == '$bwmux' else 0]})|({a}&({s[i if t == '$bwmux' else 0]}^M))" for i, (a, b) in enumerate(zip(bits("A"), bits("B")))]
        elif t == "$pmux":
            s, b, v = bits("S"), bits("B"), f"p{names[0]}"
            pre.append(f"{v}=({'|'.join(s)})^M")
            out = ["|".join([f"({a}&{v})"] + [f"({b[k * w + i]}&{s[k]})" for k in range(len(s))]) for i, a in enumerate(bits("A"))]
        elif t in ("$logic_not", "$reduce_or", "$reduce_bool", "$reduce_and", "$reduce_xor", "$reduce_xnor", "$logic_and", "$logic_or"):
            a = bits("A")
            one = {"$reduce_and": "&", "$reduce_xor": "^", "$reduce_xnor": "^"}.get(t, "|").join(a)
            if t in ("$logic_and", "$logic_or"):
                one = f"({one}){'&' if t == '$logic_and' else '|'}({'|'.join(bits('B'))})"
            out = [f"({one})" + ("^M" if t in ("$logic_not", "$reduce_xnor") else "")] + ["0"] * (w - 1)
        elif t in ("$eq", "$ne", "$eqx", "$nex"):
            k = max(len(con["A"]), len(con["B"]))
            d = "|".join(f"({a}^{b})" for a, b in zip(bits("A", k), bits("B", k)))
            out = [f"({d})" + ("^M" if t in ("$eq", "$eqx") else "")] + ["0"] * (w - 1)
        elif t in ("$add", "$sub", "$neg", "$lt", "$le", "$gt", "$ge"):
            cmp = t in ("$lt", "$le", "$gt", "$ge")
            k = max(len(con["A"]), len(con.get("B", []))) + 1 if cmp else w
            a, b = bits("A", k), bits("B", k) if "B" in con else []
            if t == "$neg":
                a, b = ["0"] * k, a
            if t in ("$gt", "$le"):
                a, b = b, a                                          # a > b is b < a; a <= b is not (b < a)
            inv, v = t != "$add", f"c{names[0]}"
            pre.append(f"{v}={'M' if inv else '0'}")
            out = []
            for i in range(k):
                y = f"({b[i]}^M)" if inv else b[i]
                out.append(f"q{names[0]}_{i}")
                pre.append(f"q{names[0]}_{i}={a[i]}^{y}^{v}")
                pre.append(f"{v}=({a[i]}&{y})|({v}&({a[i]}^{y}))")
            if cmp:
                out = [out[-1] + ("^M" if t in ("$le", "$ge") else "")] + ["0"] * (w - 1)
        elif t in ("$shl", "$sshl", "$shr", "$sshr", "$shiftx", "$shift") and str(par.get("B_SIGNED", "0"))[-1] == "0" and len(con["B"]) <= 12:
            k = max(w, len(con["A"]))
            now, left = bits("A", k), t in ("$shl", "$sshl")
            fill = now[-1] if t == "$sshr" and str(par.get("A_SIGNED", "0"))[-1] == "1" else "0"
            for j, s in enumerate(bits("B")):
                moved = [(now[i - (1 << j)] if i >= 1 << j else "0") if left else (now[i + (1 << j)] if i + (1 << j) < k else fill) for i in range(k)]
                nxt = [f"r{names[0]}_{j}_{i}" for i in range(k)]
                pre += [f"{x}=({m}&{s})|({o}&({s}^M))" for x, m, o in zip(nxt, moved, now)]
                now = nxt
            out = now[:w]
        if out is None:
            self.dark.add(self.g.kind(cell) if not t.startswith("$") else t)
            for y in ys:
                if isinstance(y, int):
                    self.free.add(y)
                    self._done[(y, tag)] = f"n{y}"
            return
        self.code += pre
        for y, nm, e in zip(ys, names, out):
            if isinstance(y, int):
                self.code.append(f"{nm}={e}")
                self._done[(y, tag)] = nm

    def _next(self, f: Ff, tag: str, at: int | None, val: str) -> str:
        x = self.g.ff[f]
        r = lambda k: self.ref(x[k], tag, at, val)  # noqa: E731
        on = lambda k: f"({r(k)}^M)" if k in x["low"] else r(k)  # noqa: E731
        if any(k in x for k in ("SET", "CLR", "ALOAD")):
            self.dark.add("a register with set, clear or load")
        out, q = r("D"), f"n{x['Q']}"
        if f not in self.used:
            self.used.add(f)
            self._need.append(f)
        if "EN" in x:
            en = on("EN")
            out = f"(({out}&{en})|({q}&({en}^M)))"
        for k in ("SRST", "ARST"):
            if k in x:
                rs = on(k)
                out = f"(({out})|{rs})" if x["value"] == "1" else f"(({out})&({rs}^M))"
        return out

    def _behind(self, net: Any) -> tuple[list[int], list[int]] | None:
        """Graph.truth, with an input of the instance as a start of its own."""
        turned = 0
        n = net
        while n in self.g.comb and n not in self.cut and self.g.cells[self.g.comb[n][0]]["type"] in ("$not", "$logic_not") and len(self.g.cells[self.g.comb[n][0]]["connections"]["A"]) == 1:
            n, turned = self.g.cells[self.g.comb[n][0]]["connections"]["A"][0], 1 - turned
        return ([n], [turned, 1 - turned]) if n in self.cut else self.g.truth(net, 6)

    def _wants(self, net: Any, value: int) -> set[tuple[int, int]]:
        """What must hold for ``net`` to have this value for good: (net, value) of every input and register on the way, back through logic and through registers."""
        g, seen, todo = self.g, set(), [(net, value)]
        while todo and len(seen) < 400:
            n, v = todo.pop()
            if not isinstance(n, int) or (n, v) in seen:
                continue
            seen.add((n, v))
            if n in self.free or n in self.cut:
                continue
            f = g.q.get(n)
            if f is not None:
                if f in self.used:                                   # it takes its data at each clock, so the data must hold; its own reset is another vote
                    todo.append((g.ff[f]["D"], v))
                continue
            if n not in g.comb:
                if n in g.box and g.kind(g.box[n][0]) in BUFFERS:
                    todo.append((g.cells[g.box[n][0]]["connections"]["I"][0], v))
                continue
            cell, i = g.comb[n]
            c = g.cells[cell]
            t, con = c["type"], c["connections"]
            one, two = con.get("A", []), con.get("B", [])
            if t in ("$not", "$_NOT_") and i < len(one):
                todo.append((one[i], 1 - v))
            elif t == "$logic_not" and i == 0 and (v or len(one) == 1):
                todo += [(x, 1 - v) for x in one]
            elif t in ("$and", "$or") and v == (t == "$and") and i < min(len(one), len(two)):
                todo += [(one[i], v), (two[i], v)]
            elif t == "$reduce_and" and v or t in ("$reduce_or", "$reduce_bool") and not v:
                todo += [(x, v) for x in one]
            elif t == "$logic_or" and not v:
                todo += [(x, 0) for x in one + two]
            elif t == "$logic_and" and v and len(one) == len(two) == 1:
                todo += [(one[0], 1), (two[0], 1)]
            elif t in ("$eq", "$eqx", "$ne", "$nex") and v == (t in ("$eq", "$eqx")) and not (any(isinstance(x, int) for x in one) and any(isinstance(x, int) for x in two)):
                todo += [(x, int(y == "1")) for x, y in ((x, y) if isinstance(x, int) else (y, x) for x, y in zip(one, two))]
            elif t in ("$lt", "$le", "$gt", "$ge") and (not any(isinstance(x, int) for x in two) or not any(isinstance(x, int) for x in one)):
                up = (t in ("$gt", "$ge")) == bool(v)                # A must be large; with the constant on the left, B small. The end of the range is enough
                left = any(isinstance(x, int) for x in one)
                todo += [(x, int(up == left)) for x in (one if left else two)]
            elif tab := self._behind(n):
                off = [k for k, y in enumerate(tab[1]) if y == v]
                todo += [(x, off[0] >> j & 1) for j, x in enumerate(tab[0]) if off and x != n and len({k >> j & 1 for k in off}) == 1]
        return seen

    # ---- the inputs ----
    def _plan(self) -> None:
        """A reset is held off, wherever its pin is: straight on the registers, behind logic, or behind a synchroniser or a counter of the design's own. A bit of a word keeps its value for a long time (a setting, a number of bytes); a single wire moves, in a different way in each group of runs."""
        g, hold = self.g, {}
        votes: Counter = Counter()
        have = 0
        for f in self.used:
            x = g.ff[f]
            pins = [k for k in ("SRST", "ARST") if k in x]
            have += bool(pins)
            asks: dict[tuple[int, int], int] = {}
            for k in pins:
                for w in self._wants(x[k], int(k in x["low"])):
                    asks[w] = max(asks.get(w, 0), 100000 if k == "ARST" else 1)
            votes.update(asks)
        for (n, v), k in votes.items():
            if votes[(n, 1 - v)] < k and (k * 2 >= have or n in self.free and re.search(r"rst|reset|clear", g.name(n), re.I)):
                hold[n] = v
        self.rest = set(hold)                                        # at rest once the reset is over: no sign of a simulation that saw too little
        for i, f in enumerate(self.order):                           # a register on the reset's way starts as it is when the reset is over (a long power-up counter never gets there)
            if g.ff[f]["Q"] in hold:
                self.state0[i] = ((1 << LANES) - 1) * hold[g.ff[f]["Q"]]
        self.inputs = []
        for n in sorted(self.free):
            nm = g.name(n)
            self.inputs.append((hold.get(n, 2), "[" in nm or nm.startswith("an unnamed")))

    def run(self, clocks: int, seconds: float, stop: Any = None) -> Iterable[tuple[list[int], list[int]]]:
        """(the watched nets, which runs take each ``flips`` net) for every clock."""
        M, rnd = (1 << LANES) - 1, self.rng.getrandbits
        q = LANES // 4
        g0, g1, g2, g3 = (((1 << q) - 1) << (q * k) for k in range(4))
        val = [M if h == 1 else 0 if h == 0 else rnd(LANES) & rnd(LANES) if word else (rnd(LANES) & g0) | g3 for h, word in self.inputs]
        s, end = self.state0, time.monotonic() + seconds
        moved = [0] * len(s)
        self.still = lambda: [self.g.name(self.g.ff[f]["Q"]) for f, m in zip(self.order, moved) if not m and self.g.ff[f]["Q"] not in self.rest]
        for t in range(clocks):
            for i, (h, word) in enumerate(self.inputs):
                if h != 2:
                    continue
                if word:
                    if t % 512 == 511:
                        k = rnd(LANES) & rnd(LANES)
                        val[i] = (val[i] & ~k | rnd(LANES) & k) & M
                    continue
                r = rnd(LANES)
                rare = rnd(LANES) & rnd(LANES) & rnd(LANES) & rnd(LANES) & rnd(LANES)
                val[i] = (r & g0) | ((val[i] ^ rare) & g1) | (rare & g2) | ((rare ^ M) & g3)
            old = s
            s, w, k = self.step(s, val, M)
            moved = [m or a != b for m, a, b in zip(moved, old, s)]
            yield w, k
            if t % 256 == 255 and (time.monotonic() > end or stop and stop()):
                return


def _runs(mask: int) -> Iterable[int]:
    while mask:
        b = mask & -mask
        yield b.bit_length() - 1
        mask ^= b


# ---- what the specification says of a pin --------------------------------------------------------------------------------------------------------------------------------
class Spec:
    def __init__(self, design: Path, xdc: str):
        import yaml
        self.docs, self.interfaces = [], []
        for n in ("spec.yaml", "build.yaml"):
            try:
                d = yaml.safe_load((design / n).read_text())
            except (OSError, yaml.YAMLError):
                continue
            if isinstance(d, dict):
                self.docs.append(d)
                if not self.interfaces:
                    self.interfaces = [i for i in d.get("io_interfaces") or [] if isinstance(i, dict)]
        self.xdc = xdc
        self.gen = {m.group(1).strip("{} ") for ln in xdc.splitlines() if re.match(r"\s*create_generated_clock\b", ln) for m in [re.search(r"\[\s*get_ports\s+(\{[^}]*\}|\S+?)\s*\]\s*;?\s*$", ln)] if m}

    def text(self, port: str) -> str:
        """The words of every entry of spec.yaml that is about this port: its own, and an interface that lists it."""
        base, out = port.split("[")[0], []

        def names(v: Any) -> set[str]:
            v = v if isinstance(v, list) else list(v.values()) if isinstance(v, dict) else [v]
            return {str(x).split("[")[0] for x in v if isinstance(x, (str, int))}

        def walk(x: Any) -> None:
            if isinstance(x, dict):
                if any(base in names(x[k]) for k in ("name", "port", "ports", "signal", "signals", "pins") if k in x):
                    out.append(" ; ".join(f"{k}: {v}" for k, v in x.items() if isinstance(v, (str, int, float, bool)) and k not in ("name", "port")))
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        for d in self.docs[:1]:
            walk({k: v for k, v in d.items() if k != "io_interfaces"})
        return " ; ".join(out).replace("open_drain: True", "open drain").replace("open_drain: False", "push-pull").replace("_", " ")

    def key(self, port: str, key: str) -> Any:
        """The value of ``key`` on this port's own row of ``ports:``."""
        for d in self.docs:
            for p in d.get("ports") or []:
                if isinstance(p, dict) and str(p.get("name")).split("[")[0] == port.split("[")[0] and key in p:
                    return p[key]
        return None

    def read_of(self, port: str) -> dict[str, Any] | None:
        base = port.split("[")[0]
        for i in self.interfaces:
            p = i.get("ports") or []
            if i.get("direction", "in") != "out" and any(str(x).split("[")[0].rstrip("*") == base or str(x) == port for x in ([p] if isinstance(p, str) else p)):
                return i
        return None

    def role(self, port: str) -> str:
        """'clock', 'select' or '' for an output."""
        base = port.split("[")[0]
        for i in self.interfaces:
            if base in (str(i.get("clock_port")), str(i.get("forwarded_clock_port"))):
                return "clock"
            if base == str(i.get("select_port")):
                return "select"
        if port in self.gen or port.endswith(".USRCCLKO") or CLOCK_NAME.search(base):
            return "clock"
        if SELECT_NAME.search(base):
            return "select"
        t = self.text(port)
        return "clock" if CLOCK_TEXT.search(t) else "select" if SELECT_TEXT.search(t) else ""


# ---- the netlist around the pins -----------------------------------------------------------------------------------------------------------------------------------------
def _bits(g: Graph, want: tuple[str, ...]) -> dict[str, int]:
    return {p if len(v["bits"]) == 1 else f"{p}[{i}]": b for p, v in g.ports.items() if v["direction"] in want for i, b in enumerate(v["bits"]) if isinstance(b, int)}


def _drivers(g: Graph) -> dict[int, list[tuple[Any, Any, bool]]]:
    """pin net -> (the value, what enables the driver, whether a one disables it) of every tri-state driver on it."""
    out: dict[int, list[tuple[Any, Any, bool]]] = {}
    for n, c in g.cells.items():
        con = c["connections"]
        if c["type"] == "$tribuf":
            for i, y in enumerate(con["Y"]):
                out.setdefault(y, []).append((con["A"][i], con["EN"][0], False))
        elif not c["type"].startswith("$") and TRISTATE.match(g.kind(n)) and "I" in con and "T" in con:
            for y in con.get("IO", con.get("O", [])):
                out.setdefault(y, []).append((con["I"][0], con["T"][0], True))
    return out


def _pin_side(g: Graph, net: int) -> int:
    """The net inside the FPGA that carries an input pin: behind its I/O buffer when the design has one."""
    for n, p, _ in g.loads.get(net, []):
        if not g.cells[n]["type"].startswith("$") and p == "IO" and g.cells[n]["connections"].get("O"):
            return g.cells[n]["connections"]["O"][0]
    return next((c["connections"]["O"][0] for c in g.cells.values() if TRISTATE.match(re.split(r"[$#(]", c["type"].lstrip("\\"))[0]) and c["connections"].get("IO") == [net] and c["connections"].get("O")), net)


def _taps(g: Graph, net: int) -> list[tuple[int, int, list[Ff], Any]]:
    """Where a pin is used, after the registers that only pass it on: (net, registers passed, the registers that take it, their clock)."""
    out, todo, seen = [], [(net, 0, None)], set()
    while todo:
        n, late, clk = todo.pop()
        if n in seen or late > 12:
            continue
        seen.add(n)
        real: dict[Any, list[Ff]] = {}
        for cell, port, i in g.ends(n):
            c = g.cells[cell]
            if not c["type"].startswith("$"):
                k = g.kind(cell)
                if k in MACROS and port == MACROS[k][1]:
                    kept = g.mods.get(c["type"], {}).get("netnames", {})             # flow/checks/elab.py keeps the two parameters as wires
                    num = lambda p, d: int("".join(str(b) for b in reversed(kept[p]["bits"])), 2) if p in kept else d  # noqa: E731
                    if num("fda_src_input_reg", 1) and any(isinstance(b, int) for b in c["connections"].get("src_clk", [])):
                        continue
                    todo.append((c["connections"][MACROS[k][0]][i], late + num("fda_" + MACROS[k][2].lower(), MACROS[k][3]), g.through(c["connections"]["dest_clk"][0])))
                continue
            if "dff" not in c["type"] or port not in ("D", "EN", "SRST"):
                continue
            for f in [(cell, i)] if port == "D" else [(cell, j) for j in range(len(c["connections"]["Q"]))]:
                x = g.ff.get(f)
                if x is None or clk is not None and g.clock(f) != clk:
                    continue
                if port == "D" and g.through(x["D"]) == n and "EN" not in x and not (isinstance(x.get("SRST"), int) and n in g.cone(x["SRST"])):
                    todo.append((x["Q"], late + 1, g.clock(f)))
                else:
                    real.setdefault(g.clock(f), []).append(f)
        out += [(n, late, sorted(set(fs))[:160], c) for c, fs in real.items() if clk is None or c == clk]
    return out


def _own_names(g: Graph, modules: dict[str, Any], top: str) -> dict[int, str]:
    """net -> its name in the instance whose logic drives it: the deepest of its names that is not an input port of its instance."""
    where: dict[str, Any] = {"": modules.get(top, {})}

    def module(path: str) -> dict[str, Any]:
        if path not in where:
            up, _, last = path.rpartition(".")
            where[path] = modules.get(module(up).get("cells", {}).get(last, {}).get("type", ""), {})
        return where[path]
    out: dict[int, str] = {}
    for n, v in g.mods[top]["netnames"].items():
        path, _, last = n.rpartition(".")
        if n.startswith("$") or last.startswith("$") or module(path).get("ports", {}).get(last, {}).get("direction") == "input" and path:
            continue
        for b in v["bits"]:
            if isinstance(b, int) and (b not in out or n.count(".") > out[b].count(".")):
                out[b] = n
    return out


def _inputs_of(g: Graph, modules: dict[str, Any], top: str, scope: str) -> set[int]:
    """The nets on the input ports of the instance ``scope``: what is beyond them is another block's business."""
    m = modules.get(top, {})
    for part in scope.split(".") if scope else []:
        m = modules.get(m.get("cells", {}).get(part, {}).get("type", ""), {})
    names = g.mods[top]["netnames"]
    return {b for p, v in m.get("ports", {}).items() if scope and v["direction"] == "input" for b in names.get(f"{scope}.{p}", {}).get("bits", []) if isinstance(b, int)}


def _scope(g: Graph, regs: Iterable[Ff]) -> str:
    """The deepest instance that holds all these registers ('' is the top)."""
    paths = [g.own.get(g.ff[f]["Q"], "").split(".")[:-1] for f in regs]
    k = 0
    while paths and all(len(p) > k and p[k] == paths[0][k] for p in paths):
        k += 1
    return ".".join(paths[0][:k]) if paths else ""


def _regs_in(g: Graph, scope: str, clk: Any) -> set[Ff]:
    return {f for f in g.ff if g.clock(f) == clk and (not scope or g.own.get(g.ff[f]["Q"], "").startswith(scope + "."))}


def _outputs(g: Graph) -> dict[str, tuple[Any, Any, bool]]:
    """Every pin the design drives -> (value net, enable net or '1', active low)."""
    tri = _drivers(g)
    out: dict[str, tuple[Any, Any, bool]] = {}
    for name, b in _bits(g, ("output", "inout")).items():
        d = tri.get(b)
        if d:
            out[name] = d[0]
        elif b in g.box and g.kind(g.box[b][0]) in ("OBUF", "OBUFDS"):
            out[name] = (g.cells[g.box[b][0]]["connections"]["I"][0], "1", False)
        elif b in g.comb or b in g.q:
            out[name] = (b, "1", False)
    for n, c in g.cells.items():                                     # the configuration clock pin of a 7 series part, the clock of its boot flash
        if not c["type"].startswith("$") and g.kind(n) in ("STARTUPE2", "STARTUPE3") and c["connections"].get("USRCCLKO"):
            out[f"{n}.USRCCLKO"] = (c["connections"]["USRCCLKO"][0], "1", False)
    return out


# ---- reads that answer a clock of this FPGA ------------------------------------------------------------------------------------------------------------------------------
def find_reads(g: Graph, skip: Iterable[str], spec: Spec) -> tuple[list[dict[str, Any]], list[str]]:
    """The inputs that are taken once in every period of an output, with the clocks between: ``({port, clock, late, after: {rise, fall: Counter}, ...}, not judged)``."""
    skip, reads, dark, unseen, end = set(skip), [], [], [], time.monotonic() + SEARCH_SECONDS
    lost: dict[tuple[str, str], list[str]] = {}
    outs = {n: v[0] if v[1] == "1" or not isinstance(v[0], int) and v[0] != "0" else v[0] if isinstance(v[0], int) else v[1] for n, v in _outputs(g).items()}
    outs = {n: v for n, v in outs.items() if isinstance(v, int) and n not in skip}
    sent = {n for n in _clocks_sent(g, spec) if n not in skip}
    buses: dict[str, list[bool]] = {}
    for port, net in sorted(_bits(g, ("input", "inout")).items()):
        if port in skip or port.split("[")[0] in skip:
            continue
        bus = buses.setdefault(port.split("[")[0], [])
        if len(bus) >= 2 and not any(bus) and not spec.read_of(port):              # the first two bits of a bus answer no clock: nor do the rest (a row of switches)
            continue
        bus.append(False)
        said = spec.read_of(port)
        told = said if said and said.get("kind") == KIND else None
        if time.monotonic() > end:
            unseen.append(port)
            continue
        blind: dict[str, str] = {}                                  # sent clock -> why this input's relation to it was not seen
        met: set[str] = set()                                       # sent clocks that ran in simulation while the input was taken, with no fixed relation
        taps = _taps(g, _pin_side(g, net))
        for tap, late, regs, clk in taps:
            if not regs or not isinstance(clk, int):
                continue
            mine = {n: v for n, v in outs.items() if n != port and any(x in g.q and g.clock(g.q[x]) == clk for x in g.cone(v))}
            if told:
                mine = {n: v for n, v in mine.items() if n in (str(told.get("clock_port")), str(told.get("select_port")))} or mine
            else:                                                    # not declared: only an output whose name, note or constraint says that it is a clock or a strobe
                mine = {n: v for n, v in mine.items() if spec.role(n)}
            if not mine:
                continue
            found = None
            for scope in dict.fromkeys(_scope(g, regs[:40] + [g.q[x] for x in g.cone(v) if x in g.q and g.clock(g.q[x]) == clk]) for v in mine.values()):
                here = _regs_in(g, scope, clk)
                near = {n: v for n, v in mine.items() if any(g.q[x] in here for x in g.cone(v) if x in g.q)}
                for deep in (0, 3):                                  # everything in the instance; else only what is near the two pins
                    pool = here
                    if deep:
                        pool = _near(g, pool, [*regs[:40], *(g.q[x] for v in near.values() for x in g.cone(v) if x in g.q)], deep)
                    try:
                        sim = Sim(g, pool, near.values(), [(tap, regs)], g.inputs_of(scope))
                    except (ValueError, KeyError, RecursionError):
                        continue
                    found = _observe(sim, list(near), port, late, [n for n in near if spec.role(n) == "clock"], not told)
                    if not found and not deep:
                        for n in near:
                            if why := _unseen(sim, n, regs):
                                blind.setdefault(n, why)
                            else:
                                met.add(n)
                    if found and deep and not told and max(found["top"].values()) < 0.5:     # simulated only in part, and the two pins keep no fixed distance: chance
                        found = None
                    if found:
                        found |= {"dark": sorted(sim.dark), "clock_net": clk, "partial": bool(deep)}
                        found.setdefault("last", {})
                        break
                if found:
                    break
            if found:
                reads.append(found)
                bus[-1] = True
                break
        else:
            if not said and _pin_side(g, net) not in g.clocks_in and (why := _why_not(g, net, taps, sent - met - {port}, blind)):
                lost.setdefault((port.split("[")[0], why), []).append(port)
            if told:
                dark.append(f"input {port}: declared as a read that answers {told.get('clock_port')}, and in {MOST_CLOCKS} simulated clocks no output was found that makes one clock period for each take of the pin")
    for (base, why), ports in lost.items():
        dark.append(f"input {ports[0] if len(ports) == 1 else base}: not declared, and whether it answers a clock this FPGA sends was not seen: {why}. Say which in spec.yaml, io_interfaces: kind {KIND} with clock_port, launch_edge and data_sheet, or kind asynchronous")
    if unseen:
        dark.append(f"{len(unseen)} input(s) not looked at in {SEARCH_SECONDS:g} s: {', '.join(unseen[:4])}")
    return reads, dark


def _clocks_sent(g: Graph, spec: Spec) -> set[str]:
    """The outputs that look like a clock and are made by registers here, or by a cell that is not looked into. A clock that only runs on (an ODDR with two constants, a clock
    net) is not one of them: Vivado times what answers it."""
    g.clocks_in = {g.clock(f) for f in g.ff}
    out, driven = set(), _outputs(g)
    for name, b in _bits(g, ("output", "inout")).items():
        if spec.role(name) != "clock":
            continue
        n = driven[name][0] if name in driven else b
        n = driven[name][1] if name in driven and not isinstance(n, int) else n
        if not isinstance(n, int):
            continue
        for x in g.cone(n):
            if x in g.q:
                out.add(name)
            elif x in g.box and x not in g.clocks_in:
                c = g.cells[g.box[x][0]]["connections"]
                data = [b for p, v in c.items() if re.match(r"(?:D\d?|D_?IN.*|CE|OCE|TCE|R|S)$", p) for b in v]
                if any(isinstance(b, int) for b in data) or not data and not re.match(r"(?:BUF|MMCM|PLL)", g.kind(g.box[x][0])):
                    out.add(name)
    return out | {n for n in driven if n.endswith(".USRCCLKO")}


def _unseen(sim: Sim, clock: str, regs: list[Ff]) -> str:
    """Why a simulation that found no relation says nothing: '' when the clock ran and the input was taken all the time, or at an even beat of its own."""
    takes, edges, clocks, even = sim.saw
    still = sim.still()
    if edges.get(clock, 0) >= 8 and takes >= 6:
        return "" if even else f"some logic decides when it is taken, and {clock} ran without one period for each take (random inputs can break up a transfer)"
    none = f"{clock} did not move" if edges.get(clock, 0) < 8 else "nothing took the input"
    words = Counter(n.split("[")[0] for n in still).most_common(3)   # a long counter shows as many bits
    return f"{none} in {clocks} simulated clocks" + (f"; {len(still)} register{'s' * (len(still) != 1)} never moved ({', '.join(f'{n}: {k}' for n, k in words)})" if still else "")


def _why_not(g: Graph, net: int, taps: list[Any], sent: set[str], blind: dict[str, str]) -> str:
    """Why 'no relation found' is not an answer for this input, or '' when the netlist or the simulation shows that it is no serial read."""
    if not sent:
        return ""
    for n in sorted(sent):
        if n in blind:
            return blind[n]
    if not any(t[2] for t in taps):
        cells = sorted({g.kind(c) for c, _, _ in g.ends(_pin_side(g, net)) if not g.cells[c]["type"].startswith("$")})
        return f"it goes to {', '.join(cells[:2])}, which this check does not look into" if cells else ""
    return f"no simulation held both it and {', '.join(sorted(sent)[:2])}"


def _near(g: Graph, pool: set[Ff], start: Iterable[Ff], deep: int) -> set[Ff]:
    seen, now = set(start) & pool, set(start) & pool
    for _ in range(deep):
        now = {g.q[n] for f in now for k in ("D", "EN", "SRST") if k in g.ff[f] for n in g.cone(g.ff[f][k]) if n in g.q} & pool - seen
        seen |= now
    return seen


def _observe(sim: Sim, outs: list[str], port: str, late: int, clocks: Iterable[str] = (), loose: bool = False) -> dict[str, Any] | None:
    """Run it, and find the output with one rising and one falling edge between any two takes; else, among the ``clocks``, one with the same number of takes in every period."""
    edges: list[list[list[tuple[int, int]]]] = [[[] for _ in range(LANES)] for _ in outs]         # per output and run: (clock, 1 rise / 0 fall)
    takes: list[list[int]] = [[] for _ in range(LANES)]
    count, last, t0 = [0], None, time.monotonic()
    for t, (w, k) in enumerate(sim.run(MOST_CLOCKS, MOST_SECONDS, lambda: count[0] > ENOUGH * LANES // 4 or count[0] == 0 and time.monotonic() - t0 > MOST_SECONDS / 2)):
        if last is not None:
            for j, (a, b) in enumerate(zip(last, w)):
                for r in _runs(a ^ b):
                    edges[j][r].append((t, b >> r & 1))
        for r in _runs(k[0]):
            takes[r].append(t - late + 1)
            count[0] += 1
        last = w
    gaps = Counter(b - a for x in takes for a, b in zip(x, x[1:]))
    best = _match(outs, edges, takes, port, late, clocks)
    idle = len(gaps) <= 1
    if best is None and loose and gaps and gaps.most_common(1)[0][0] == 1:       # taken again and again while something lasts: the last one stays
        best = _match(outs, edges, [[a for a, b in zip(x, [*x[1:], 0]) if b != a + 1] for x in takes], port, late, clocks)
        idle = True
    sim.saw = (max(map(len, takes)), {n: max(map(len, e)) for n, e in zip(outs, edges)}, t + 1, idle)
    return best


def _match(outs: list[str], edges: list[list[list[tuple[int, int]]]], takes: list[list[int]], port: str, late: int, clocks: Iterable[str]) -> dict[str, Any] | None:
    """The output whose edges keep step with the takes, and the times between them."""
    best = None
    for j, name in enumerate(outs):
        good = pairs = 0
        gaps = sorted(b - a for x in takes for a, b in zip(x, x[1:]))
        if len(gaps) < 6:
            return None
        usual = gaps[len(gaps) // 2]
        after: dict[int, Counter] = {0: Counter(), 1: Counter()}
        before: dict[int, Counter] = {0: Counter(), 1: Counter()}
        worst: dict[int, Counter] = {0: Counter(), 1: Counter()}    # per transfer: the usual time from an edge to a take, and the shortest
        starts: dict[int, Counter] = {0: Counter(), 1: Counter()}   # per transfer: an edge before the first take, before the second, and edges at or after the last
        for r in range(LANES):
            ev, i = edges[j][r], 0
            last_at, prev_at = {0: None, 1: None}, {0: None, 1: None}
            old, seen = None, {0: 0, 1: 0}
            burst: list[int] = []
            spans: dict[int, list[int]] = {0: [], 1: []}
            for e in takes[r]:
                if old is not None and e - old > 1.3 * usual:         # a transfer has ended
                    if len(burst) > 2:
                        for d in (0, 1):
                            at = [x for x, k in ev if k == d and burst[0] - 1.5 * usual < x < burst[-1] + 1.5 * usual]
                            starts[d][(any(x < burst[0] for x in at), any(x < burst[1] for x in at), min(3, sum(x >= burst[-1] for x in at)))] += 1
                    for d, v in spans.items():
                        if len(v) > 2:
                            worst[d][(sorted(v)[len(v) // 2], min(v))] += 1
                    burst, spans = [], {0: [], 1: []}
                while i < len(ev) and ev[i][0] < e:
                    prev_at[ev[i][1]], last_at[ev[i][1]] = last_at[ev[i][1]], ev[i][0]
                    seen[ev[i][1]] += 1
                    i += 1
                if old is not None and e - old <= 1.3 * usual:
                    pairs += 1
                    good += seen == {0: 1, 1: 1}
                for d in (0, 1):
                    if last_at[d] is not None and e - last_at[d] <= 1.6 * usual:      # an older edge belongs to the transfer before
                        after[d][e - last_at[d]] += 1
                        spans[d].append(e - last_at[d])
                        if prev_at[d] is not None and e - prev_at[d] <= 2.6 * usual:
                            before[d][(e - last_at[d], e - prev_at[d])] += 1
                burst.append(e)
                old, seen = e, {0: 0, 1: 0}
        if pairs >= 6 and good >= 0.8 * pairs and (best is None or good / pairs > best["share"]):
            best = {"port": port, "clock": name, "late": late, "after": {"rising": after[1], "falling": after[0]}, "before": {"rising": before[1], "falling": before[0]}, "starts": {"rising": starts[1], "falling": starts[0]},
                    "worst": {"rising": worst[1], "falling": worst[0]}, "many": 0, "share": good / pairs, "usual": usual,
                    "top": {d: max(after[d].values(), default=0) / max(1, sum(after[d].values())) for d in (0, 1)}}
    if best is None:
        for j, name in enumerate(outs):
            if name in clocks and (r := _several(edges[j], takes)) and (best is None or r["share"] > best["share"]):
                best = {"port": port, "clock": name, "late": late, "usual": 0, "top": {0: 1.0, 1: 1.0}, "starts": {}, **r}
    return best


def _several(edges: list[list[tuple[int, int]]], takes: list[list[int]]) -> dict[str, Any] | None:
    """An output with the same number of takes, two or more, in each of its periods (three samples and a vote; a bit on both edges). ``after``: from an edge of a kind to a take;
    ``last``: to the last take before the next edge of that kind; ``both``: from the nearest edge of either kind."""
    per: Counter = Counter()
    after: dict[int, Counter] = {0: Counter(), 1: Counter()}
    last: dict[int, Counter] = {0: Counter(), 1: Counter()}
    both: Counter = Counter()
    for ev, tk in zip(edges, takes):
        for d in (0, 1):
            at = [t for t, k in ev if k == d]
            gaps = sorted(b - a for a, b in zip(at, at[1:]))
            usual = gaps[len(gaps) // 2] if gaps else 0
            i = 0
            for a, b in zip(at, at[1:]):
                while i < len(tk) and tk[i] <= a:
                    i += 1
                j = i
                while j < len(tk) and tk[j] <= b:
                    j += 1
                if j > i and b - a <= 1.3 * usual:
                    if d:
                        per[j - i] += 1
                    for x in tk[i:j]:
                        after[d][x - a] += 1
                    last[d][tk[j - 1] - a] += 1
        i, now = 0, None
        for x in tk:
            while i < len(ev) and ev[i][0] < x:
                now = ev[i][0]
                i += 1
            if now is not None:
                both[x - now] += 1
    if not per:
        return None
    m, n = per.most_common(1)[0]
    share = n / sum(per.values())
    if not 2 <= m <= 8 or n < 6 or share < 0.8:
        return None
    return {"many": m, "share": share, "after": {"rising": after[1], "falling": after[0], "both": both}, "before": {}, "worst": {}, "last": {"rising": last[1], "falling": last[0]}}


def _common(c: Counter) -> list[int]:
    """The values that are not strays (a transfer cut short by a random input)."""
    n = sum(c.values())
    return sorted(k for k, v in c.items() if v * 20 >= n)


def judge_read(r: dict[str, Any], spec: Spec, period: float | None, delays: dict[str, float] | None = None) -> dict[str, Any]:
    """One read -> ``{verdict: pass | fail | not judged, message, code}``. ``delays``: the routed delays ``{out, in}`` of the two pins, in ns."""
    said, port, clock = spec.read_of(r["port"]), r["port"], r["clock"]
    if period is None and said and said.get("sample_period_ns"):
        period = float(said["sample_period_ns"])
    t = lambda n: f"{n * period:g} ns" if period else f"{n} clocks"  # noqa: E731
    seen = " and ".join(f"{'/'.join(t(n) for n in _common(r['after'][e])[:3])} after its {e} edge" for e in ("rising", "falling") if _common(r["after"][e]))
    what = f"input {port} answers the clock this FPGA sends on {clock}: it is sampled {seen}" + (f" ({r['late']} clocks before the register that takes it, by its synchroniser)" if r["late"] > 1 else "")
    ds = (said or {}).get("data_sheet") or {}
    if said and said.get("kind") not in (KIND, "asynchronous"):
        return {"verdict": "elsewhere", "message": f"input {port}: declared as {said.get('kind')}, so Vivado times it (flow/io_check.py)"}
    edge = str((said or {}).get("launch_edge") or "").lower()
    miss = []
    if edge not in ("rising", "falling", *(["both"] if r.get("many") else [])):
        miss.append(f"launch_edge (the edge of {clock} on which the device sends a bit)")
    if not isinstance(ds.get("tco_max_ns"), (int, float)):
        miss.append("data_sheet: tco_max_ns (the device's longest delay from that edge to its data)")
    if miss:
        return {"verdict": "not judged", "message": f"{what}. Whether the bit has arrived by then needs {' and '.join(miss)}: put it in spec.yaml, io_interfaces: "
                f"{{name, kind: {KIND}, ports: [{port}], clock_port: {clock}, launch_edge, data_sheet}}"}
    if str(said.get("clock_port")) not in (clock, clock.split("[")[0], "None"):
        return {"verdict": "not judged", "message": f"{what}, and the declaration names {said.get('clock_port')} as its clock"}
    if r.get("dark"):
        return {"verdict": "not judged", "message": f"{what}, but the logic that steers it holds {', '.join(r['dark'][:3])}, which this check does not simulate"}
    if r.get("many"):
        return _judge_several(r, what, edge, ds, period, t, delays)
    first_by = str(said.get("first_bit") or "").lower()
    st = r["starts"][edge]
    late1 = sum(n for (one, _, tail), n in st.items() if not one and tail > 0)       # nothing sent by a clock edge before the first take, and a bit sent that is never taken
    late2 = sum(n for (_, two, tail), n in st.items() if not two and tail > 1)       # the same one bit further on: the first two takes are the bit the select sent
    if late2 * 2 > sum(st.values()) or first_by == "clock" and late1 * 2 > sum(st.values()):
        return {"verdict": "fail", "code": "PIN-READ-FIRST", "message": f"{what}. That is one bit behind: the design takes " + ("a bit before the first" if first_by == "clock" else "the first bit twice, "
                f"before the first") + f" {edge} edge has sent the next, and never takes the last one. Take the pin " + ("on the other edge" if r["late"] < 2 or first_by == "clock" else "later, by the clocks its synchroniser uses")}
    if first_by not in ("clock", "select") and late1 * 2 > sum(st.values()):
        return {"verdict": "not judged", "message": f"{what}. The first bit is taken before the first {edge} edge has sent one: right only if the select sends it. Say so in spec.yaml "
                "(io_interfaces, first_bit: select or clock)"}
    if period is None:
        return {"verdict": "not judged", "message": f"{what}, and the period of the clock that samples it is not in the constraints as a clock on a pin (give sample_period_ns)"}
    trace = float(ds.get("trace_ns") or 0)
    need = float(ds["tco_max_ns"]) + trace + sum((delays or {}).values())
    keep = float(ds.get("tco_min_ns") or 0) + trace
    parts = f"clock-to-output {ds['tco_max_ns']:g} ns" + (f", traces {trace:g} ns" if trace else "") + (f", the FPGA's own pins {delays['out']:.1f} ns out and {delays['in']:.1f} ns in" if delays else "")
    n = sum(r["before"][edge].values())
    rows = [k for k, v in r["before"][edge].items() if v * 20 >= n] or [(x, x) for x in _common(r["after"][edge])]
    ok, bad = [], []
    for a, b in rows:
        (ok if a * period >= need or a * period < keep and b * period >= need else bad).append(a)
    lo = {k: v for k, v in r["worst"].get(edge, {}).items() if keep <= k[1] * period < need or 0 < k[1] * period < need and not ds.get("tco_min_ns")}
    if bad and ok or lo:
        inside = sum(v for (mid, _), v in lo.items() if mid * period >= need)
        if inside * 5 >= sum(r["worst"][edge].values()):               # early inside a transfer whose other bits are in time: no setting explains that
            k = min(k[1] for k in lo if k[0] * period >= need)
            return {"verdict": "fail", "code": "PIN-READ-EARLY", "message": f"{what}. The device sends the bit on the {edge} edge and it needs {need:.4g} ns to arrive ({parts}), but one bit of a "
                    f"transfer (often the last) is sampled only {t(k)} after that edge"}
    if bad and ok:
        return {"verdict": "not judged", "message": f"{what}. In some of the simulated transfers that is too early ({parts}: {need:g} ns) and in others not: the clock's rate depends on a setting"}
    if bad:
        return {"verdict": "fail", "code": "PIN-READ-EARLY", "message": f"{what}. The device sends the bit on the {edge} edge and it needs {need:.4g} ns to arrive ({parts}), but it is sampled "
                f"{t(min(bad))} after that edge. Slow the clock, or take the pin later"}
    slack = min(a if a * period >= need else b for a, b in rows) * period - need
    return {"verdict": "pass", "message": f"{what}; it needs {need:.4g} ns ({parts}): {slack:.4g} ns to spare", "slack_ns": round(slack, 3)}


def _judge_several(r: dict[str, Any], what: str, edge: str, ds: dict[str, Any], period: float | None, t: Any, delays: dict[str, float] | None) -> dict[str, Any]:
    """A pin that is taken two or more times in every period of its clock."""
    what += f", {r['many']} times in each period"
    if period is None:
        return {"verdict": "not judged", "message": f"{what}, and the period of the clock that samples it is not in the constraints as a clock on a pin (give sample_period_ns)"}
    trace = float(ds.get("trace_ns") or 0)
    need = float(ds["tco_max_ns"]) + trace + sum((delays or {}).values())
    every = _common(r["after"][edge])
    last = _common(r["last"][edge]) if edge != "both" else every
    if not every or not last:
        return {"verdict": "not judged", "message": f"{what}: the times could not be read"}
    if max(last) * period < need or edge == "both" and min(every) * period < need:
        return {"verdict": "fail", "code": "PIN-READ-EARLY", "message": f"{what}. The device sends the bit on {'each' if edge == 'both' else 'the ' + edge} edge and it needs {need:.4g} ns to arrive, but "
                + (f"it is sampled {t(min(every))} after that edge" if edge == "both" else f"even the last of these samples is only {t(max(last))} after that edge") + ". Slow the clock, or take the pin later"}
    if min(every) * period >= need:
        return {"verdict": "pass", "message": f"{what}; it needs {need:.4g} ns: {min(every) * period - need:.4g} ns to spare", "slack_ns": round(min(every) * period - need, 3)}
    return {"verdict": "not judged", "message": f"{what}. The bit needs {need:.4g} ns and the first of these samples is {t(min(every))} after the edge: right only if the design does not use that one. "
            "If the device sends a bit on both edges, say launch_edge: both"}


# ---- pins that must not glitch or fight -------------------------------------------------------------------------------------------------------------------------------------
def _moves(g: Graph, nets: list[Any], scope: str, most: int = 6000) -> tuple[set[tuple[int, int]], list[str]] | None:
    """The changes from one clock to the next that the nets make together in simulation, as (before, after) numbers, and what keeps the simulation from being the whole
    truth: cells it does not know, registers behind the nets that never moved (a counter too long for it)."""
    qs = [g.q[n] for n in nets if n in g.q]
    clks = {g.clock(f) for f in qs}
    if len(qs) != len(nets) or len(clks) != 1:
        return None
    seen: set[tuple[int, int]] = set()
    dark: set[str] = set()
    for deep in (0, 2):
        pool = _regs_in(g, scope, next(iter(clks)))
        if deep:
            pool = _near(g, pool, qs, deep)
        try:
            sim = Sim(g, pool | set(qs), nets, (), g.inputs_of(scope))
        except (ValueError, KeyError, RecursionError):
            continue
        last = None
        for w, _ in sim.run(MOST_CLOCKS if len(seen) < 2 else most, MOST_SECONDS / 2):
            if last is not None:
                ch = [a ^ b for a, b in zip(last, w)]
                two = one = 0
                for c in ch:
                    two |= one & c
                    one |= c
                for r in _runs(two if len(seen) > 8 else one):
                    seen.add((sum((a >> r & 1) << i for i, a in enumerate(last)), sum((b >> r & 1) << i for i, b in enumerate(w))))
            last = w
        dark |= sim.dark
        if still := sim.still():
            dark.add(f"{still[0]}, which never moved in {MOST_CLOCKS} clocks," if len(still) == 1 else f"{len(still)} registers that never moved in the simulated clocks ({', '.join(still[:3])})")
        if deep:
            dark.add("the logic further away")
        if seen:
            break
    return seen, sorted(dark)


def _hazard(val: list[int], a: int, b: int) -> bool:
    """Some order in which the changing inputs of a function arrive gives an extra pulse."""
    ch = a ^ b
    subs, s = [], ch
    while s:
        subs.append(s)
        s = (s - 1) & ch
    if val[a] == val[b]:
        return any(val[a ^ s] != val[a] for s in subs)
    done = [s for s in subs if s != ch and val[a ^ s] == val[b]]
    back = [s for s in subs if s != ch and val[a ^ s] == val[a]]
    return any(x & y == x for x in done for y in back if x != y)


def judge_pins(g: Graph, spec: Spec, slow: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"findings": [], "notes": [], "not_judged": [], "judged": []}
    slow = set(slow)
    clock_nets = {g.clock(f) for f in g.ff}
    for name, (value, enable, low) in sorted(_outputs(g).items()):
        if name in slow:
            continue
        text = spec.text(name)
        text = NOT_PUSH.sub("", text)
        two_way = enable != "1"
        key = spec.key(name, "open_drain")                          # the port's own yes or no goes before its words
        says, push = bool(OPEN_TEXT.search(text)), bool(PUSH_TEXT.search(text))
        said_open = key if isinstance(key, bool) else says and not push
        maybe = not said_open and not isinstance(key, bool) and (push and bool(OPEN_WORDS.search(text)) or not push and bool(OPEN_NAME.search(name.split("[")[0])) and two_way)
        if said_open or maybe:
            r = _high(g, value, enable, low)
            if r == "no":
                out["judged"].append(f"{name} (released, never driven high)")
            elif r == "yes" and said_open:
                out["findings"].append({"code": "PIN-DRIVEN-HIGH", "where": name, "count": 1, "message": f"pin {name} is an open-drain line by the specification, and the design drives it high"
                                        + (" (its output is always on)" if not two_way else "") + ": two drivers can fight on it. Drive only a constant 0 and put the value on the output enable, so that a "
                                        "one is a released line"})
                continue
            elif r == "yes":
                out["not_judged"].append(f"pin {name} " + ("is described with both open drain and push-pull" if push else "has the name of an I2C line") + " and is driven high: wrong if the line is open drain. Say in spec.yaml which it is (open_drain: true or false on the port)")
            else:
                out["not_judged"].append(f"pin {name}: open drain, and whether its driver is ever on with a one was not seen")
        role = spec.role(name)
        if not role:
            continue
        net = enable if two_way and not isinstance(value, int) else value
        leaves = sorted(g.cone(net))
        kind = "clock" if role == "clock" else "select or strobe"
        if len(leaves) <= 1:
            if leaves and leaves[0] in g.box:
                out["judged"].append(f"{name} (from {g.kind(g.box[leaves[0]][0])})")
            elif leaves:
                out["judged"].append(f"{name} (one register or pin)")
            continue
        names = ", ".join(sorted(g.name(n) for n in leaves)[:4])
        fix = "Give it a register of its own"
        if set(leaves) & clock_nets:
            gate = [g.q[n] for n in leaves if n in g.q]
            clk = next(iter(set(leaves) & clock_nets))
            if all(_falls(g, f) for f in gate) and gate:
                out["not_judged"].append(f"{kind} pin {name}: logic of the clock {g.name(clk)} and a register on its other edge ({names})")
            else:
                out["findings"].append({"code": "PIN-GLITCH", "where": name, "count": 1, "message": f"{kind} pin {name} is the clock {g.name(clk)} gated in logic ({names}): it can give a short false pulse. "
                                        "Send the clock through an ODDR, or make it in a register"})
            continue
        tab = g.truth(net)
        if tab is None:
            out["not_judged"].append(f"{kind} pin {name} leaves from logic of {len(leaves)} signals ({names}), more than this check follows. {fix}")
            continue
        need = [n for j, n in enumerate(tab[0]) if any(tab[1][k] != tab[1][k ^ 1 << j] for k in range(len(tab[1])))]
        busy = [n for n in need if not RESET_NAME.search(g.name(n))]           # a reset that holds the pin off changes once, with the pin at rest
        if len(busy) <= 1 and need:
            out["judged"].append(f"{name} (one register" + (", held off by the reset)" if len(busy) < len(need) else ")"))
            continue
        scope = _scope(g, [g.q[n] for n in tab[0] if n in g.q])
        mv = _moves(g, tab[0], scope)
        if mv is None:
            out["not_judged"].append(f"{kind} pin {name} leaves from logic of signals that are not registers of one clock ({names}). {fix}")
            continue
        seen, dark = mv
        hit = next(((a, b) for a, b in sorted(seen) if _hazard(tab[1], a, b)), None)
        if hit and scope:                                    # the block's own inputs moved as they liked: its parents may never move them so
            seen, dark = _moves(g, tab[0], "") or (set(), ["the whole design"])
            hit = next(((a, b) for a, b in sorted(seen) if _hazard(tab[1], a, b)), None)
        if hit:
            both = [g.name(n) for j, n in enumerate(tab[0]) if (hit[0] ^ hit[1]) >> j & 1]
            out["findings"].append({"code": "PIN-GLITCH", "where": name, "count": 1, "message": f"{kind} pin {name} leaves from logic, and {' and '.join(both[:4])} change on the same clock edge: the one that "
                                    f"arrives first can give a short false pulse. {fix}"})
        elif not seen or dark:
            out["not_judged"].append(f"{kind} pin {name} leaves from logic of {names}, and " + (f"not simulated in full: {'; '.join(dark[:2])}" if dark else "no change was seen in simulation") + f". {fix}")
        else:
            out["notes"].append({"code": "PIN-LOGIC", "where": name, "message": f"{kind} pin {name} leaves from logic of {names}; no two of them changed together in a way that gives a pulse"})
            out["judged"].append(f"{name} (logic, no pulse in simulation)")
    return out


def _falls(g: Graph, f: Ff) -> bool:
    return str(g.cells[f[0]]["parameters"].get("CLK_POLARITY", "1"))[-1] == "0"


def _high(g: Graph, value: Any, enable: Any, low: bool) -> str:
    """Is the driver ever on with a one: 'no', 'yes' (seen in simulation, or always), '?'."""
    off = "1" if low else "0"
    if value == "0" or enable == off:
        return "no"
    if not isinstance(value, int) and not isinstance(enable, int):
        return "yes"
    leaves = sorted(g.cone(value) | g.cone(enable))
    if len(leaves) <= 10:
        try:
            can = False
            for k in range(1 << len(leaves)):
                env = {n: k >> j & 1 for j, n in enumerate(leaves)}
                can |= bool(g.value(value, dict(env)) and g.value(enable, dict(env)) != int(low))
            if not can:
                return "no"
            if len(leaves) == 1:
                return "yes"
        except (KeyError, RecursionError):
            pass
    qs = [g.q[n] for n in leaves if n in g.q]
    clks = {g.clock(f) for f in qs}
    if len(clks) != 1:
        return "?"
    ways = list(dict.fromkeys([(_scope(g, qs), 0), ("", 0), ("", 2)]))         # a one that only the block's own inputs, moving as they like, bring about is no finding
    for scope, deep in ways:
        pool = _regs_in(g, scope, next(iter(clks)))
        if deep:
            pool = _near(g, pool, qs, deep)
        try:
            sim = Sim(g, pool | set(qs), [value, enable], (), g.inputs_of(scope))
        except (ValueError, KeyError, RecursionError):
            continue
        for (v, e), _ in sim.run(MOST_CLOCKS, MOST_SECONDS / 2):
            if v & (~e if low else e) & ((1 << LANES) - 1):
                if not (scope or deep or sim.dark):
                    return "yes"
                break
    return "?"


# ---- a design ------------------------------------------------------------------------------------------------------------------------------------------------------------
def _periods(xdc: str) -> dict[str, float]:
    """port -> period of the clock the constraints put on it."""
    out = {}
    for ln in xdc.splitlines():
        m = re.match(r"\s*create_clock\b(.*)", ln.split("#", 1)[0])
        p, w = (re.search(r"-period\s+([\d.]+)", m.group(1)), re.search(r"get_ports\s+(?:\{\s*)*([\w\[\]]+)", m.group(1))) if m else (None, None)
        if p and w:
            out[w.group(1).rstrip("]") + ("]" if "[" in w.group(1) else "")] = float(p.group(1))
    return out


def evaluate(design: Path, root: Path = ROOT) -> dict[str, Any]:
    """``{gates, checks: {gate: {verdict, findings, not_judged, judged, notes}}, reads}``: ``reads`` is what the gate after routing needs (:func:`judge_routed`)."""
    from flow import checks as C
    from flow import known_constraints as KC
    from flow.checks import elab
    import yaml
    design = Path(design).resolve()
    ctx = C.Ctx(design, "rtl", "base", root)
    why, g, reads = "", None, []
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
            el = elab.run_sv(sv + C._soc_stub(design, work), hdr, C.build_top(design), defines, work, cwd=root, ip_names=C._ip_names(ctx), flat=True, memories=False, generics=generics)
            if el.ok and el.top in el.flat:
                g = Graph(el.flat, el.top)
                g.own = _own_names(g, el.modules, el.top)
                g.inputs_of = lambda scope: _inputs_of(g, el.modules, el.top, scope)
            else:
                why = "the design could not be elaborated: " + "; ".join(el.errors[:2])[:300]
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if g:
        kc = KC.Ctx(design, root)
        xdc = "\n".join(t for _, t in KC.constraint_text(design, kc.cfg, root))
        spec, periods = Spec(design, xdc), _periods(xdc)
        slow = {n for n in _bits(g, ("input", "output", "inout")) if kc.board_slow(n)}
        found, dark = find_reads(g, slow | set(periods), spec)
        nets = {b: n for n, b in _bits(g, ("input",)).items()}
        rd: dict[str, Any] = {"findings": [], "notes": [], "not_judged": dark, "judged": []}
        for r in found:
            period = periods.get(nets.get(r.pop("clock_net"), ""))
            v = judge_read(r, spec, period)
            reads.append({**{k: r[k] for k in ("port", "clock", "late", "dark", "partial", "many")}, "period_ns": period, "verdict": v["verdict"],
                          **{k: {e: sorted([*(x if isinstance(x, tuple) else (x,)), n] for x, n in r[k][e].items()) for e in r[k]} for k in ("after", "before", "worst", "last")},
                          "starts": {e: [[*x, n] for x, n in r["starts"][e].items()] for e in r["starts"]}})
            if v["verdict"] == "fail":
                rd["findings"].append({"code": v["code"], "where": r["port"], "count": 1, "message": v["message"]})
            elif v["verdict"] == "not judged":
                rd["not_judged"].append(v["message"])
            else:
                rd["notes"].append({"code": "PIN-READ", "where": r["port"], "message": v["message"] + ("" if v["verdict"] == "elsewhere" else "; the FPGA's own pin delays are known after routing")})
        res = {READS: _group(rd), PINS: judge_pins(g, spec, slow)}
    else:
        res = {k: {"findings": [], "notes": [], "not_judged": [why], "judged": []} for k in GATES}
    gates = {}
    for k, r in res.items():
        r["verdict"] = "fail" if r["findings"] else "not judged" if r["not_judged"] else "pass" if r["judged"] else "nothing to judge"
        if k == READS and r["verdict"] == "nothing to judge" and reads:
            r["verdict"] = "after routing"
        if r["verdict"] in ("pass", "fail"):
            gates[k] = r["verdict"] == "pass"
    return {"gates": gates, "checks": res, "reads": reads}


def _group(r: dict[str, Any]) -> dict[str, Any]:
    """One line for the bits of one bus that are in the same case."""
    seen: dict[str, int] = {}
    for m in r["not_judged"]:
        k = re.sub(r"\[\d+\]", "[*]", m)
        seen[k] = seen.get(k, 0) + 1
    first = {re.sub(r"\[\d+\]", "[*]", m): m for m in reversed(r["not_judged"])}
    r["not_judged"] = [k if n > 1 else first[k] for k, n in seen.items()]
    return r


def parse_delays(text: str) -> dict[str, dict[str, float]]:
    """pin_delays_route.tsv (flow/pin_delays.tcl) -> {port: {out, in}}: from the clock edge at the clock's source to the pin, and from the pin to the register less its clock's delay."""
    out: dict[str, dict[str, float]] = {}
    lines = text.splitlines()
    if not lines or lines[-1] != "END":
        raise ValueError("pin_delays_route.tsv is cut off")
    for ln in lines:
        f = ln.split("\t")
        if f[0] == "PIN" and len(f) >= 5:
            try:
                out.setdefault(f[1], {})[f[2]] = float(f[3]) - float(f[4])
            except ValueError:
                continue
    return out


def judge_routed(record: dict[str, Any], delays: dict[str, dict[str, float]] | None, design: Path, why: str = "") -> dict[str, Any]:
    """The verdict after routing: ``record`` is pin_checks.json, ``delays`` :func:`parse_delays`. ``{verdict, findings, not_judged, judged}``."""
    spec = Spec(design, "")
    out: dict[str, Any] = {"findings": [], "not_judged": [], "judged": []}
    for r in record.get("reads") or []:
        if r["verdict"] == "elsewhere":
            continue
        tup = lambda rows: Counter({tuple(x[:-1]) if len(x) > 2 else x[0]: x[-1] for x in rows})  # noqa: E731
        live = {**r, "after": {e: tup(v) for e, v in r["after"].items()}, **{k: {e: tup(v) for e, v in r[k].items()} for k in ("before", "worst", "last")},
                "starts": {e: tup(v) for e, v in r["starts"].items()}}
        o, i = (delays or {}).get(r["clock"], {}).get("out"), (delays or {}).get(r["port"], {}).get("in")
        v = judge_read(live, spec, r["period_ns"], {"out": o, "in": i} if o is not None and i is not None else None)
        if v["verdict"] == "pass" and (o is None or i is None):
            v = {"verdict": "not judged", "message": f"input {r['port']}: in time by the data sheet alone, and {why or 'the delay of ' + (r['clock'] if o is None else r['port']) + ' inside the FPGA was not found'}"}
        if v["verdict"] == "fail":
            out["findings"].append({"code": v["code"], "where": r["port"], "count": 1, "message": v["message"]})
        else:
            out["judged" if v["verdict"] == "pass" else "not_judged"].append(v["message"])
    _group(out)
    out["verdict"] = "fail" if out["findings"] else "not judged" if out["not_judged"] else "pass" if out["judged"] else "nothing to judge"
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Reads that answer a clock this FPGA sends, and pins that must not glitch or fight, on a design's elaborated RTL")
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
        r = {"gates": {}, "checks": {k: {"verdict": "not judged", "findings": [], "notes": [], "not_judged": [why], "judged": []} for k in GATES}, "reads": []}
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
