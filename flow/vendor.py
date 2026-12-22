#!/usr/bin/env python3
"""Which vendor's flow builds a design (brief 351).

    python3 flow/vendor.py designs/<name>        # prints vivado or quartus

The board file says it: ``flow: quartus`` in ``boards/<board>/board.yaml`` sends the design to the Quartus back end
(``flow/quartus/run_quartus.sh``). A board without the key, and a design whose board cannot be found from its build.yaml, is
built by Vivado, so every design that existed before brief 351 is dispatched exactly as before. ``flow/run_vivado.sh`` calls this
first and hands a Quartus design over before it looks for Vivado.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
VENDORS = ("vivado", "quartus")


def vendor_for_board(board: str | None) -> str:
    """The flow named by the board file (``flow:``), ``vivado`` when the key is absent or there is no board."""
    if not board:
        return "vivado"
    f = ROOT / "boards" / board / "board.yaml"
    if not f.is_file():
        return "vivado"
    v = str((yaml.safe_load(f.read_text()) or {}).get("flow") or "vivado")
    if v not in VENDORS:
        raise ValueError(f"boards/{board}/board.yaml: flow {v!r} is not one of {VENDORS}")
    return v


def board_of(cfg: dict) -> str | None:
    """build.yaml's ``board``, else the board whose part it names (flow/prepare.py board_for)."""
    try:
        from flow.prepare import board_for
    except ImportError:                     # run as a script: flow/ itself is on sys.path
        from prepare import board_for       # type: ignore[no-redef]
    return board_for(cfg) if cfg.get("board") or cfg.get("part") else None


def vendor_for_design(design: Path) -> str:
    cfg = yaml.safe_load((Path(design) / "build.yaml").read_text()) or {}
    return vendor_for_board(board_of(cfg))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: flow/vendor.py <design dir>", file=sys.stderr)
        return 2
    print(vendor_for_design(Path(argv[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
