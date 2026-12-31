"""Brief 518: findings of our own gates that were untrue of right designs, and beside each mend a planted fault of the kind it could now miss.

The recorded dumps in fixtures/false_stops_518 were made by its vivado_518.tcl (Vivado 2026.1, xc7a100tcsg324-1, synthesis only)."""
from __future__ import annotations

from pathlib import Path

import pytest

from flow import cdc_margin as CM
from flow import clock_mux_check as MX
from flow import gates, io_check
from flow import iob_check as IC
from flow.checks import elab
from flow.checks import resets as RS

FX = Path(__file__).parent / "fixtures" / "false_stops_518"
R105 = Path(__file__).resolve().parents[2] / "results" / "105_constraints_survey" / "raw"
needs_tool = pytest.mark.skipif(elab.find_tool() is None, reason="yosys (OSS CAD Suite) not installed")
CFG = {"synchronisers": set(RS.RECOGNISED), "declared": set(), "async_inputs": set()}


# ---- a reset synchroniser is known by its shape -----------------------------------------------------------------------------------
FAULTY = {"f_one", "f_bare", "f_data", "f_same", "f_clk_a", "f_clk_b", "f_ctl_a", "f_ctl_b", "f_tap", "f_raw"}


@needs_tool
def test_source_only_the_right_synchronisers_are_exempt(tmp_path: Path) -> None:
    d = tmp_path / "x"
    d.mkdir()
    src = d / "resets.sv"
    src.write_text((FX / "resets.sv").read_text())
    parts: dict[str, str] = {}
    fs = RS.source_findings(d, [src], dict(CFG), root=d, top="resets", parts=parts)
    assert parts["source"] == "ran"
    lines = src.read_text().splitlines()
    flagged = {ln for f in fs if f["code"] == "RST-ASYNC-01" for ln in [f["line"]]}
    for n, text in enumerate(lines, 1):
        if "always_ff" in text and " or posedge " in text:
            name = text.split("<=")[0].split()[-1]
            assert (n in flagged) == (name in FAULTY), (name, sorted(flagged))


def test_netlist_only_the_right_synchronisers_are_exempt() -> None:
    rows = RS.read_scan(FX / "resets_scan.tsv")
    chain = {r["cell"] for r in rows if r["sync_chain"] == "1"}
    assert chain == {"ok_reg[0]", "ok_reg[1]", "ok_reg[2]", "lo_a_reg", "lo_b_reg"}
    assert {r["cell"] for r in rows if r["ref"] in ("FDCE", "FDPE")} - chain >= {"f_data_reg[0]", "f_data_reg[1]", "f_tap_reg[0]", "f_tap_reg[1]", "f_clk_b_reg", "f_ctl_b_reg", "f_raw_reg"}
    f = [x for x in RS.netlist_findings(rows, dict(CFG)) if x["code"] == "RST-ASYNC-01"]
    assert f and not any(c in x["message"] for x in f for c in ("ok_reg", "lo_a"))


def test_netlist_crossing_reset_into_a_synchroniser_is_none_and_beside_it_is_one() -> None:
    row = {"cell": "u/s_reg[0]", "ref": "FDPE", "pin": "PRE", "pin_inverted": "0", "clock": "b", "hier": "m", "root_kind": "cell", "root": "r_reg", "root_ref": "FDRE",
           "root_inverted": "0", "path": "", "root_clock": "a", "root_async_reg": "", "root_hier": "", "d_ref": "GND", "q_refs": "FDPE", "sync_struct": ""}
    assert RS.netlist_findings([{**row, "sync_chain": "1"}], dict(CFG)) == []
    for r in ({**row, "sync_chain": ""}, row):                                  # not a stage; and a scan from before the column
        assert {f["code"] for f in RS.netlist_findings([r], dict(CFG))} == {"RST-ASYNC-01", "RST-CDC-01"}
    lut = {**row, "sync_chain": "1", "root_ref": "LUT2", "root": "g"}           # logic in front of the synchroniser stays a finding
    assert {f["code"] for f in RS.netlist_findings([lut], dict(CFG))} == {"RST-LUT-01"}


# ---- an input that is bounded, not timed ------------------------------------------------------------------------------------------
def test_only_an_input_taken_by_synchronisers_alone_may_be_bounded() -> None:
    got = {x.split("|")[1]: x.split("|")[2:] for x in (FX / "io_paths_synth.txt").read_text().splitlines() if x.startswith("INPUT|")}
    assert got == {"ok": ["1", "1", "1"], "f_plain": ["1", "0", "1"], "f_tap": ["1", "0", "1"], "f_two": ["2", "1", "2"], "f_half": ["1", "0", "0"]}
    assert gates.bounded_async_inputs(FX, "synth") == {"ok"}
    text = (FX / "check_timing_synth.rpt").read_text()
    ports = gates.parse_check_timing_ports(text)
    assert set(ports["partial_input_delay"]) == set(got)                       # Vivado says the same of all five
    counts = {"partial_input_delay": 5}
    assert not gates.unconstrained_ok(counts, ports, set(), bounded={"ok"})
    assert gates.unconstrained_ok({"partial_input_delay": 1}, {"partial_input_delay": ["ok"]}, set(), bounded={"ok"})
    assert not gates.unconstrained_ok({"partial_input_delay": 1}, {"partial_input_delay": ["ok"]}, set())
    assert not gates.unconstrained_ok({"partial_input_delay": 1}, {}, set(), bounded={"ok"})          # no names: nothing is excused
    assert not gates.unconstrained_ok({"no_input_delay": 1}, {"no_input_delay": ["ok"]}, set(), bounded={"ok"})
    w = gates._bounded_input_warning(ports, {"ok"}, "post_synth")
    assert w[0]["ports"] == ["ok"] and gates._bounded_input_warning({}, {"ok"}, "post_synth") == []


# ---- the select of a clock multiplexer --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind,verdict", [(0, "pass"), (1, "fail"), (2, "fail"), (3, "fail")])
def test_only_the_select_that_may_change_at_any_time_is_no_hidden_crossing(kind: int, verdict: str) -> None:
    r = MX.judge((FX / f"mux_{kind}.tsv").read_text(), (FX / f"mux_{kind}.ci.rpt").read_text())
    assert r["verdict"] == verdict, r
    assert ("CLKMUX-SRC-GROUPED" in {f["code"] for f in r["findings"]}) == (verdict == "fail")


# ---- the mark on an I/O register --------------------------------------------------------------------------------------------------
def test_a_marked_register_in_the_io_logic_is_honoured_and_one_in_a_slice_is_not() -> None:
    d = "PART|xc7a100tcsg324-1|artix7\nMARKED|u/a_reg|FDRE|TRUE|{}|{}|REGISTER.SDR.FDRE\n# end\n"
    good = IC.evaluate(d.format("ILOGICE3.IFF", "ILOGIC_X0Y109"))
    assert good["pass"] and good["registers"][0]["packed"]
    for bel, site in (("SLICEL.AFF", "SLICE_X3Y3"), ("", "")):
        bad = IC.evaluate(d.format(bel, site))
        assert not bad["pass"] and bad["findings"][0]["code"] == "IOB-MARK-ORPHAN"


# ---- a delay against the data sheet ------------------------------------------------------------------------------------------------
IN = {"name": "i", "kind": "source_synchronous", "direction": "in", "ports": ["D"], "data_sheet": {"tco_max_ns": 7.15, "tco_min_ns": 1.0, "trace_ns": 0.7}}
OUT = {"name": "o", "kind": "system_synchronous", "direction": "out", "ports": ["Q"], "data_sheet": {"tsu_ns": 8.0, "th_ns": 0.0, "trace_ns": 0.7}}


def _io(i: dict, mx: float, mn: float, comment: str = "# from the data sheet") -> tuple[set[str], set[str]]:
    c = "set_input_delay" if i["direction"] == "in" else "set_output_delay"
    x = f"create_clock -name c -period 16.67 [get_ports CK]\n{comment}\n{c} -clock c -max {mx} [get_ports {i['ports'][0]}]\n{comment}\n{c} -clock c -min {mn} [get_ports {i['ports'][0]}]\n"
    r = io_check.evaluate(None, "synth", [("a.xdc", x)], [i], [], [])
    return {f["rule"] + f["message"].split(": -")[-1][:3] if f["rule"] == "IO-VALUE" else f["rule"] for f in r["failures"]}, {w["code"] for w in r["warnings"]}


@pytest.mark.parametrize("i,mx,mn,fails", [
    (IN, 7.85, 1.7, set()), (IN, 7.35, 0.8, set()), (IN, 9.0, 0.0, set()),              # the formula; the clock's trace cancels; stricter on both sides
    (IN, 7.0, 0.8, {"IO-VALUEmax"}),                                                    # below the device's own tCO: never right
    (IN, 7.85, 2.0, {"IO-VALUEmin"}), (IN, 7.85, -1.0, {"IO-VALUEmin"}),                # hides a hold violation; the wrong sign
    ({**IN, "kind": "system_synchronous"}, 7.35, 0.8, {"IO-VALUEmax"}),                 # the clock does not come with the data: its trace cancels nothing
    ({**IN, "data_sheet": {**IN["data_sheet"], "clock_trace_ns": 0.1}}, 7.35, 0.8, {"IO-VALUEmax"}),       # the traces are declared, and differ
    ({**IN, "data_sheet": {**IN["data_sheet"], "clock_trace_ns": 0.7}}, 7.15, 1.0, set()),
    (OUT, 9.0, 0.0, set()), (OUT, 8.7, 0.7, set()), (OUT, 8.0, 0.0, {"IO-VALUEmax"}), (OUT, 8.7, 1.5, {"IO-VALUEmin"})])
def test_only_a_delay_on_the_unsafe_side_stops(i: dict, mx: float, mn: float, fails: set[str]) -> None:
    assert _io(i, mx, mn)[0] == fails


def test_a_delay_without_its_derivation_is_a_warning_and_the_author_is_still_told() -> None:
    fails, warns = _io(IN, 7.85, 1.7, "# 1 to 7.15 after the edge")
    assert not fails and warns == {"IO-NO-FORMULA", "IO-CLOCK-TRACE"}         # the second since brief 519: the clock's trace is not declared
    x = "create_clock -name c -period 10 [get_ports CK]\nset_input_delay -clock c -max 3 [get_ports D]\n"
    assert "IO-NO-FORMULA" in {f["rule"] for f in io_check.static_findings([("a.xdc", x)])}


# ---- the skew of a bus bounded by its clocks --------------------------------------------------------------------------------------
CLOCKS = {"a": {"period": 10.0, "root": "a"}, "b0": {"period": 16.67, "root": "b"}}


def _rows(*r: tuple[str, str, float]) -> list[dict]:
    return CM.parse_exceptions_dpo("\n".join(f"{n}         {f}   *               {t}      max_dpo={v}       -   " for n, (f, t, v) in enumerate(r, 5)))


def test_the_bound_of_a_clock_pair_is_the_line_of_its_own_direction() -> None:
    g = "[get_clocks -include_generated_clocks b]"
    there, back = ("[get_clocks a]", g, 8.0), (g, "[get_clocks a]", 500.0)
    assert CM.covering_dpo(_rows(there, back), "a", "b0", CLOCKS) == 8.0
    assert CM.covering_dpo(_rows(there, back), "b0", "a", CLOCKS) == 500.0
    assert CM.covering_dpo(_rows(("[get_clocks a]", "[get_clocks b]", 8.0), ("[get_cells x]", "[get_cells y]", 900.0)), "a", "b0", CLOCKS) == 900.0      # which line is not known: the loosest
    assert CM.covering_dpo([], "a", "b0", CLOCKS) is None


def _bus(tmp: Path, src: str, dpo: str) -> dict:
    """Brief 105's Gray bus, with the exceptions report this case needs."""
    d = tmp / "b"
    d.mkdir()
    for f in ("cdc_paths_synth.rpt", "cdc_synth.rpt"):
        (d / f).write_text((R105 / src / f).read_text())
    (d / "bus_skew_route.rpt").write_text("Bus Skew Report\n\nNo bus skew constraints\n")
    (d / "exceptions_route.rpt").write_text(dpo)
    return CM.evaluate(d, part="xc7a100tcsg324-1")


@pytest.mark.parametrize("src,dpo,stops", [("m3_b", "5  [get_clocks *]  *  [get_clocks *]  max_dpo=6  -\n", False),
                                           ("m3_b", "5  [get_clocks *]  *  [get_clocks *]  max_dpo=600  -\n", True),      # a bound that bounds nothing
                                           ("m3_b", "", True)])
def test_a_bus_is_bounded_only_by_a_tight_exception(tmp_path: Path, src: str, dpo: str, stops: bool) -> None:
    r = _bus(tmp_path, src, dpo)
    f = [x for x in r["findings"] if x["code"] == "CDCM-SKEW-MISSING"]
    assert bool([x for x in f if x["level"] == "gate"]) == stops, r["findings"]
    assert stops or f, "without set_bus_skew the crossing is still named"


def test_a_bus_with_one_bit_left_out_of_the_exception_is_stopped(tmp_path: Path) -> None:
    from flow import cdc_structure
    d = tmp_path / "b"
    d.mkdir()
    text = (R105 / "m3_b" / "cdc_synth.rpt").read_text()
    row = next(ln for ln in text.splitlines() if "Max Delay Datapath Only" in ln)
    (d / "cdc_synth.rpt").write_text(text.replace(row, row.replace("Max Delay Datapath Only", "None                   ")))
    (d / "cdc_paths_synth.rpt").write_text((R105 / "m3_b" / "cdc_paths_synth.rpt").read_text())
    (d / "bus_skew_route.rpt").write_text("Bus Skew Report\n\nNo bus skew constraints\n")
    (d / "exceptions_route.rpt").write_text("5  [get_clocks *]  *  [get_clocks *]  max_dpo=6  -\n")
    s = cdc_structure.evaluate(d / "cdc_paths_synth.rpt", d / "cdc_synth.rpt")
    assert not s["pass"] or not CM.evaluate(d)["pass"]
