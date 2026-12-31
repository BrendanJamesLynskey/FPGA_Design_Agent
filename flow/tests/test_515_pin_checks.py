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
          "b_f3_onewire_boost": (PC.PINS, "fail"), "b_f4_sda_push": (PC.PINS, "not judged"), "b_r1_cs_decode_ok": (PC.PINS, "pass"), "b_r2_iobuf_gray": (PC.PINS, "pass"),
          # a third, on ordinary designs with a two-register reset of their own: four of the eight were "not judged" or "nothing to judge" before the reset was followed back
          "c_f_spi_fast": (PC.READS, "fail"), "c_k_spi_slow": (PC.READS, "after routing"), "c_n_spi_nodecl": (PC.READS, "not judged"), "c_f_i2c_push": (PC.PINS, "fail"),
          "c_k_i2c_od": (PC.PINS, "pass"), "c_f_strobe_dec": (PC.PINS, "fail"), "c_k_strobe_reg": (PC.PINS, "pass"), "c_k_strobe_onebit": (PC.PINS, "pass")}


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


@needs_elab
def test_a_delay_file_that_lacks_one_pin_names_the_pin(repo, judged, tmp_path):
    """Brief 518: the gate said "build again" of a build whose file was there and had no line for the sent clock."""
    d = repo / "designs" / "x515_rd_async_t"
    (tmp_path / "pin_checks.json").write_text(json.dumps(judged["rd_async_t"]))
    clock = judged["rd_async_t"]["reads"][0]["clock"]
    (tmp_path / "pin_delays_route.tsv").write_text("".join(ln for ln in DELAYS.splitlines(True) if clock not in ln))
    g, warn = {}, []
    gates._pins(tmp_path, "route", g, warn, d)
    assert g == {} and f"the delay of {clock} inside the FPGA was not found" in warn[0]["note"] and "build again" not in warn[0]["note"]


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


# ---- a reset made inside the design: the simulation must hold it off through its registers, or it resets the design at random and sees no transfer --------------------------------
_CLK = "always_ff @(posedge CLK100MHZ) "
#: style -> (what makes `rst` from CPU_RESETN, whether the registers take it asynchronously)
RESETS = {
    "two registers": ("logic r1, rst; " + _CLK + "begin r1 <= ~CPU_RESETN; rst <= r1; end", False),
    "asynchronous on, synchronous off": ("logic r1, r2; always_ff @(posedge CLK100MHZ or negedge CPU_RESETN) if (!CPU_RESETN) {r2, r1} <= 2'b00; else {r2, r1} <= {r1, 1'b1}; wire rst = !r2;", False),
    "the same, on asynchronous pins": ("logic r1, rst; always_ff @(posedge CLK100MHZ or negedge CPU_RESETN) if (!CPU_RESETN) {rst, r1} <= 2'b11; else {rst, r1} <= {r1, 1'b0};", True),
    "active-high button": ("logic b1, b2, b3; " + _CLK + "begin b1 <= CPU_RESETN; b2 <= b1; b3 <= b2; end wire rst = b3;", False),
    "power-up counter, no pin": ("logic [19:0] up = '0; logic rst = 1'b1; " + _CLK + "begin if (up != 20'd900000) up <= up + 20'd1; rst <= up != 20'd900000; end", False),
    "power-up shift register, no pin": ("logic [15:0] up = '0; " + _CLK + "up <= {up[14:0], 1'b1}; wire rst = ~&up;", False),
    "gated by the MMCM's locked": ("wire locked, fb, c0; MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(10.0), .CLKOUT0_DIVIDE_F(10.0)) u_mmcm (.CLKIN1(CLK100MHZ), .CLKFBIN(fb), .CLKFBOUT(fb), "
                                   ".CLKOUT0(c0), .LOCKED(locked), .PWRDWN(1'b0), .RST(1'b0)); logic r1, r2; " + _CLK + "begin r1 <= locked & CPU_RESETN; r2 <= r1; end wire rst = ~r2;", False),
    "a button with a debouncer": ("logic b1, b2, rst; logic [17:0] n; " + _CLK + "begin b1 <= ~CPU_RESETN; b2 <= b1; if (b2 == rst) n <= '0; else begin n <= n + 18'd1; if (&n) rst <= b2; end end", False),
}
#: design -> (gate, verdict)
BEHIND = {"c_f_spi_fast": (PC.READS, "fail"), "c_k_spi_slow": (PC.READS, "after routing"), "c_n_spi_nodecl": (PC.READS, "not judged"), "c_f_i2c_push": (PC.PINS, "fail"), "c_k_i2c_od": (PC.PINS, "pass")}


def _with_reset(review, tmp_path, name, style):
    text, hard = RESETS[style]
    d = review / "designs" / f"{name}_{list(RESETS).index(style)}"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(review / "designs" / name, d)
    for f in (d / "build.yaml", d / "spec.yaml"):
        f.write_text(re.sub(rf"\b{name}\b", d.name, f.read_text()))
    top = d / "rtl" / "top.sv"
    s = top.read_text()
    s = re.sub(r",\s*rst1\s*,\s*rst\s*;", ";", re.sub(r"rst1\s*<=\s*~CPU_RESETN;\s*rst\s*<=\s*rst1;", "", s))
    s = re.sub(r"\br\b(?!\w)", "rst", re.sub(r"\br\s*<=\s*~CPU_RESETN;", "", re.sub(r"(logic[^;]*),\s*r\s*;", r"\1;", s)))
    assert "CPU_RESETN;" not in s
    s = re.sub(r"\);", ");\n " + text.replace("\\", r"\\"), s, count=1)
    if hard:
        head, _, rest = s.partition(text)
        s = head + text + re.sub(r"@\(posedge CLK100MHZ\)(\s*(?:begin\s*)?if\s*\(rst\))", r"@(posedge CLK100MHZ or posedge rst)\1", rest)
    top.write_text(s)
    return d


@needs_elab
@pytest.mark.parametrize("name", BEHIND)
@pytest.mark.parametrize("style", RESETS)
def test_a_reset_made_in_the_design_does_not_blind_the_check(review, tmp_path, name, style):
    gate, want = BEHIND[name]
    r = PC.evaluate(_with_reset(review, tmp_path, name, style), review)
    assert r["checks"][gate]["verdict"] == want, r["checks"][gate]
    if gate == PC.READS:
        assert len(r["reads"]) == 1 and r["reads"][0]["port"] == "miso" and r["reads"][0]["clock"] == "sck"
    assert all(v for k, v in r["gates"].items() if k != gate)


def _judge(review, tmp_path, rtl, notes=("serial data from the device",)):
    d = review / "designs" / f"z_{tmp_path.name}"
    shutil.copytree(review / "designs" / "c_n_spi_nodecl", d)
    for f in (d / "build.yaml", d / "spec.yaml"):
        f.write_text(f.read_text().replace("c_n_spi_nodecl", d.name).replace("data from the flash, changes on the falling edge", notes[0]))
    (d / "rtl" / "top.sv").write_text(rtl)
    return PC.evaluate(d, review)["checks"][PC.READS]


_HEAD = "module top(input logic CLK100MHZ, input logic CPU_RESETN, input logic miso, output logic sck, output logic csn, output logic [7:0] word);\n"


@needs_elab
def test_no_relation_found_is_no_answer_when_the_clock_never_ran(review, tmp_path):
    """The read starts after ten seconds: the simulation never gets there, and says so."""
    s = (review / "designs" / "c_n_spi_nodecl" / "rtl" / "top.sv").read_text().replace("if(&gap) nx=LOW", "if(&gap && (&late)) nx=LOW").replace("wire tick", "logic [29:0] late='0; always_ff @(posedge CLK100MHZ) if(!(&late)) late<=late+1'b1;\n wire tick")
    r = _judge(review, tmp_path, s)
    assert r["verdict"] == "not judged" and "sck did not move" in r["not_judged"][0] and "(late: " in r["not_judged"][0] and "kind sampled_read" in r["not_judged"][0]


@needs_elab
@pytest.mark.parametrize("cell", ["IDDR #(.DDR_CLK_EDGE(\"SAME_EDGE\")) u_i (.Q1(q), .Q2(), .C(CLK100MHZ), .CE(1'b1), .D(miso), .R(1'b0), .S(1'b0));"])
def test_an_input_that_goes_into_a_cell_not_looked_into_is_not_judged(review, tmp_path, cell):
    r = _judge(review, tmp_path, _HEAD + "logic q; " + cell + "\n logic [7:0] n; always_ff @(posedge CLK100MHZ) begin n<=n+1'b1; sck<=n[4]; csn<=1'b0; if(&n[4:0]) word<={word[6:0],q}; end\nendmodule\n")
    assert r["verdict"] == "not judged" and "IDDR" in r["not_judged"][0]


@needs_elab
def test_nothing_to_judge_is_earned(review, tmp_path):
    """The clock runs and the input is taken, each in its own time: a button that counts, next to a serial output."""
    r = _judge(review, tmp_path, _HEAD + "logic [4:0] n; logic m1,m2,m3; always_ff @(posedge CLK100MHZ) begin n<=n+1'b1; sck<=n[4]; csn<=1'b0; m1<=miso; m2<=m1; m3<=m2; if(m2&&!m3) word<=word+1'b1; end\nendmodule\n", ("a button",))
    assert r["verdict"] == "nothing to judge", r


@needs_elab
def test_a_clock_that_only_runs_on_asks_nothing(review, tmp_path):
    """sck is the board's clock sent on by an ODDR with two constants: Vivado times what answers it."""
    r = _judge(review, tmp_path, _HEAD + "ODDR u_o (.Q(sck), .C(CLK100MHZ), .CE(1'b1), .D1(1'b1), .D2(1'b0), .R(1'b0), .S(1'b0)); always_ff @(posedge CLK100MHZ) begin csn<=1'b0; word<={word[6:0],miso}; end\nendmodule\n")
    assert r["verdict"] == "nothing to judge", r


@needs_elab
def test_a_clock_gated_in_an_oddr_is_not_passed_over(review, tmp_path):
    r = _judge(review, tmp_path, _HEAD + "logic [7:0] n; logic on; ODDR u_o (.Q(sck), .C(CLK100MHZ), .CE(1'b1), .D1(on), .D2(1'b0), .R(1'b0), .S(1'b0)); always_ff @(posedge CLK100MHZ) begin n<=n+1'b1; "
               "on<=n[7:3]==5'd3; csn<=1'b0; if(on) word<={word[6:0],miso}; end\nendmodule\n")
    assert r["verdict"] == "not judged", r


@needs_elab
def test_a_bit_taken_again_and_again_while_the_clock_is_low_is_seen(review, tmp_path):
    """No strobe: the register follows the pin while sck is low, and the last value stays."""
    r = _judge(review, tmp_path, _HEAD + "logic [7:0] n; logic m1,m2,bit_q; always_ff @(posedge CLK100MHZ) begin n<=n+1'b1; csn<=n[7]; sck<=n[3]&!n[7]; m1<=miso; m2<=m1; if(!n[3]&&!n[7]) bit_q<=m2; "
               "if(&n[3:0]) word<={word[6:0],bit_q}; end\nendmodule\n")
    assert r["verdict"] == "not judged" and "answers the clock this FPGA sends on sck" in r["not_judged"][0], r
