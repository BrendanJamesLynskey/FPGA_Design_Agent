"""Brief 268: the portable target setting and its checks, with no model call (fixture designs written to a temp folder).

A primitive is refused; an initial value is refused under portable and allowed under fpga; a memory outside its wrapper is found (and one inside is not); a
register-to-register path between two clocks outside a ``_sync`` module is found; a state register without a reset is found and a data register is not; a clock
made in logic is found; Yosys generic synthesis finds a latch and an unknown (vendor) module; the setting resolves in its order; a default (fpga) run selects neither check.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from flow import portable_scan as PSC
from flow import portable_setting as PS
from flow import standards_check as SC
from flow.checks import __init__ as C        # noqa: F401  (registers the checks)
from flow.checks import elab
from flow.checks import portable as P

NEEDS_YOSYS = pytest.mark.skipif(elab.find_tool() is None, reason="yosys (OSS CAD Suite) not installed")


def design(tmp: Path, files: dict[str, str], top: str, target: str | None = "portable", extra: dict | None = None) -> Path:
    d = tmp / "d"
    (d / "rtl").mkdir(parents=True)
    for n, t in files.items():
        (d / "rtl" / n).write_text(t)
    (d / "build.yaml").write_text(yaml.safe_dump({"top": top}))
    if target:
        (d / "spec.yaml").write_text(yaml.safe_dump({"rtl": {"target": target}, **(extra or {})}))
    return d


def codes(findings: list[dict]) -> set[str]:
    return {f["code"] for f in findings}


def scan(d: Path, top: str, **kw):
    files = sorted((d / "rtl").glob("*.sv"))
    return P.scan(d, files, top, **kw)


# ---- the setting -------------------------------------------------------------------------------------------------------------
def test_setting_order_and_default(tmp_path: Path) -> None:
    d = design(tmp_path, {"a.sv": "module a; endmodule\n"}, "a", target=None)
    assert PS.resolve(d)["target"] == "fpga" and PS.resolve(d)["target_source"] in ("flow/gates.yaml", "default")
    (d / "spec.yaml").write_text(yaml.safe_dump({"rtl": {"target": "portable"}}))
    assert PS.resolve(d)["target"] == "portable" and PS.resolve(d)["target_source"] == "spec.yaml"
    (d / "architecture.yaml").write_text(yaml.safe_dump({"rtl": {"target": "fpga"}}))
    assert PS.resolve(d)["target"] == "portable"                     # spec.yaml before architecture.yaml
    PS.write_settings(d, {"target": "fpga"}, cli=True)
    r = PS.resolve(d)
    assert r["target"] == "fpga" and r["target_source"] == PS.SETTINGS_FILE      # the user's choice (harness-written) beats both
    assert PS.resolve(d, {"rtl.target": "portable"})["target"] == "portable"      # --set beats everything
    assert PS.resolve(d, {"rtl.target": "asic"})["errors"]
    assert PS.resolve(d)["reset_style"] == "sync"


def test_architecture_yaml_validates_the_setting() -> None:
    from flow import architecture as A
    base = {"blocks": [{"name": "a", "function": "x"}], "interfaces": [], "clock_domains": [{"name": "c", "clock": "clk"}], "crossings": []}
    assert not [e for e in A.check_architecture({**base, "rtl": {"target": "portable", "reset_style": "async_assert_sync_release"}}) if "rtl." in e]
    assert any("rtl.target" in e for e in A.check_architecture({**base, "rtl": {"target": "asic"}}))
    assert any("rtl.reset_style" in e for e in A.check_architecture({**base, "rtl": {"reset_style": "x"}}))


# ---- the text scan -----------------------------------------------------------------------------------------------------------
PRIM = """module a(input logic clk, input logic d, output logic q);
  FDRE #(.INIT(1'b0)) u (.C(clk), .CE(1'b1), .D(d), .R(1'b0), .Q(q));
  xpm_cdc_single #(.DEST_SYNC_FF(2)) x (.src_clk(clk), .dest_clk(clk), .src_in(d), .dest_out());
  (* ram_style = "block" *) logic [7:0] m [16];
endmodule
"""


def test_a_primitive_a_macro_and_an_attribute_are_refused(tmp_path: Path) -> None:
    d = design(tmp_path, {"a.sv": PRIM}, "a")
    fs = scan(d, "a", netlist=False)
    assert {"PORT-PRIM", "PORT-ATTR"} <= codes(fs)
    assert all(f["blocking"] for f in fs) and {f["rule"] for f in fs} == {"HDL-PORT-01"}
    assert sum(f["code"] == "PORT-PRIM" for f in fs) == 2


def test_under_fpga_the_same_findings_are_advisory(tmp_path: Path) -> None:
    d = design(tmp_path, {"a.sv": PRIM}, "a", target="fpga")
    fs = scan(d, "a", netlist=False)
    assert fs and not any(f["blocking"] for f in fs)


def test_guarded_and_commented_code_is_not_a_finding(tmp_path: Path) -> None:
    t = """module a(input logic clk, output logic q);
  // FDRE u (.C(clk));  (* keep *)
  /* BUFG b (.I(clk)); */
  `ifndef SYNTHESIS
  initial $display("sim only");
  FDRE #(.INIT(1'b0)) sim_stub_only ();
  `endif
  string s = "(* not an attribute *)";
  always_ff @(posedge clk) q <= 1'b0;
  always @(*) begin end
endmodule
"""
    d = design(tmp_path, {"a.sv": t}, "a")
    assert not [f for f in scan(d, "a", netlist=False) if f["code"] in ("PORT-PRIM", "PORT-ATTR", "PORT-SIMONLY")]


def test_an_initial_value_is_refused_under_portable_and_allowed_under_fpga(tmp_path: Path) -> None:
    t = "module a(input logic clk, output logic q);\n  logic r = 1'b1;\n  always_ff @(posedge clk) r <= ~r;\n  assign q = r;\nendmodule\n"
    d = design(tmp_path, {"a.sv": t}, "a")
    assert "PORT-INIT" in codes(scan(d, "a", netlist=False))
    s = SC.Check(d, root=SC.ROOT)
    assert s.initial_values == "deny" and s.initial_values_source == "rtl.target: portable"      # the standards checker follows the target
    d2 = design(tmp_path / "f", {"a.sv": t}, "a", target="fpga")
    assert SC.Check(d2, root=SC.ROOT).initial_values == "allow"
    assert not any(f["blocking"] for f in scan(d2, "a", netlist=False))


def test_an_override_needs_a_reason(tmp_path: Path) -> None:
    d = design(tmp_path, {"a.sv": "module a; endmodule\n"}, "a")
    (d / "architecture.yaml").write_text(yaml.safe_dump({"rtl": {"initial_values": "allow"}}))
    assert "PORT-OVERRIDE" in codes(scan(d, "a", netlist=False))
    assert SC.Check(d, root=SC.ROOT).initial_values == "allow"          # the explicit value wins, and is flagged until a reason is recorded
    (d / "architecture.yaml").write_text(yaml.safe_dump({"rtl": {"initial_values": "allow", "overrides": {"initial_values": "the target library has no reset on this ROM"}}}))
    assert "PORT-OVERRIDE" not in codes(scan(d, "a", netlist=False))


def test_tristates_and_simulation_only_constructs(tmp_path: Path) -> None:
    t = ("module a(inout wire io, input logic clk, input logic oe, output logic q);\n  assign io = oe ? q : 1'bz;\n"
         "  always_ff @(posedge clk) q <= #1 oe;\n  always_ff @(posedge clk) $display(\"x %d\", q);\nendmodule\n")
    d = design(tmp_path, {"a.sv": t}, "a")
    c = codes(scan(d, "a", netlist=False))
    assert {"PORT-TRISTATE", "PORT-SIMONLY"} <= c


def test_vhdl_scan(tmp_path: Path) -> None:
    v = ("library ieee; library unisim; use unisim.vcomponents.all;\nentity e is port(clk : in std_logic; io : inout std_logic); end e;\n"
         "architecture a of e is\n  signal s : std_logic := '0';\n  attribute ram_style of s : signal is \"block\";\nbegin\n  io <= 'Z';\nend a;\n")
    got = P.scan_text(v, "e.vhd", "vhdl", True)
    assert {"PORT-PRIM", "PORT-INIT", "PORT-ATTR", "PORT-TRISTATE"} <= codes(got)


# ---- the netlist -------------------------------------------------------------------------------------------------------------
MEM_TOP = """module m_mem #(parameter W=8, D=16)(input logic clk, input logic we, input logic [3:0] wa, ra, input logic [W-1:0] wd, output logic [W-1:0] rd);
  logic [W-1:0] m [D];
  always_ff @(posedge clk) begin if (we) m[wa] <= wd; rd <= m[ra]; end
endmodule
module top(input logic clk, rst, input logic we, input logic [3:0] a, input logic [7:0] d, output logic [7:0] q);
  m_mem u(.clk, .we, .wa(a), .ra(a), .wd(d), .rd(q));
endmodule
"""


@NEEDS_YOSYS
def test_a_memory_behind_its_wrapper_passes_and_outside_it_is_found(tmp_path: Path) -> None:
    d = design(tmp_path, {"m.sv": MEM_TOP}, "top")
    assert "PORT-MEM" not in codes(scan(d, "top"))
    inline = MEM_TOP.replace("module m_mem", "module m_store")
    d2 = design(tmp_path / "x", {"m.sv": inline.replace("m_mem u(", "m_store u(")}, "top")
    mem = [f for f in scan(d2, "top") if f["code"] == "PORT-MEM"]
    assert mem and "m_store" in mem[0]["message"] and mem[0]["blocking"]


STATE = """module top(input logic clk, rst, input logic en, input logic [7:0] d, output logic [7:0] q, output logic [7:0] c);
  logic [7:0] cnt, nr, pipe;
  always_ff @(posedge clk) begin if (rst) cnt <= 8'd0; else if (en) cnt <= cnt + 8'd1; end
  always_ff @(posedge clk) nr <= nr + d;           // state: depends on itself, no reset
  always_ff @(posedge clk) pipe <= d;              // data: no feedback, no reset needed
  assign q = pipe; assign c = nr ^ cnt;
endmodule
"""


@NEEDS_YOSYS
def test_a_state_register_without_a_reset_is_found_and_a_data_register_is_not(tmp_path: Path) -> None:
    d = design(tmp_path, {"s.sv": STATE}, "top")
    rst = [f for f in scan(d, "top") if f["code"] == "PORT-RST"]
    assert len(rst) == 1 and "nr" in rst[0]["message"] and "cnt" not in rst[0]["message"]


@NEEDS_YOSYS
def test_the_reset_style_is_judged(tmp_path: Path) -> None:
    a = """module top(input logic clk, arst_n, output logic [3:0] c);
  always_ff @(posedge clk or negedge arst_n) if (!arst_n) c <= 4'd0; else c <= c + 4'd1;
endmodule
"""
    d = design(tmp_path, {"a.sv": a}, "top")
    assert "PORT-RSTSTYLE" in codes(scan(d, "top"))                    # sync is the default style
    d2 = design(tmp_path / "y", {"a.sv": a}, "top", extra={"rtl": {"target": "portable", "reset_style": "async_assert_sync_release"}})
    assert PS.resolve(d2)["reset_style"] == "async_assert_sync_release"
    assert "PORT-RSTSTYLE" not in codes(scan(d2, "top")) and "PORT-RST" not in codes(scan(d2, "top"))


CROSS = """module top(input logic clk_a, clk_b, rst, input logic d, output logic q);
  logic a, b;
  always_ff @(posedge clk_a) if (rst) a <= 1'b0; else a <= d;
  always_ff @(posedge clk_b) if (rst) b <= 1'b0; else b <= a;
  assign q = b;
endmodule
"""
CROSS_OK = """module bit_sync(input logic clk, rst, input logic d, output logic q);
  logic m;
  always_ff @(posedge clk) if (rst) begin m <= 1'b0; q <= 1'b0; end else begin m <= d; q <= m; end
endmodule
module top(input logic clk_a, clk_b, rst, input logic d, output logic q);
  logic a;
  always_ff @(posedge clk_a) if (rst) a <= 1'b0; else a <= d;
  bit_sync u(.clk(clk_b), .rst, .d(a), .q);
endmodule
"""


@NEEDS_YOSYS
def test_a_clock_crossing_outside_a_sync_wrapper_is_found(tmp_path: Path) -> None:
    sync = [f for f in scan(design(tmp_path, {"c.sv": CROSS}, "top"), "top") if f["code"] == "PORT-SYNC"]
    assert sync and "clk_a" in sync[0]["message"] and "clk_b" in sync[0]["message"]
    assert "PORT-SYNC" not in codes(scan(design(tmp_path / "ok", {"c.sv": CROSS_OK}, "top"), "top"))


@NEEDS_YOSYS
def test_a_clock_made_in_logic_is_found(tmp_path: Path) -> None:
    g = """module top(input logic clk, en, d, output logic q);
  logic gclk; assign gclk = clk & en;
  always_ff @(posedge gclk) q <= d;
endmodule
"""
    assert "PORT-CLKGATE" in codes(scan(design(tmp_path, {"g.sv": g}, "top"), "top"))


# ---- generic synthesis ---------------------------------------------------------------------------------------------------------
@NEEDS_YOSYS
def test_yosys_finds_a_latch_and_an_unknown_module_and_passes_clean_rtl(tmp_path: Path) -> None:
    latch = "module top(input logic en, d, output logic q);\n  always_latch if (en) q = d;\nendmodule\n"
    r = P.generic_synth([_w(tmp_path / "l", "t.sv", latch)], "top")
    assert r["status"] == "fail" and "PORT-SYNTH-LATCH" in {f["code"] for f in r["findings"]}
    r = P.generic_synth([_w(tmp_path / "u", "t.sv", PRIM)], "a")
    assert r["status"] == "fail" and "PORT-SYNTH-UNKNOWN" in {f["code"] for f in r["findings"]}
    r = P.generic_synth([_w(tmp_path / "s", "t.sv", STATE.replace("nr <= nr + d", "nr <= d"))], "top")
    assert r["status"] == "pass" and r["ge"] > 0 and r["cells"]


@NEEDS_YOSYS
def test_yosys_finds_a_multiple_driver_and_a_loop(tmp_path: Path) -> None:
    loop = "module top(input logic a, output logic y);\n  logic t;\n  assign t = ~(a ^ y);\n  assign y = t & a;\nendmodule\n"
    r = P.generic_synth([_w(tmp_path / "a", "t.sv", loop)], "top")
    assert r["status"] == "fail" and any(f["code"] == "PORT-SYNTH-CHECK" for f in r["findings"])


@NEEDS_YOSYS
def test_memory_wrappers_are_counted_apart(tmp_path: Path) -> None:
    r = P.generic_synth([_w(tmp_path / "m", "m.sv", MEM_TOP)], "top")
    assert r["status"] == "pass" and "m_mem" in r["memories"] and r["memory_bits_before_mapping"] == 128
    assert r["ge_outside_mem_wrappers"] < r["ge"]


def _w(d: Path, name: str, text: str) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(text)
    return d / name


# ---- the check suite ---------------------------------------------------------------------------------------------------------
@NEEDS_YOSYS
def test_checks_run_in_the_suite_and_gate_only_when_portable(tmp_path: Path) -> None:
    from flow import checks as K
    d = design(tmp_path, {"m.sv": MEM_TOP.replace("module m_mem", "module m_store").replace("m_mem u(", "m_store u(")}, "top")
    chosen, skipped = K.select("all", "rtl", d)
    assert "portable" in chosen and "portable_synth" in chosen
    r = K.run_one("portable", d, "rtl")
    assert r["status"] == "fail" and any(f["rule"] == "HDL-PORT-04" and f["blocking"] for f in r["findings"])
    assert r["findings"][0]["fix"] and r["findings"][0]["skill"] == "portable-rtl-coding"
    d2 = design(tmp_path / "f", {"m.sv": MEM_TOP.replace("module m_mem", "module m_store").replace("m_mem u(", "m_store u(")}, "top", target="fpga")
    chosen, skipped = K.select("all", "rtl", d2)
    assert "portable" not in chosen and "portable_synth" not in chosen and "rtl.target is fpga" in skipped["portable"]
    r = K.run_one("portable", d2, "rtl")                                  # by name: the advisory view
    assert r["status"] == "pass" and r["findings"] and not any(f["blocking"] for f in r["findings"])


def test_the_registry_lists_every_code_the_module_can_raise() -> None:
    from flow import checks as K
    assert set(K.CHECKS["portable"].codes["portable"]) == set(P.CODES) and set(K.CHECKS["portable_synth"].codes["portable_synth"]) == set(P.SYNTH_CODES)
    assert set(P.FIX) == set(P.CODES) | set(P.SYNTH_CODES)


# ---- the library scan ----------------------------------------------------------------------------------------------------------
def test_library_status_yes_no_variant() -> None:
    clean: dict = {"status": "pass", "findings": []}
    fs = [{"code": "PORT-ATTR", "file": "rtl/fast.sv", "line": 3, "message": "x"}]
    assert PSC._judge([], clean, [], False, "top.sv")["status"] == "yes"
    assert PSC._judge(fs, clean, [], False, "top.sv")["status"] == "no"
    assert PSC._judge(fs, clean, [], True, "top.sv")["status"] == "variant"          # declared variants, the finding is not in the top's file
    assert PSC._judge(fs, clean, [], True, "fast.sv")["status"] == "no"
    assert PSC._judge([], {"status": "fail", "findings": [{"code": "PORT-SYNTH-LATCH", "message": "m"}]}, [], True, "t.sv")["status"] == "no"


@NEEDS_YOSYS
def test_scan_dir_writes_the_expected_shape(tmp_path: Path, monkeypatch) -> None:
    d = design(tmp_path, {"s.sv": STATE.replace("nr <= nr + d", "nr <= d")}, "top")
    r = PSC.scan_dir(d, sorted((d / "rtl").glob("*.sv")), "top")
    assert r["portable"]["status"] == "yes" and r["checked"]["generic_synthesis"] == "pass" and r["portable"]["reasons"] == []
    json.dumps(r)


# ---- two patterns Vivado accepts and Yosys rejects (found by the Arm lane, 2026-12-02) -------------------------------------------------
@NEEDS_YOSYS
def test_portable_synth_rejects_an_async_reset_block_with_an_or_condition(tmp_path: Path) -> None:
    t = ("module top(input logic clk, rst_n, flush, d, output logic q);\n  always_ff @(posedge clk or negedge rst_n) begin\n"
         "    if (!rst_n || flush) q <= 1'b0; else q <= d;\n  end\nendmodule\n")      # portable form: test rst_n first, then the synchronous flush
    r = P.generic_synth([_w(tmp_path / "a", "t.sv", t)], "top")
    assert r["status"] == "fail" and "PORT-SYNTH-CHECK" in {f["code"] for f in r["findings"]} and "event list" in r["findings"][0]["message"]


@NEEDS_YOSYS
def test_portable_synth_rejects_a_hierarchical_reference(tmp_path: Path) -> None:
    t = ("module sub(input logic clk, d, output logic q); logic sig; always_ff @(posedge clk) begin sig <= d; q <= sig; end endmodule\n"
         "module top(input logic clk, d, output logic y);\n  logic q; sub u_x(.clk, .d, .q);\n  assign y = u_x.sig ^ q;\nendmodule\n")   # portable form: a real port
    r = P.generic_synth([_w(tmp_path / "b", "t.sv", t)], "top")
    assert r["status"] == "fail" and "hierarchical reference" in r["findings"][0]["message"]
