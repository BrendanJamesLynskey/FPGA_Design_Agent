"""Brief 396: what a must-have statement names exists, in the specification and in the elaborated design, before a test counts for it.

Names come from two places, both read by code: the statement's own words (a register-map row, a board signal such as ``LED[3]``) and the
optional ``creates`` list of a spec requirement (``[{port: X}, {register: Y}, {signal: Z}]``). The design is elaborated by Icarus
(``-i``: a vendor primitive it does not have is left out), so the ports and signals are the compiler's, not a pattern's. **Unread means no
accusation:** a design that does not elaborate, a VHDL design, a register decoded with no name anywhere, a statement that names nothing are
recorded as not checked. docs/independent_check.md."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any, Callable

from agent.graph import created
from agent.graph.interview import _offset_int
from flow import customer_ledger, gate_scope, sources, spec_read

#: ``run(argv) -> (returncode, text)``
Run = Callable[[list[str]], tuple[int, str]]
PREFIX = "omission: "
_NO_CREATES = re.compile(r"omission: requirement (\S+) does not say what it creates\b")
_ANSWER_ROW = re.compile(r"(?<![\w.])([A-Za-z_]\w*): offset (0x[0-9a-fA-F]+|\d+)\s*,\s*(?=R[OW]|W[O1])")
_TABLE_ROW = re.compile(r"(?<![\w-])(0x[0-9a-fA-F]+)\s+([A-Z][A-Z0-9_]+)\s+(?:RO|RW|WO|W1C|W1P)\b")
_NEGATED = re.compile(r"(?i)\b(?:not (?:used|needed|required|connected|driven)|unused|no need|without|do(?:es)? not use)\b|^\s*if\b|\bif (?:the|my|your) design\b")
_BOARD_PORT = re.compile(r"get_ports\s*\{?\s*([A-Za-z_]\w*)")
_PIN = re.compile(r"(?i)PACKAGE_PIN\s+(\w+).*?get_ports\s*\{?\s*([A-Za-z_]\w*)(?:\[(\d+)\])?")


def statements(design: Path) -> list[dict]:
    """The customer's requirement statements that are must-have and not declined."""
    from agent.graph import requirement_record
    led = customer_ledger.load_ledger(design)
    if not led:
        return []
    spec = _spec(design)
    declined = {str(d.get("id")) for d in spec.get("declined_customer_requirements") or [] if isinstance(d, dict)}
    return [e for e in led.get("entries") or []
            if e.get("kind") == "requirement" and e["id"] not in declined and requirement_record.priority(str(e.get("text") or "")) == "must"]


def _spec(design: Path) -> dict:
    from agent.graph.spec_schema import SpecError, load_spec
    try:
        return load_spec(design / "spec.yaml")
    except SpecError:
        return {}


def creates_of(spec: dict) -> list[tuple[str, str, str]]:
    """``(requirement id, kind, name)`` of every ``creates`` entry of the spec's requirements."""
    out = []
    for r in spec.get("requirements") or []:
        if not isinstance(r, dict):
            continue
        for c in r.get("creates") or []:
            if isinstance(c, dict):
                out += [(str(r.get("id")), k, str(v).split("[")[0].strip()) for k, v in c.items() if k in ("port", "register", "signal") and v]
    return out


def registers_named(text: str) -> list[tuple[str, int]]:
    """``(name, offset)`` of the register-map rows in a statement: an answer's "NAME: offset 0xNN, ACC" (several may share one entry) or a
    request's table row "0xNNN NAME ACC". A range row is left to the register-map checks."""
    found = [(m[1], m[2]) for m in _ANSWER_ROW.finditer(text)] + [(m[2], m[1]) for m in _TABLE_ROW.finditer(text)]
    return [(n, o) for n, x in dict.fromkeys(found) if (o := _offset_int(x)) is not None]


def board_ports(root: Path, board: str) -> set[str]:
    out: set[str] = set()
    for p in sorted((root / "boards" / board).glob("*.xdc")):
        out |= set(_BOARD_PORT.findall(p.read_text(errors="replace")))
    return out


def _ruled_out(name: str, text: str) -> bool:
    """Every mention of ``name`` rules it out ("wait_out is pin D14, not UART_CTS"): the statement does not ask for that port (brief 455)."""
    mention = rf"(?<![\w.])`?{re.escape(name)}(?!\w)"
    rejected = rf"(?i:\b(?:not|nor|never|instead of|rather than)\s+(?:(?:on|to|at|the|board's|port|pin|signal)\s+)*){mention}"
    return len(re.findall(rejected, text)) == len(re.findall(mention, text)) > 0


def ports_named(text: str, known: set[str]) -> list[str]:
    """Board signals a statement names as signals: the board's own name, in code marks, or written with an index or an underscore."""
    if _NEGATED.search(text):
        return []
    out = {n for n in known if re.search(rf"`{re.escape(n)}(?:\[[\d:]+\])?`", text)}
    out |= {n for n in known if n.upper() == n and ("_" in n or re.search(rf"\b{re.escape(n)}\[", text))
            and re.search(rf"(?<![\w.]){re.escape(n)}(?!\w)", text)}
    return sorted(n for n in out if not _ruled_out(n, text))


def spec_errors(design: Path, spec: dict) -> list[str]:
    """What the specification alone can be judged on (the clarify exit): a register a must-have statement names is in ``registers.map``, and,
    once any requirement says what it creates, every one does."""
    errs = []
    rows = spec_read.register_rows(spec)
    names = {str(r.get("name", "")).lower() for r in rows}
    offsets = {_offset_int(r.get("offset")) for r in rows}
    for e in statements(design):
        for name, off in registers_named(str(e["text"])):
            if name.lower() not in names and off not in offsets:
                errs.append(f"{PREFIX}{e['id']} names the register {name} at offset 0x{off:02X}; spec.yaml registers.map has no such register")
    reqs = [r for r in spec.get("requirements") or [] if isinstance(r, dict)]
    if any(r.get("creates") for r in reqs):
        errs += [f"{PREFIX}requirement {r.get('id')} does not say what it creates (creates: [{{port|register|signal: NAME}}])"
                 for r in reqs if not r.get("creates") and str(r.get("priority") or "must") == "must"]
    for rid, kind, name in creates_of(spec):
        if kind == "register" and name.lower() not in names:
            errs.append(f"{PREFIX}requirement {rid} says it creates the register {name}; spec.yaml registers.map has no register of that name")
    return errs


def told(errors: list[str]) -> str:
    """:func:`spec_errors` as the Clarifier reads them: the requirements that lack ``creates`` in one line with their ids (thirty such lines
    would be cut off by the message's length limit), every other line whole. Empty for no error."""
    ids = [m[1] for e in errors if (m := _NO_CREATES.match(e))]
    lines = [e for e in errors if not _NO_CREATES.match(e)]
    if ids:
        lines.append(f"{PREFIX}{len(ids)} requirement(s) that must be met do not say what they create; give each one creates: "
                     f"[{{port|register|signal: NAME}}]: {', '.join(ids)}")
    return "; ".join(lines)


def parse_vvp(text: str) -> dict[str, set[str]]:
    """The top module's ports and parameters, and every signal and parameter name of the elaborated design (lower case)."""
    ports: set[str] = set()
    inputs: set[str] = set()
    params: set[str] = set()
    names: set[str] = set()
    top = False
    for line in text.splitlines():
        m = re.match(r'S_\w+ \.scope (\w+), "([^"]*)" "[^"]*"[^;]*?(, S_\w+)?;', line)
        if m:
            top = m[1] == "module" and not m[3]
            names.add(m[2].lower())
            continue
        if m := re.match(r'\s+\.port_info \d+ /(\w+) \d+ "([^"]+)"', line):
            names.add(m[2].lower())
            if top:
                ports.add(m[2].lower())
                if m[1] != "OUTPUT":
                    inputs.add(m[2].lower())
        elif m := re.match(r'\w+ \.(?:var|net|param|array)[\w/]* "([^"]+)"', line):
            names.add(m[1].lower())
            if top and re.match(r'\w+ \.param[\w/]* "[^"]+" 0 ', line):                        # 1 marks a localparam
                params.add(m[1].lower())
    return {"ports": ports, "inputs": inputs, "params": params, "names": names}


def elaborate(design: Path, top: str, run: Run) -> tuple[dict[str, Any] | None, str]:
    """``(ports, names and the compiler's text, "")`` or ``(None, why)``."""
    files = sources.design_rtl(design)
    if not files or any(sources.language(p) == "vhdl" for p in files):
        return None, "no RTL" if not files else "VHDL: not elaborated"
    with tempfile.TemporaryDirectory(dir=design / "build" if (design / "build").is_dir() else None) as t:
        out = Path(t) / "elab.vvp"
        rc, text = run(["iverilog", "-g2012", "-i", "-t", "vvp", "-s", top, "-o", str(out), *[f"-I{d}" for d in sorted({str(p.parent) for p in files})],
                        *[str(p) for p in files]])
        if rc != 0 or not out.is_file():
            return None, "the design did not elaborate: " + " ".join(text.split())[-300:]
        text = out.read_text(errors="replace")
        found = {**parse_vvp(text), "vvp": text}
    return (found, "") if found["ports"] else (None, f"no port found on the top module {top}")


def _constrained(design: Path, root: Path, board: str) -> set[str]:
    """Board signal names whose pin the design's own constraints give to a port, whatever that port is called."""
    master: dict[str, str] = {}
    for p in sorted((root / "boards" / board).glob("*.xdc")):
        for line in p.read_text(errors="replace").splitlines():
            if m := _PIN.search(line):
                master[m[1].upper()] = m[2]
    out = set()
    if (design / "design.xdc").is_file():
        for line in (design / "design.xdc").read_text(errors="replace").splitlines():
            if not line.lstrip().startswith("#") and (m := _PIN.search(line)) and m[1].upper() in master:
                out.add(master[m[1].upper()])
    return out


def design_check(design: Path, root: Path, board: str, top: str, run: Run) -> dict[str, Any]:
    """``{problems, not_checked, checked}`` for the elaborated design: the ports the statements name and the ports and signals the requirements
    say they create. A register is judged against the specification's map (:func:`spec_errors`) and by the tests, not here: a design that decodes
    by address holds no register's name, so a name rule accuses right designs (measured on the kept runs). ``names`` (with ``creates`` entries only,
    brief 467): what drives each created name; one that only a constant drives does not count (:mod:`agent.graph.created`)."""
    spec = _spec(design)
    known = board_ports(root, board) | {str(p.get("name")) for p in spec.get("ports") or [] if isinstance(p, dict) and str(p.get("name", "")).isupper()}
    wanted = [(e["id"], "port", n) for e in statements(design) for n in ports_named(str(e["text"]), known)]
    made = [c for c in dict.fromkeys(creates_of(spec)) if c[1] != "register"]
    wanted += made
    if not wanted:
        return {"problems": [], "not_checked": "no must-have statement names a port", "checked": 0}
    found, why = elaborate(design, top, run)
    if found is None:
        return {"problems": [], "not_checked": why, "checked": 0}
    gate_scope.record_names(design, top, found, board_ports(root, board))         # brief 420: the evidence of a statement that only names things
    pins = {n.lower() for n in _constrained(design, root, board)}
    texts = {str(r.get("id")): str(r.get("text") or "") for r in spec.get("requirements") or [] if isinstance(r, dict)}
    rows = created.judge(design, found["vvp"], found["inputs"], found["names"], [c for c in made if not (c[1] == "port" and c[2].lower() in pins and c[2].lower() not in found["ports"])], texts) if made else []
    judged = {(r["requirement"], r["kind"], r["name"]): r for r in rows}
    problems = []
    for rid, kind, name in dict.fromkeys(wanted):
        n = name.lower()
        row = judged.get((rid, kind, name))
        if row and row["state"] == created.CONSTANT:
            if row["accuse"]:
                problems.append(f"{PREFIX}{rid} creates the {kind} {name}, but only a constant drives it, so nothing in the design stands for it")
            continue
        if row and kind == "signal":
            ok = not row["accuse"]
        else:
            ok = (n in found["ports"] or n in pins) if kind == "port" else n in found["names"]
        if not ok:
            problems.append(f"{PREFIX}{rid} names the {kind} {name}, which the elaborated design does not have")
    return {"problems": problems, "not_checked": "", "checked": len(dict.fromkeys(wanted)), **({"names": rows} if made else {})}
