"""Brief 271: an out-of-context run models the global buffer on the clock by default (HD.CLK_SRC), for the parts it was measured on."""
from pathlib import Path

import pytest

from flow import arith_pareto, ipchar, ooc_clock_src as oc


def test_site_for_measured_families_and_none_elsewhere(monkeypatch):
    monkeypatch.delenv(oc.ENV, raising=False)
    assert oc.site("xc7a100tcsg324-1") == "BUFGCTRL_X0Y16"
    assert oc.site("xc7z020clg484-1") == "BUFGCTRL_X0Y16"
    assert oc.site("xczu3eg-sfvc784-2-e") is None          # not measured: no property, as before
    assert oc.site("xck26-sfvc784-2LV-c") == "BUFGCE_X0Y24"   # brief 289: UltraScale+ has BUFGCE sites, not BUFGCTRL_X0Y16
    assert oc.site("") is None


def test_environment_override(monkeypatch):
    monkeypatch.setenv(oc.ENV, "none")
    assert oc.site("xc7a100tcsg324-1") is None
    monkeypatch.setenv(oc.ENV, "BUFGCTRL_X0Y3")
    assert oc.site("xc7a100tcsg324-1") == "BUFGCTRL_X0Y3"
    assert oc.site("xczu3eg-sfvc784-2-e") == "BUFGCTRL_X0Y3"


def test_ipchar_jobs_file_carries_the_site(tmp_path, monkeypatch):
    monkeypatch.delenv(oc.ENV, raising=False)
    j = [{"block": "b", "wd": tmp_path / "w", "top": "t", "clock_ns": 20.0, "generics": {}, "sources": ["a.sv"]}]
    ipchar.write_jobs(j, "xc7a100tcsg324-1", tmp_path / "jobs.tcl")
    assert "set ipchar(clk_src) {BUFGCTRL_X0Y16}" in (tmp_path / "jobs.tcl").read_text()
    monkeypatch.setenv(oc.ENV, "none")
    ipchar.write_jobs(j, "xc7a100tcsg324-1", tmp_path / "jobs2.tcl")
    assert "set ipchar(clk_src) {}" in (tmp_path / "jobs2.tcl").read_text()
    t = (ipchar.ROOT / "flow" / "ipchar.tcl").read_text()
    assert "HD.CLK_SRC $ipchar(clk_src)" in t and t.index("synth_design -top") < t.index("HD.CLK_SRC $")     # after synthesis: the port exists only then


def test_arith_pareto_tcl_sets_the_property_after_synthesis():
    t = arith_pareto.TCL.format(threads=1, part="xc7a100tcsg324-1", clock=10.0, jobs="a b", clk_src="BUFGCTRL_X0Y16", io_frac=0.25, io_ref="insertion", boundary_tcl="/x/ooc_boundary.tcl")
    assert "set clk_src {BUFGCTRL_X0Y16}" in t and t.index("synth_design -top") < t.index("HD.CLK_SRC $")


# ---- brief 274: boundary delays for block-alone runs ----------------------------------------------------------------
def test_io_fraction_default_and_setting(monkeypatch):
    monkeypatch.delenv(oc.ENV_IO, raising=False)
    assert oc.io_fraction() == oc.DEFAULT_IO_FRACTION == 0.25
    monkeypatch.setenv(oc.ENV_IO, "0.4")
    assert oc.io_fraction() == 0.4
    for off in ("0", "none", "NONE"):
        monkeypatch.setenv(oc.ENV_IO, off)
        assert oc.io_fraction() == 0.0
    monkeypatch.setenv(oc.ENV_IO, "1.2")
    with pytest.raises(ValueError):
        oc.io_fraction()


def test_ipchar_jobs_file_carries_the_fraction_and_tcl_sets_the_delays(tmp_path, monkeypatch):
    j = [{"block": "b", "wd": tmp_path / "w", "top": "t", "clock_ns": 20.0, "generics": {}, "sources": ["a.sv"]}]
    monkeypatch.delenv(oc.ENV_IO, raising=False)
    ipchar.write_jobs(j, "xc7a100tcsg324-1", tmp_path / "j.tcl")
    assert "set ipchar(io_frac) 0.25" in (tmp_path / "j.tcl").read_text()
    monkeypatch.setenv(oc.ENV_IO, "0")
    ipchar.write_jobs(j, "xc7a100tcsg324-1", tmp_path / "j0.tcl")
    assert "set ipchar(io_frac) 0.0" in (tmp_path / "j0.tcl").read_text()
    t = (ipchar.ROOT / "flow" / "ipchar.tcl").read_text()
    assert "if {$ipchar(io_frac) > 0}" in t and "ooc_boundary $clkport $clock_ns $ipchar(io_frac) $ipchar(io_ref)" in t
    assert t.index("synth_design -top") < t.index("ooc_boundary $clkport")      # ports exist only after synthesis
    b = (ipchar.ROOT / "flow" / "ooc_boundary.tcl").read_text()
    assert "set_input_delay -clock $refclk" in b and "set_output_delay -clock $refclk" in b
    assert 'NAME != $clkport' in b                                              # the clock port gets no delay


def test_arith_pareto_tcl_has_the_delays_and_the_setting_is_honoured(monkeypatch):
    t = arith_pareto.TCL.format(threads=1, part="xc7a100tcsg324-1", clock=10.0, jobs="a b", clk_src="BUFGCTRL_X0Y16", io_frac=0.25, io_ref="insertion", boundary_tcl="/x/ooc_boundary.tcl")
    assert "set io_frac 0.25" in t and "ooc_boundary clk $clock_ns $io_frac $io_ref" in t
    assert t.index("synth_design -top") < t.index("ooc_boundary clk")
    monkeypatch.setenv(oc.ENV_IO, "none")
    assert oc.io_fraction() == 0.0


def test_board_tops_carry_no_boundary_delays_of_this_kind():
    for f in ("build.tcl", "build_xdc.tcl"):
        p = ipchar.ROOT / "flow" / f
        if p.exists():
            assert "io_frac" not in p.read_text() and "ooc_clock_src" not in p.read_text()


def test_274_fixture_records_match_their_golden_reports():
    """The numbers in results/274_ooc_boundary_delays are those of the saved Vivado 2026.1 reports (no Vivado run here)."""
    import json
    import re
    from pathlib import Path
    r = Path(ipchar.ROOT) / "results" / "274_ooc_boundary_delays"
    rec = json.loads((r / "records" / "fixtures_10ns.json").read_text())["runs"]
    for name, v in rec.items():
        txt = (r / "golden" / f"{name}_worst_output.rpt").read_text()
        m = re.search(r"Slack \((?:MET|VIOLATED)\)\s*:\s*(-?[\d.]+)ns", txt)
        if v["output_path_slack_ns"] is None:
            assert m is None and "Slack:                    inf" in txt         # ports unconstrained: the path is never timed
        else:
            assert m and float(m.group(1)) == v["output_path_slack_ns"]
            assert float(re.search(r"Clock Path Skew:\s*(-?[\d.]+)ns", txt).group(1)) == v["output_path_skew_ns"]
    # the gate costs about the buffer delay: (a) against (b) and (c), on the same constraint
    a = rec["gated_out_on"]["output_path_slack_ns"]
    for other in ("gated_rereg_on", "ce_only_on"):
        assert 1.5 < rec[other]["output_path_slack_ns"] - a < 2.5


# ---- brief 276: boundary delays measured from the block's own clock insertion ----------------------------------------
def test_io_reference_default_and_setting(monkeypatch):
    monkeypatch.delenv(oc.ENV_REF, raising=False)
    assert oc.io_reference() == oc.DEFAULT_IO_REF == "insertion"
    for v, want in (("clk", "clk"), ("CLK", "clk"), ("Insertion", "insertion"), ("1.6", "1.6"), ("0", "0.0")):
        monkeypatch.setenv(oc.ENV_REF, v)
        assert oc.io_reference() == want
    for bad in ("-1", "fast"):
        monkeypatch.setenv(oc.ENV_REF, bad)
        with pytest.raises(ValueError):
            oc.io_reference()


def test_jobs_file_carries_the_reference_and_the_proc_file(tmp_path, monkeypatch):
    j = [{"block": "b", "wd": tmp_path / "w", "top": "t", "clock_ns": 20.0, "generics": {}, "sources": ["a.sv"]}]
    monkeypatch.delenv(oc.ENV_REF, raising=False)
    ipchar.write_jobs(j, "xc7a100tcsg324-1", tmp_path / "j.tcl")
    txt = (tmp_path / "j.tcl").read_text()
    assert "set ipchar(io_ref) insertion" in txt and f"set ipchar(boundary_tcl) {{{oc.tcl_boundary_file()}}}" in txt
    assert Path(oc.tcl_boundary_file()).is_file()
    monkeypatch.setenv(oc.ENV_REF, "clk")                                       # fall back to brief 274's behaviour
    ipchar.write_jobs(j, "xc7a100tcsg324-1", tmp_path / "j2.tcl")
    assert "set ipchar(io_ref) clk" in (tmp_path / "j2.tcl").read_text()


def test_boundary_proc_models_the_insertion_with_a_virtual_clock():
    b = (ipchar.ROOT / "flow" / "ooc_boundary.tcl").read_text()
    assert "proc ooc_boundary" in b and "create_clock -name $refclk -period $clock_ns" in b      # virtual: no port or pin
    assert "set_clock_latency -source $ins" in b and "STARTPOINT_CLOCK_DELAY" in b
    assert b.index("set_clock_latency -source") < b.index("set_input_delay")                     # the reference exists before it is used
    assert 'if {$ref ne "clk"}' in b                                                             # "clk" keeps brief 274's constraints


def test_arith_pareto_export_carries_reference_and_proc_file(tmp_path, monkeypatch):
    t = arith_pareto.TCL.format(threads=1, part="xc7a100tcsg324-1", clock=10.0, jobs="a b", clk_src="BUFGCTRL_X0Y16", io_frac=0.25, io_ref="clk", boundary_tcl="/x/b.tcl")
    assert "set io_ref clk" in t and "set boundary_tcl {/x/b.tcl}" in t


def test_board_tops_do_not_source_the_boundary_proc():
    for f in ("build.tcl", "build_xdc.tcl"):
        p = ipchar.ROOT / "flow" / f
        if p.exists():
            assert "ooc_boundary" not in p.read_text()


def test_276_records_match_their_golden_reports():
    """results/276_ooc_output_delay_insertion: the numbers are those of the saved Vivado 2026.1 reports (no Vivado run here)."""
    import json
    r = Path(ipchar.ROOT) / "results" / "276_ooc_output_delay_insertion"
    rec = json.loads((r / "records" / "fixtures_10ns.json").read_text())["runs"]
    import re
    for name, v in rec.items():
        txt = (r / "golden" / f"{name}_worst_output.rpt").read_text()
        assert float(re.search(r"Slack \((?:MET|VIOLATED)\)\s*:\s*(-?[\d.]+)ns", txt).group(1)) == v["output_path_slack_ns"]
        sk = re.search(r"Clock Path Skew:\s*(-?[\d.]+)ns", txt)
        assert (float(sk.group(1)) if sk else 0.0) == v["output_path_skew_ns"]       # no skew line: exactly zero
    # the method removes the clock insertion from the output paths: skew 0 on the two ungated outputs, and the gate costs the same as before
    for f in ("gated_rereg", "ce_only"):
        assert rec[f"{f}_ins"]["output_path_skew_ns"] == 0.0
        assert 1.5 < rec[f"{f}_ins"]["output_path_slack_ns"] - rec[f"{f}_on"]["output_path_slack_ns"] < 1.8
    a = rec["gated_out_ins"]["output_path_slack_ns"]
    for other in ("gated_rereg_ins", "ce_only_ins"):
        assert 1.8 < rec[other]["output_path_slack_ns"] - a < 2.1
    # the 274 rows are reproduced by the 274 method
    old = json.loads((Path(ipchar.ROOT) / "results" / "274_ooc_boundary_delays" / "records" / "fixtures_10ns.json").read_text())["runs"]
    for f in ("gated_out", "gated_rereg", "ce_only"):
        assert rec[f"{f}_on"]["output_path_slack_ns"] == old[f"{f}_on"]["output_path_slack_ns"]
