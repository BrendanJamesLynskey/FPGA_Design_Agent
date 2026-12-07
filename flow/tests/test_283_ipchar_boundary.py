"""Brief 283: the characterisation runner records whether the worst path sits at a port, and keeps the figures measured before the boundary was timed."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from flow import ipchar  # noqa: E402

REGISTERED_VARIANTS = {"word_reg", "byte_reg", "reg_in", "reg_cfg", "dsp_bram_reg", "dist_ram_reg", "serial_reg", "bram_reg", "lut_reg", "lutram_reg"}   # brief 286

RPT = """Timing Report

Slack (MET) :             1.234ns  (required time - arrival time)
  Source:                 {sp}
  Destination:            {ep}
  Path Group:             clk
"""


def _wd(tmp_path, sp, ep):
    (tmp_path / "timing_worst_setup.rpt").write_text(RPT.format(s="x", sp=sp, ep=ep))
    return tmp_path


def test_worst_path_port_reads_start_and_end(tmp_path):
    reg = "acc_reg[3]/C\n                            (rising edge-triggered cell FDRE clocked by clk  {rise@0.000ns fall@2.000ns})"
    inp = "din[3]\n                            (input port clocked by fda_io_ref  {rise@0.000ns fall@2.000ns})"
    out = "dout[3]\n                            (output port clocked by fda_io_ref)"
    assert ipchar.worst_path_port(_wd(tmp_path, reg, "acc_reg[4]/D\n                            (rising edge-triggered cell FDRE clocked by clk)")) == "none"
    assert ipchar.worst_path_port(_wd(tmp_path, inp, "acc_reg[4]/D\n                            (rising edge-triggered cell FDRE clocked by clk)")) == "input"
    assert ipchar.worst_path_port(_wd(tmp_path, reg, out)) == "output"
    assert ipchar.worst_path_port(_wd(tmp_path, inp, out)) == "input and output"
    assert ipchar.worst_path_port(tmp_path / "missing") == "none"


def test_char_files_keep_the_pre_boundary_figures():
    """Every re-measured row carries before_boundary with the old WNS, and the file says the boundary was timed."""
    for f in Path(__file__).resolve().parents[2].glob("ip_lib/*/char/*.json"):
        d = json.loads(f.read_text())
        if "boundary" not in d:
            continue
        assert d["boundary"]["timed"] is True and "boundary timed" in d["flow"], f
        for r in d["results"]:
            assert r["worst_path_port"] in ("none", "input", "output", "input and output"), (f, r["variant"])
            if "before_boundary" in r:       # brief 286: rows of a registered variant were never measured with the ports unconstrained
                assert "wns_ns" in r["before_boundary"], (f, r["variant"])
            else:
                assert r["variant"] in REGISTERED_VARIANTS, (f, r["variant"])


def test_k26_rows_keep_the_pre_buffer_figures():
    """Brief 292: every K26 row carries before_clock_source with the figures measured before the clock buffer was modelled; the file names the site."""
    files = list(Path(__file__).resolve().parents[2].glob("ip_lib/*/char/xck26-*.json"))
    assert len(files) == 6
    for f in files:
        d = json.loads(f.read_text())
        assert d["clock_source"] == {"site": "BUFGCE_X0Y24", "family": "k26"} and "HD.CLK_SRC BUFGCE_X0Y24" in d["flow"], f
        for r in d["results"]:
            assert {"wns_ns", "fmax_mhz", "lut", "ff", "date"} <= set(r["before_clock_source"]), (f, r["variant"])
            if "before_boundary" in r:                  # rows of a registered variant (brief 286) were never measured with the ports unconstrained
                assert "wns_ns" in r["before_boundary"], (f, r["variant"])
