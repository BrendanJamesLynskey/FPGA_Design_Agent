"""Brief 289: the K26 block-alone flow models a global clock buffer (a BUFGCE site), and the 7-series jobs files are unchanged."""
from flow import ipchar, ooc_clock_src as oc

K26 = "xck26-sfvc784-2LV-c"
A7 = "xc7a100tcsg324-1"


def _job(tmp_path):
    return [{"block": "b", "wd": tmp_path / "w", "top": "t", "clock_ns": 8.0, "generics": {}, "sources": ["a.sv"]}]


def test_site_is_set_per_family(monkeypatch):
    monkeypatch.delenv(oc.ENV, raising=False)
    assert oc.site(A7) == "BUFGCTRL_X0Y16"          # 7-series: byte-identical to before brief 289
    assert oc.site("xc7z020clg484-1") == "BUFGCTRL_X0Y16"
    assert oc.site(K26) == "BUFGCE_X0Y24"           # UltraScale+: a BUFGCE site (the part has no BUFGCTRL_X0Y16)
    assert oc.site("xczu3eg-sfvc784-2-e") is None   # not measured: still no property


def test_k26_jobs_file_carries_the_bufgce_site_and_a7_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.delenv(oc.ENV, raising=False)
    ipchar.write_jobs(_job(tmp_path), K26, tmp_path / "k.tcl")
    ipchar.write_jobs(_job(tmp_path), A7, tmp_path / "a.tcl")
    assert "set ipchar(clk_src) {BUFGCE_X0Y24}" in (tmp_path / "k.tcl").read_text()
    assert "set ipchar(clk_src) {BUFGCTRL_X0Y16}" in (tmp_path / "a.tcl").read_text()


def test_switch_off_still_works_on_the_k26(tmp_path, monkeypatch):
    monkeypatch.setenv(oc.ENV, "none")
    assert oc.site(K26) is None
    ipchar.write_jobs(_job(tmp_path), K26, tmp_path / "k0.tcl")
    assert "set ipchar(clk_src) {}" in (tmp_path / "k0.tcl").read_text()
