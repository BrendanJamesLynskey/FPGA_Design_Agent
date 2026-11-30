"""Brief 250: how Vivado 2026.1 treats clock groups that name the clocks of an MMCM by a way that does not resolve to them, and what
flow/exceptions_check.py says about each. The fixtures (flow/tests/fixtures/clock_group_objects/) are one MMCM making a 100 MHz and a 150 MHz clock
from a 100 MHz input and one unsynchronised crossing between them; golden/ holds the reports and the filtered log (log_filtered.txt) of each variant
(``run_all.sh`` makes them, one Vivado per variant, out of context on xc7a100tcsg324-1).

Measured, Vivado 2026.1:
- groups naming nets or clocks that do not exist: CRITICAL WARNING 12-4739 and 18-4644 (or 12-5201 when one group still resolves), no exception
  created, the crossing stays timed;
- groups naming the primary input clock only (``get_clocks clk_in``, or ``-of_objects [get_ports clk_in]``): accepted without a Critical Warning,
  the rows are "Non-existent path" and the crossing between the MMCM's clocks stays ``Clean / Timed`` with a 3.33 ns setup window;
- groups naming the MMCM output pins: the crossing is ``Ignored / Asynchronous Groups``.
The exceptions gate already fails the first two (EXC-XDC-MSG, EXC-IGNORED), and the last as TIMING-47 (the outputs of one MMCM are synchronous): no gap.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import exceptions_check as E  # noqa: E402
from flow import gates  # noqa: E402

FX = Path(__file__).resolve().parent / "fixtures" / "clock_group_objects"


def verdict(name: str, tmp_path: Path) -> tuple[bool, set[str]]:
    d = tmp_path / name
    d.mkdir()
    for f in (FX / "golden" / name).iterdir():
        if f.name != "log_filtered.txt":
            (d / f.name).write_text(f.read_text())
    (d / "vivado.log").write_text((FX / "golden" / name / "log_filtered.txt").read_text())      # *.log is git-ignored: stored as .txt
    r = E.evaluate(d, "synth", [FX / "xdc" / "cgo.clocks.xdc", FX / "xdc" / f"{name}.xdc"])
    return bool(r["pass"]), {f["rule"] for f in r["failures"]}


def test_the_gate_verdict_of_each_way_of_naming_the_clocks(tmp_path: Path) -> None:
    assert verdict("cgo_g0", tmp_path) == (True, set())                            # no group: nothing to say (the crossing is timed)
    assert verdict("cgo_g1", tmp_path) == (False, {"EXC-XDC-MSG"})                  # nets that do not exist
    assert verdict("cgo_g2", tmp_path) == (False, {"EXC-XDC-MSG"})                  # one group resolves, the other does not (12-5201: one group left)
    assert verdict("cgo_g3", tmp_path) == (False, {"EXC-XDC-MSG"})                  # clock names that do not exist
    assert verdict("cgo_g5", tmp_path) == (False, {"EXC-IGNORED"})                  # the primary only
    assert verdict("cgo_g6", tmp_path) == (False, {"EXC-IGNORED"})                  # the primary and one MMCM output
    assert verdict("cgo_g4", tmp_path) == (False, {"TIMING-47"})                    # right objects, wrong idea: one MMCM's outputs are synchronous


def test_primary_only_groups_leave_the_mmcm_crossing_timed() -> None:
    def row(name: str) -> dict[str, str]:
        rows = gates.parse_clock_interaction((FX / "golden" / name / "clock_interaction_synth.rpt").read_text())
        return next(r for r in rows if (r["from"], r["to"]) == ("o0", "o1"))
    assert "Asynchronous Groups" in row("cgo_g4")["constraints"] and row("cgo_g4")["classification"] == "Ignored"
    for n in ("cgo_g5", "cgo_g6", "cgo_g0"):
        assert row(n)["constraints"] == "Timed", n
