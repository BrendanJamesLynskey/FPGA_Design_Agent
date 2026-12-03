"""Brief 266: SAIF power goals, the report parser, the verdict, the scripts, and the low-power lever list. No Vivado, no model call.

The report texts are built here in the layout Vivado 2025.2 prints (Summary rows, 'Design Nets Matched', by-hierarchy table), in uW as
``set_units -power uW`` makes it; the measured reports of the public demonstration design are under ``flow/tests/data/b266/``."""
import json
from pathlib import Path

import pytest

from flow import goals as G, power_levers as PL, power_saif as PS

DATA = Path(__file__).parent / "data" / "b266"


def report(total=87987.383, dyn=4111.484, matched="95%   (9332/9823)", act="ln.saif", conf="High", unit="uW", hier=None, hier_all=False) -> str:
    static = total - dyn
    rows = [("Total On-Chip Power", total), ("Design Power Budget", "Unspecified*"), ("Dynamic", dyn), ("Device Static", static)]
    s = "1. Summary\n----------\n\n+---+---+\n"
    for k, v in rows:
        s += f"| {k} ({unit}) | {v if isinstance(v, str) else format(v, '.3f')} |\n"
    s += (f"| Junction Temperature (C) | 25.4 |\n| Confidence Level         | {conf} |\n| Setting File             | --- |\n"
          f"| Simulation Activity File | {act or '---'} |\n| Design Nets Matched      | {matched} |\n+---+---+\n\n\n")
    s += ("1.1 On-Chip Components\n----------------------\n\n+---+---+\n| On-Chip | Power (uW) | Used | Available | Utilization (%) |\n"
          f"| Clocks | {dyn * 0.7:.3f} | 3 | --- | --- |\n| Signals | {dyn * 0.2:.3f} | 10 | --- | --- |\n| Static Power | {static:.3f} | | | |\n"
          f"| Total | {total:.3f} | | | |\n+---+---+\n\n\n1.2 Power Supply Summary\n---\n\n"
          "1.3 Confidence Level\n--------------------\n\n+---+\n| User Input Data | Confidence | Details | Action |\n"
          "| Design implementation state | High | Design is routed | |\n| Internal nodes activity | Medium | User specified less than 25% | x |\n"
          f"| Overall confidence level | {conf} | | |\n+---+\n\n\n2. Settings\n----\n\n")
    if hier:
        s += "3.1 By Hierarchy\n----------------\n\n"
        if hier_all:
            s += "+---+\n| Name | Power (uW) | Clock # | Clock (uW) | Signal # | Signal (uW) |\n+---+\n"
            for n, p in hier:
                s += f"| {n} |  {p:.3f}  |       3 |  {p * .7:.3f}  |     33 |    {p * .2:.3f}    |\n"
        else:
            s += "+---+\n| Name | Power (uW) |\n+---+\n" + "".join(f"| {n} | {p:.3f} |\n" for n, p in hier)
        s += "+---+\n"
    return s


def rec(active=None, idle=None, basis="netlist", clock=50.0, cpo=20000.0, vectorless=None) -> dict:
    runs = {}
    if active is not None:
        runs["active"] = PS.run_entry(active, scenario="one op every 20000 clk", basis=basis, clock_mhz=clock, clk_per_op=cpo, report_file="a.rpt")
    if idle is not None:
        runs["idle"] = PS.run_entry(idle, scenario="no start", basis=basis, clock_mhz=clock, report_file="i.rpt")
    return PS.record("blk", "xc7a100tcsg324-1", runs, vectorless)


def goal(text, **at):
    g = G.parse_goal(text)
    return G.Goal(g.metric, g.op, g.bound, g.name, g.priority, g.source, tuple(sorted({**g.at_dict, **at}.items())))


# --- goals -------------------------------------------------------------------------------------------------------------------

def test_goal_text_and_mapping_forms() -> None:
    g = G.parse_goal("power<=2mW@saif")
    assert (g.metric, g.bound, g.activity, g.needs_saif) == ("power_w", 0.002, "saif", True)
    assert G.parse_goal("power<=0.5W").needs_saif is False
    assert G.parse_goal("idle_power<=200uW@saif").bound == pytest.approx(0.0002)
    spec = {"goals": [{"metric": "energy_per_op_j", "op": "le", "bound": 5e-8, "at": {"activity": "saif", "clock_mhz": 50, "clk_per_op": 20000}},
                      {"metric": "power_w", "op": "le", "bound": 0.002, "name": "active", "at": {"activity": "saif", "scope": "dynamic", "hier": "u1"}},
                      {"metric": "power_w", "op": "le", "bound": 0.5}]}
    gs = G.load(spec)
    assert [g.needs_saif for g in gs] == [True, True, False]
    assert G.load({"goals": [json.loads(json.dumps(g.as_dict())) for g in gs]}) == gs        # as_dict round-trips
    assert "@saif" in gs[0].text()


@pytest.mark.parametrize("text,fragment", [
    ("idle_power<=0.2mW", "idle_power is judged on a SAIF run"),
    ("energy_per_op<=5nJ@saif", "cannot carry"),
    ("power<=2mW@gate", "one of saif, vectorless"),
    ("lut<=3@saif", "only power, idle_power and energy_per_op take @"),
])
def test_goal_refusals(text, fragment) -> None:
    with pytest.raises(G.GoalError, match=fragment):
        G.parse_goal(text)


@pytest.mark.parametrize("d,fragment", [
    ({"metric": "energy_per_op_j", "op": "le", "bound": 1e-8, "at": {"activity": "saif"}}, "needs at.clock_mhz"),
    ({"metric": "power_w", "op": "le", "bound": 0.1, "at": {"activity": "saif", "scope": "peak"}}, "scope must be"),
    ({"metric": "power_w", "op": "le", "bound": 0.1, "at": {"colour": "red"}}, "unknown at key"),
    ({"metric": "lut", "op": "le", "bound": 10, "at": {"activity": "saif"}}, "only power"),
    ({"metric": "idle_power_w", "op": "le", "bound": 0.1, "at": {"activity": "vectorless"}}, "idle_power is judged"),
])
def test_goal_mapping_refusals(d, fragment) -> None:
    with pytest.raises(G.GoalError, match=fragment):
        G.load({"goals": [d]})


def test_plain_and_saif_power_goals_coexist_but_not_twice() -> None:
    G.load({"goals": [{"metric": "power_w", "op": "le", "bound": 0.5}, {"metric": "power_w", "op": "le", "bound": 0.002, "at": {"activity": "saif"}}]})
    with pytest.raises(G.GoalError, match="second goal"):
        G.load({"goals": [{"metric": "power_w", "op": "le", "bound": 0.002, "at": {"activity": "saif"}}] * 2})


def test_trace_requirement_states_the_scenario() -> None:
    r = G.requirements({"goals": [{"metric": "power_w", "op": "le", "bound": 0.002, "at": {"activity": "saif", "scenario": "one vector per 20000 clk", "clock_mhz": 50}}]})
    c = r[0]["performance"]["condition"]
    assert "SAIF" in c and "one vector per 20000 clk" in c and "50 MHz" in c


# --- the parser -------------------------------------------------------------------------------------------------------------

def test_parse_report_in_uw_and_in_w() -> None:
    s = PS.parse_report(report(matched="83%   (8109/9823)", hier=[("blk", 4111.487), ("  u1", 100.0)]))
    assert s["unit"] == "uW" and s["dynamic_w"] == pytest.approx(4.111484e-3) and s["total_w"] == pytest.approx(0.087987383)
    assert s["nets_matched"] == {"pct": 83, "matched": 8109, "total": 9823, "fraction": pytest.approx(8109 / 9823)}
    assert s["activity_file"] == "ln.saif" and s["confidence"] == "High"
    assert s["hierarchy"][0] == {"name": "blk", "depth": 0, "power_w": pytest.approx(4.111487e-3)}
    assert s["hierarchy"][1]["depth"] == 1
    assert s["confidence_rows"]["Internal nodes activity"]["confidence"] == "Medium"
    assert s["components"]["Clocks"] == pytest.approx(4111.484 * 0.7e-6)
    w = PS.parse_report(report(total=0.336, dyn=0.003, unit="W", matched="NA", act=None))
    assert w["unit"] == "W" and w["dynamic_w"] == 0.003 and w["nets_matched"] is None and w["activity_file"] is None


def test_parse_hier_all_columns() -> None:
    s = PS.parse_report(report(hier=[("blk", 2000.0)], hier_all=True))
    assert s["hierarchy"][0]["power_w"] == pytest.approx(2e-3) and s["hierarchy"][0]["clock_w"] == pytest.approx(1.4e-3)


def test_not_a_report_is_refused() -> None:
    with pytest.raises(ValueError, match="not a report_power"):
        PS.parse_report("Timing report\nWNS 1.0")


def test_real_public_report_parses() -> None:
    t = (Path(__file__).resolve().parents[2] / "results" / "102_stage3" / "build_base" / "power.rpt").read_text()
    s = PS.parse_report(t)
    assert s["total_w"] == pytest.approx(0.336) and s["nets_matched"] is None and s["hierarchy"][0]["name"] == "fcs_top"


# --- the verdict ------------------------------------------------------------------------------------------------------------

def test_saif_goal_met_and_not_met() -> None:
    r = rec(active=report(dyn=1500.0), idle=report(dyn=150.0))
    assert PS.evaluate(goal("power<=2mW@saif"), r)["met"] is True
    v = PS.evaluate(goal("power<=1mW@saif"), r)
    assert v["met"] is False and v["value"] == pytest.approx(1.5e-3) and v["coverage"] == pytest.approx(0.95, abs=1e-2)


def test_under_ninety_percent_is_reported_not_judged() -> None:
    r = rec(active=report(dyn=500.0, matched="83%   (8109/9823)"))
    for text in ("power<=2mW@saif", "power<=0.1mW@saif"):          # neither passes nor fails
        v = PS.evaluate(goal(text), r)
        assert v["met"] is None and v["value"] == pytest.approx(5e-4) and "under 90%" in v["reason"]
    ok = rec(active=report(dyn=500.0, matched="95%   (950/1000)"))
    assert PS.evaluate(goal("power<=2mW@saif"), ok)["met"] is True


def test_vectorless_number_never_passes_a_saif_goal() -> None:
    vl = report(dyn=18780.0, act=None, matched="NA")
    r = rec(active=None, vectorless=vl)
    v = PS.evaluate(goal("power<=2mW@saif"), r)
    assert v["met"] is None and "never judged on the vectorless number" in v["reason"] and v["vectorless"]["dynamic_w"] == pytest.approx(0.01878)
    assert PS.evaluate(goal("power<=2mW@saif"), None)["met"] is None
    # a run whose report read no activity file (a vectorless report filed as a run) is refused
    bad = rec(active=report(dyn=100.0, act=None, matched="NA"))
    v = PS.evaluate(goal("power<=2mW@saif"), bad)
    assert v["met"] is None and "no simulation activity file" in v["reason"]


def test_side_by_side_vectorless_is_carried() -> None:
    r = rec(active=report(dyn=1500.0, matched="95%   (95/100)"), vectorless=report(dyn=18780.0, act=None, matched="NA"))
    v = PS.evaluate(goal("power<=2mW@saif"), r)
    assert v["vectorless"]["dynamic_w"] == pytest.approx(0.01878) and v["confidence"] == "High"


def test_rtl_saif_never_passes() -> None:
    r = rec(active=report(dyn=100.0, matched="99%   (99/100)"), basis="rtl")
    v = PS.evaluate(goal("power<=2mW@saif"), r)
    assert v["met"] is None and "from rtl simulation" in v["reason"]


def test_clock_and_operation_period_must_match() -> None:
    r = rec(active=report(dyn=100.0, matched="99%   (99/100)"))
    assert PS.evaluate(goal("power<=2mW@saif", clock_mhz=100), r)["met"] is None
    assert "bench ran at 50 MHz" in PS.evaluate(goal("power<=2mW@saif", clock_mhz=100), r)["reason"]
    assert PS.evaluate(goal("power<=2mW@saif", clock_mhz=50), r)["met"] is True
    assert "one operation per 20000" in PS.evaluate(goal("power<=2mW@saif", clk_per_op=1000), r)["reason"]


def test_idle_and_total_scope_and_hierarchy_row() -> None:
    ok = "95%   (95/100)"
    r = rec(active=report(dyn=1500.0, matched=ok, hier=[("blk", 1500.0), ("  core", 900.0)]), idle=report(dyn=150.0, matched=ok))
    assert PS.evaluate(goal("idle_power<=0.2mW@saif"), r)["met"] is True
    assert PS.evaluate(goal("idle_power<=0.1mW@saif"), r)["met"] is False
    assert PS.evaluate(goal("power<=2mW@saif", scope="total"), r)["met"] is False        # device static (about 84 mW) counts in total scope
    h = PS.evaluate(goal("power<=1mW@saif", hier="core"), r)
    assert h["met"] is True and h["value"] == pytest.approx(9e-4)
    assert PS.evaluate(goal("power<=1mW@saif", hier="nope"), r)["met"] is None


def test_energy_per_op() -> None:
    r = rec(active=report(dyn=2000.0, matched="95%   (95/100)"))
    g = G.from_dict({"metric": "energy_per_op_j", "op": "le", "bound": 1e-6, "at": {"activity": "saif", "clock_mhz": 50, "clk_per_op": 20000}})
    v = PS.evaluate(g, r)
    assert v["value"] == pytest.approx(2e-3 * 20000 / 50e6) and v["met"] is True            # 0.8 uJ per operation


# --- the scripts and the collect step ----------------------------------------------------------------------------------------

def test_netlist_conn_include_handles_escaped_and_plain_ports() -> None:
    nl = "module blk (\n  clk,\n  \\x_in[1] ,\n  \\x_in[0] ,\n  start,\n  valid);\n  input clk;\nendmodule\n"
    t = PS.netlist_conn_include(nl, "blk")
    assert ".\\x_in[1] (x_in[1])" in t and ".clk(clk)" in t and t.count(",") == 4
    with pytest.raises(ValueError):
        PS.netlist_conn_include(nl, "other")


def test_plan_and_collect(tmp_path: Path) -> None:
    PS.plan(tmp_path, dcp="/b/post_route.dcp", top="blk", bench="tb", dut_path="dut", clock_mhz=50.0, bench_files=["tb.sv"],
            scenarios={"active": {"clk_per_op": 20000, "warmup_ns": 1000, "scenario": "x"}, "idle": {"scenario": "none"}})
    p = (tmp_path / "power.tcl").read_text()
    assert "set_units -power uW" in p and "read_saif -out_file power_active_unmatched.txt -strip_path tb/dut active.saif" in p
    assert (tmp_path / "sim_active.tcl").read_text().startswith("run 1000 ns\nopen_saif active.saif\nlog_saif [get_objects -r /tb/dut/*]")
    assert "write_verilog -force -mode funcsim" in (tmp_path / "netlist.tcl").read_text()
    (tmp_path / "power_active.rpt").write_text(report(matched="95%   (95/100)", hier=[("blk", 4111.4)]))
    (tmp_path / "vectorless.rpt").write_text(report(dyn=18780.0, act=None, matched="NA"))
    out = PS.collect(tmp_path)
    assert sorted(out["runs"]) == ["active"] and out["missing"] == ["idle"]
    assert out["runs"]["active"]["clock_mhz"] == 50.0 and out["runs"]["active"]["clk_per_op"] == 20000
    assert PS.load(tmp_path)["vectorless"]["dynamic_w"] == pytest.approx(0.01878)
    assert PS.evaluate(goal("idle_power<=0.2mW@saif"), PS.load(tmp_path))["met"] is None        # the missing idle run is not guessed


def test_cli_evaluate(tmp_path: Path) -> None:
    (tmp_path / "spec.yaml").write_text("goals:\n  - {metric: power_w, op: le, bound: 0.002, at: {activity: saif}}\n")
    (tmp_path / "r.json").write_text(json.dumps(rec(active=report(dyn=1000.0, matched="95%   (95/100)"))))
    assert PS.main(["evaluate", str(tmp_path / "spec.yaml"), str(tmp_path / "r.json")]) == 0


# --- the lever list --------------------------------------------------------------------------------------------------------

LEVERS = """BUF u_gate BUFGCE CE=signal
BUF u_free BUFGCE CE=const1
BRAM r1 RAMB36E1 ENA=signal ENB=signal DOA_REG=1 DOB_REG=0
BRAM r2 RAMB18E1 ENA=const1 ENB=const1 DOA_REG=0 DOB_REG=0
FF u_core total=500 ce_signal=0 ce_const1=500
FF u_small total=10 ce_signal=0 ce_const1=10
FF u_en total=200 ce_signal=200 ce_const1=0
"""
DSP = "u_dsp0 DSP48E1 AREG=1 BREG=1 MREG=1 PREG=1\nu_dsp1 DSP48E1 AREG=0 BREG=0 MREG=0 PREG=0\n"


def test_lever_list() -> None:
    res = PL.inspect(LEVERS, DSP, {"a.v": "assign gclk = clk & en;\n"})
    by = {i["id"]: i for i in res["items"]}
    assert res["advisory"] is True
    assert by["clock_gating"]["status"] == "used" and "u_gate" in by["clock_gating"]["evidence"]
    assert by["register_enable"]["status"] == "partly" and "u_core" in by["register_enable"]["evidence"] and "u_small" not in by["register_enable"]["evidence"].split("none")[0].split("no enabled register:")[-1]
    assert by["bram_enable"]["status"] == "partly" and "1 use the output register" in by["bram_enable"]["evidence"]
    assert by["dsp_registers"]["status"] == "partly" and "1 of 2" in by["dsp_registers"]["evidence"]
    assert by["rtl_gated_clock"]["status"] == "not_used" and "assign gclk" in by["rtl_gated_clock"]["evidence"]


def test_lever_list_unknown_and_not_applicable() -> None:
    by = {i["id"]: i for i in PL.inspect(None, None, None)["items"]}
    assert {i["status"] for i in by.values()} == {"unknown"}
    by = {i["id"]: i for i in PL.inspect("FF top total=8 ce_signal=8 ce_const1=0\n", "", {"a.v": "module m; endmodule"})["items"]}
    assert by["bram_enable"]["status"] == "n/a" and by["dsp_registers"]["status"] == "n/a" and by["rtl_gated_clock"]["status"] == "used"
    assert by["clock_gating"]["status"] == "not_used"
    no_gate = {i["id"]: i for i in PL.inspect("", "", None, allows_clock_gating=False)["items"]}
    assert "spec does not allow" in no_gate["clock_gating"]["advice"]


def test_normalise_saif_names(tmp_path: Path) -> None:
    raw = "(INSTANCE dut\n   (NET\n      (beta\\[0\\] (T0 3))\n      (\\\\br\\[0\\]_i_29_n_0\\  (T0 1))\n      (\\\\v_acc_reg_n_0_\\[19\\]\\  (T0 2))\n"
    assert PS.normalise_saif(raw).count("(br\\[0\\]_i_29_n_0  (T0 1)") == 1 and "(beta\\[0\\] (T0 3)" in PS.normalise_saif(raw)
    assert "(\\br\\[0\\]_i_29_n_0  (T0 1)" in PS.normalise_saif(raw, "single")
    f = tmp_path / "a.saif"
    f.write_text(raw)
    assert PS.normalise_files([f]) == ["a.saif: 2 net names rewritten"] and (tmp_path / "a.orig.saif").read_text() == raw
    assert PS.normalise_files([f]) == ["a.saif: 0 net names rewritten"]          # already normal; the original is kept
    with pytest.raises(ValueError):
        PS.normalise_saif(raw, "other")


def test_power_tcl_reads_raw_names_then_normalised(tmp_path: Path) -> None:
    PS.plan(tmp_path, dcp="x.dcp", top="blk", bench="tb", dut_path="dut", clock_mhz=50.0, bench_files=[], scenarios={"active": {"scenario": "x"}})
    t = (tmp_path / "power.tcl").read_text()
    assert t.index("active.orig.saif") < t.index("-strip_path tb/dut active.saif") and "power_active_rawnames.rpt" in t
    (tmp_path / "power_active.rpt").write_text(report(matched="100%   (10/10)", hier=[("blk", 1.0)]))
    (tmp_path / "power_active_rawnames.rpt").write_text(report(matched="81%   (81/100)", dyn=8667.0))
    run = PS.collect(tmp_path)["runs"]["active"]
    assert run["summary"]["nets_matched"]["pct"] == 100 and run["raw_names"]["nets_matched"]["pct"] == 81
