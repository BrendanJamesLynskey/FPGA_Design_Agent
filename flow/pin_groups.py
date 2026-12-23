"""Brief 358: a board pin group of which a design's top drives some pins and leaves out others. Report only: this module judges nothing (``agent.core.constraints``
decides what a finding costs).

A group is a multi-bit port of the board's pin file (``LEDR``, ``HEX0``, ``AN``) or an ordered group of ``board.yaml``'s ``resources`` (the Nexys A7's cathodes CA..CG
and DP). A pin is driven when an output (or inout) of the top is on it, whatever it is tied to. Which pin a port bit is on comes from ``design.xdc`` (Vivado) or from the
port's own name (Quartus, or before there is an XDC). A group with a pin on an input of the top is not judged. A bit inside a declared width that nothing assigns is not
looked for here: the lint gate's UNDRIVEN warning is that check.

    python -m flow.pin_groups <design dir> --board <board>
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

from agent.core import boards

ROOT = Path(__file__).resolve().parents[1]
_BIT = re.compile(r"^(.*?)\[(\d+)\]$")


def base(name: str) -> str:
    return re.sub(r"\[[^\]]*\]$", "", str(name).strip())


def _norm(name: str) -> str:
    return re.sub(r"[_\-]", "", base(name)).lower()


def groups(board: str) -> dict[str, list[str]]:
    """``{group: [board pins, bit 0 first]}``."""
    out = {name: [f"{name}[{i}]" for i in bits] for name, bits in boards.port_buses(board).items()}
    for name, pins in boards.port_groups(board).items():
        out.setdefault(name, pins)
    return out


def meanings(board: str) -> dict[str, str]:
    """``{board pin: what it is for}``, only where the board's own data says it."""
    return {f"{bus}[{bit}]": what for buses, bit, what, _ in boards.bit_meanings(board) for bus in buses}


def design_ports(files: list[Path], top: str) -> dict[str, dict[str, Any]] | None:
    """``{port: {"dir": input/output/inout, "bits": [indices] or None when the width is not a literal}}`` of the top; None when no file has it."""
    from flow import vhdl
    from flow.standards_check import parse_modules
    for f in files:
        text = f.read_text(errors="replace")
        if vhdl.is_vhdl(str(f)):
            ports = vhdl.entity_ports(text, top)
            if ports is not None:
                return {n: {"dir": {"in": "input", "out": "output", "buffer": "output"}.get(d, d), "bits": None} for n, d in ports.items()}
            continue
        for m in parse_modules(text, f.name):
            if m.name != top:
                continue
            out = {}
            for n, p in m.ports.items():
                w = str(p.get("width") or "").strip()
                r = re.fullmatch(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", w)
                lo, hi = sorted((int(r.group(1)), int(r.group(2)))) if r else (0, 0)
                out[n] = {"dir": p.get("dir"), "bits": list(range(lo, hi + 1)) if r else ([] if not w else None)}
            return out
    return None


def pins_used(ports: dict[str, dict[str, Any]], board: str, xdc_text: str | None) -> dict[str, tuple[str, str]]:
    """``{board pin: (direction, design port)}``."""
    out: dict[str, tuple[str, str]] = {}
    names = boards.pin_names(board)
    if xdc_text is not None:                                          # Vivado: the constraint file says which pin each port bit is on
        from agent.core.constraints import placed_pins
        from tools.inventory_check import parse_xdc
        y = yaml.safe_load((ROOT / "boards" / board / "board.yaml").read_text())
        by_pin = {pin: port for port, (pin, _s) in parse_xdc((ROOT / "boards" / board / y["master_xdc"]).read_text())[0].items()}
        for port, (pin, _rest, _n) in placed_pins(xdc_text).items():
            p = ports.get(base(port))
            if p and pin in by_pin:
                out[by_pin[pin]] = (p["dir"], base(port))
        return out
    by_base: dict[str, list[str]] = {}
    for n in names:
        by_base.setdefault(_norm(n), []).append(n)
    for port, p in ports.items():
        have = by_base.get(_norm(port), [])
        m = re.fullmatch(r"([A-Za-z_]\w*?)(\d+)", port)
        if not have and m and f"{m.group(1)}[{m.group(2)}]" in names:  # ARDUINO_IO0 for ARDUINO_IO[0]
            have = [f"{m.group(1)}[{m.group(2)}]"]
        for n in have:
            bit = _BIT.match(n)
            if not bit or len(have) == 1 or p["bits"] is None or int(bit.group(2)) in p["bits"]:
                out[n] = (p["dir"], port)
    return out


def partly_driven(ports: dict[str, dict[str, Any]] | None, board: str, xdc_text: str | None = None) -> list[dict[str, Any]]:
    """One record per group with some pins on outputs of the top and some on nothing: ``group``, ``ports`` (the design's), ``width``, ``driven``, ``left_out``
    (board pins), ``meaning`` (``{pin: what}`` of the left-out pins the board data names)."""
    if not ports:
        return []
    used = pins_used(ports, board, xdc_text)
    mean = meanings(board)
    out = []
    for name, pins in groups(board).items():
        driven = [p for p in pins if used.get(p, ("",))[0] in ("output", "inout")]
        if not driven or any(used.get(p, ("",))[0] == "input" for p in pins):
            continue
        left = [p for p in pins if p not in used]
        if left:
            out.append({"group": name, "ports": sorted({used[p][1] for p in driven}), "width": len(pins), "driven": len(driven), "left_out": left,
                        "meaning": {p: mean[p] for p in left if p in mean}})
    return out


#: how a text may name a pin beside its board name: the checker's reading of the port name ``DP``, not a claim about the board
_SYNONYMS = {"dp": ["decimal point"]}


def named_by(finding: dict[str, Any], text: str) -> list[str]:
    """The sentences of ``text`` that name a pin the finding lists as left out: by its board name (``HEX0[7]``, ``DP``) or by what the board data says it is
    for ("decimal point")."""
    words: set[str] = set()
    for p in finding["left_out"]:
        words.add(p.lower())
        words.update(_SYNONYMS.get(p.lower(), []))
        if p in finding["meaning"]:
            words.add(re.sub(r"^(the|a|an) ", "", finding["meaning"][p].lower()))
    pat = re.compile("|".join(rf"(?<![\w\[]){re.escape(w)}s?(?![\w\[])" for w in sorted(words)), re.I)
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n\s*\n|\n(?=\s*[-*|#])", text) if pat.search(s)]


#: a sentence that says a pin is not wanted does not count as asking for it
_NOT_WANTED = re.compile(r"(?i)\b(unused|not (be )?(used|driven|connected|needed|fitted)|unconnected|floating|undriven|need not|no need|ignored?|don't care|do not care)\b")


def _spec_ports(spec: Any) -> list[dict[str, Any]]:
    ports = (spec or {}).get("ports") if isinstance(spec, dict) else None
    if isinstance(ports, dict):
        return [{"name": k, **(v if isinstance(v, dict) else {})} for k, v in ports.items()]
    return [p for p in ports or [] if isinstance(p, dict) and p.get("name")]


def _width(entry: dict[str, Any]) -> int | None:
    w = str(entry.get("width", 1))
    return int(w) if w.isdigit() else None


def _is_output(entry: dict[str, Any]) -> bool:
    return str(entry.get("direction", "")).strip().lower() in ("out", "output", "inout")


def spec_widths(spec: Any, finding: dict[str, Any]) -> dict[str, int]:
    """``{port: width}`` of the spec.yaml ports that are the finding's design ports (or are named like its group), where a width is a plain number."""
    want = {_norm(p) for p in [*finding["ports"], finding["group"]]}
    return {base(e["name"]): _width(e) for e in _spec_ports(spec) if _norm(e["name"]) in want and _width(e) is not None}


def statements(design: Path, spec: Any) -> str:
    """What the customer and the specification say: the request (``spec.md``), the specification's requirement texts and the recorded answers."""
    parts = [(design / "spec.md").read_text(errors="replace")] if (design / "spec.md").is_file() else []
    for key in ("requirements", "resolved_questions"):
        for r in (spec.get(key) or [] if isinstance(spec, dict) else []):
            parts.append(" ".join(str(v) for k, v in r.items() if k in ("text", "answer", "question")) if isinstance(r, dict) else str(r))
    return "\n\n".join(parts)


def asked(finding: dict[str, Any], text: str) -> list[str]:
    """The sentences that name a left-out pin and do not say it is unused."""
    return [s for s in named_by(finding, text) if not _NOT_WANTED.search(s)]


def notable(finding: dict[str, Any], board: str) -> bool:
    """A left-out pin is worth a word even when nobody named it: the board data says what it is for, or the group is one the board file puts together (a digit's
    cathodes). A plain bus used in part (4 of 16 LEDs) is normal and gets none."""
    return bool(finding["meaning"]) or finding["group"] in boards.port_groups(board)


def judge(finding: dict[str, Any], board: str, spec: Any, text: str) -> str:
    """Brief 358's rule for a partly driven group of a top: ``fail`` (the specification or the customer names a left-out pin, and the specification does not
    itself give the port the narrower width), ``spec`` (it does: the Clarifier's to correct), ``advise`` (a notable pin nobody named), "" (nothing to say)."""
    widths = spec_widths(spec, finding)
    narrow = any(w < finding["width"] for w in widths.values())
    wide = any(w >= finding["width"] for w in widths.values())           # the specification declares the whole port, so it names every pin of it
    wanted = asked(finding, text) or (wide and finding["meaning"])
    if wanted:
        return "spec" if narrow else "fail"
    return "advise" if notable(finding, board) else ""


def spec_narrower(design: Path, board: str) -> list[dict[str, Any]]:
    """The specification's own outputs that are narrower than the board group of the same name (before any RTL exists). One record per port: ``port``,
    ``group``, ``width`` (of the group), ``spec_width``, ``left_out``, ``meaning``, ``asked`` (the sentences), ``notable``."""
    try:
        spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else None
    except yaml.YAMLError:
        return []
    by_norm = {_norm(g): g for g in groups(board)}
    outputs = [e for e in _spec_ports(spec) if _is_output(e)]
    others = {_norm(e["name"]) for e in outputs}
    mean, text, out = meanings(board), statements(design, spec), []
    for e in outputs:
        group, w = by_norm.get(_norm(e["name"])), _width(e)
        if not group or w is None:
            continue
        pins = groups(board)[group]
        left = [p for p in pins[w:] if "[" in p or _norm(p) not in others]     # a single-bit board pin (DP) the spec declares by its own name is not left out
        if any(re.search(r"(?i)(^|_)dp|decimal|point", f"{o['name']} {o.get('role', '')} {o.get('board_pin_role', '')}") for o in outputs if o is not e):
            left = [p for p in left if p.lower() != "dp"]                # only a single-bit board pin can be another port; HEX0[7] is bit 7 of HEX0
        if not left:
            continue
        f = {"port": base(e["name"]), "group": group, "width": len(pins), "spec_width": w, "left_out": left, "meaning": {p: mean[p] for p in left if p in mean}}
        f["asked"] = asked(f, text)
        f["notable"] = notable(f, board)
        out.append(f)
    return out


def _pins(finding: dict[str, Any]) -> str:
    return ", ".join(f"{p} ({finding['meaning'][p]})" if p in finding["meaning"] else p for p in finding["left_out"])


def _quote(sentences: list[str]) -> str:
    return " ".join(sentences[0].split())[:160] if sentences else ""


def spec_message(f: dict[str, Any]) -> str:
    """What the Clarifier is told about one of :func:`spec_narrower`'s records."""
    why = f" The request or a requirement names them: \"{_quote(f['asked'])}\"." if f["asked"] else ""
    return (f"spec.yaml gives the output {f['port']} width {f['spec_width']}, and the board's {f['group']} is {f['width']} bits wide: {_pins(f)} would be on no output."
            f"{why}")


def clarify_text(found: list[dict[str, Any]]) -> str:
    """The note to the Clarifier about :func:`spec_narrower`'s records that are worth one (asked, or a notable pin)."""
    asked_ones = [f for f in found if f["asked"]]
    quiet = [f for f in found if not f["asked"] and f["notable"]]
    out = [f"- {spec_message(f)} Correct the width in spec.yaml." for f in asked_ones]
    out += [f"- {spec_message(f)} Nothing asks for them: keep the narrower width only if leaving them unconnected is intended." for f in quiet]
    return "\n\nYOUR spec.yaml AGAINST THE BOARD'S PORT WIDTHS (FDA-CON-20):\n" + "\n".join(out) + "\n" if out else ""


def top_message(f: dict[str, Any], quote: list[str]) -> str:
    """What the writer of the RTL is told about one partly driven group."""
    why = f" The request or a requirement names them: \"{_quote(quote)}\"." if quote else ""
    return (f"{f['group']} is {f['width']} bits wide on this board and the top drives {f['driven']} of them ({', '.join(f['ports'])}): {_pins(f)} are on no "
            f"output.{why}")


def top_findings(design: Path, board: str, root: Path = ROOT) -> tuple[list[dict[str, Any]], list[str]]:
    """``(failing findings, advice lines)`` for the design's top, by :func:`judge`."""
    try:
        spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else None
    except yaml.YAMLError:
        spec = None
    text = statements(design, spec)
    fails, advice = [], []
    for f in analyse(design, board, root) or []:
        verdict = judge(f, board, spec, text)
        quote = asked(f, text)
        if verdict == "fail":
            fails.append({"file": "rtl", "rule": "FDA-CON-20", "line": 0, "text": f"group {f['group']}",
                          "message": top_message(f, quote) + " Declare the port at the board's width and drive each of these pins; a constant counts."})
        elif verdict == "spec":
            advice.append("FDA-CON-20 (advice) " + top_message(f, quote) + " spec.yaml gives the port the narrower width: the specification is the "
                          "Clarifier's to correct, so do not change the port against it.")
        elif verdict == "advise":
            advice.append("FDA-CON-20 (advice) " + top_message(f, quote) + " Nothing asks for them: no change is needed if that is intended.")
    return fails, advice


def analyse(design: Path, board: str, root: Path = ROOT) -> list[dict[str, Any]] | None:
    """The report for a design folder (``build.yaml``, ``design.xdc``, ``spec.yaml``, ``spec.md``). None when the top cannot be read."""
    cfg = yaml.safe_load((design / "build.yaml").read_text()) if (design / "build.yaml").is_file() else {}
    top = str((cfg or {}).get("top") or "")
    files: list[Path] = []
    for pat in (cfg or {}).get("sources") or ["rtl/*.sv", "rtl/*.v", "rtl/*.vhd"]:
        hits = glob.glob(pat) if Path(pat).is_absolute() else []
        for cand in (str(root / pat), str(design / pat), str(design / "rtl" / Path(pat).name)):      # a kept record names its files from the run folder
            hits = hits or glob.glob(cand)
        files += [Path(h) for h in sorted(hits)]
    ports = design_ports(files, top)
    if ports is None:
        return None
    y = yaml.safe_load((ROOT / "boards" / board / "board.yaml").read_text())
    xdc = None if y.get("master_pins") or not (design / "design.xdc").is_file() else (design / "design.xdc").read_text()
    found = partly_driven(ports, board, xdc)
    try:
        spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else None
    except yaml.YAMLError:                                           # an unreadable specification gives no widths; its text is still searched
        spec = None
    text = statements(design, spec)
    for f in found:
        f["spec_widths"] = spec_widths(spec, f)
        f["named_by"] = named_by(f, text)
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="report-only: board pin groups a design's top drives in part")
    ap.add_argument("design", type=Path)
    ap.add_argument("--board", required=True)
    a = ap.parse_args(argv)
    print(json.dumps(analyse(a.design, a.board), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
