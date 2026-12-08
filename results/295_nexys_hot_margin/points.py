"""The sweep grids of brief 295 (see PREREG.md), built from brief 294's list of the clocks the MMCM can reach.

    python3 results/295_nexys_hot_margin/points.py          # prints both grids

Each point is (MHz, M, D, O). `grid(row)`: the three lowest points of brief 294's grid (the sanity steps), then
  add128: every reachable clock from 300 to 420 MHz;
  adcd:   brief 294's 1.5 %-thinned grid from 300 to 464 MHz.
"""
from __future__ import annotations

import importlib.util
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("pts294", HERE.parent / "294_nexys_timing_margin" / "points.py")
P294 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P294)

LO = Fraction(300)
HI = {"add128": Fraction(420), "adcd": Fraction(464)}
THIN = {"add128": Fraction(0), "adcd": Fraction(3, 200)}
SANITY = 3


def grid(row: str) -> list[tuple[float, int, int, int]]:
    cand = P294.candidates()
    out = [(f, *cand[Fraction(f).limit_denominator(1000)]) for f, *_ in P294.grid()[:SANITY]]
    kept: list[Fraction] = []
    for f in sorted(cand):
        if LO <= f <= HI[row] and (not kept or f / kept[-1] - 1 >= THIN[row]):
            kept.append(f)
    return out + [(float(f), *cand[f]) for f in kept]


if __name__ == "__main__":
    for row in ("add128", "adcd"):
        g = grid(row)
        print(row, len(g), "points")
        for f, m, d, o in g:
            print(f"  {f:9.3f} MHz  M {m:2d}  D {d:2d}  O {o:2d}  VCO {100 * m / d:7.1f}")
