"""Brief 481: after a change the Result page says what was kept, and lists each constraint command that was added, removed or changed beside the request, marked
by code as asked for, not asked for, or to be checked. The runs are finished by the agent's own code (``demo_481``). No model, no Vivado."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

import pytest

from agent import access
from navigator import constraints_diff as CD
from navigator import guards as G
from navigator import result as RS
from navigator.tests import demo_481 as D
from navigator.tests.test_103s2_navigator import MODELS, FakeRunner, FakeSpawner, env   # noqa: F401  (env is a fixture)

ROOT = Path(__file__).resolve().parents[2]
KEPT = ["kept"] * 3 + ["passed"] * 6 + ["not run"]


@pytest.fixture(scope="module")
def made():
    keep = os.environ.get("FDA_481_KEEP")
    runs = Path(keep).resolve() if keep else ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    old, access._TEST_BYPASS = access._TEST_BYPASS, True          # the repository's own test bypass (conftest.py sets it per test; this fixture is per module)
    try:
        ids = D.cases(runs)
    finally:
        access._TEST_BYPASS = old
    (runs / "cases.json").write_text(json.dumps(ids))
    yield runs, ids
    if not keep:
        shutil.rmtree(runs, ignore_errors=True)


def copy_of(made, case: str, tmp: str) -> tuple[Path, str]:
    runs, ids = made
    dst = runs / tmp
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(runs / ids[case], dst)
    return runs, tmp


def states(v: dict) -> list[str]:
    return [s["state"] for s in v["stages"]]


# -- kept stages ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("case", ["kept_docs_off", "kept_docs_on"])
def test_the_summary_the_agent_writes_names_the_kept_stages_on_both_routes(made, case):
    runs, ids = made
    s = json.loads((runs / ids[case] / "summary.json").read_text())
    assert s["gates_carried"] == D.STAGES[:3] and s["resumed_from"].endswith(D.NAME)
    assert states(RS.view(runs, ids[case])) == KEPT


def test_a_run_made_before_takes_the_kept_stages_from_its_own_handover(made):
    runs, rid = copy_of(made, "kept_docs_off", "20261221-000000-0001")
    s = json.loads((runs / rid / "summary.json").read_text())
    del s["gates_carried"], s["resumed_from"]
    (runs / rid / "summary.json").write_text(json.dumps(s))
    h = runs / rid / D.NAME / "handover.yaml"
    h.write_text(h.read_text().replace(made[1]["kept_docs_off"], rid))
    assert states(RS.view(runs, rid)) == KEPT
    h.write_text(h.read_text().replace(rid, "20261201-000000-ffff"))          # another run's handover is not this run's record
    assert states(RS.view(runs, rid)) == ["not recorded"] * 3 + ["passed"] * 6 + ["not run"]
    h.unlink()
    assert states(RS.view(runs, rid)) == ["not recorded"] * 3 + ["passed"] * 6 + ["not run"]


# -- only what was asked ------------------------------------------------------------------------------------------------------------------
def rows(v: dict) -> list[tuple[str, str, str]]:
    return [(r["op"], r["verdict"], r["command"]) for r in v["changed"]["constraints"]]


def test_one_asked_and_two_unasked_lines(made):
    runs, ids = made
    v = RS.view(runs, ids["added"])
    assert rows(v) == [("added", "asked for", "set_clock_uncertainty -setup 0.3 [get_clocks sys_clk_pin]"),
                       ("added", "added, not asked for", "set_output_delay -clock sys_clk_pin 0 [get_ports {LED[*]}]"),
                       ("added", "added, not asked for", "set_false_path -to [get_ports {LED[*]}]")]
    why = v["changed"]["constraints"][1]["reasons"]
    assert why[0] == "In the file: The LEDs drive slow board loads; no synchronous capture timing."
    assert why[1].startswith("In its closing message: ") and "set_output_delay" in why[1]


def test_a_removed_line(made):
    runs, ids = made
    assert rows(RS.view(runs, ids["removed"])) == [("removed", "removed, not asked for", "set_false_path -to [get_ports {LED[*]}]"),
                                                  ("added", "asked for", "set_clock_uncertainty -setup 0.3 [get_clocks sys_clk_pin]")]


def test_a_reordered_and_recommented_file_is_no_difference(made):
    runs, ids = made
    v = RS.view(runs, ids["reordered"])
    assert v["changed"]["constraints"] == [] and [f["file"] for f in v["changed"]["files"]] == ["design.xdc"]


def test_only_a_constraints_change_has_the_list(made):
    runs, rid = copy_of(made, "added", "20261221-000000-0002")
    r = json.loads((runs / rid / "resume.json").read_text())
    r["entry"]["kind"] = "rtl"
    (runs / rid / "resume.json").write_text(json.dumps(r))
    assert RS.view(runs, rid)["changed"]["constraints"] is None


UNC = "set_clock_uncertainty -setup 0.3 [get_clocks sys_clk_pin]"


@pytest.mark.parametrize("request_, old, new, want", [
    ("Add 0.3 ns of clock uncertainty", "", UNC, "asked for"),
    ("Add 0.2 ns of clock uncertainty", "", UNC, "check this one"),                                    # another figure
    ("Do not add clock uncertainty", "", UNC, "check this one"),                                       # named, but to say no
    ("Make the timing constraints better", "", UNC, "check this one"),                                 # code cannot tell
    ("Add a false path on the reset input", "", "set_false_path -from [get_ports {rst_n}]", "check this one"),
    ("Add a false path on rst_n", "", "set_false_path -from [get_ports {rst_n}]", "asked for"),
    ("Add a false path on rst_n", "", "set_false_path -from [get_ports {led[*]}]", "check this one"),  # asked, but elsewhere
    ("Add a false path on rst_n", "", UNC, "added, not asked for"),
    ("Change the clock period to 20 ns", "create_clock -period 10 [get_ports clk]", "create_clock -period 20 [get_ports clk]", "asked for"),
    ("Change the clock period to 20 ns", "set_property IOSTANDARD LVCMOS33 [get_ports clk]", "set_property IOSTANDARD LVCMOS18 [get_ports clk]", "changed, not asked for"),
    ("Change the clock period to 20 ns", UNC, "", "removed, not asked for"),
    ("Remove the clock uncertainty", UNC, "", "asked for"),
    ("Add clock uncertainty", UNC, "", "check this one"),                                              # asked to add, and one went
    ("Add clock uncertainty", "", "if {1} { set_false_path -to [get_ports led] }", "check this one"),  # not one plain command
])
def test_the_verdict(request_, old, new, want):
    got = CD.compare({"design.xdc": old}, {"design.xdc": new}, request_)
    assert [r["verdict"] for r in got] == [want], got


def rst(flags: str) -> str:
    return f"set_false_path {flags}"


@pytest.mark.parametrize("request_, old, new", [                     # found by review: none of these may read "asked for"
    ("Remove the pull-up. Change the clock period to 8 ns", "create_clock -period 10 [get_ports clk]", ""),
    ("Add a false path on a; remove the max delay", rst("-from [get_ports a]"), ""),
    ("Add a false path on rst", "", "set_false_path"),
    ("Add a false path on rst", "", rst("-to [get_pins sync_reg[0]/D]")),
    ("Add a false path on rst", "", rst("-from [get_clocks a] -to [get_clocks b]")),
    ("Add a false path on rst", "", rst("-from [get_ports rst] -through [get_nets foo]")),
    ("Add a false path on rst", "", rst("-from [get_ports *]")),
    ("Set the clock period of clk to 5 ns", "", "create_clock -period 5 [get_ports other]"),
    ("A false path on rst is not wanted.", "", rst("-from [get_ports rst]")),
    ("Do not, under any circumstances, add a false path on rst.", "", rst("-from [get_ports rst]")),
    ("The page says rst has a false path. Check timing.", "", rst("-from [get_ports rst]")),
    ("Change the I/O standard of a to LVCMOS33", "", "set_property IOSTANDARD LVCMOS18 [get_ports a]"),
    ("Set slew of a to slow", "", "set_property SLEW FAST [get_ports a]"),
    ("Put led[1] on pin E4 and led[0] on pin E3", "", "set_property PACKAGE_PIN E3 [get_ports led[1]]\nset_property PACKAGE_PIN E4 [get_ports led[0]]"),
    ("Add a clock group for c and d", "", "set_clock_groups -asynchronous -group [get_clocks a] -group [get_clocks b]"),
    ("Add 0.3 ns of clock uncertainty for setup", "", "set_clock_uncertainty -hold 0.3 [get_clocks c]"),
])
def test_a_line_code_cannot_match_in_full_is_never_read_as_asked_for(request_, old, new):
    got = CD.compare({"design.xdc": old}, {"design.xdc": new}, request_)
    assert got and "asked for" not in [r["verdict"] for r in got], got


@pytest.mark.parametrize("old, new", [
    ({}, {"a.xdc": "set x [set_false_path -from [get_ports rst]]"}),
    ({"a.xdc": "set_false_path -to [get_ports -filter {DIRECTION == OUT && NAME != led}]"},
     {"a.xdc": "set_false_path -to [get_ports -filter {DIRECTION != OUT && NAME == led}]"}),
    ({"a.xdc": "set d 2", "b.xdc": "set_max_delay $d -to [get_ports a]"}, {"a.xdc": "set d 200", "b.xdc": "set_max_delay $d -to [get_ports a]"}),
    ({"a.xdc": "set_property IOSTANDARD LVCMOS18 [get_ports a]\nset_property IOSTANDARD LVCMOS33 [get_ports a]"},
     {"a.xdc": "set_property IOSTANDARD LVCMOS33 [get_ports a]\nset_property IOSTANDARD LVCMOS18 [get_ports a]"}),
    ({"a.xdc": "current_instance u1\nset_false_path -to [get_pins r/D]\ncurrent_instance"}, {"a.xdc": "set_false_path -to [get_pins r/D]"}),
])
def test_no_command_that_differs_is_left_off_the_list(old, new):
    assert CD.compare(old, new, "anything")


def test_a_change_of_value_is_one_changed_command_and_layout_is_none():
    a = 'set_property -dict { PACKAGE_PIN N17  IOSTANDARD LVCMOS33 } [get_ports { BTNC }];  # BTNC\ncreate_clock -period 10.00 -waveform {0 5} [get_ports {CLK}]\n'
    b = "set_property IOSTANDARD LVCMOS33 [get_ports BTNC]\nset_property PACKAGE_PIN N17 \\\n    [get_ports BTNC]\ncreate_clock -period 10 -waveform {0 5} [get_ports CLK]; # x\n"
    assert CD.compare({"design.xdc": a}, {"other.xdc": b}, "anything") == []
    (r,) = CD.compare({"d.xdc": a}, {"d.xdc": a.replace("N17", "M17")}, "Move BTNC to pin M17")
    assert (r["op"], r["verdict"]) == ("changed", "asked for") and "N17" in r["was"] and "M17" in r["command"]


# -- the slot text ------------------------------------------------------------------------------------------------------------------------
def test_an_agent_run_takes_its_slot_as_a_normal_run_and_a_board_read_as_a_board_job(env):  # noqa: F811
    from navigator import runctl as R
    rc = R.RunControl(ROOT, env["handoff"], env["handoff"] / "runs", FakeRunner(env["handoff"]), env["state"], lambda: MODELS, spawner=FakeSpawner())
    text = rc._slot({"target": "c10"}).text
    assert text.startswith("navigator-run: agent run c10") and G.lock_text("navigator read-only x", 1).startswith("103S2:")
    lock = env["handoff"] / "l.lock"
    a = G.OwnedLock(lock, text)
    a.take()
    assert a.release()
