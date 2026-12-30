"""Brief 515: the checks at the pins that meet another chip (flow/pin_checks.py). Each fixture of fixtures/pins_515 is one planted fault and its clean twin."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from agent.graph import stages
from flow import checks as C
from flow import failure_kind, gates, io_check
from flow import pin_checks as PC
from flow.checks import elab

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "flow" / "tests" / "fixtures" / "pins_515"
#: fixture -> (gate, code). The other two fixtures are gaps these checks do not judge: a bus whose bits leave at different times, and an I/O standard (FDA-CON-3 stops it)
WANT = {"rd_async": (PC.READS, "PIN-READ-EARLY"), "rd_undeclared": (PC.READS, "PIN-READ-EARLY"), "rd_edge": (PC.READS, "PIN-READ-FIRST"), "rd_deep_sync": (PC.READS, "PIN-READ-FIRST"),
        "clk_decode": (PC.PINS, "PIN-GLITCH"), "cs_decode": (PC.PINS, "PIN-GLITCH"), "od_sda": (PC.PINS, "PIN-DRIVEN-HIGH"), "od_buffer": (PC.PINS, "PIN-DRIVEN-HIGH")}
READS = [n for n, (g, _) in WANT.items() if g == PC.READS]
#: pin delays as flow/pin_delays.tcl wrote them for the routed rd_async twin
DELAYS = "PIN\tadc_cs_n\tout\t6.632\t-5.304\tsys_clk\tu_adc/cs_n_reg/C\nPIN\tadc_sclk\tout\t5.899\t-5.304\tsys_clk\tu_adc/sclk_reg/C\nPIN\tadc_sdata\tin\t2.556\t5.004\tsys_clk\tu_sd/s1_reg[0]/D\nEND\n"
needs_elab = pytest.mark.skipif(elab.find_tool() is None, reason="yosys (OSS CAD Suite) not installed; the reset-elab CI job runs these")
needs_sim = pytest.mark.skipif(shutil.which("iverilog") is None, reason="Icarus Verilog not installed")


def _make(tmp_path_factory, *more):
    r = tmp_path_factory.mktemp("pins515")
    for x in ("shell", "boards", "ip_lib"):
        (r / x).symlink_to(ROOT / x)
    subprocess.run([sys.executable, str(FIX / "make_designs.py"), str(r), *more], check=True, capture_output=True)
    return r


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    """The designs whose spec.yaml holds what the data sheet says."""
    return _make(tmp_path_factory, "--told")


@pytest.fixture(scope="module")
def judged(repo):
    return {d.name[5:]: PC.evaluate(d, repo) for d in sorted((repo / "designs").iterdir())}


@needs_elab
@pytest.mark.parametrize("name", WANT)
def test_a_planted_fault_fails_its_check_and_only_that_one(judged, name):
    gate, code = WANT[name]
    r = judged[f"{name}_f"]
    assert r["gates"][gate] is False, r["checks"]
    assert {f["code"] for f in r["checks"][gate]["findings"]} == {code}
    assert all(v for k, v in r["gates"].items() if k != gate)


@needs_elab
@pytest.mark.parametrize("name", WANT)
def test_its_clean_twin_is_not_stopped_and_was_looked_at(judged, name):
    gate, _ = WANT[name]
    r = judged[f"{name}_t"]
    assert all(r["gates"].values()) and not r["checks"][gate]["findings"] and not r["checks"][gate]["not_judged"], r["checks"]
    assert r["checks"][gate]["verdict"] == ("after routing" if gate == PC.READS else "pass")


@needs_elab
@pytest.mark.parametrize("name", ["bus_mixed_f", "bus_mixed_t", "io_std_f", "io_std_t"])
def test_what_these_checks_do_not_judge_is_not_stopped(judged, name):
    assert all(judged[name]["gates"].values())


@needs_elab
def test_without_the_data_sheet_a_read_is_not_judged_and_asks_by_name(tmp_path_factory):
    """The gap itself: the pin is marked async, or timed by the board clock, and nobody says that it answers a clock."""
    r = _make(tmp_path_factory, *READS)
    for name in READS:
        for kind in "ft":
            c = PC.evaluate(r / "designs" / f"x515_{name}_{kind}", r)
            assert PC.READS not in c["gates"] and c["checks"][PC.READS]["verdict"] == "not judged"
            why = c["checks"][PC.READS]["not_judged"][0]
            assert "tco_max_ns" in why and "launch_edge" in why and "kind: sampled_read" in why


# ---- designs by a reviewer who had the check's code and not these fixtures: the first version caught none of the eight faults and stopped two of the four right designs ----------
REVIEW = {"r_f1_vote": (PC.READS, "fail"), "r_f2_lastbit": (PC.READS, "fail"), "r_f3_ddr": (PC.READS, "not judged"), "r_f4_xpm": (PC.READS, "fail"), "r_ok1_hold": (PC.READS, "after routing"),
          "r_ok2_late_strobe": (PC.READS, "after routing"), "p_f1_locked": (PC.PINS, "fail"), "p_f2_syncn": (PC.PINS, "fail"), "p_f3_bank": (PC.PINS, "not judged"),
          "p_f4_odnote": (PC.PINS, "fail"), "p_ok1_trig": (PC.PINS, "pass"), "p_ok2_submux": (PC.PINS, "pass"),
          # a second reviewer, on the mended version: seven of eight faults stopped, none of the four right designs; b_f4 passed because its note also says "push-pull" of another line
          "a_f1_sync_margin": (PC.READS, "fail"), "a_f2_par_strobe": (PC.READS, "fail"), "a_f3_i2s_decode": (PC.READS, "fail"), "a_f4_wrong_mode": (PC.READS, "fail"),
          "a_r1_delayed_take": (PC.READS, "after routing"), "a_r2_mode3_tight": (PC.READS, "after routing"), "b_f1_cnt_strobe": (PC.PINS, "fail"), "b_f2_cs_decode": (PC.PINS, "fail"),
          "b_f3_onewire_boost": (PC.PINS, "fail"), "b_f4_sda_push": (PC.PINS, "not judged"), "b_r1_cs_decode_ok": (PC.PINS, "pass"), "b_r2_iobuf_gray": (PC.PINS, "pass")}


@pytest.fixture(scope="module")
def review(tmp_path_factory):
    r = tmp_path_factory.mktemp("pins515review")
    for x in ("shell", "boards", "ip_lib"):
        (r / x).symlink_to(ROOT / x)
    shutil.copytree(FIX / "review", r / "designs")
    return r


@needs_elab
@pytest.mark.parametrize("name", REVIEW)
def test_a_reviewers_designs(review, name):
    gate, want = REVIEW[name]
    r = PC.evaluate(review / "designs" / name, review)
    assert r["checks"][gate]["verdict"] == want, r["checks"][gate]
    assert all(v for k, v in r["gates"].items() if k != gate)


@needs_elab
def test_the_ports_own_word_on_open_drain_goes_first(review):
    d = review / "designs" / "b_f4_sda_push"
    y = d / "spec.yaml"
    old = y.read_text()
    doc = yaml.safe_load(old)
    try:
        for said, want in ((True, "fail"), (False, "pass")):
            next(p for p in doc["ports"] if "sda" in p["name"])["open_drain"] = said
            y.write_text(yaml.safe_dump(doc))
            assert PC.evaluate(d, review)["checks"][PC.PINS]["verdict"] == want
    finally:
        y.write_text(old)


@needs_elab
def test_a_bit_on_both_edges_can_be_said(review):
    d = review / "designs" / "r_f3_ddr"
    y = d / "spec.yaml"
    old = y.read_text()
    y.write_text(old.replace("launch_edge: falling", "launch_edge: both"))
    try:
        assert PC.evaluate(d, review)["gates"][PC.READS] is False
    finally:
        y.write_text(old)


# ---- after routing ----------------------------------------------------------------------------------------------------------------------------------------------------
@needs_elab
def test_the_fpgas_own_pin_delays_count(repo, judged):
    d = repo / "designs" / "x515_rd_async_t"
    delays = PC.parse_delays(DELAYS)
    assert round(delays["adc_sclk"]["out"], 3) == 11.203 and round(delays["adc_sdata"]["in"], 3) == -2.448
    r = PC.judge_routed(judged["rd_async_t"], delays, d)
    assert r["verdict"] == "pass" and "30.2" in r["judged"][0], r             # 80 ns, less 40 + 1 of the data sheet and 8.8 of the two pins
    y = d / "spec.yaml"
    old = y.read_text()
    y.write_text(old.replace("tco_max_ns: 40.0", "tco_max_ns: 75.0"))        # in time by the data sheet alone (76 of 80 ns), and not with the pins
    try:
        assert PC.evaluate(d, repo)["checks"][PC.READS]["verdict"] == "after routing"
        r = PC.judge_routed(judged["rd_async_t"], delays, d)
        assert r["verdict"] == "fail" and r["findings"][0]["code"] == "PIN-READ-EARLY" and "11.2 ns out" in r["findings"][0]["message"]
    finally:
        y.write_text(old)


@needs_elab
def test_no_pin_delays_is_never_a_pass(repo, judged):
    d = repo / "designs" / "x515_rd_async_t"
    assert PC.judge_routed(judged["rd_async_t"], None, d, "no file")["verdict"] == "not judged"
    with pytest.raises(ValueError):
        PC.parse_delays(DELAYS.replace("END\n", ""))


# ---- the faults are faults: the word is wrong with the device of the data sheet, and right in the twin ----------------------------------------------------------------------
#: ports, launch edge, delay, the bits of the pattern that the LEDs must show
DEVICE = {"rd_async": (".adc_cs_n(sel), .adc_sclk(sck), .adc_sdata(d)", "negedge", 41, 5), "rd_deep_sync": (".dev_cs_n(sel), .dev_clk(sck), .dev_di(), .dev_do(d)", "negedge", 16, 12),
          "rd_undeclared": (".conv(sel), .bit_clk(sck), .bit_in(d)", "negedge", 13, 2), "rd_edge": (".ss_n(sel), .sck(sck), .so(d)", "posedge", 31, 0)}
PAT = "101100100111010001101010"


@needs_sim
@pytest.mark.parametrize("name", READS)
def test_a_read_fault_gives_a_wrong_word(repo, tmp_path, name):
    ports, launch, tco, first = DEVICE[name]
    got = {}
    for kind in "ft":
        m = ROOT / "flow" / "cdc_models"
        subprocess.run(["iverilog", "-g2012", f"-DPORTS={ports}", f"-DLAUNCH={launch}", f"-DTCO={tco}", *(["-DCLOCK_FIRST"] if name == "rd_edge" else []), "-s", "tb", "-o", str(tmp_path / "a.vvp"),
                        str(m / "cdc_inj_pkg.sv"), str(FIX / "tb_reply.sv"), str(repo / "designs" / f"x515_{name}_{kind}" / "rtl" / "pins_top.sv"), str(ROOT / "shell/rtl/reset_sync.sv"),
                        str(ROOT / "shell/rtl/sync2.sv"), str(m / "xpm_cdc_models.sv")], check=True, capture_output=True)
        got[kind] = re.search(r"led (\w+)", subprocess.run(["vvp", "-n", str(tmp_path / "a.vvp")], check=True, capture_output=True, text=True).stdout).group(1)
    assert got["t"] == PAT[first:first + 4] and got["f"] != got["t"], got


# ---- the suite and the gates give one verdict --------------------------------------------------------------------------------------------------------------------------------
@needs_elab
@pytest.mark.parametrize("name", ["rd_async_f", "rd_async_t", "od_sda_f", "clk_decode_t"])
def test_the_suite_and_the_gate_agree(repo, judged, tmp_path, name):
    d = repo / "designs" / f"x515_{name}"
    (tmp_path / "pin_checks.json").write_text(json.dumps(judged[name]))
    g: dict = {}
    gates._pins(tmp_path, "synth", g, [], d)
    r = C.CHECKS["pins"].run(C.Ctx(d, "rtl", "base", repo))
    assert g == judged[name]["gates"] and bool(r["findings"]) == (not all(g.values()))
    assert {f["code"] for f in r["findings"]} <= set(C.CHECKS["pins"].codes["pins"])


def _record(**checks) -> dict:
    row = {"verdict": "pass", "findings": [], "notes": [], "not_judged": [], "judged": ["x"]}
    return {"checks": {PC.READS: {**row, **checks.get("r", {})}, PC.PINS: {**row, **checks.get("p", {})}}, "reads": []}


def test_a_build_without_the_file_has_no_gate(tmp_path):
    g, w = {}, []
    assert gates._pins(tmp_path, "synth", g, w, tmp_path) is None and gates._pins(tmp_path, "route", g, w, tmp_path) is None and g == {} and w == []


def test_not_judged_is_a_warning_and_no_gate(tmp_path):
    (tmp_path / "pin_checks.json").write_text(json.dumps(_record(r={"verdict": "not judged", "not_judged": ["input d: needs tco_max_ns"]})))
    g, w = {}, []
    gates._pins(tmp_path, "synth", g, w, tmp_path)
    assert g == {PC.PINS: True} and w[0]["meaning"] == "not judged" and "tco_max_ns" in w[0]["note"]


def test_an_unreadable_file_fails(tmp_path):
    (tmp_path / "pin_checks.json").write_text("{")
    g = {}
    assert "build again" in gates._pins(tmp_path, "synth", g, [], tmp_path)["error"] and "build again" in gates._pins(tmp_path, "route", g, [], tmp_path)["error"]
    assert g == {PC.READS: False, PC.PINS: False, PC.READS_ROUTED: False}


def test_the_checks_own_failure_is_written_as_not_judged(tmp_path, monkeypatch):
    monkeypatch.setattr(PC, "evaluate", lambda *a: 1 / 0)
    assert PC.main(["x", "--out", str(tmp_path / "o.json")]) == 0
    r = json.loads((tmp_path / "o.json").read_text())
    assert r["gates"] == {} and all(v["verdict"] == "not judged" and "ZeroDivisionError" in v["not_judged"][0] for v in r["checks"].values())


@pytest.mark.parametrize("stage, gate, message", [
    ("post_synth", PC.READS, "input adc_sdata answers the clock this FPGA sends on adc_sclk: it is sampled 40 ns after its falling edge"),
    ("post_synth", PC.PINS, "clock pin sr_sclk leaves from logic, and ph[0] and ph[1] change on the same clock edge"),
    ("post_route", PC.READS_ROUTED, "input adc_sdata: the device's clock-to-output delay and the FPGA's own pins need 86 ns"),
])
def test_the_role_is_told_which_and_what_and_it_goes_to_the_rtl(stage, gate, message):
    st = {"stages": {stage: {"ran": True, "gates": {gate: False}, "pins": {gate: {"verdict": "fail", "findings": [{"code": "PIN-X", "where": "w", "message": message}]}}}}}
    ok, bad = stages._stage_pass(st, stage)
    assert not ok and bad == [f"{stage}:{gate} (PIN-X {message})"]
    for s in stages.MACHINE:
        if s.n in (4, 6, 8):
            assert stages.classify(s, bad) == "rtl"
    assert failure_kind.line_kind(bad[0])[0] == "design"


def test_the_new_kind_is_read_by_the_interface_check_and_asks_for_no_delay(tmp_path):
    (tmp_path / "spec.yaml").write_text(yaml.safe_dump({"io_interfaces": [{"name": "a", "kind": PC.KIND, "ports": ["d"], "clock_port": "c", "launch_edge": "falling", "data_sheet": {"tco_max_ns": 1}}]}))
    ifs, _, errs = io_check.load_interfaces(tmp_path / "spec.yaml")
    assert len(ifs) == 1 and errs == []
    assert io_check.evaluate(None, "synth", [], ifs, [], [])["failures"] == []
