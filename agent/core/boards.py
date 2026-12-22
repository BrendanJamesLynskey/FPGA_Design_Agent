"""Pick a board file from what a request says (brief 95).

``--board`` takes a board id (``nexys_a7_100t``) or the words of a request ("the Arty A7-100T", "a PYNQ-Z2"). A request that
names two boards, or a family that has several ("Arty A7"), is refused with the candidates; a board the agent cannot yet
write constraints for is refused with the reason. The catalogue and the trust labels are in ``boards/catalogue.yaml`` and
``docs/board_catalogue.md``.
"""

from __future__ import annotations

import argparse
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


def physical_order(board: str | None) -> dict[str, Any]:
    """``board.yaml``'s ``physical_order`` (brief 356): ``rows`` (``what``, ``left``, ``right``, ``from``) and ``not_stated`` (``row``, ``reason``). ``{}`` when the
    board has none."""
    f = cat.BOARDS / str(board) / "board.yaml"
    return ((yaml.safe_load(f.read_text()) or {}).get("physical_order") or {}) if f.is_file() else {}


def physical_order_note(board: str | None) -> str:
    """The board's rows of digits, LEDs, switches and buttons from left to right, as text for a role's request; "" when the board file says nothing. Built from
    ``board.yaml``, so no private prompt holds a board fact. Brief 356: a design scrolled its text the wrong way because nobody was told which digit is on the left."""
    po = physical_order(board)
    out = [f"- {r['what']}: leftmost {r['left']}, rightmost {r['right']} ({r['from']})" for r in po.get("rows") or []]
    if out:
        out.append("  The index changes by one from each position to the next. Words such as left, right, first character or most significant digit mean these positions, "
                   "unless the request says otherwise: then the request decides.")
    out += [f"- {n['row']}: the board file does not say which end is on the left ({n['reason']}). If the behaviour depends on it, it is an open question for the customer, "
            "not something to assume." for n in po.get("not_stated") or []]
    return "\n\nWHERE THE INDEXED PARTS ARE ON THIS BOARD, seen from the front (board.yaml physical_order):\n" + "\n".join(out) + "\n" if out else ""
