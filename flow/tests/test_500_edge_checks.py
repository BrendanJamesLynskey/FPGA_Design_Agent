"""Brief 500: the two checks at the edges of a design (flow/edge_checks.py). Each fixture of fixtures/edge_500 is one planted fault and its clean twin."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent.graph import stages
from flow import edge_checks as EC
from flow import failure_kind, gates
from flow.checks import elab

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "flow" / "tests" / "fixtures" / "edge_500"
NAMES = sorted(f.stem for f in (FIX / "rtl").glob("*.sv"))
FAULTS = [n for n in NAMES if "`ifdef FAULT" in (FIX / "rtl" / f"{n}.sv").read_text()]
CODES = {"in_logic_first": "EDGE-IN-LOGIC", "in_two_syncs": "EDGE-IN-TWICE", "rst_toggle_value": "EDGE-RST-VALUE"}
needs_elab = pytest.mark.skipif(elab.find_tool() is None, reason="yosys (OSS CAD Suite) not installed; the reset-elab CI job runs these")
needs_sim = pytest.mark.skipif(shutil.which("iverilog") is None, reason="Icarus Verilog not installed")


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    r = tmp_path_factory.mktemp("edge500")
    for x in ("shell", "boards", "ip_lib"):
        (r / x).symlink_to(ROOT / x)
    subprocess.run([sys.executable, str(FIX / "make_designs.py"), str(r)], check=True, capture_output=True)
    return r


@pytest.fixture(scope="module")
def judged(repo):
    return {d.name[5:]: EC.evaluate(d, repo) for d in sorted((repo / "designs").iterdir())}


def _own(name):
    return EC.INPUTS if name.startswith("in_") else EC.RESETS


def test_enough_faults_for_each_check():
    assert sum(n.startswith("in_") for n in FAULTS) >= 3 and sum(n.startswith("rst_") for n in FAULTS) >= 3


@needs_elab
@pytest.mark.parametrize("name", FAULTS)
def test_a_planted_fault_fails_its_check_and_only_that_one(judged, name):
    r = judged[f"{name}_f"]
    assert r["gates"][_own(name)] is False, r
    want = CODES.get(name, "EDGE-IN-NOSYNC" if name.startswith("in_") else "EDGE-RST-ONESIDE")
    assert {f["code"] for f in r["checks"][_own(name)]["findings"]} == {want}
    assert all(v for k, v in r["gates"].items() if k != _own(name))


@needs_elab
@pytest.mark.parametrize("name", FAULTS)
def test_its_clean_twin_passes(judged, name):
    r = judged[f"{name}_t"]
    assert r["gates"][_own(name)] is True and all(r["gates"].values()), r
    assert r["checks"][_own(name)]["judged"]                      # and it passes because something was judged


@needs_elab
def test_a_bus_taken_on_a_strobe_is_not_judged_and_never_a_pass(judged):
    r = judged["in_held_bus_t"]
    assert EC.INPUTS not in r["gates"] and r["checks"][EC.INPUTS]["verdict"] == "not judged"
    assert len(r["checks"][EC.INPUTS]["not_judged"]) == 2 and "holds it still" in r["checks"][EC.INPUTS]["not_judged"][0]


@needs_elab
def test_no_crossing_is_nothing_to_judge(judged):
    r = judged["in_fsm_t"]
    assert EC.RESETS not in r["gates"] and r["checks"][EC.RESETS]["verdict"] == "nothing to judge"


def _copy(repo: Path, src: str, name: str) -> Path:
    e = repo / "designs" / name
    shutil.copytree(repo / "designs" / src, e)
    (e / "build.yaml").write_text((e / "build.yaml").read_text().replace(f"designs/{src}/", f"designs/{name}/"))
    return e


@needs_elab
def test_a_block_the_front_end_cannot_read_is_not_judged(repo):
    e = _copy(repo, "x500_in_fsm_f", "x500_unread")
    p = e / "rtl" / "edge_top.sv"
    p.write_text(p.read_text().replace("endmodule", "  not_a_module u_x (.a(JB1));\nendmodule"))
    r = EC.evaluate(e, repo)
    shutil.rmtree(e)
    assert r["gates"] == {} and all(v["verdict"] == "not judged" and "not_a_module" in v["not_judged"][0] for v in r["checks"].values())


@needs_elab
def test_a_clock_manager_does_not_hide_a_crossing(repo):
    """The clocks of a design with an MMCM come out of a block that the front end knows only by name: its outputs must still be outputs."""
    e = _copy(repo, "x500_rst_toggle_dest_f", "x500_mmcm")
    p = e / "rtl" / "edge_top.sv"
    t = p.read_text().replace("input logic CLK_B", "input logic CLK_IN")
    t = t.replace("  logic rst_a;", "  logic rst_a, CLK_B, fb, raw;\n  MMCME2_BASE #(.CLKFBOUT_MULT_F(10.0)) u_mm (.CLKIN1(CLK_IN), .CLKFBIN(fb), .CLKFBOUT(fb), "
                  ".CLKOUT0(raw), .PWRDWN(1'b0), .RST(1'b0));\n  BUFG u_bg (.I(raw), .O(CLK_B));", 1)
    p.write_text(t)
    r = EC.evaluate(e, repo)
    shutil.rmtree(e)
    assert r["gates"].get(EC.RESETS) is False, r["checks"][EC.RESETS]


@needs_elab
def test_the_supplied_library_block_is_told_as_a_note(repo):
    """ip_lib/jtag_regs/rtl/jtag_bus.sv resets the receiver's copy and not the cable side's toggle. True, and not the design's to mend; a changed copy is the design's."""
    e = _copy(repo, "x500_in_fsm_t", "x500_jtag")
    shutil.copy(ROOT / "ip_lib" / "jtag_regs" / "rtl" / "jtag_bus.sv", e / "rtl" / "jtag_bus.sv")
    p = e / "rtl" / "edge_top.sv"
    p.write_text(p.read_text().replace("endmodule", "  logic we, re; logic [11:0] ad; logic [31:0] wd;\n  jtag_bus u_jtag (.clk(CLK100MHZ), .rst(rst), .h_we(we), .h_re(re), "
                                                    ".h_addr(ad), .h_wdata(wd), .h_rdata(wd));\nendmodule"))
    b = e / "build.yaml"
    b.write_text(b.read_text() + "\ndefines: [SYNTHESIS]\n")
    r = EC.evaluate(e, repo)["checks"][EC.RESETS]
    j = e / "rtl" / "jtag_bus.sv"
    j.write_text(j.read_text().replace("wait_n <= '0;", "wait_n <= '1;"))
    r2 = EC.evaluate(e, repo)["checks"][EC.RESETS]
    shutil.rmtree(e)
    assert r["verdict"] != "fail" and any("supplied library block jtag_bus" in n["message"] for n in r["notes"]), r
    assert r2["verdict"] == "fail", r2


# ---- the faults are faults: the receiver acts on something nobody sent ------------------------------------------------------------------------------------------------
def _simulate(d: Path, tmp: Path) -> tuple[str, int]:
    rtl = (d / "rtl" / "edge_top.sv").read_text()
    defs = [f"-DHAS_JB{k}" for k in (1, 2, 4) if re.search(rf"logic JB{k}\b", rtl)] + (["-DEVENT_IN_CLEAR"] if "four_phase" in d.name else [])
    m = ROOT / "flow" / "cdc_models"
    subprocess.run(["iverilog", "-g2012", *defs, "-s", "tb", "-o", str(tmp / "a.vvp"), str(m / "cdc_inj_pkg.sv"), str(FIX / "tb_phantom.sv"), str(d / "rtl" / "edge_top.sv"),
                    str(ROOT / "shell/rtl/reset_sync.sv"), str(ROOT / "shell/rtl/sync2.sv"), str(m / "xpm_cdc_models.sv")], check=True, capture_output=True)
    out = subprocess.run(["vvp", "-n", str(tmp / "a.vvp")], check=True, capture_output=True, text=True).stdout
    return out, int(re.search(r"moves (\d+)", out).group(1))


@needs_sim
@pytest.mark.parametrize("name", [n for n in FAULTS if n.startswith("rst_") and n != "rst_xpm_pulse"])     # the flow's model of that macro has no resets; AMD's own shows it
def test_each_reset_fault_makes_an_event_nobody_sent(repo, tmp_path, name):
    own_words = {"rst_handshake": 1, "rst_four_phase": 1}.get(name, 0)         # what the twin rightly shows meanwhile: its next word, and the one event sent during the clear
    assert _simulate(repo / "designs" / f"x500_{name}_t", tmp_path)[1] == own_words
    assert _simulate(repo / "designs" / f"x500_{name}_f", tmp_path)[1] > own_words


# ---- single designs in other styles, from a review of the first version and from a run of the agent: what each check says of them ----------------------------------------------------------------------
MORE = {"in_raw_clear": (EC.INPUTS, "fail"), "in_generic": (EC.INPUTS, "pass"), "rst_case": (EC.RESETS, "fail"), "rst_gray_macro": (EC.RESETS, "fail"),
        "rst_receiver_enable": (EC.RESETS, "fail"), "rst_masked_pin": (EC.RESETS, "fail"), "rst_gated": (EC.RESETS, "pass"), "rst_stretcher": (EC.RESETS, "pass"),
        "rst_count_fault": (EC.RESETS, "fail"), "rst_count_follows": (EC.RESETS, "pass"),
        "rst_two_decodes": (EC.RESETS, "not judged"), "rst_state_machine": (EC.RESETS, "not judged")}


@pytest.fixture(scope="module")
def more(tmp_path_factory):
    r = tmp_path_factory.mktemp("edge500more")
    for x in ("shell", "boards", "ip_lib"):
        (r / x).symlink_to(ROOT / x)
    subprocess.run([sys.executable, str(FIX / "make_designs.py"), "--more", str(r)], check=True, capture_output=True)
    return r


@needs_elab
@pytest.mark.parametrize("name", MORE)
def test_other_styles(more, name):
    gate, want = MORE[name]
    r = EC.evaluate(more / "designs" / f"x500_{name}_t", more)
    assert r["checks"][gate]["verdict"] == want, r["checks"][gate]


@needs_elab
def test_the_parameters_of_the_build_are_used(more):
    b = more / "designs" / "x500_in_generic_t" / "build.yaml"
    old = b.read_text()
    b.write_text(old.replace("generics: {}", "generics:\n  BYPASS: \"1'b1\""))
    try:
        assert EC.evaluate(b.parent, more)["gates"][EC.INPUTS] is False
    finally:
        b.write_text(old)


# ---- the gates, and what the role that must mend it is told --------------------------------------------------------------------------------------------------------------
def _record(**checks) -> dict:
    row = {"verdict": "pass", "findings": [], "notes": [], "not_judged": [], "judged": ["x"]}
    return {"checks": {EC.INPUTS: {**row, **checks.get("i", {})}, EC.RESETS: {**row, **checks.get("r", {})}}}


def test_a_build_without_the_file_has_neither_gate(tmp_path):
    g, w = {}, []
    assert gates._edge(tmp_path, g, w) is None and g == {} and w == []


def test_not_judged_is_a_warning_and_no_gate(tmp_path):
    (tmp_path / "edge_checks.json").write_text(json.dumps(_record(i={"verdict": "not judged", "not_judged": ["input A: it ends at a latch"]})))
    g, w = {}, []
    gates._edge(tmp_path, g, w)
    assert g == {EC.RESETS: True} and w[0]["meaning"] == "not judged" and "latch" in w[0]["note"]


def test_an_unreadable_file_fails(tmp_path):
    (tmp_path / "edge_checks.json").write_text("{")
    g = {}
    assert "build again" in gates._edge(tmp_path, g, [])["error"] and g == {EC.INPUTS: False, EC.RESETS: False}


def test_the_checks_own_failure_is_written_as_not_judged(tmp_path, monkeypatch):
    monkeypatch.setattr(EC, "evaluate", lambda *a: 1 / 0)
    assert EC.main(["x", "--out", str(tmp_path / "o.json")]) == 0
    r = json.loads((tmp_path / "o.json").read_text())
    assert r["gates"] == {} and all(v["verdict"] == "not judged" and "ZeroDivisionError" in v["not_judged"][0] for v in r["checks"].values())


@pytest.mark.parametrize("gate, key, message", [
    (EC.INPUTS, "i", "asynchronous input JB1 is taken by q, which is not the first stage of a synchroniser"),
    (EC.RESETS, "r", "xpm_cdc_pulse u_clr_cdc (RST_USED = 1): src_rst comes from a_cdc and dest_rst from nothing"),       # "cdc" in a name must not send it to the constraints
])
def test_the_role_is_told_which_and_what_and_it_goes_to_the_rtl(gate, key, message):
    rec = _record(**{key: {"verdict": "fail", "findings": [{"code": "EDGE-X", "where": "w", "message": message}]}})
    st = {"stages": {"post_synth": {"ran": True, "gates": {EC.INPUTS: gate != EC.INPUTS, EC.RESETS: gate != EC.RESETS}, "edge": rec["checks"]}}}
    ok, bad = stages._stage_pass(st, "post_synth")
    assert not ok and bad == [f"post_synth:{gate} (EDGE-X {message})"]
    for s in stages.MACHINE:
        if s.n in (4, 6, 8):
            assert stages.classify(s, bad) == "rtl"
    assert failure_kind.line_kind(bad[0])[0] == "design"
