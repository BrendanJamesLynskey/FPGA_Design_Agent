"""Brief 271: an out-of-context run models the global buffer on the clock by default (HD.CLK_SRC), for the parts it was measured on."""
import pytest

from flow import arith_pareto, ipchar, ooc_clock_src as oc


def test_site_for_measured_families_and_none_elsewhere(monkeypatch):
    monkeypatch.delenv(oc.ENV, raising=False)
    assert oc.site("xc7a100tcsg324-1") == "BUFGCTRL_X0Y16"
    assert oc.site("xc7z020clg484-1") == "BUFGCTRL_X0Y16"
    assert oc.site("xczu3eg-sfvc784-2-e") is None          # not measured: no property, as before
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
    t = arith_pareto.TCL.format(threads=1, part="xc7a100tcsg324-1", clock=10.0, jobs="a b", clk_src="BUFGCTRL_X0Y16", io_frac=0.25)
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
    assert "if {$io_frac > 0}" in t and "set_input_delay -clock clk" in t and "set_output_delay -clock clk" in t
    assert t.index("synth_design -top") < t.index("set_output_delay")          # ports exist only after synthesis
    assert 'NAME != $clkport' in t                                              # the clock port gets no delay


def test_arith_pareto_tcl_has_the_delays_and_the_setting_is_honoured(monkeypatch):
    t = arith_pareto.TCL.format(threads=1, part="xc7a100tcsg324-1", clock=10.0, jobs="a b", clk_src="BUFGCTRL_X0Y16", io_frac=0.25)
    assert "set io_frac 0.25" in t and "set_output_delay -clock clk" in t and "set_input_delay -clock clk" in t
    assert t.index("synth_design -top") < t.index("set_output_delay")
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
