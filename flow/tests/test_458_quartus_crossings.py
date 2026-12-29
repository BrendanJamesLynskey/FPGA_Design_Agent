"""Brief 458: clock crossings, synchroniser failure rate, exceptions and constraint checks judged on a Quartus build.

The property: a crossing with no synchroniser, a synchroniser with too little time to settle, a clock relation nobody stated and a constraint that does nothing each fail
the build by name; what the reports cannot answer is "not judged" and never a pass. The report texts are SYNTHETIC, in Quartus's layout, with typed figures (the licence does
not allow publishing real ones). The seeded faults they stand for are ``flow/quartus/proof/faults/f20`` to ``f39``; the last test judges their local builds.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.graph import stages as ST  # noqa: E402
from flow import cdc_margin  # noqa: E402
from flow.quartus import crossings as X  # noqa: E402
from flow.quartus import gates as QG  # noqa: E402
from flow.quartus import project as QP  # noqa: E402

PASS = ROOT / "flow" / "tests" / "fixtures" / "quartus_351" / "pass"
FAULTS = ROOT / "flow" / "quartus" / "proof" / "faults"
TWO = ["CLOCK\tca\tbase\t\tMAX10_CLK1_50", "CLOCK\tcb\tbase\t\tMAX10_CLK2_50"]
BIG, NONE = "Greater than 1 Billion", "Not Calculated"


def table(title: str, head: list[str], *rows: list[str]) -> str:
    return "\n".join(["+---+", f"; {title} ;", "+---+", "; " + " ; ".join(head) + " ;", "+---+", *("; " + " ; ".join(r) + " ;" for r in rows), "+---+"]) + "\n"


MARKED, LISTED = "User Specified", "Automatic"


def section(i: int, node: str, how: str | None, stages: int | None) -> str:
    """One chain's own section, with the three rows that are read; None leaves a row out."""
    rows = [["Synchronization Node", node]] + ([["Method of Synchronizer Identification", how]] if how else []) + ([["Number of Synchronization Registers in Chain", str(stages)]] if stages is not None else [])
    return f"Synchronizer Chain #{i}: Worst-Case MTBF is typed\n===\n" + table("Chain", ["Property", "Value"], *rows) + "\n"


def meta(*corners: dict[str, str], found: int | None = None, how: str | dict | None = MARKED, stages: int | None = 2) -> str:
    """``report_metastability`` with one ``{first register: MTBF}`` per operating condition. ``how``: the way the chains were found, for all or by first register."""
    out = ""
    for c in corners:
        out += "---\n; MTBF Summary ;\n---\n" + f"Number of Synchronizer Chains Found: {len(c) if found is None else found}\nShortest Synchronizer Chain: 2 Registers\n\n"
        out += table("Synchronizer Summary", ["Source Node", "Synchronization Node", "Worst-Case MTBF (Years)", "Typical MTBF (Years)", "Included in Design MTBF"],
                     *([f"src_{n}", n, v, v, "Yes"] for n, v in c.items())) + "\n" + "".join(section(i, n, how.get(n, MARKED) if isinstance(how, dict) else how, stages) for i, n in enumerate(c, 1))
    return out


def xfer(*cut: tuple[str, str], timed: tuple = ()) -> str:
    return "\n".join(table(title, ["From Clock", "To Clock", "RR Paths", "FR Paths", "RF Paths", "FF Paths"],
                           *([a, b, "false path", "0", "0", "0"] for a, b in cut), *([a, b, "3", "0", "0", "0"] for a, b in timed)) for title in ("Setup Transfers", "Hold Transfers"))


def build(tmp: Path, lines: list[str] | None = None, sdc: str = "", spec: str = "", net: str | None = "END\n", **reports: str) -> dict:
    tmp.mkdir(exist_ok=True)
    d = tmp / "build"
    shutil.copytree(PASS, d)
    if lines is not None:
        (d / "crossings.txt").write_text("\n".join([*lines, "END"]) + "\n")
    for name, text in reports.items():
        (d / f"{name}.rpt").write_text(text)
    (tmp / "design.sdc").write_text(sdc)
    if net is not None:
        (d / "async_inputs.txt").write_text(net)
    prep = json.loads((d / "prepare.json").read_text())
    prep.update(sdc=[str(tmp / "design.sdc")], design=str(tmp))
    (d / "prepare.json").write_text(json.dumps(prep))
    if spec:
        (tmp / "spec.yaml").write_text(spec)
    return QG.evaluate(d)


def crossing(mtbf: str = BIG, fan: str = "s2", how: str = "cut", fin: str = "t_q", levels: int = 0) -> dict:
    return {"lines": [*TWO, f"XING\tca\tcb\t{how}\tt_q\ts1\t{levels}", "FAN\ts1\t" + fan, "FIN\ts1\t" + fin, "OUT\tLEDR[0]"], "metastability": meta(*[{"s1": mtbf}] * 3),
            "clock_transfers": xfer(("ca", "cb")) if how == "cut" else xfer(timed=(("ca", "cb"),))}


def failed(r: dict) -> set[str]:
    return {k for k, v in r["gates"].items() if not v}


def why(r: dict, gate: str) -> str:
    return " ".join((r["stages"]["post_route"].get("findings") or {}).get(gate) or [])


# ---- crossings ----------------------------------------------------------------------------------------------------------------------------

def test_a_marked_synchroniser_passes_every_gate(tmp_path):
    r = build(tmp_path, **crossing())
    assert not failed(r)
    assert all(r["gates"][g] is True for g in (X.CROSSINGS, X.MTBF, X.TRANSFERS, X.EXCEPTIONS, X.CHECKS))


def test_a_crossing_with_no_chain_fails_and_says_how_to_mend_it(tmp_path):
    a = crossing()
    a["metastability"] = (PASS / "metastability.rpt").read_text()
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS}
    text = why(r, X.CROSSINGS)
    assert "t_q (ca) to s1 (cb)" in text and "SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" in text


def test_a_chain_whose_first_stage_feeds_two_registers_fails(tmp_path):
    r = build(tmp_path, **crossing(fan="s2\tpeek"))
    assert failed(r) == {X.CROSSINGS} and "peek" in why(r, X.CROSSINGS)


def test_a_first_stage_that_drives_a_pin_fails(tmp_path):
    assert failed(build(tmp_path, **crossing(fan="LEDR[0]"))) == {X.CROSSINGS}


def test_logic_before_a_synchroniser_fails(tmp_path):
    a = crossing()
    a["lines"].insert(3, "XING\tca\tcb\tcut\tg_q\ts1\t1")
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS} and "logic stands before" in why(r, X.CROSSINGS)
    assert failed(build(tmp_path / "b", **crossing(levels=2))) == {X.CROSSINGS} and not failed(build(tmp_path / "c", **crossing(levels=1)))


def test_a_bounded_crossing_still_needs_a_synchroniser(tmp_path):
    a = crossing(how="timed")
    a["metastability"] = (PASS / "metastability.rpt").read_text()
    exc = table("Report Exceptions Summary", ["Status", "Exception Command", "From", "To", "Value"], ["Complete", "set_max_delay", "[get_registers {t_q}]", "", "5.000"])
    assert failed(build(tmp_path, sdc="set_max_delay -from [get_registers {t_q}] 5.000\n", exceptions=exc, **a)) == {X.CROSSINGS}


HELD = [*TWO, "XING\tca\tcb\tcut\treq\ts1\t1", "FAN\ts1\ts2", "FIN\ts1\treq", "XING\tca\tcb\tcut\tbus\td\t1", "FAN\td\tnext", "FIN\td\tbus\ten", "FIN\ten\ts2\tother"]


def test_data_held_by_a_synchronised_enable_needs_a_simulation(tmp_path):
    a = {**crossing(), "lines": HELD}
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS} and "bus (ca) to d" in why(r, X.CROSSINGS) and "simulation" in why(r, X.CROSSINGS)      # test_460_held_data.py: with one
    a["lines"] = [x.replace("\tbus\td\t1", "\tbus\td\t3") for x in HELD]                    # logic on the way: not a held value
    r = build(tmp_path / "b", **a)
    assert failed(r) == {X.CROSSINGS} and "simulation" not in why(r, X.CROSSINGS)


@pytest.mark.parametrize("local", ["b_q", "state[0]\tstate[1]", "SW[0]"])
def test_an_unsynchronised_signal_used_in_logic_fails(tmp_path, local):
    a = {**crossing(), "lines": [x for x in HELD if not x.startswith("FIN\td") and not x.startswith("FIN\ten")] + [f"FIN\td\tbus\t{local}", "FIN\tstate[0]\tstate[1]\tbus", "IN\tSW[0]"]}
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS} and "bus (ca) to d" in why(r, X.CROSSINGS)


def test_a_list_that_was_cut_short_is_not_a_pass(tmp_path):
    a = crossing()
    a["lines"].append("FULL\tca\tcb")
    r = build(tmp_path, **a)
    assert not failed(r) and {X.CROSSINGS, X.TRANSFERS} <= set(r["not_judged"]) and not {X.CROSSINGS, X.TRANSFERS} & set(r["gates"])


def test_a_pin_timed_by_a_virtual_clock_is_not_a_crossing(tmp_path):
    r = build(tmp_path, lines=[TWO[0], "CLOCK\tvclk\tbase\t", "OUT\tLEDR[0]", "IN\tKEY[0]", "XING\tca\tvclk\ttimed\tt_q\tLEDR[0]\t0", "XING\tvclk\tca\ttimed\tKEY[0]\tq\t0"])
    assert not failed(r) and "ca to vclk" in r["not_judged"][X.PIN_PATHS]


def test_a_design_with_one_clock_has_nothing_to_judge(tmp_path):
    r = build(tmp_path)
    assert not failed(r)
    for g in (X.CROSSINGS, X.MTBF, X.TRANSFERS):
        assert g not in r["gates"] and r["not_judged"][g]


# ---- failure rate -------------------------------------------------------------------------------------------------------------------------

def test_a_chain_with_no_figure_is_not_judged_and_never_a_pass(tmp_path):
    r = build(tmp_path, **crossing(NONE))
    assert not failed(r) and X.MTBF not in r["gates"]
    assert "Not Calculated" in r["not_judged"][X.MTBF] and "s1" in r["not_judged"][X.MTBF]


def test_a_low_figure_in_one_operating_condition_fails(tmp_path):
    a = crossing()
    a["metastability"] = meta({"s1": BIG}, {"s1": "2.5e+03"}, {"s1": BIG})
    r = build(tmp_path, **a)
    assert failed(r) == {X.MTBF} and "2.5e+03 years" in why(r, X.MTBF) and "s1" in why(r, X.MTBF)


def test_a_low_figure_fails_even_when_another_condition_has_none(tmp_path):
    a = crossing()
    a["metastability"] = meta({"s1": "2.5e+03"}, {"s1": NONE}, {"s1": BIG})
    assert failed(build(tmp_path, **a)) == {X.MTBF}


def test_the_limit_is_the_vivado_sides(tmp_path):
    assert X.MTBF_LIMIT_YEARS == cdc_margin.MTBF_TARGET_YEARS
    r = build(tmp_path, spec="mtbf_requirement: {years: 1.0e12, scope: per_chain, source: stated}\n", **crossing())
    assert not failed(r) and "stops at" in r["not_judged"][X.MTBF]                             # a longer requirement than the report can show
    r = build(tmp_path / "b", spec="mtbf_requirement: {years: 1.0e3, scope: per_chain, source: stated}\n", **crossing("2.5e+03"))
    assert r["gates"][X.MTBF] is True


def test_an_input_pin_whose_synchroniser_is_not_identified_is_named(tmp_path):
    d = tmp_path / "build"
    shutil.copytree(PASS, d)
    (tmp_path / "design.sdc").write_text("set_false_path -from [get_ports {SW[0]}]\n")
    prep = json.loads((d / "prepare.json").read_text())
    (d / "prepare.json").write_text(json.dumps({**prep, "sdc": [str(tmp_path / "design.sdc")]}))
    (d / "async_inputs.txt").write_text("PIN\tSW[0]\tmeta\nCLR\tSW[0]\nREG\tmeta\tq\nEND\n")
    r = QG.evaluate(d)
    assert X.MTBF not in r["gates"] and "meta" in r["not_judged"][X.MTBF]


@pytest.mark.parametrize("net", [None, "", "PIN\tSW[0]\tmeta\n", "PIN\tSW[0]\tmeta\nERR\tx\nEND\n"])
def test_an_unread_pin_list_is_not_a_pass(tmp_path, net):
    r = build(tmp_path, net=net, **crossing())
    assert X.MTBF not in r["gates"] and "async_inputs.txt" in r["not_judged"][X.MTBF]


@pytest.mark.parametrize("text,years", [(BIG, 1e9), ("1.5e+04", 1.5e4), ("0.002", 0.002), (NONE, None), ("n/a", None), ("", None)])
def test_the_mtbf_column(text, years):
    assert X.chain_years(text) == years


def test_a_design_that_misses_timing_has_no_figures_and_is_not_a_cut_off_report(tmp_path):
    a = crossing(NONE)
    a["metastability"] = re.sub(r"Number of [^\n]*\nShortest[^\n]*", "Design MTBF is not calculated because the design doesn't meet its timing requirements.", a["metastability"])
    r = build(tmp_path, **a)
    assert not failed(r) and "misses timing" in r["not_judged"][X.MTBF]
    a["metastability"] = a["metastability"].replace("Synchronizer Chain #1", "")
    assert {X.CROSSINGS, X.MTBF} <= failed(build(tmp_path / "b", **a))


# ---- how clocks relate --------------------------------------------------------------------------------------------------------------------

def test_two_oscillators_timed_together_fail(tmp_path):
    r = build(tmp_path, **crossing(how="timed"))
    assert failed(r) == {X.TRANSFERS} and "set_clock_groups -asynchronous" in why(r, X.TRANSFERS)


def test_a_bounded_crossing_is_not_an_undeclared_one(tmp_path):
    sdc = "set_max_delay -from [get_registers {t_*}] -to [get_registers {s1}] 5.000\n"
    exc = table("Report Exceptions Summary", ["Status", "Exception Command", "From", "To", "Value"], ["Complete", "set_max_delay", "[get_registers {t_*}]", "[get_registers {s1}]", "5.000"])
    assert not failed(build(tmp_path, sdc=sdc, exceptions=exc, **crossing(how="timed")))
    assert failed(build(tmp_path / "b", sdc=sdc.replace("t_*", "other"), exceptions=exc, **crossing(how="timed"))) == {X.TRANSFERS}


EXC = table("Report Exceptions Summary", ["Status", "Exception Command", "From", "To", "Value"], ["Complete", "set_max_delay", "x", "y", "5.000"])


@pytest.mark.parametrize("args,verdict", [
    ("-from [get_registers -nowarn {t_*}] -to [get_registers {u_s|s1}] 5", True), ("-from ca -to cb 5", True), ("-to [get_registers *s1] 5", True),
    ("-to [get_registers {u_s|s1x}] 5", False), ("5", False), ("-through [get_pins {a|b}] 5", None), ("-to $regs 5", None), ("-to [list a b] 5", None)])
def test_how_a_delay_bound_is_matched(tmp_path, args, verdict):
    a = crossing(how="timed")
    a["lines"] = [x.replace("\ts1", "\tsync2:u_s|s1") for x in a["lines"]]
    a["metastability"] = meta(*[{"sync2:u_s|s1": BIG}] * 3)
    r = build(tmp_path, sdc=f"set_max_delay {args}\n", exceptions=EXC, **a)
    assert r["gates"].get(X.TRANSFERS) is verdict
    assert (X.TRANSFERS in r["not_judged"]) == (verdict is None)


def test_clocks_that_never_run_together_may_be_cut(tmp_path):
    a = crossing()
    a["lines"][1] = "CLOCK\tcb\tbase\t\tMAX10_CLK1_50"
    a["metastability"] = (PASS / "metastability.rpt").read_text()
    assert failed(build(tmp_path, **a)) == {X.TRANSFERS}
    assert not failed(build(tmp_path / "b", sdc="set_clock_groups -logically_exclusive -group {ca} -group {cb}\n", **a))


def test_paths_that_only_the_transfer_report_has_fail(tmp_path):
    r = build(tmp_path, lines=TWO, clock_transfers=xfer(timed=(("ca", "cb"),)))
    assert failed(r) == {X.TRANSFERS} and "ca to cb" in why(r, X.TRANSFERS)


def test_clocks_of_one_source(tmp_path):
    a = crossing(how="timed")
    a["lines"][1] = "CLOCK\tcb\tgenerated\tca\tpll|clk[0]"
    assert not failed(build(tmp_path, **a))
    a = crossing()
    a["lines"][1] = "CLOCK\tcb\tgenerated\tca\tpll|clk[0]"
    assert not failed(build(tmp_path / "c", **a))                                              # cut and synchronised: more than it needs, not wrong
    a["metastability"] = (PASS / "metastability.rpt").read_text()
    r = build(tmp_path / "b", **a)
    assert failed(r) == {X.TRANSFERS} and "one source" in why(r, X.TRANSFERS)


# ---- exceptions and check_timing ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("status,cmd,src,fails", [
    ("Invalid", "set_false_path", "[get_registers {a}]", True), ("Fully overridden", "set_multicycle_path", "[get_registers {a}]", True),
    ("Invalid", "set_false_path", "[get_ports {KEY[1]}]", False), ("Complete", "set_false_path", "[get_registers {a}]", False),
    ("Partially overridden", "set_multicycle_path", "[get_registers {a}]", False)])
def test_an_exception_that_changes_nothing(tmp_path, status, cmd, src, fails):
    r = build(tmp_path, exceptions=table("Report Exceptions Summary", ["Status", "Exception Command", "From", "To", "Value"], [status, cmd, src, "", ""]))
    assert failed(r) == ({X.EXCEPTIONS} if fails else set())


def checks(item: str, reason: str) -> str:
    title = {"multicycle_consistency": "Setup/Hold Multicycle Consistency"}.get(item, item.replace("_", " ").title())
    return (PASS / "check_timing.rpt").read_text().replace(f"; {item} ; 0 ;", f"; {item} ; 1 ;") + "\n" + table(title, ["Port", "Reason"], ["x1", reason])


@pytest.mark.parametrize("item", sorted(X.JUDGED_CHECKS))
def test_each_judged_check_fails_with_its_fix(tmp_path, item):
    r = build(tmp_path, check_timing=checks(item, "wrong here"))
    assert failed(r) == {X.CHECKS} and X.JUDGED_CHECKS[item] in why(r, X.CHECKS) and "x1 wrong here" in why(r, X.CHECKS)
    assert failed(build(tmp_path / "b", check_timing=checks(item, "wrong here").rsplit("+---+\n; ", 2)[0])) == {X.CHECKS}    # counted, and no table


def test_one_value_for_minimum_and_maximum_is_how_a_slow_pin_is_written(tmp_path):
    r = build(tmp_path, check_timing=checks("io_min_max_delay_consistency", "Min rise delay is equal to max rise delay."))
    assert not failed(r) and r["gates"][X.CHECKS] is True


def test_a_recorded_check_does_not_fail(tmp_path):
    r = build(tmp_path, check_timing=(PASS / "check_timing.rpt").read_text().replace("; virtual_clock ; 0 ;", "; virtual_clock ; 1 ;"))
    assert not failed(r) and r["stages"]["post_route"]["crossings"]["check_timing"] == {"virtual_clock": 1}


# ---- a report that is not there -----------------------------------------------------------------------------------------------------------

READS = {"crossings.txt": {X.CROSSINGS, X.MTBF, X.TRANSFERS}, "metastability.rpt": {X.CROSSINGS, X.MTBF}, "clock_transfers.rpt": {X.TRANSFERS}, "check_timing.rpt": {X.CHECKS},
         "exceptions.rpt": {X.EXCEPTIONS}}


@pytest.mark.parametrize("name", sorted(READS))
@pytest.mark.parametrize("how", ["gone", "empty", "cut off"])
def test_a_missing_or_empty_report_fails_every_gate_that_reads_it(tmp_path, name, how):
    d = tmp_path / "build"
    shutil.copytree(PASS, d)
    text = (d / name).read_text()
    (d / name).unlink()
    if how != "gone":
        (d / name).write_text("" if how == "empty" else text[:len(text) // 3])
    r = QG.evaluate(d)
    assert READS[name] <= failed(r)
    assert all(name in why(r, g) for g in READS[name]) and not READS[name] & set(r["not_judged"])


def test_more_chains_than_listed_is_a_cut_off_report(tmp_path):
    a = crossing()
    a["metastability"] = meta(*[{"s1": BIG}] * 3, found=7)
    assert {X.CROSSINGS, X.MTBF} <= failed(build(tmp_path, **a))


# ---- wiring -------------------------------------------------------------------------------------------------------------------------------

def test_the_shells_synchronisers_are_marked_in_the_project_and_not_in_its_frozen_source():
    names = [ROOT / "shell" / "rtl" / x for x in ("sync2.sv", "reset_sync.sv")]
    q = QP.qsf_text("t", "MAX 10", "D", names, [], {}, [])
    for reg, entity in (("s1", "sync2"), ("s2", "sync2"), ("q", "reset_sync")):
        assert f"SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS -to {reg} -entity {entity}" in q
        assert f"module {entity}" in "".join(p.read_text() for p in names)
    assert "SYNCHRONIZER" not in QP.qsf_text("t", "MAX 10", "D", [ROOT / "x" / "sync2.sv"], [], {}, [])
    assert all("altera_attribute" not in p.read_text() for p in names)


def test_the_gates_are_in_the_mapping_and_the_document():
    doc = (ROOT / "docs" / "quartus_back_end.md").read_text()
    for g in X.GATES:
        assert g in {m["quartus"] for m in QG.MAPPING} and g in doc, g


@pytest.mark.parametrize("gate,cause", [(X.CROSSINGS, "rtl"), (X.MTBF, "rtl"), (X.TRANSFERS, "constraints"), (X.EXCEPTIONS, "constraints"), (X.CHECKS, "constraints")])
def test_the_finding_reaches_the_role_that_mends_it(tmp_path, gate, cause):
    a = crossing()
    if gate == X.CROSSINGS:
        a = crossing(fan="s2\tpeek")
    elif gate == X.MTBF:
        a = crossing("0.5")
    elif gate == X.TRANSFERS:
        a = crossing(how="timed")
    elif gate == X.EXCEPTIONS:
        a["exceptions"] = table("Report Exceptions Summary", ["Status", "Exception Command", "From", "To", "Value"], ["Invalid", "set_false_path", "[get_registers {a}]", "", ""])
    else:
        a["check_timing"] = checks("partial_multicycle", "wrong here")
    r = build(tmp_path, **a)
    ok, fails = ST._stage_pass(r, "post_route")
    assert not ok and len(fails) == 1 and why(r, gate)[:200] in fails[0]
    assert ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) == cause


def test_a_missing_report_is_sent_to_no_role(tmp_path):
    r = build(tmp_path, metastability="")
    ok, fails = ST._stage_pass(r, "post_route")
    assert not ok and ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) is None


#: seeded fault or twin -> the gate that must fail (None: must pass). rule D101 names f25 and f35 too; the routed netlist answers f25, and a simulation f35 (brief 460)
EXPECT = {"f20_logic_between_stages": X.CROSSINGS, "f21_crossings_done_right": None, "f22_no_time_to_settle": X.MTBF, "f23_time_to_settle": None,
          "f24_clocks_not_related": X.TRANSFERS, "f25_related_clocks_timed": None, "f26_related_clocks_cut": X.TRANSFERS, "f27_multicycle_hold_wrong": X.CHECKS,
          "f28_multicycle_right": None, "f29_exception_without_path": X.EXCEPTIONS, "f30_input_delay_swapped": X.CHECKS, "f31_input_delay_max_only": X.CHECKS,
          "f32_input_delay_right": None, "f33_two_clocks_one_pin": X.CHECKS, "f34_logic_before_synchroniser": X.CROSSINGS, "f35_data_held_by_enable": None, "f36_address_not_synchronised": X.CROSSINGS, "f37_synchroniser_not_identified": X.CROSSINGS, "f38_first_stage_drives_a_pin": X.CROSSINGS,
          "f39_first_stage_clears_a_register": X.CROSSINGS}


@pytest.mark.parametrize("name", sorted(EXPECT))
def test_local_fault_builds_meet_their_expectation(name):
    assert (FAULTS / name / "build.yaml").is_file()
    d = FAULTS / name / "build" / "base"
    if not (d / "crossings.txt").is_file():
        pytest.skip("no local build")
    if name.startswith("f35") and not (d / "held_data.json").is_file():
        pytest.skip("flow/quartus/held_data.py has not run on the local build")
    r = QG.evaluate(d)
    if EXPECT[name] is None:
        assert r["pass"], failed(r)
    else:
        assert EXPECT[name] in failed(r)
    if EXPECT[name] == X.CROSSINGS:                                 # brief 460: the gate that reads the netlist is the one that says so
        assert "post_synth_cdc_synchronised" not in failed(r)
