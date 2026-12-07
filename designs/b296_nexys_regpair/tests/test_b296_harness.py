"""Brief 296: the registered-pair harness in simulation (Icarus Verilog).

Checks what the board results rest on: the MMCM's DRP sequence writes the registers the AMD Clocking Wizard's own tables and divide-count function
give, for every point of the sweep grid and for illegal requests; each of the four variants gives the same signature in two starts (the block is reset at each
start) and the variants differ; the stimulus reaches the block's paths (frames sent, events, hits); a seeded fault on the transmit byte changes the signature and
only the transmit sub-signature; the igmp frames' checksums are right and the generated ROM is current.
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
RES = ROOT / "results" / "296_nexys_registered_margin"
D = ROOT / "designs" / "b296_nexys_regpair"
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
    return _load(RES / "reference.py", "ref296")


@pytest.fixture(scope="module")
def pts():
    return _load(RES / "points.py", "pts296")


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


def _sim(block, impl, ncyc, fault=0):
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "sim"
        subprocess.run(["iverilog", "-g2012", "-s", "m6_core_tb", f"-Pm6_core_tb.NCYC={ncyc}", f"-Pm6_core_tb.BLOCK={block}", f"-Pm6_core_tb.IMPL_SEL={impl}",
                        f"-Pm6_core_tb.FAULT={fault}", "-o", str(exe), str(ROOT / "designs/b296_nexys_regpair/tb/m6_core_tb.sv"), *[str(ROOT / f) for f in _rtl()]],
                       check=True, capture_output=True)
        return subprocess.run(["vvp", str(exe)], check=True, capture_output=True, text=True).stdout


def _rtl():
    return ["designs/b296_nexys_regpair/rtl/m6_core.sv", "designs/b296_nexys_regpair/rtl/m6_wrap_arp.sv", "designs/b296_nexys_regpair/rtl/m6_wrap_igmp.sv",
            "designs/b296_nexys_regpair/rtl/m6_igmp_rom.sv", "ip_lib/arp_responder/rtl/arp_responder.sv", "ip_lib/igmp_join/rtl/igmp_join.sv"]


def _lines(out):
    sims = [ln for ln in out.splitlines() if ln.startswith("M6-SIM")]
    stim = next(ln for ln in out.splitlines() if ln.startswith("M6-STIM"))
    key = lambda ln: re.search(r"sig=(\w+) nfold=(\d+) .* sub=(\w+) (\w+) (\w+)", ln).groups()   # noqa: E731
    return key(sims[0]), key(sims[1]), dict(re.findall(r"(\w+)=(\d+)", stim))


@pytest.mark.parametrize("block,impl", [(3, 0), (3, 1), (4, 0), (4, 1)])
def test_two_starts_agree_and_stimulus_reaches_the_block(block, impl):
    first, second, stim = _lines(_sim(block, impl, 6000))
    assert first == second, "the block must be reset at each start so that a run repeats"
    assert int(first[1]) == 6000 + 128
    assert int(stim["tx_frames"]) > 0 and int(stim["events"]) > 0
    if block == 3:
        assert int(stim["lk_hits"]) > 0


def test_variants_differ_and_blocks_differ():
    sigs = {(b, i): _lines(_sim(b, i, 4000))[0][0] for b in (3, 4) for i in (0, 1)}
    assert len(set(sigs.values())) == 4, sigs


@pytest.mark.parametrize("block", [3, 4])
def test_seeded_fault_changes_signature_and_only_the_transmit_group(block):
    good = _lines(_sim(block, 0, 6000))[0]
    bad = _lines(_sim(block, 0, 6000, fault=1))[0]
    assert good[0] != bad[0]
    assert good[4] != bad[4]                              # sub0: the transmit stream
    assert good[2:4] == bad[2:4]                          # the other groups are not touched


def test_igmp_frames_have_right_checksums_and_the_rom_is_current():
    sys.path.insert(0, str(D))
    try:
        gen = _load(D / "gen_igmp_frames.py", "gen296")
    finally:
        sys.path.remove(str(D))
    for f in gen.frames():
        assert len(f) == 42 and gen.csum(f[14:34]) == 0 and gen.csum(f[34:42]) == 0
    assert (D / "rtl/m6_igmp_rom.sv").read_text() == gen.text()
