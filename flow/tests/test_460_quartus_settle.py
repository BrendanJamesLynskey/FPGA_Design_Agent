"""Brief 460: what Design Assistant's crossing rules find on the RTL's structure is answered by the design's own routed netlist.

The property: a finding of D101 or D103 is open after synthesis, and once the design is routed it either is answered by a gate that looked at that register's paths, or
fails. It never becomes a pass because nothing looked. The report texts are SYNTHETIC, in Quartus's layout.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.graph import review as RV  # noqa: E402
from agent.graph import stages as ST  # noqa: E402
from flow.quartus import crossings as X  # noqa: E402
from flow.quartus import gates as QG  # noqa: E402
from flow.quartus import structure as S  # noqa: E402
from flow.tests import test_352_quartus_structure as T352  # noqa: E402
from flow.tests import test_458_quartus_crossings as T458  # noqa: E402

FAULTS = ROOT / "flow" / "quartus" / "proof" / "faults"
TWO, HELD, PASS = T458.TWO, T458.HELD, T458.PASS
PLL = [TWO[0], "CLOCK\tcb\tgenerated\tca\tpll|clk[0]"]


def run(tmp: Path, *found: tuple[str, str], shown: str = "", **kw) -> dict:
    """A routed build whose Design Assistant log holds ``(rule, register)`` findings; ``shown``: what a simulation said of ``bus to d``."""
    T458.build(tmp, **kw)
    if shown:
        sha = json.loads((tmp / "build" / "prepare.json").read_text())["sources_sha256"]
        (tmp / "build" / "held_data.json").write_text(json.dumps({"sources_sha256": sha, "rows": [{"pairs": ["bus to d"], "verdict": shown, "text": "said"}]}))
    (tmp / "build" / S.DA_LOG).write_text(T352.da(*(("High", rule, node) for rule, node in found)))
    return QG.evaluate(tmp / "build")


def named(r: dict) -> str:
    return " ".join(r["stages"]["post_synth"]["structure"]["findings"].get(S.CDC) or [])


def related(how: str = "timed") -> dict:
    return {"lines": [*PLL, f"XING\tca\tcb\t{how}\tc[19]\tr[0]\t1", "FAN\tr[0]\tLEDR[0]", "FIN\tr[0]\tc[19]", "OUT\tLEDR[0]"],
            "clock_transfers": T458.xfer(("ca", "cb")) if how == "cut" else T458.xfer(timed=(("ca", "cb"),))}


# ---- after synthesis ----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rule", ["D101", "D103"])
def test_a_finding_is_open_after_synthesis_and_named(rule):
    r = S.judge(T352.da(("High", rule, "u_a|q")), T352.net({}, {}), [])
    assert S.CDC not in r["gates"] and r["not_judged"][S.CDC].startswith("open until the design is routed") and "u_a|q" in r["not_judged"][S.CDC]
    assert S.judge(T352.da(), T352.net({}, {}), [])["gates"][S.CDC] is True


def test_a_reset_finding_is_not_left_open():
    r = S.judge(T352.da(("High", "R104", "t_q")), T352.net({}, {}), [])
    assert r["gates"][S.RESET] is False and not r["open"]


# ---- answered by the netlist --------------------------------------------------------------------------------------------------------------

def test_clocks_of_one_source_that_are_timed_pass(tmp_path):
    r = run(tmp_path, ("D101", "c[19]"), **related())
    assert r["pass"] and r["gates"][S.CDC] is True and r["gates"][X.TRANSFERS] is True
    assert "not counted" in r["stages"]["post_synth"]["structure"]["advisories"][0]["note"]


def test_a_good_synchroniser_on_the_netlist_answers_the_finding(tmp_path):
    r = run(tmp_path, ("D101", "t_q"), **T458.crossing())
    assert r["pass"] and r["gates"][S.CDC] is True


def test_a_fault_fails_in_the_netlist_gate_alone_and_goes_to_the_rtl(tmp_path):
    r = run(tmp_path, ("D101", "t_q"), **T458.crossing(fan="s2\tpeek"))
    assert T458.failed(r) == {X.CROSSINGS} and "crossings_have_synchronisers fails for it: t_q" in r["not_judged"][S.CDC]
    ok, fails = ST._stage_pass(r, "post_route")
    assert not ok and ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) == "rtl"


def test_related_clocks_that_are_cut_fail_as_an_undeclared_relation(tmp_path):
    r = run(tmp_path, ("D101", "c[19]"), **related("cut"))
    assert T458.failed(r) == {X.TRANSFERS} and X.TRANSFERS in r["not_judged"][S.CDC]


def test_data_behind_a_synchronised_enable_is_answered_by_a_simulation(tmp_path):
    a = {**T458.crossing(), "lines": HELD}
    r = run(tmp_path / "a", ("D101", "bus"), shown="held", **a)
    assert not T458.failed(r) and r["gates"][S.CDC] is r["gates"][X.CROSSINGS] is True
    page = RV.not_judged_html(ST.not_judged_lines({"gates_base": r}))
    assert "bus to d" in page and "for the cases run, no more" in page
    for n, said in enumerate(("", "moved", "few", "none")):
        r = run(tmp_path / str(n), ("D101", "bus"), shown=said, **a)
        assert T458.failed(r) == {X.CROSSINGS} and "crossings_have_synchronisers fails for it: bus" in r["not_judged"][S.CDC]


# ---- no answer is a failure ---------------------------------------------------------------------------------------------------------------

def test_a_register_the_netlist_does_not_list_fails_and_goes_to_the_rtl(tmp_path):
    r = run(tmp_path, ("D101", "t_q"), ("D101", "other"), **T458.crossing())
    assert T458.failed(r) == {S.CDC} and "names other" in named(r) and "names t_q" not in named(r)
    for n, stage in ((8, "post_synth"), (6, "post_route")):                            # stages 5 and 6 read the routed stage, stage 8 the other
        _, fails = ST._stage_pass(r, stage)
        assert "other" in fails[0] and ST.classify(next(s for s in ST.MACHINE if s.n == n), fails) == "rtl"
    notes = [a["note"] for a in r["stages"]["post_synth"]["structure"]["advisories"]]
    assert notes[0].startswith("not counted") and notes[1] == "fails: no answer"


@pytest.mark.parametrize("extra", ["XING\tca2\tcb\tcut\tz\ts1\t1", "XING\tvclk\tcb\ttimed\tSW[0]\ts1\t1", None])
def test_anything_else_that_reaches_the_first_stage_at_any_moment_fails(tmp_path, extra):
    a = T458.crossing(levels=1)
    a["lines"] += ["IN\tSW[0]", "CLOCK\tvclk\tbase\t", "CLOCK\tca2\tgenerated\tcb\tpll|clk[0]"] + ([extra] if extra else [])
    a["clock_transfers"] = T458.xfer(("ca", "cb"), ("ca2", "cb"))
    if extra is None:
        a.update(sdc="set_false_path -from [get_ports {SW[0]}]\n", net="PIN\tSW[0]\ts1\nREG\ts1\ts2\nEND\n")
    r = run(tmp_path, ("D103", "t_q"), **a)
    assert r["gates"][X.CROSSINGS] is False and "logic stands before" in T458.why(r, X.CROSSINGS) and r["gates"].get(S.CDC) is not True


def test_a_fit_that_failed_leaves_the_finding_open(tmp_path):
    run(tmp_path, ("D101", "c[19]"), **related())
    f = next((tmp_path / "build").glob("*.fit.summary"))
    f.write_text(f.read_text().replace("Successful", "Failed", 1))
    for n in ("crossings.txt", "metastability.rpt", "clock_transfers.rpt"):
        (tmp_path / "build" / n).unlink()
    r = QG.evaluate(tmp_path / "build")
    assert not r["pass"] and S.CDC not in r["gates"] and "fitter did not finish" in r["not_judged"][S.CDC] and "c[19]" in r["not_judged"][S.CDC]
    assert r["first_failed_stage"] == "post_route"


def test_a_missing_report_is_sent_to_no_role(tmp_path):
    run(tmp_path, ("D101", "c[19]"), **related())
    (tmp_path / "build" / "crossings.txt").unlink()
    _, fails = ST._stage_pass(QG.evaluate(tmp_path / "build"), "post_route")
    assert any(S.CDC in f for f in fails) and ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) is None


def test_one_good_path_does_not_answer_for_another(tmp_path):
    a = T458.crossing()
    a["lines"][2:2] = ["CLOCK\tcc\tgenerated\tca\tpll|clk[1]", "XING\tca\tcc\tcut\tt_q\tz\t0", "FAN\tz\ty"]
    a["metastability"] = T458.meta(*[{"s1": T458.BIG, "z": T458.BIG}] * 3)
    a["clock_transfers"] = T458.xfer(("ca", "cb"), ("ca", "cc"))
    r = run(tmp_path, ("D103", "t_q"), **a)                                        # t_q to z: cut between clocks of one source and into a chain, which no gate judges
    assert T458.failed(r) == {S.CDC} and "t_q to z" in named(r)


@pytest.mark.parametrize("name", ["crossings.txt", "metastability.rpt", "clock_transfers.rpt"])
@pytest.mark.parametrize("how", ["gone", "empty", "cut off"])
@pytest.mark.parametrize("case", ["related", "held"])
def test_a_report_that_cannot_be_read_answers_nothing(tmp_path, name, how, case):
    node, kw = ("c[19]", related()) if case == "related" else ("bus", {**T458.crossing(), "lines": HELD, "shown": "held"})
    assert not T458.failed(run(tmp_path, ("D101", node), **kw))
    f = tmp_path / "build" / name
    text = f.read_text()
    f.unlink()
    if how != "gone":
        f.write_text("" if how == "empty" else text[:len(text) // 3])
    r = QG.evaluate(tmp_path / "build")
    assert r["gates"][S.CDC] is False and name in named(r) and "rebuild" in named(r)


def test_a_transfer_report_cut_after_its_first_table_is_cut(tmp_path):
    run(tmp_path, ("D101", "c[19]"), **related())
    f = tmp_path / "build" / "clock_transfers.rpt"
    f.write_text(f.read_text().split("; Hold Transfers")[0])
    r = QG.evaluate(tmp_path / "build")
    assert {S.CDC, X.TRANSFERS} <= T458.failed(r)


def test_a_list_cut_short_answers_nothing(tmp_path):
    a = T458.crossing()
    a["lines"].append("FULL\tca\tcb")
    r = run(tmp_path, ("D101", "t_q"), **a)
    assert T458.failed(r) == {S.CDC} and "more crossings from ca to cb than are listed" in named(r)


def test_a_full_list_of_one_clock_does_not_touch_the_registers_of_another(tmp_path):
    a = T458.crossing()
    a["lines"] += ["CLOCK\tcc\tgenerated\tcb\tpll|clk[1]", "FULL\tcc\tcb"]
    r = run(tmp_path, ("D101", "t_q"), **a)
    assert not T458.failed(r) and r["gates"][S.CDC] is True


def test_a_finding_that_counts_more_than_it_names_fails(tmp_path):
    run(tmp_path, ("D101", "t_q"), **T458.crossing())
    f = tmp_path / "build" / S.DA_LOG
    text = f.read_text()
    assert "Found 1 " in text
    f.write_text(text.replace("Found 1 ", "Found 12 "))
    r = QG.evaluate(tmp_path / "build")
    assert T458.failed(r) == {S.CDC} and "counts 12 crossings and names 1" in named(r)


def test_the_rule_checker_is_told_to_name_every_register():
    q = S.stand_in_qsf('set_global_assignment -name FAMILY "MAX 10"\n')
    assert "DRC_DETAIL_MESSAGE_LIMIT 10000" in q and "DRC_VIOLATION_MESSAGE_LIMIT 10000" in q


def test_only_the_register_named_is_answered():
    v = [{"rule": "D101", "severity": "High", "text": "", "nodes": ["g[0]", "g[1]"]}]
    good = {"verdict": "good", "gate": X.CROSSINGS, "text": "x"}
    assert S.settle(v, {"g[0]": [good], "g[1]": [good]})["ok"] is True
    assert S.settle(v, {"g[0]": [good], "g[1]": [{**good, "verdict": "none"}]})["ok"] is False
    assert S.settle(v, {"g[0]": [good]})["ok"] is False
    assert S.settle([{**v[0], "nodes": ["g (Bus)"]}], {"g[0]": [good]})["ok"] is False
    assert S.settle([{**v[0], "nodes": []}], {"g[0]": [good]})["ok"] is False


# ---- local builds of the seeded designs ---------------------------------------------------------------------------------------------------

#: design -> the gate that must fail; None: nothing may fail, once flow/quartus/held_data.py has run on the build
EXPECT = {"f35_data_held_by_enable": None, "f40_enable_not_synchronised": X.CROSSINGS, "f41_data_changes_under_enable": X.CROSSINGS, "f42_crosses_twice": S.RESET, "f43_wide_value_held": None,
          "f44_data_changes_early": X.CROSSINGS}


@pytest.mark.parametrize("name", sorted(EXPECT))
def test_local_builds_meet_their_expectation(name):
    assert (FAULTS / name / "build.yaml").is_file()
    d = FAULTS / name / "build" / "base"
    if not (d / "crossings.txt").is_file():
        pytest.skip("no local build")
    if EXPECT[name] is None and not (d / "held_data.json").is_file():
        pytest.skip("flow/quartus/held_data.py has not run on the local build")
    r = QG.evaluate(d)
    if EXPECT[name]:
        assert EXPECT[name] in T458.failed(r)
    else:
        assert r["pass"] and X.HELD_LIMIT in r["not_judged"]
