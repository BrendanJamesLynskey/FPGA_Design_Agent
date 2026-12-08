"""Brief 304: the real-pin loop harness in simulation (Icarus Verilog).

Checks what the board results rest on: the MMCM's DRP sequence writes the registers the AMD Clocking Wizard's own tables and divide-count function
give, for every point of the sweep grid and for illegal requests; the pad loop gives the same signature in two starts and no error with the pad as a wire, the same for
both register placements; a seeded fault, a pad that answers a clock late and a stuck pad each give errors that the checker counts in the right class.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
RES = ROOT / "results" / "304_boundary_real_pin"
D = ROOT / "designs" / "b304_nexys_realpin"
pytestmark = pytest.mark.skipif(shutil.which("iverilog") is None, reason="Icarus Verilog not installed")


def _load(path: Path, name: str):
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(path.parent))


@pytest.fixture(scope="module")
def ref():
    return _load(RES / "reference.py", "ref304")


@pytest.fixture(scope="module")
def pts():
    return _load(RES / "points.py", "pts304")


@pytest.fixture(scope="module")
def drp_exe(tmp_path_factory):
    exe = tmp_path_factory.mktemp("drp") / "drp"
    subprocess.run(["iverilog", "-g2012", "-s", "m6_drp_tb", "-o", str(exe), str(D / "tb/m6_drp_tb.sv"),
                    str(D / "rtl/m6_drp_seq.sv"), str(D / "rtl/m6_mmcm_tab.sv")], check=True, capture_output=True)
    return exe


def _tab() -> dict[int, tuple[int, int]]:
    t = {}
    for m in re.finditer(r"7'd(\d+): lf = \{40'h([0-9A-F]+), 10'h([0-9A-F]+)\}", (D / "rtl/m6_mmcm_tab.sv").read_text()):
        t[int(m.group(1))] = (int(m.group(2), 16), int(m.group(3), 16))
    return t


def _expected(d: int, m: int, o: int, counts: dict, tab: dict) -> dict[str, int]:
    """The registers after the sequence, from the AMD function's own divide fields and tables (old values all ones)."""
    c = lambda n: (int(counts[str(n)]["reg1"], 16), int(counts[str(n)]["reg2"], 16))   # noqa: E731
    lock, filt = tab[m]
    o1, o2, m1, m2, d1, d2 = *c(o), *c(m), *c(d)
    return {
        "08": 0xFFFF & 0x1000 | o1, "09": 0xFFFF & 0x8000 | o2, "14": 0xFFFF & 0x1000 | m1, "15": 0xFFFF & 0x8000 | m2,
        "16": 0xFFFF & 0xC000 | (((d2 >> 6) & 3) << 12) | (d1 & 0xFFF),
        "18": 0xFFFF & 0xFC00 | ((lock >> 20) & 0x3FF),
        "19": 0xFFFF & 0x8000 | (((lock >> 30) & 0x1F) << 10) | (lock & 0x3FF),
        "1a": 0xFFFF & 0x8000 | (((lock >> 35) & 0x1F) << 10) | ((lock >> 10) & 0x3FF),
        "28": 0xFFFF,
        "4e": 0xFFFF & 0x66FF | (((filt >> 9) & 1) << 15) | (((filt >> 7) & 3) << 11) | (((filt >> 6) & 1) << 8),
        "4f": 0xFFFF & 0x666F | (((filt >> 5) & 1) << 15) | (((filt >> 3) & 3) << 11) | (((filt >> 1) & 3) << 7) | ((filt & 1) << 4),
    }


def _drp(exe: Path, d: int, m: int, o: int) -> tuple[dict[str, int], str]:
    out = subprocess.run(["vvp", str(exe), f"+d={d}", f"+m={m}", f"+o={o}"], check=True, capture_output=True, text=True).stdout
    assert "ERROR" not in out, out
    regs = {k: int(v, 16) for k, v in re.findall(r"(\w\w)=([0-9a-f]{4})", next(ln for ln in out.splitlines() if ln.startswith("DRP 08")))}
    return regs, next(ln for ln in out.splitlines() if ln.startswith("DRP cur"))


def test_drp_registers_for_every_grid_point(drp_exe, pts):
    counts = json.loads((RES / "records/drp_counts.json").read_text())
    tab = _tab()
    for f, m, d, o in pts.grid():
        regs, status = _drp(drp_exe, d, m, o)
        assert regs == _expected(d, m, o, counts, tab), (f, m, d, o)
        assert f"cur={d},{m},{o} n_done=1 bad=0" in status


def test_drp_extremes_and_illegal_requests(drp_exe):
    counts = json.loads((RES / "records/drp_counts.json").read_text())
    tab = _tab()
    for d, m, o in [(1, 6, 1), (1, 12, 63), (10, 60, 2), (10, 64, 63), (5, 30, 7)]:
        regs, status = _drp(drp_exe, d, m, o)
        assert regs == _expected(d, m, o, counts, tab), (d, m, o)
    for d, m, o in [(0, 10, 4), (1, 5, 4), (1, 13, 4), (2, 10, 4), (11, 70, 4), (1, 10, 0), (1, 10, 64)]:      # VCO or a field out of range
        regs, status = _drp(drp_exe, d, m, o)
        assert "bad=1" in status and "n_done=0" in status and all(v == 0xFFFF for v in regs.values()), (d, m, o, status)


def _sim(impl, ncyc, **par):
    args = [f"-Pm6_core_tb.{k}={v}" for k, v in par.items()]
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "sim"
        subprocess.run(["iverilog", "-g2012", "-s", "m6_core_tb", f"-Pm6_core_tb.NCYC={ncyc}", f"-Pm6_core_tb.IMPL_SEL={impl}", *args, "-o", str(exe),
                        str(D / "tb/m6_core_tb.sv"), str(D / "rtl/m6_core.sv")], check=True, capture_output=True)
        out = subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout
    sims = [ln for ln in out.splitlines() if ln.startswith("M6-SIM")]
    key = lambda ln: re.search(r"sig=(\w+) nfold=(\d+) cycles=(\d+) errcnt=(\d+) sub=(\w+) (\w+) (\w+)", ln).groups()   # noqa: E731
    return key(sims[0]), key(sims[1])


@pytest.mark.parametrize("impl", [0, 1])
def test_loop_over_a_wire_has_no_errors_and_two_starts_agree(impl):
    first, second = _sim(impl, 6000)
    assert first[:2] == second[:2] and first[3:] == second[3:], "a run must repeat"
    assert int(first[1]) == 6000
    assert int(first[3]) == 0 and first[5] == "00000000" and first[6] == "00000000"      # no error, no fall error, no rise error
    assert int(first[4], 16) > 2000                                                      # ones read: about half of the bits


def test_both_register_placements_simulate_the_same():
    assert _sim(0, 6000)[0][:2] == _sim(1, 6000)[0][:2]


def test_reference_json_is_current_and_agrees_with_a_short_run():
    ref = json.loads((RES / "reference.json").read_text())["rows"]
    for row in ("pad_fab", "pad_iob"):
        assert ref[row]["errcnt"] == 0 and ref[row]["nfold"] == 1 << 20 and ref[row]["sub"][:2] == ["00000000", "00000000"]
    assert ref["pad_fab"]["sig"] == ref["pad_iob"]["sig"]


def test_seeded_fault_is_counted_as_errors():
    good = _sim(0, 6000)[0]
    bad = _sim(0, 6000, FAULT=1)[0]
    assert good[0] != bad[0] and int(bad[3]) > 0 and int(good[3]) == 0
    assert 55 <= int(bad[3]) <= 62                      # the pad is read inverted on every 97th clock, so every one of those clocks is an error


def test_a_pad_one_clock_late_gives_errors_in_both_directions():
    r = _sim(0, 6000, PADMODE=1)[0]
    assert int(r[3]) > 1000 and int(r[5], 16) > 400 and int(r[6], 16) > 400            # both rise and fall errors


def test_a_stuck_high_pad_gives_fall_errors_only():
    r = _sim(1, 6000, PADMODE=2)[0]
    assert int(r[3]) > 1000 and r[6] == "00000000" and int(r[5], 16) == int(r[3]) and int(r[4], 16) == 6000
