"""Brief 334: STALE-EVID-01 on the ``sim`` kind. A simulation does not read a constraint file, so an XDC edit (the design's, or the board's master XDC)
cannot make simulation evidence stale; an RTL, test, model or spec change still does, and a build is still stale when an XDC changes.
The case: 331's p6 r5 stage 8 changed design.xdc only and the check asked for a stage-2 re-run that stage 8 cannot make."""
from __future__ import annotations

from pathlib import Path

from flow import stale_check as SC
from flow.tests.test_106_orchestrator import _built


def _sim_design(tmp_path: Path):
    root, d = _built(tmp_path)
    (d / "tests").mkdir()
    (d / "tests" / "test_a_rtl.py").write_text("def test(): pass\n")
    (root / "boards" / "b1" / "b1.xdc").write_text("set_property PACKAGE_PIN A1 [get_ports c]\n")
    SC.stamp(d, "sim", root)
    SC.stamp(d, "build:base", root)
    return root, d


def test_an_xdc_edit_does_not_make_sim_evidence_stale(tmp_path):
    root, d = _sim_design(tmp_path)
    assert SC.check(d, "sim", root)["status"] == "fresh"
    (d / "x.xdc").write_text("create_clock -period 8 [get_ports c];\n")
    r = SC.check(d, "sim", root)
    assert r["status"] == "fresh", r
    assert [f["where"] for f in SC.findings(d, root) if f["code"] == "STALE-EVID-01"] == ["build/build:base"]


def test_a_board_master_xdc_edit_does_not_make_sim_evidence_stale(tmp_path):
    root, d = _sim_design(tmp_path)
    (root / "boards" / "b1" / "b1.xdc").write_text("set_property PACKAGE_PIN B2 [get_ports c]\n")
    assert SC.check(d, "sim", root)["status"] == "fresh"
    assert SC.check(d, "build:base", root)["status"] == "stale"


def test_a_stamp_taken_before_the_change_with_xdc_in_it_is_still_read_correctly(tmp_path):
    """Stamps from earlier runs list the XDC among the sim inputs; reading one must not call the XDC 'removed' or 'changed'."""
    root, d = _sim_design(tmp_path)
    import json
    lin = d / "build" / "lineage.json"
    rec = json.loads(lin.read_text())
    rec["stamps"]["sim"]["inputs"]["designs/x/x.xdc"] = SC.sha(d / "x.xdc")
    lin.write_text(json.dumps(rec))
    (d / "x.xdc").write_text("create_clock -period 9 [get_ports c];\n")
    assert SC.check(d, "sim", root)["status"] == "fresh"


def test_rtl_test_model_and_spec_changes_still_make_sim_stale(tmp_path):
    root, d = _sim_design(tmp_path)
    for rel, new in (("rtl/a.sv", "module a; wire w; endmodule\n"), ("tests/test_a_rtl.py", "def test(): assert 1\n"), ("spec.md", "spec v2\n")):
        p = d / rel
        old = p.read_text()
        p.write_text(new)
        r = SC.check(d, "sim", root)
        assert r["status"] == "stale" and any(rel in c for c in r["changed"]), rel
        p.write_text(old)
        assert SC.check(d, "sim", root)["status"] == "fresh", rel


def test_a_new_rtl_file_still_makes_sim_stale_but_a_new_xdc_does_not(tmp_path):
    root, d = _sim_design(tmp_path)
    (d / "extra.xdc").write_text("# new\n")
    assert SC.check(d, "sim", root)["status"] == "fresh"
    (d / "rtl" / "b.sv").write_text("module b; endmodule\n")
    r = SC.check(d, "sim", root)
    assert r["status"] == "stale" and r["added"] == ["designs/x/rtl/b.sv"]
