"""Pick a board file from what a request says (brief 95).

``--board`` takes a board id (``nexys_a7_100t``) or the words of a request ("the Arty A7-100T", "a PYNQ-Z2"). A request that
names two boards, or a family that has several ("Arty A7"), is refused with the candidates; a board the agent cannot yet
write constraints for is refused with the reason. The catalogue and the trust labels are in ``boards/catalogue.yaml`` and
``docs/board_catalogue.md``.
"""

from __future__ import annotations

import argparse
import re
from typing import Any

import yaml

from flow import board_catalogue as cat


def board_name(value: str) -> str:
    """argparse ``type=`` for commands that only read a finished design (``document``, ``resume``): the board id for an id or a
    free-text request, whether or not the agent can write that board's constraints."""
    if (cat.BOARDS / value).is_dir() and value not in cat.load():
        return value                    # a board directory the catalogue does not list: as before, a plain name
    return board_arg(value, require_targetable=False)


def board_arg(value: str, require_targetable: bool = True) -> str:
    """argparse ``type=`` for ``run``: the board id for an id or a free-text request; refuses a board the agent cannot target."""
    boards = cat.load()
    if value in boards:
        board = value
    else:
        board, cands = cat.resolve(value)
        if board is None:
            if cands:
                raise argparse.ArgumentTypeError(f"{value!r} names more than one board ({', '.join(cands)}); say which")
            raise argparse.ArgumentTypeError(f"no board named in {value!r}; the catalogue has: {', '.join(boards)}")
    e = boards[board]
    if require_targetable and not e.get("targetable"):
        raise argparse.ArgumentTypeError(
            f"{board} ({e['display']}) is in the catalogue but the agent cannot target it yet: {e.get('smoke_note') or 'no usable pin list'}. "
            f"See boards/{board}/board.yaml (facts and known gaps)")
    return board


def left_to_right(board: str | None) -> dict[str, Any]:
    """``board.yaml``'s ``left_to_right`` (brief 356): ``rows`` (``what``, ``left``, ``right``, ``from``) and ``not_stated`` (``row``, ``reason``). ``{}`` when the
    board has none."""
    f = cat.BOARDS / str(board) / "board.yaml"
    return ((yaml.safe_load(f.read_text()) or {}).get("left_to_right") or {}) if f.is_file() else {}


def left_to_right_note(board: str | None) -> str:
    """The board's rows of digits, LEDs, switches and buttons from left to right, as text for a role's request; "" when the board file says nothing. Built from
    ``board.yaml``, so no private prompt holds a board fact. Brief 356: a design scrolled its text the wrong way because nobody was told which digit is on the left."""
    po = left_to_right(board)
    out = [f"- {r['what']}: leftmost {r['left']}, rightmost {r['right']} ({r['from']})" for r in po.get("rows") or []]
    if out:
        out.append("  The index changes by one from each position to the next. Words such as left, right, first character or most significant digit mean these positions, "
                   "unless the request says otherwise: then the request decides.")
    out += [f"- {n['row']}: the board file does not say which end is on the left ({n['reason']}). If the behaviour depends on it, it is an open question for the customer, "
            "not something to assume." for n in po.get("not_stated") or []]
    return "\n\nWHERE THE INDEXED PARTS ARE ON THIS BOARD, seen from the front (board.yaml left_to_right):\n" + "\n".join(out) + "\n" if out else ""


def pin_names(board: str | None) -> list[str]:
    """Every port name of the board's own pin file (``board.yaml``'s ``master_pins`` or ``master_xdc``), in the file's order; [] when the board has none."""
    f = cat.BOARDS / str(board) / "board.yaml"
    y = (yaml.safe_load(f.read_text()) or {}) if f.is_file() else {}
    if y.get("master_pins"):
        from flow.quartus.project import board_pins
        return list(board_pins(str(board)))
    if y.get("master_xdc"):
        from tools.inventory_check import parse_xdc
        return list(parse_xdc((f.parent / y["master_xdc"]).read_text())[0])
    return []


def port_buses(board: str | None) -> dict[str, list[int]]:
    """``{name: sorted bit indices}`` of the board's ports of more than one bit, from the pin file (brief 358)."""
    out: dict[str, list[int]] = {}
    for n in pin_names(board):
        m = re.fullmatch(r"(.*)\[(\d+)\]", n)
        if m:
            out.setdefault(m.group(1), []).append(int(m.group(2)))
    return {k: sorted(v) for k, v in out.items() if len(v) > 1}


def port_groups(board: str | None) -> dict[str, list[str]]:
    """``board.yaml``'s ordered ``resources`` that join several ports into one group (the Nexys A7's eight cathodes CA..CG and DP): a list that is not just a
    renaming of one bus."""
    f = cat.BOARDS / str(board) / "board.yaml"
    res = ((yaml.safe_load(f.read_text()) or {}).get("resources") or {}) if f.is_file() else {}
    pins = set(pin_names(board))
    return {k: list(v) for k, v in res.items()
            if isinstance(v, list) and len(v) > 1 and set(v) <= pins and len({re.sub(r"\[\d+\]$", "", p) for p in v}) > 1}


def bit_meanings(board: str | None) -> list[tuple[list[str], int, str, str]]:
    """``(buses, bit, what, source)`` where a pin group's note in the board's pin list says what a bit is for ("bit 7 is the decimal point"). Only the pin
    lists of ``master_pins`` boards carry such notes; nothing is inferred."""
    f = cat.BOARDS / str(board) / "board.yaml"
    y = (yaml.safe_load(f.read_text()) or {}) if f.is_file() else {}
    if not y.get("master_pins"):
        return []
    out = []
    for g in (yaml.safe_load((f.parent / y["master_pins"]).read_text()) or {}).get("groups", []):
        src = g.get("source") or {}
        for m in re.finditer(r"\bbit (\d+) is ([^;.]+)", str(g.get("note") or "")):
            buses = list(dict.fromkeys(re.sub(r"\[\d+\]$", "", p) for p in g.get("pins") or {}))
            where = ", ".join(x for x in (str(src.get("doc") or ""), str(src.get("table") or ""), f"page {src['pages']}" if src.get("pages") else "") if x)
            out.append((buses, int(m.group(1)), m.group(2).strip(), where))
    return out


def _index_text(bits: list[int]) -> str:
    """``7:0`` for a whole run of indices, else the runs joined by commas (``1-4,7-10``)."""
    runs: list[list[int]] = []
    for i in bits:
        if runs and i == runs[-1][1] + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    if len(runs) == 1:
        return f"{runs[0][1]}:{runs[0][0]}"
    return ",".join(str(a) if a == z else f"{a}-{z}" for a, z in runs)


def widths_note(board: str | None) -> str:
    """The board's multi-bit ports and their widths, as text for a role's request; "" when the pin file has none. Brief 358: a specification gave a digit port
    7 bits where the board has 8, and the eighth pin was never driven. Built from the board's files, so no private prompt holds a board fact."""
    buses = port_buses(board)
    same: dict[str, list[str]] = {}
    for name, bits in buses.items():
        same.setdefault(_index_text(bits), []).append(name)
    lines = [f"- [{idx}]: {', '.join(names)}" for idx, names in same.items()]
    # brief 362: the group's label (``seg``) is board.yaml's, not a port of the pin file, so it is not said: a design took it for a port name
    lines += [f"- one bit each: {', '.join(ports)}. The pin file has no bus for them." for ports in port_groups(board).values()]
    lines += [f"- Bit {bit} of {', '.join(names)} is {what} ({where})." for names, bit, what, where in bit_meanings(board)]
    if not lines:
        return ""
    return ("\n\nWIDTHS OF THE BOARD'S MULTI-BIT PORTS, from the board's pin file. A design need not use every port, or every bit of one.\n" + "\n".join(lines) + "\n")
