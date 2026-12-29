"""Brief 358: a board pin group of which a design's top drives some pins and leaves out others. Report only: this module judges nothing (``agent.core.constraints``
decides what a finding costs).

A group is a multi-bit port of the board's pin file (``LEDR``, ``HEX0``, ``AN``) or an ordered group of ``board.yaml``'s ``resources`` (the Nexys A7's cathodes CA..CG
and DP). A pin is driven when an output (or inout) of the top is on it, whatever it is tied to. Which pin a port bit is on comes from ``design.xdc`` (Vivado) or from the
port's own name (Quartus, or before there is an XDC). A group with a pin on an input of the top is not judged. A bit inside a declared width that nothing assigns is not
looked for here: the lint gate's UNDRIVEN warning is that check.

Only structure fails a design: spec.yaml declares the group at the board's width and the top declares fewer bits (:func:`verdict`). What the request says never does.
Widths are read from a plain number in spec.yaml and from one packed range ``[n:0]`` on the top; anything else (``[W-1:0]``, ``[3:0][7:0]``, ``[8:1]``, VHDL) is not
read, and a width that is not read never fails.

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
from flow import spec_read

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
    """``{port: {"dir": input/output/inout, "bits": [indices], [] for a scalar, or None when the width is not read}}`` of the top; None when no file has it."""
    from flow import vhdl
    from flow.standards_check import parse_modules, strip_comments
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
            code, out = strip_comments(text)[0], {}
            for n, p in m.ports.items():
                w = str(p.get("width") or "").strip()
                r = re.fullmatch(r"\[\s*(\d+)\s*:\s*0\s*\]", w)
                twice = re.search(rf"\b(?:input|output|inout)\b[^;,()]*\]\s*\[[^\]]*\]\s*{n}\b", code)      # the port parser keeps the first range only
                bits = None if twice else list(range(int(r.group(1)) + 1)) if r else ([] if not w else None)
                out[n] = {"dir": p.get("dir"), "bits": bits}
            return out
    return None


def pins_used(ports: dict[str, dict[str, Any]], board: str, xdc_text: str | None) -> tuple[dict[str, tuple[str, str]], dict[str, int]]:
    """``({board pin: (direction, design port)}, {design port: declared bits that design.xdc places on no pin})``."""
    out: dict[str, tuple[str, str]] = {}
    names = boards.pin_names(board)
    if xdc_text is not None:                                          # Vivado: the constraint file says which pin each port bit is on
        from agent.core.constraints import placed_pins
        from tools.inventory_check import parse_xdc
        y = yaml.safe_load((ROOT / "boards" / board / "board.yaml").read_text())
        by_pin = {pin: port for port, (pin, _s) in parse_xdc((ROOT / "boards" / board / y["master_xdc"]).read_text())[0].items()}
        placed = placed_pins(xdc_text)
        for port, (pin, _rest, _n) in placed.items():
            p, bit = ports.get(base(port)), _BIT.match(port)
            if p and pin in by_pin and not (bit and p["bits"] is not None and int(bit.group(2)) not in p["bits"]):     # a line for a bit the top lacks drives nothing
                out[by_pin[pin]] = (p["dir"], base(port))
        unplaced = {n: sum(k not in placed for k in ([f"{n}[{i}]" for i in p["bits"]] or [n])) for n, p in ports.items() if p["bits"] is not None}
        return out, unplaced
    by_base: dict[str, list[str]] = {}
    for n in names:
        by_base.setdefault(_norm(n), []).append(n)
    for port, p in ports.items():
        have = by_base.get(_norm(port), [])
        bits = [n for n in names if _BIT.match(n) and re.sub(r"[\[\]]", "", n) == port]
        if not have and len(bits) == 1:                                # ARDUINO_IO0 for ARDUINO_IO[0], KEY0 for KEY[0]
            have = bits
        for n in have:
            bit = _BIT.match(n)
            if not bit or len(have) == 1 or p["bits"] is None or int(bit.group(2)) in p["bits"]:
                out[n] = (p["dir"], port)
    return out, {}


def partly_driven(ports: dict[str, dict[str, Any]] | None, board: str, xdc_text: str | None = None) -> list[dict[str, Any]]:
    """One record per group with some pins on outputs of the top and some on nothing: ``group``, ``ports`` (the design's), ``width``, ``driven``, ``declared``
    (the bits the top declares for the group, placed or not; None when a width is not read), ``left_out`` (board pins), ``meaning`` (``{pin: what}`` of the
    left-out pins the board data names)."""
    if not ports:
        return []
    used, unplaced = pins_used(ports, board, xdc_text)
    mean = meanings(board)
    out = []
    for name, pins in groups(board).items():
        driven = [p for p in pins if used.get(p, ("",))[0] in ("output", "inout")]
        if not driven or any(used.get(p, ("",))[0] == "input" for p in pins):
            continue
        left = [p for p in pins if p not in used]
        if not left:
            continue
        names = {_norm(name), *(_norm(p) for p in pins)}
        mine = {used[p][1] for p in driven} | {n for n, p in ports.items() if p["dir"] != "input" and _norm(n) in names}
        read = all(ports[n]["bits"] is not None for n in mine)
        out.append({"group": name, "ports": sorted(mine), "width": len(pins), "driven": len(driven),
                    "declared": len(driven) + sum(unplaced.get(n, 0) for n in mine) if read else None,
                    "left_out": left, "meaning": {p: mean[p] for p in left if p in mean}})
    return out


def named(pins: list[str], text: str) -> list[str]:
    """The pins whose board name appears in the text. It decides only whether a plain bus is worth a note, never whether anything fails."""
    return [p for p in pins if re.search(rf"(?i)(?<![\w\[]){re.escape(p)}(?![\w\[])", text)]


def _spec_ports(spec: Any) -> list[dict[str, Any]]:
    ports = (spec or {}).get("ports") if isinstance(spec, dict) else None
    if isinstance(ports, dict):
        return [{"name": k, **(v if isinstance(v, dict) else {})} for k, v in ports.items()]
    return [p for p in ports or [] if isinstance(p, dict) and p.get("name")]


def _width(entry: dict[str, Any]) -> int | None:
    w = str(entry.get("width", 1))
    return int(w) if w.isdigit() else None


def _is_output(entry: dict[str, Any]) -> bool:
    return spec_read.direction(entry) in ("out", "inout")


def spec_group(spec: Any, group: str, pins: list[str], ports: tuple[str, ...] = ()) -> tuple[int | None, list[str], list[str]]:
    """``(bits, names, covered pins)`` of the spec.yaml outputs that make up a group: the one named like the group or the design's port, and the scalar ones named
    like its pins, added together. ``bits`` is None when one of their widths is not a plain number."""
    whole = {_norm(group), *(_norm(p) for p in ports)}
    single = {_norm(p): p for p in pins if "[" not in p}
    total, names, covered = 0, [], []
    for e in _spec_ports(spec):
        key, w = _norm(e["name"]), _width(e)
        if not _is_output(e) or key not in whole | set(single):
            continue
        if w is None:
            return None, [], []
        total += w
        names.append(base(e["name"]))
        covered += [single[key]] if key in single else pins[:w]
    return total, names, covered


def statements(design: Path, spec: Any) -> str:
    """What the customer and the specification say: the request (``spec.md``), the specification's requirement texts and the recorded answers."""
    parts = [(design / "spec.md").read_text(errors="replace")] if (design / "spec.md").is_file() else []
    for key in ("requirements", "resolved_questions"):
        for r in (spec.get(key) or [] if isinstance(spec, dict) else []):
            parts.append(" ".join(str(v) for k, v in r.items() if k in ("text", "answer", "question")) if isinstance(r, dict) else str(r))
    return "\n\n".join(parts)


def _read_spec(design: Path) -> Any:
    try:
        return yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else None
    except yaml.YAMLError:                                           # an unreadable specification gives no widths; the request is still searched
        return None


def worth_a_word(f: dict[str, Any], board: str) -> bool:
    """The board data says what a left-out pin is for, or the group is one the board file puts together (a digit's cathodes), or a left-out pin's name appears in
    the text. A plain bus used in part (4 of 16 LEDs) is normal and gets none."""
    return bool(f["meaning"] or f["named"]) or f["group"] in boards.port_groups(board)


def spec_narrower(design: Path, board: str) -> list[dict[str, Any]]:
    """The groups whose specification outputs are narrower than the board's (before any RTL exists): ``port`` (their names), ``group``, ``width``,
    ``spec_width``, ``left_out``, ``meaning``, ``named``."""
    spec = _read_spec(design)
    mean, text, out = meanings(board), statements(design, spec), []
    for group, pins in groups(board).items():
        total, names, covered = spec_group(spec, group, pins)
        if not names or total >= len(pins):
            continue
        left = [p for p in pins if p not in covered]
        if any(re.search(r"(?i)(^|_)dp|decimal|point", f"{o['name']} {o.get('role', '')} {o.get('board_pin_role', '')}")
               for o in _spec_ports(spec) if _is_output(o) and base(o["name"]) not in names):
            left = [p for p in left if p != "DP"]                    # only a single-bit board pin can be another port; HEX0[7] is bit 7 of HEX0
        if left:
            out.append({"port": ", ".join(names), "group": group, "width": len(pins), "spec_width": total, "left_out": left,
                        "meaning": {p: mean[p] for p in left if p in mean}, "named": named(left, text)})
    return out


def _pins(finding: dict[str, Any]) -> str:
    return ", ".join(f"{p} ({finding['meaning'][p]})" if p in finding["meaning"] else p for p in finding["left_out"])


def _what(f: dict[str, Any], board: str) -> str:
    """The group in words. A label of ``board.yaml`` (``seg``) is not a port of the pin file, so its pins are named and it is not (brief 362)."""
    pins = boards.port_groups(board).get(f["group"])
    return f"{', '.join(pins)} are {len(pins)} one-bit ports" if pins else f"{f['group']} is {f['width']} bits wide"


def clarify_text(found: list[dict[str, Any]], board: str) -> str:
    """The note to the Clarifier about :func:`spec_narrower`'s records that are worth one."""
    out = [f"- spec.yaml gives {f['port']} {f['spec_width']} bits, and the board's {_what(f, board)}: {_pins(f)} would be on no output. "
           + ("Give those pins an output too, or leave them out" if f["group"] in boards.port_groups(board) else "Give the port the board's width, or keep it narrower")
           + " if leaving those pins unconnected is what the customer wants."
           for f in found if worth_a_word(f, board)]
    return "\n\nYOUR spec.yaml AGAINST THE BOARD'S PORT WIDTHS (FDA-CON-20):\n" + "\n".join(out) + "\n" if out else ""


def verdict(f: dict[str, Any], board: str) -> str:
    """For one record of :func:`analyse`: ``fail`` (spec.yaml declares the board's width and the top declares fewer bits), ``xdc`` (the top declares the bits
    and design.xdc places too few), ``spec`` (spec.yaml is the narrow one), ``advise``, or "" (nothing to say)."""
    declared = f["declared"]
    if declared is not None and declared >= f["width"]:
        return "xdc"
    if declared is not None and f["spec_width"] is not None and f["spec_width"] >= f["width"]:
        return "fail"
    if not worth_a_word(f, board):
        return ""
    return "spec" if f["spec_width"] and f["spec_width"] < f["width"] else "advise"


def top_findings(design: Path, board: str, root: Path = ROOT) -> tuple[list[dict[str, Any]], list[str]]:
    """``(failing findings, advice lines)`` for the design's top, by :func:`verdict`."""
    fails, advice = [], []
    for f in analyse(design, board, root) or []:
        v = verdict(f, board)
        head = f"{_what(f, board)} on this board and {f['driven']} of them are driven ({', '.join(f['ports'])}): {_pins(f)} are on no output."
        if v == "fail":
            fails.append({"file": "rtl", "rule": "FDA-CON-20", "line": 0, "text": f"group {', '.join(boards.port_groups(board).get(f['group'], [f['group']]))}",
                          "message": f"{head} spec.yaml declares {f['spec_width']} bits and the top declares {f['declared']}. "
                          + ("Give each of these pins an output" if f["group"] in boards.port_groups(board) else "Declare the port at the board's width")
                          + " and drive each of these pins; a constant counts."})
        elif v == "xdc":
            advice.append(f"FDA-CON-20 (advice) {head} The top declares the bits: design.xdc does not place them, so correct design.xdc, not the RTL.")
        elif v == "spec":
            advice.append(f"FDA-CON-20 (advice) {head} spec.yaml gives the port the narrower width: the specification is the Clarifier's to correct, so do not "
                          "change the port against it.")
        elif v == "advise":
            advice.append(f"FDA-CON-20 (advice) {head} No change is needed if that is intended.")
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
    spec = _read_spec(design)
    text, every = statements(design, spec), groups(board)
    found = partly_driven(ports, board, xdc)
    for f in found:
        f["spec_width"] = spec_group(spec, f["group"], every[f["group"]], tuple(f["ports"]))[0]
        f["named"] = named(f["left_out"], text)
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
