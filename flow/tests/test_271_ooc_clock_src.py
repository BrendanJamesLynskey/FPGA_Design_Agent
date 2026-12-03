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
    t = arith_pareto.TCL.format(threads=1, part="xc7a100tcsg324-1", clock=10.0, jobs="a b", clk_src="BUFGCTRL_X0Y16")
    assert "set clk_src {BUFGCTRL_X0Y16}" in t and t.index("synth_design -top") < t.index("HD.CLK_SRC $")
