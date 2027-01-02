"""Brief 531: four findings that were untrue of the design, and the faults each mend could now miss. The fixtures are trimmed reports of real builds (Vivado 2026.1,
xc7a100t): g531_twin is clean, g531_few has a pin with only a maximum delay, a store bounded on four of its eight words and three dead constraint lines, g531_two has a
late divided clock inside the device and a store that no pointer guards."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from agent.graph import stages
from flow import cdc_structure as CS
from flow import exceptions_check as X
from flow import gates

FX = Path(__file__).parent / "fixtures" / "untrue_531"


def _build(tmp: Path, name: str) -> Path:
    d = tmp / "designs" / name / "build" / "base"
    shutil.copytree(FX / name, d)
    (d / "vivado.log").write_text((d / "vivado_log.txt").read_text())      # *.log is git-ignored: stored as .txt
    (d / "prepare.json").write_text(json.dumps({"files": [str(d / "design.xdc")]}))      # an absolute path stays itself under the repository root
    return d


def _edit(f: Path, old: str, new: str, count: int = 0) -> None:
    s = f.read_text()
    assert re.search(old, s, re.M), (f.name, old)
    f.write_text(re.sub(old, new, s, count=count, flags=re.M))


# ---- an input with both delays beside a datapath-only bound ---------------------------------------------------------------------------
def _partial(d: Path) -> tuple[bool, set[str]]:
    text = (d / "check_timing_synth.rpt").read_text()
    both = gates.both_delays_given(d, "synth")
    return gates.unconstrained_ok(gates.parse_check_timing(text), gates.parse_check_timing_ports(text), set(), bounded=both), both


def test_both_delays_are_no_partial_delay(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    assert gates.parse_check_timing_ports((d / "check_timing_synth.rpt").read_text())["partial_input_delay"] == ["JB2"]
    assert _partial(d) == (True, {"JB2"})
    w = gates._both_delays_warning({"partial_input_delay": ["JB2"]}, {"JB2"}, "post_synth")
    assert w[0]["name"] == "inputs_hold_not_checked" and "hold" in w[0]["note"] and gates._both_delays_warning({}, {"JB2"}, "post_synth") == []


def test_only_a_maximum_is_still_partial(tmp_path: Path) -> None:
    assert _partial(_build(tmp_path, "g531_few")) == (False, set())


LINE = r"^set_input_delay -clock line_clk 0\.000 \[get_ports JB2\]$"


@pytest.mark.parametrize("new", [
    "set_input_delay -clock line_clk -max 0.000 [get_ports JB2]",                                                                           # the text says one, whatever the dump says
    "set_input_delay -clock line_clk -min 0.000 [get_ports JB2]",
    "set_input_delay -clock line_clk -rise 0.000 [get_ports JB2]",                                                                          # one edge of the data only
    "set_input_delay -clock line_clk 0.000 [get_ports JB2]\nset_input_delay -clock board_clk -max 1.000 [get_ports JB2]",                    # the second line takes the first away
    "set_input_delay -clock line_clk 0.000 [get_ports JB2]\nset_input_delay -clock line_clk -clock_fall -max 0.000 -add_delay [get_ports JB2]",      # one side for the falling edge
    "foreach p {JB2} { set_input_delay -clock line_clk 0.000 [get_ports $p] }",                                                             # not followed by the reader
    "set_input_delay -clock line_clk 0.000 [get_ports JB2]\nset_input_delay -clock line_clk -clock_fall -add_delay -max 8.000 \\\n    [get_ports JB2]",      # over two lines
    "set_input_delay -clock line_clk 0.000 [get_ports JB2]\nset_input_delay -clock line_clk -clock_fall -add_delay -max 8.000 [get_ports -quiet JB2]",
    "set_input_delay -clock line_clk 0.000 [get_ports JB2]\nset_input_delay -clock v -add_delay 1.000 [get_ports JB2]\nset_input_delay -clock line_clk -max 0.000 [get_ports JB2]",      # takes the delays on v away
    "set_input_delay -clock line_clk 0.000 [get_ports JB2]\nreset_input_delay [get_ports JB2]",
    "",
])
def test_what_the_text_does_not_show_stays_a_stop(tmp_path: Path, new: str) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "design.xdc", LINE, new)
    assert _partial(d) == (False, set())


def test_a_generated_clock_has_a_source_and_reads_no_file(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "design.xdc", LINE, r"create_generated_clock -name h -source [get_ports CLK100MHZ] -divide_by 2 [get_pins h_reg/Q]\n\g<0>")
    assert _partial(d)[0]
    _edit(d / "design.xdc", LINE, r"\g<0>\nsource more.xdc")
    assert not _partial(d)[0]


def test_min_and_max_on_two_lines_are_both_and_the_dump_must_agree(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "design.xdc", LINE, "set_input_delay -clock line_clk -max 2.000 [get_ports JB2]\nset_input_delay -clock line_clk -min 0.000 [get_ports JB2]")
    assert _partial(d)[0]
    _edit(d / "io_paths_synth.txt", r"^IO\|JB2\|in\|min\|.*$", "NOIO|JB2|in|min")
    assert _partial(d) == (False, set())


def test_without_the_bound_the_finding_is_not_explained(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "io_paths_synth.txt", r"^INPUT\|JB2\|1\|0\|1$", "INPUT|JB2|1|0|0")
    assert not _partial(d)[0]


# ---- a false path to an output: the rule stays, the message names the declaration ----------------------------------------------------------
def test_the_stop_names_the_declaration_for_an_output(tmp_path: Path) -> None:
    text = ("6. checking no_output_delay (2)\n-------------------------------\n There is 1 port with no output delay specified. (HIGH)\n\nBARE\n\n"
            " There is 1 port with no output delay but user has a false path constraint (MEDIUM)\n\nHEAT[0]\n\n\n7. checking multiple_clock (0)\n")
    why = gates.false_path_outputs(text, tmp_path)
    assert set(why) == {"HEAT[0]"} and "`async: true` in spec.yaml" in why["HEAT[0]"] and "mark port HEAT " in why["HEAT[0]"]
    ok, bad = stages._stage_pass({"stages": {"post_synth": {"ran": True, "gates": {"post_synth_no_unconstrained_endpoints": False}, "unconstrained_ports": {"no_output_delay": ["HEAT[0]"]},
                                                            "false_path_outputs": why}}}, "post_synth")
    assert not ok and "async: true" in bad[0]
    assert not gates.unconstrained_ok({"no_output_delay": 1}, {"no_output_delay": ["HEAT[0]"]}, set())
    (tmp_path / "spec.yaml").write_text("ports:\n- {name: HEAT, dir: out, width: 1, async: true}\n")
    assert gates.false_path_outputs(text, tmp_path) == {}


# ---- a constraint line is judged at its last read ------------------------------------------------------------------------------------
def _exc(d: Path) -> tuple[set[tuple[str, int]], set[int]]:
    r = X.evaluate(d, "synth")
    return {(f["rule"], f["line"]) for f in r["failures"]}, {i["line"] for i in r["info"] if i["rule"] == "EXC-XDC-EARLY-READ"}


def _no(d: Path, text: str) -> int:
    return next(n for n, ln in enumerate((d / "design.xdc").read_text().splitlines(), 1) if text in ln)


def test_a_line_the_last_read_applied_is_no_stop(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    assert _exc(d) == (set(), {_no(d, "CLOCK_DEDICATED_ROUTE")})


def test_lines_still_empty_or_too_late_are_stops_in_their_own_words(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_few")
    fails, info = _exc(d)
    assert fails == {("EXC-XDC-MSG", _no(d, "wbinn_reg")), ("EXC-XDC-LINE", _no(d, "nobody_reg")), ("EXC-XDC-LINE", _no(d, "DONT_TOUCH"))}
    assert info == {_no(d, "CLOCK_DEDICATED_ROUTE")}


@pytest.mark.parametrize("old,new", [
    ("", ""),                                                                       # one read only (the log is cut before the second)
    (r"(Parsing XDC File [^\n]*\n)(Finished Parsing [^\n]*\n)\Z", r"\1"),            # the last read did not end
    (r"(Parsing XDC File [^\n]*\n)(Finished Parsing [^\n]*\n)\Z", r"\1WARNING: [Vivado 12-507] No nets matched 'JB3_IBUF'. [/work/designs/g531_twin/design.xdc:28]\n\2"),      # a plain warning there
    (r"\Z", "INFO: [Common 17-14] Message 'Common 17-55' appears 100 times and further instances of the messages will be disabled.\n"),
    (r"^Command: synth_design -top.*\n", ""),                                       # the real synthesis is not in the log
    (r"^(Finished )?Parsing XDC File.*\n", ""),                                      # the reads are not in the log
])
def test_a_log_that_does_not_show_a_clean_last_read_keeps_the_stop(tmp_path: Path, old: str, new: str) -> None:
    d = _build(tmp_path, "g531_twin")
    if not old:
        text = (d / "vivado.log").read_text()
        (d / "vivado.log").write_text(text[:text.index("Command: synth_design -top")].replace("synth_design -rtl", "synth_design -top"))
    else:
        text = (d / "vivado.log").read_text()
        out = re.sub(old, new, text, flags=re.M if old.startswith("^") else 0)
        assert out != text
        (d / "vivado.log").write_text(out)
    assert _exc(d)[0] == {("EXC-XDC-LINE", _no(d, "CLOCK_DEDICATED_ROUTE"))}


def test_which_lines_may_wait_for_the_last_read() -> None:
    ok = X.settled_by_last_read
    assert ok("set_false_path -from [get_cells a_reg]") and ok("set_property CLOCK_DEDICATED_ROUTE FALSE [get_nets a_IBUF]  # n side")
    assert ok("set_property -dict { PACKAGE_PIN E3 IOSTANDARD LVCMOS33 } [get_ports c]")
    for late in ("set_property DONT_TOUCH TRUE [get_cells a_reg]", "set_property -dict { LOC A1 MAX_FANOUT 8 } [get_cells a]", "set regs [get_cells a_reg*]",
                 "set_false_path -to [get_cells a]; set_property KEEP TRUE [get_nets b]", "create_clock -period 8 [get_nets c]", "set_input_delay -clock c 1 [get_ports a]", "set_property $p TRUE [get_nets a]", "", None):
        assert not ok(late), late
    assert X.is_exception_line("set_max_delay 3 -from [get_cells a]") and X.is_exception_line(None) and not X.is_exception_line("set_input_delay -clock c 1 [get_ports a]")


def test_a_file_read_for_several_cells_counts_from_the_earliest_last_read() -> None:
    def read(cell: str, msg: bool) -> str:
        m = "CRITICAL WARNING: [Vivado 12-4739] set_false_path:No valid object(s) found for '-from [get_cells x]'. [/w/a.xdc:3]\n"
        return f"Parsing XDC File [/w/a.xdc] for cell '{cell}'\n{m if msg else ''}Finished Parsing XDC File [/w/a.xdc] for cell '{cell}'\n"
    start = "Command: synth_design -top t\n"
    one_dead = start + read("u1", True) + read("u2", True) + read("u1", True) + read("u2", False)
    alive = start + read("u1", True) + read("u2", True) + read("u1", False) + read("u2", False)
    assert X.split_by_last_read(X.xdc_messages(one_dead), one_dead)[1] == [] and len(X.split_by_last_read(X.xdc_messages(alive), alive)[1]) == 1


def test_two_files_of_one_name_are_two_files(tmp_path: Path) -> None:
    """Found in review: the last read settles a line of one design.xdc; the same line of the other is still empty."""
    d = _build(tmp_path, "g531_twin")
    other = tmp_path / "ip" / "design.xdc"
    other.parent.mkdir()
    n = _no(d, "CLOCK_DEDICATED_ROUTE")
    other.write_text("\n" * (n - 1) + "set_false_path -from [get_cells gone_reg]\n")
    (d / "prepare.json").write_text(json.dumps({"files": [str(d / "design.xdc"), str(other)]}))
    line = f"CRITICAL WARNING: [Common 17-55] 'set_property' expects at least one object. [{other}:{n}]\n"
    log = (d / "vivado.log").read_text()
    (d / "vivado.log").write_text(log + f"Parsing XDC File [{other}]\n{line}Finished Parsing XDC File [{other}]\n")
    assert ("EXC-XDC-MSG", n) in _exc(d)[0]


# ---- a FIFO store made of registers ----------------------------------------------------------------------------------------------------
def _cdc(d: Path) -> tuple[bool, dict[str, int], str]:
    r = CS.evaluate(d / "cdc_paths_synth.rpt", d / "cdc_synth.rpt")
    return r["pass"], r["summary"], r["unsafe"][0]["why"] if r["unsafe"] else ""


def _as_old(d: Path) -> None:
    _edit(d / "cdc_paths_synth.rpt", r"^(STORE\|.*|# stores v1)\n", "")


def test_a_whole_store_with_its_pointer_is_a_fifo(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    assert _cdc(d) == (True, {"fifo": 8, "gray": 4}, "")
    _as_old(d)                                                                      # a report without the store lines cannot show it: judged as before
    assert not _cdc(d)[0]


def test_a_store_bounded_in_part_is_a_stop(tmp_path: Path) -> None:
    ok, _, why = _cdc(_build(tmp_path, "g531_few"))
    assert not ok and "only 4 of the 8 crossing paths" in why


def test_a_part_bound_is_a_stop_also_when_the_reported_word_has_it(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    word = re.search(r"^PATH\|u_lane/q_reg\[0\]\|.*?\|(u_lane/slot_reg\[\d\])\[0\]\|", (d / "cdc_paths_synth.rpt").read_text(), re.M).group(1)
    _edit(d / "cdc_synth.rpt", r"u_lane/slot_reg\[\d\](\[\d\]/C)", word.replace("\\", "") + r"\1")      # report_cdc happens to name the word that the dump names
    assert _cdc(d)[0]
    _edit(d / "cdc_paths_synth.rpt", r"^(STORE\|u_lane/q_reg\[3\]\|D\|u_lane/slot_reg\|8\|0\|)8", r"\g<1>7")
    ok, summary, why = _cdc(d)
    assert not ok and summary["unsafe"] == 1 and "on a part only" in why


@pytest.mark.parametrize("edit", [
    (r"^(STORE\|u_lane/q_reg\[5\]\|D\|u_lane/slot_reg\|8\|)0\|8", r"\g<1>1|9"),            # a raw register of the other clock beside the store
    (r"^(STORE\|u_lane/q_reg\[5\]\|D\|u_lane/slot_reg\|8\|0\|)8", r"\g<1>-1"),             # too many to look at
    (r"^STORE\|u_lane/q_reg\[5\]\|.*\n", ""),                                           # one bit not counted
    (r"^(PATH\|u_lane/g1_reg\[3\]\|FDRE\|D\|board_clk\|1\|.*?\|1\|)2\|", r"\g<1>1|"),      # one pointer bit has no second stage
])
def test_a_store_that_is_not_shown_whole_is_a_stop(tmp_path: Path, edit: tuple[str, str]) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "cdc_paths_synth.rpt", *edit)
    assert not _cdc(d)[0]


def test_a_synchroniser_that_does_not_choose_the_word_is_no_pointer(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "cdc_paths_synth.rpt", r"^(PATH\|u_lane/g1_reg.*\|)[^|]*$", r"\1led_reg[0]")      # four safe bits, and they end elsewhere
    assert "own write pointer (3 bit(s) or more" in _cdc(d)[2]
    d = _build(tmp_path / "b", "g531_twin")
    _edit(d / "cdc_paths_synth.rpt", r"^PATH\|u_lane/g1_reg\[[123]\]\|.*\n", "")             # one bit cannot choose among eight words
    assert "own write pointer (3 bit(s) or more" in _cdc(d)[2]


def test_an_unrelated_synchroniser_is_no_pointer(tmp_path: Path) -> None:
    """Found in review: a mode bus, safely synchronised, enables the read, and nothing says that a word was written."""
    d = _build(tmp_path, "g531_twin")
    _edit(d / "cdc_paths_synth.rpt", r"^(LAUNCH\|u_lane/wgray_reg\[(\d)\]\|).*$", r"\1u_lane/mode_q_reg[\2]")
    assert "own write pointer" in _cdc(d)[2]
    d = _build(tmp_path / "b", "g531_twin")
    _edit(d / "cdc_paths_synth.rpt", r"^LAUNCH\|(u_lane/wgray_reg\[2\])\|", r"LAUNCH|\1|\1,")      # two bits that count by themselves: a binary counter
    assert "Gray coded" in _cdc(d)[2]
    d = _build(tmp_path / "c", "g531_twin")
    _edit(d / "cdc_paths_synth.rpt", r"^(WRITE\|u_lane/slot_reg\|).*$", r"\1")                      # the write address is not seen
    assert not _cdc(d)[0]


def test_the_blind_read_and_the_binary_pointer_are_stops(tmp_path: Path) -> None:
    """Real build of the two stores the review asked about, beside the first store, which is right; its serial input has one delay only on the falling edge."""
    d = _build(tmp_path, "g531_leak")
    r = CS.evaluate(d / "cdc_paths_synth.rpt", d / "cdc_synth.rpt")
    bad = {u["src"].split("[")[0] for u in r["unsafe"]}
    assert not r["pass"] and {"u_blind/bay_reg", "u_bin/rack_reg"} <= bad and "u_lane/slot_reg" not in bad
    assert _partial(d) == (False, set())


def test_store_names() -> None:
    assert CS.store_name("u/slot_reg[7][0]/C") == "u/slot_reg" == CS.store_name("u/slot_reg[7][7:0]") and CS.store_name("g[1].m_reg[3][data][2]") == "g[1].m_reg"
    assert CS.store_name("u/r_reg[3]") is None and CS.store_name("g[1].u/r_reg") is None


# ---- hold at a pin after placement -------------------------------------------------------------------------------------------------------
def _hold(d: Path) -> tuple[bool, list[str]]:
    st = gates.evaluate(d)["stages"]["post_place"]
    return st["gates"]["post_place_hold"], [w["name"] for w in st.get("warnings", [])]


@pytest.mark.parametrize("old", [False, True])
def test_a_pin_that_routing_closed_is_a_warning_with_both_figures(tmp_path: Path, old: bool) -> None:
    d = _build(tmp_path, "g531_twin")
    if old:
        (d / "hold_paths_place.txt").unlink()
    assert _hold(d) == (True, ["post_place_hold_closed_by_routing"])
    w = gates.evaluate(d)["stages"]["post_place"]["warnings"][0]
    assert w["place_whs_ns"] < -0.5 and w["route_whs_ns"] >= 0 and str(w["place_whs_ns"]) in w["note"] and str(w["route_whs_ns"]) in w["note"]


def test_not_routed_or_not_closed_is_a_stop(tmp_path: Path) -> None:
    d = _build(tmp_path, "g531_twin")
    shutil.copy(d / "timing_summary_place.rpt", d / "timing_summary.rpt")      # routed, and hold still fails
    assert _hold(d) == (False, [])
    (d / "timing_summary.rpt").unlink()
    assert _hold(d) == (False, [])


@pytest.mark.parametrize("old,new", [
    (r"^# end$", "PATH|inside|-0.500|a_reg/C|b_reg/D\n# end"),
    (r"^# end$", "CAP|20000\n# end"),
    (r"^# end$", "ERROR|no such thing\n# end"),
    (r"^# end\n", ""),
    (r"^PATH.*\n", ""),
])
def test_one_path_inside_the_device_or_a_cut_list_is_a_stop(tmp_path: Path, old: str, new: str) -> None:
    d = _build(tmp_path, "g531_twin")
    _edit(d / "hold_paths_place.txt", old, new)
    assert _hold(d) == (False, [])


def test_a_small_miss_inside_has_the_limit_it_has_without_a_pin(tmp_path: Path) -> None:
    """The gate passes a miss inside the device down to its limit when no pin fails. A failing pin beside it does not make it stricter."""
    d = _build(tmp_path, "g531_twin")
    _edit(d / "hold_paths_place.txt", r"^# end$", "PATH|inside|-0.499|a_reg/C|b_reg/D\n# end")
    assert _hold(d) == (True, ["post_place_hold_closed_by_routing"])


@pytest.mark.parametrize("old,new", [
    (r"  Logic Levels:           1  \(IBUF=1\)", "  Logic Levels:           2  (IBUF=1 LUT2=1)"),            # another path can end at the same register
    (r"(input port clocked by line_clk)", "rising edge-triggered cell FDRE clocked by line_clk"),
    (r"(\s-4\.353\s+-\S+\s+)9(\s)", r"\g<1>12\2"),                                                       # three more failing endpoints than are listed
])
def test_older_reports_must_show_every_failing_path_at_a_pin(tmp_path: Path, old: str, new: str) -> None:
    d = _build(tmp_path, "g531_twin")
    (d / "hold_paths_place.txt").unlink()
    _edit(d / "timing_summary_place.rpt", old, new)
    assert _hold(d) == (False, [])


def test_the_late_clock_inside_and_the_loose_store_are_stops(tmp_path: Path) -> None:
    """Real build: nine pins and eight registers fail hold after placement and routing closes all of it; a second store is read by a counter of its own, its clock pair
    wholly bounded and a synchroniser of another signal beside it. The pin with both delays and the first store are right."""
    d = _build(tmp_path, "g531_two")
    assert _hold(d) == (False, []) and "near_q_reg" in gates.evaluate(d)["stages"]["post_place"]["hold_at_pins"]
    (d / "hold_paths_place.txt").unlink()
    assert _hold(d) == (False, [])
    ok, summary, why = _cdc(d)
    assert not ok and summary["fifo"] == 8 and summary["unsafe"] == 8 and "u_loose/bin_reg" in why and _partial(d)[0]


def test_the_new_code_keeps_its_owner_and_its_kind() -> None:
    from agent.core import know_how_maps
    from flow import failure_kind
    assert know_how_maps.expand_codes("EXC-XDC-LINE design.xdc:4") == ["EXC-XDC-LINE"]
    rule = next(r for r in failure_kind._LINE_RULES if r[0] == "flow_xdc_command")[2]
    for code, hit in (("EXC-XDC-MSG", True), ("EXC-XDC-LINE", True), ("EXC-IGNORED", False)):
        assert bool(rule.search(f"{code} known_post.xdc:14 set_input_delay -clock c [expr 1/0] [get_ports a]")) is hit


def test_the_gate_names_can_still_be_read_from_the_source() -> None:
    from flow import gate_names
    assert "post_place:post_place_hold" in gate_names.vivado_gates()
