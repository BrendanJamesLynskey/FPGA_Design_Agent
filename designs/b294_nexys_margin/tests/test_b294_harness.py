"""Brief 294: the timing-margin harness in simulation (Icarus Verilog).

Checks what the board results rest on: the MMCM's DRP sequence writes the registers the AMD Clocking Wizard's own tables and divide-count function
give, for every point of the sweep grid and for illegal requests; add128's RTL equals an independent Python model; the on-chip comparison and
the signature both notice a wrong sum (seeded fault), and name the bit; the adc_histogram path of this core equals brief 293's.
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
RES = ROOT / "results" / "294_nexys_timing_margin"
D = ROOT / "designs" / "b294_nexys_margin"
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
    return _load(RES / "reference.py", "ref294")


@pytest.fixture(scope="module")
def pts():
    return _load(RES / "points.py", "pts294")


@pytest.fixture(scope="module")
def drp_exe(tmp_path_factory):
    exe = tmp_path_factory.mktemp("drp") / "drp"
    subprocess.run(["iverilog", "-g2012", "-s", "m4_drp_tb", "-o", str(exe), str(D / "tb/m4_drp_tb.sv"),
                    str(D / "rtl/m4_drp_seq.sv"), str(D / "rtl/m4_mmcm_tab.sv")], check=True, capture_output=True)
    return exe


def _tab() -> dict[int, tuple[int, int]]:
    t = {}
    for m in re.finditer(r"7'd(\d+): lf = \{40'h([0-9A-F]+), 10'h([0-9A-F]+)\}", (D / "rtl/m4_mmcm_tab.sv").read_text()):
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


def test_add_rtl_equals_python_model(ref):
    for n in (1000, 4096, 9001):
        r = ref.simulate("add128", n)
        sig, nf = ref.add_model(n)
        assert (r["sig"], r["nfold"]) == (f"{sig:08x}", nf)
        assert r["errcnt"] == 0 and int(r["errmask"], 16) == 0
        assert r["cycles_to_done"] < n + 40


def test_seeded_fault_is_seen_by_comparison_and_signature(ref):
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "sim"
        srcs = [str(ROOT / f) for f in ref.RTL["add128"]]
        subprocess.run(["iverilog", "-g2012", "-s", "m4_core_tb", "-Pm4_core_tb.NCYC=4096", "-Pm4_core_tb.FAULT=1", "-o", str(exe),
                        str(ROOT / ref.TB), *srcs], check=True, capture_output=True)
        out = subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout
    m = re.search(r"sig=(\w+) nfold=(\d+) cycles=\d+ errcnt=(\d+) errmask=(\w+)", out)
    good_sig, _ = ref.add_model(4096)
    assert m.group(1) != f"{good_sig:08x}"
    assert int(m.group(3)) == 43 and int(m.group(4), 16) == 1 << 100


def test_adc_path_equals_brief_293(ref):
    r = ref.simulate("adcd", 6000)
    sys.path.insert(0, str(ROOT / "results/293_nexys_fmax_validation"))
    try:
        r293 = _load(ROOT / "results/293_nexys_fmax_validation/reference.py", "ref293").simulate("adcd", 6000)
    finally:
        sys.path.remove(str(ROOT / "results/293_nexys_fmax_validation"))
    assert (r["sig"], r["nfold"]) == (r293["sig"], r293["nfold"])
