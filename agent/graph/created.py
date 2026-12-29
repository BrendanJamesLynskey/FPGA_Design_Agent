"""Brief 467: a name that a requirement says it creates must do something (docs/independent_check.md).

The omission check (:mod:`agent.graph.omission`) asks whether the name exists. This file asks what drives it, from the compiler's own output: a name whose every
driver is a constant stands for nothing, so it does not count. It accuses only where the requirement's words describe something that changes and nothing in them
asks for a constant (a version register, an output held low); otherwise the name is recorded as **not checked**. What cannot be read is never a fault.

A design with a program keeps much of its state there: a signal's name is then also looked for in the program and in the supplied block, and nobody is asked to
add a wire for it."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from flow import requirement_words as rw
from flow import sources

DRIVEN, CONSTANT, UNREAD, MISSING = "driven", "constant", "unread", "missing"

_REF = re.compile(r"\b[LvoRS]_?0x[0-9a-f]+(?:_\d+)?\b")
_LIT = re.compile(r"^C4<([01xz]+)>$")
_ITEM = re.compile(r'^(v0x[0-9a-f]+(?:_\d+)?) \.(net|var|array)([\w/]*) \*?"([^"]+)"(.*)$')
_SOURCE = re.compile(r"^([Lo]_?0x[0-9a-f]+(?:_\d+)?) \.(\S+)(.*)$")
_STORE = re.compile(r"^\s+%(?:store|assign|force|cassign|deassign|release|ix/getv|callf?|vpi_\w+)\S*\s")
_PLAIN = re.compile(r"^\s+%(?:store|assign)/(?:vec4|real)\s+(v0x[0-9a-f]+(?:_\d+)?)\s*,")
#: what carries its inputs through without a state or a function of its own: constant when all of them are
_PASSES = ("functor", "part", "concat", "repeat", "reduce", "arith", "cmp", "extend", "shift", "delay", "cast")


class Drivers:
    """What drives each named signal of an elaborated design (the text of ``iverilog -t vvp``)."""

    def __init__(self, vvp: str, inputs: set[str] = frozenset()):
        self.items: dict[str, list[tuple[str, str, str]]] = {}           # lower-case name -> [(label, net|var|array, rest)]
        self.by_label: dict[str, tuple[str, str]] = {}
        self.sources: dict[str, tuple[str, str]] = {}
        self.stores: dict[str, list[str | None]] = {}                    # variable -> the constant each statement stores, None for anything else
        self.inputs: set[str] = set()                                    # labels of the top module's own inputs
        self.initial: set[str] = set()                                   # variables that a thread which runs once (an initial value, an initial block) stores to
        top, thread = False, set()
        lines = vvp.splitlines()
        for i, line in enumerate(lines):
            if m := re.match(r'S_\w+ \.scope (\w+), "[^"]*" "[^"]*"[^;]*?(, S_\w+)?;', line):
                top = m[1] == "module" and not m[2]
            elif m := _ITEM.match(line):
                self.items.setdefault(m[4].lower(), []).append((m[1], m[2], m[5]))
                self.by_label[m[1]] = (m[2], m[5])
                if top and m[4].lower() in inputs:
                    self.inputs |= {m[1], *_REF.findall(m[5])}
            elif m := _SOURCE.match(line):
                self.sources[m[1]] = (m[2], m[3])
            elif re.match(r"\s+%end;", line):
                self.initial |= thread
            elif " .thread " in line or line.startswith("    .thread") or re.match(r"\s*\.scope\b|T_\w+ ;$", line):
                thread = set()
            elif _STORE.match(line):
                plain = _PLAIN.match(line)
                for ref in _REF.findall(line):
                    thread.add(ref)
                    self.stores.setdefault(ref, []).append(self._pushed(lines, i) if plain and plain[1] == ref else None)
        self._seen: dict[str, tuple[str, str]] = {}

    @staticmethod
    def _pushed(lines: list[str], i: int) -> str | None:
        """The constant that the statement at line ``i`` stores, or None when it is worked out."""
        said = []
        for line in reversed(lines[:i]):
            if m := re.match(r"\s+%(pushi|concati)/(?:vec4|real)\s+(.*?);", line):
                said.append(m[2])
                if m[1] == "pushi":
                    return "|".join(reversed(said))
            else:
                return None
        return None

    def _state(self, ref: str, depth: int = 0) -> tuple[str, str]:
        """``(state, value)`` of one label; the value only where it is known."""
        if ref in self.inputs:
            return DRIVEN, ""
        if ref in self._seen:
            return self._seen[ref]
        self._seen[ref] = (DRIVEN, "")                                   # a loop holds a state: never a constant
        self._seen[ref] = got = self._work_out(ref, depth)
        return got

    def _work_out(self, ref: str, depth: int) -> tuple[str, str]:
        if depth > 400:
            return UNREAD, ""
        if ref in self.by_label:
            kind, rest = self.by_label[ref]
            if kind == "array":
                return (DRIVEN if self.stores.get(ref) else UNREAD), ""
            if kind == "var":
                stored = self.stores.get(ref)
                if not stored:
                    return UNREAD, ""                                    # also a variable that only a block the compiler does not have drives
                if None in stored or len(set(stored)) > 1:
                    return DRIVEN, ""
                return (CONSTANT if ref in self.initial else UNREAD), ""         # without a first value a flag that is only ever set does change
            refs = _REF.findall(rest)
            return self._state(refs[0], depth + 1) if refs else (UNREAD, "")
        if ref not in self.sources:
            return UNREAD, ""
        op, rest = self.sources[ref]
        if ref.startswith("o"):
            return UNREAD, ""                                            # nothing the compiler sees drives it: perhaps a vendor's block, which it left out
        if op.split("/")[0] not in _PASSES:
            return DRIVEN, ""
        rest = re.sub(r"\[[^\]]*\]", " ", rest)
        args = [a.strip() for a in rest.rstrip("; ").split(",")]
        gate = args[0].split()[0] if op == "functor" and args[0] else ""
        if gate == "BUFT" and (m := _LIT.match(args[1])):
            return CONSTANT, m[1]
        found = [self._state(r, depth + 1) for r in _REF.findall(rest)]
        if gate == "AND" and any(s == CONSTANT and v and not v.strip("0") for s, v in found):
            return CONSTANT, "0"
        if gate == "OR" and any(s == CONSTANT and v and not v.strip("1") for s, v in found):
            return CONSTANT, "1"
        if any(s == DRIVEN for s, _ in found):
            return DRIVEN, ""
        if not found or any(s == UNREAD for s, _ in found):
            return UNREAD, ""
        return CONSTANT, found[0][1] if gate == "BUFZ" else ""

    def of(self, name: str) -> str:
        """Over every signal of that name in the hierarchy: driven if one is, constant only if all are. ``missing``: there is no signal of that name."""
        states = {self._state(label)[0] for label, _, _ in self.items.get(name.lower(), [])}
        return DRIVEN if DRIVEN in states else UNREAD if UNREAD in states else CONSTANT if states else MISSING


# ---- the requirement's words -----------------------------------------------------------------------------------------------------------

_ASKS_CONSTANT = re.compile(
    r"\b(?:version|revision|identif\w+|id|constants?|fixed|hard-?wired|tied|unused|reserved|spare|disabled|not used|always|never|stays?|stay|remains?|held|holds?|kept"
    r"|permanently|defaults?|parameters?|enabled|(?:be|set to|driven to|tied to|driven|equals?) (?:0|1|zero|one|low|high|off|on)|(?:is|are|reads?|outputs?|drives?) (?:as )?(?:0|1|zero|one|low|high|off|on|\d+'[bhd]\w+|0x[0-9a-f]+))\b", re.I)
_CHANGES = re.compile(
    r"\b(?:counts?|counted|increments?|decrements?|toggles?|changes?|pulses?|blinks?|rises?|falls?|follows?|shifts?|moves?|counter|ticks?|steps?|wraps?|every|each|when|while"
    r"|after|until|whenever|during|updates?|loads?|clears?|sets?|sends?|receives?|starts?|stops?|debounced?|synchroni[sz]e[sd]?)\b", re.I)


def wants(text: str) -> str:
    """``change``: the words describe something that changes and nothing asks for a constant. ``constant``: they ask for one and describe no change. "" else."""
    c, m = bool(_ASKS_CONSTANT.search(text)), bool(_CHANGES.search(text))
    return "change" if m and not c else "constant" if c and not m else ""


# ---- the program and the supplied block ------------------------------------------------------------------------------------------------

def _software(design: Path) -> bool:
    from flow.softcpu.agent import is_soc
    try:
        return (Path(design) / "fw").is_dir() or is_soc(Path(design))
    except Exception:                                         # noqa: BLE001 (a build.yaml that cannot be read is the build's own fault to name)
        return False


def _uses(files: list[Path], name: str) -> int:
    n = 0
    for p in files:
        text = p.read_text(errors="replace")
        text = re.sub(r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\\n])*\"", " ", text, flags=re.S)
        n += len(re.findall(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I))
    return n


def elsewhere(design: Path, name: str) -> str:
    """Where a name lives that the design's own RTL does not hold: "the program", "the supplied block" or "". One mention is a declaration that nothing uses."""
    def files(folder: Path, *suffixes: str) -> list[Path]:
        return sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix in suffixes) if folder.is_dir() else []
    if _uses(files(Path(design) / "fw", ".c", ".h", ".s", ".S"), name) > 1:
        return "the program"
    if _uses(files(Path(design) / "build" / "soc", ".sv", ".v", ".svh", ".h"), name) > 1:
        return "the supplied block"
    return ""


def judge(design: Path, vvp: str, inputs: set[str], known: set[str], wanted: list[tuple[str, str, str]], texts: dict[str, str]) -> list[dict[str, Any]]:
    """One row for each created name: ``{requirement, kind, name, state, counts, accuse, why}``. ``known``: every name of the elaborated design, modules and
    parameters too. ``accuse`` only for what is certain."""
    drivers, soft, rows = Drivers(vvp, inputs), _software(design), []
    rtl = "\n".join(sources.strip_comments(p.read_text(errors="replace"), "sv") for p in sources.design_rtl(design))
    for rid, kind, name in wanted:
        state = drivers.of(name)
        row = {"requirement": rid, "kind": kind, "name": name, "state": state, "counts": True, "accuse": False, "why": ""}
        rows.append(row)
        if state == DRIVEN or (state == MISSING and name.lower() in known):              # a module, an instance, a parameter: it is there, and has no driver
            continue
        if kind == "signal" and state != UNREAD and (where := elsewhere(design, name)):
            row.update(state="elsewhere", why=f"it is in {where}")
            continue
        row["counts"] = False
        if state == UNREAD:
            row["why"] = "not checked: what drives it could not be read"
        elif state == MISSING:
            if len(re.findall(rf"(?<!\w){re.escape(name)}(?!\w)", rtl, re.I)) > 1:
                row["why"] = "not checked: the RTL uses the name, and the compiler left it out (it may belong to a vendor's block)"
            elif soft and kind == "signal":
                row["why"] = "not checked: neither the RTL, the program nor the supplied block has the name; a wire is not wanted for it"
            else:
                row.update(accuse=True, why=f"the elaborated design does not have the {kind}")
        else:
            asks = wants(re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", " ", texts.get(rid, ""), flags=re.I))          # a name such as `spare` asks for nothing
            if asks == "constant":
                row.update(counts=True, why="a constant, which the requirement asks for")
            elif soft and kind == "signal":
                row["why"] = "not checked: only a constant drives it; the function may be in the program, which has no such name"
            elif asks == "change":
                row.update(accuse=True, why="only a constant drives it, and the requirement describes something that changes")
            else:
                row["why"] = "not checked: only a constant drives it, and the requirement does not say whether it should change"
    return rows


def record(run_dir: Path, design: Path, rows: list[dict[str, Any]]) -> list[str]:
    """Keep the judged names beside the design, with the hash of the RTL they were read from. Returns the names that do not count."""
    from agent.graph import fault_step
    (Path(run_dir) / rw.NAMES).write_text(json.dumps({"rtl_sha": fault_step.rtl_sha(design), "names": rows}, indent=1) + "\n")
    return list(dict.fromkeys(r["name"] for r in rows if not r["counts"]))
