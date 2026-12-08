"""The sweep grid of brief 296 (see PREREG.md): every achievable test clock 100 MHz * M / (D * O) from 100 to 464 MHz, thinned so that
each kept frequency is at least 1.5 % above the previous one. Each point is (M, D, O): MMCM multiplier, input divider, CLKOUT0 divider.

    python3 results/296_nexys_registered_margin/points.py          # prints the grid
"""
from __future__ import annotations

from fractions import Fraction

F_MIN, F_MAX, THIN = Fraction(100), Fraction(464), Fraction(3, 200)   # MHz, MHz, 1.5 %
VCO_MIN, VCO_MAX = 600, 1200                                          # MHz, MMCM at speed grade -1


def candidates() -> dict[Fraction, tuple[int, int, int]]:
    """Every achievable frequency (MHz, exact) with its preferred (M, D, O): smallest D, then highest VCO."""
    best: dict[Fraction, tuple[tuple[int, Fraction], tuple[int, int, int]]] = {}
    for d in range(1, 11):
        for m in range(2, 65):
            vco = Fraction(100 * m, d)
            if not (VCO_MIN <= vco <= VCO_MAX):
                continue
            for o in range(2, 64):
                f = vco / o
                if F_MIN <= f <= F_MAX:
                    key = (d, -vco)
                    if f not in best or key < best[f][0]:
                        best[f] = (key, (m, d, o))
    return {f: v[1] for f, v in best.items()}


def grid() -> list[tuple[float, int, int, int]]:
    cand = candidates()
    kept: list[Fraction] = []
    for f in sorted(cand):
        if not kept or f / kept[-1] - 1 >= THIN:
            kept.append(f)
    return [(float(f), *cand[f]) for f in kept]


if __name__ == "__main__":
    g = grid()
    print(len(g), "points")
    for f, m, d, o in g:
        print(f"{f:9.3f} MHz  M {m:2d}  D {d:2d}  O {o:2d}  VCO {100 * m / d:7.1f}")
