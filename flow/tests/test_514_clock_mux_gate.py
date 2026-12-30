"""Brief 514: the clock-mux check (brief 208) as a gate of the build. The dumps are real ones: brief 208's arms (fixtures/clock_mux), and five finished designs
with a glitch-free mux (fixtures/clock_mux/p6_*) that are right and must not be stopped."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from agent.graph import stages
from flow import checks, failure_kind, gates
from flow import clock_mux_check as CM
from flow.tests.test_208_clock_mux import BLOCKING

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "flow" / "tests" / "fixtures" / "clock_mux"
DATA = ROOT / "flow" / "tests" / "data"
RIGHT = sorted(d.name for d in FIX.glob("p6_*"))
ARMS = sorted(BLOCKING) + RIGHT
GATE = {"synth": "post_synth_clock_mux_clean", "route": "clock_mux_clean"}


def build(tmp: Path, arm: str | None, stage: str = "route") -> Path:
    """A design folder whose build has the dump and the clock-interaction report of ``arm``."""
    b = tmp / "designs" / "m" / "build" / "base"
    b.mkdir(parents=True)
    (b / "timing_summary_synth.rpt").write_text("")
    if arm:
        shutil.copy(FIX / arm / "clock_mux.tsv", b / f"clock_mux_{stage}.tsv")
        if (FIX / arm / "clock_interaction.rpt").is_file():
            shutil.copy(FIX / arm / "clock_interaction.rpt", b / f"clock_interaction_{stage}.rpt")
    return b


def gate(b: Path, stage: str = "route") -> tuple[bool | None, dict, list]:
    g, w = {}, []
    r = gates._clock_mux(b, stage, g, GATE[stage], w)
    return g.get(GATE[stage]), r, w


def suite(b: Path, stage: str = "route") -> dict:
    return checks.run_one("clock_mux", b.parent.parent, stage, b.name)


@pytest.mark.parametrize("stage", ["synth", "route"])
@pytest.mark.parametrize("arm", ARMS)
def test_gate_and_suite_give_one_verdict(tmp_path, arm, stage):
    b = build(tmp_path, arm, stage)
    ok, r, warn = gate(b, stage)
    s = suite(b, stage)
    want = BLOCKING.get(arm, set())
    assert {f["code"] for f in r["findings"]} == want == {f["code"] for f in s["findings"] if f["blocking"]}
    if want:
        assert ok is False and s["status"] == "fail"
    elif r["verdict"] == "not_judged":
        assert ok is None and s["status"] == "not_run" and [w for w in warn if w["meaning"] == "not judged"]
    else:
        assert ok is (True if r["verdict"] == "pass" else None) and s["status"] == "pass"


def test_the_right_designs_pass_and_there_are_five():
    assert len(RIGHT) == 5
    for arm in RIGHT:
        r = CM.judge((FIX / arm / "clock_mux.tsv").read_text(), (FIX / arm / "clock_interaction.rpt").read_text())
        assert r["verdict"] == "pass" and r["muxes"] == 1, arm


def test_a_synchronisers_own_false_path_is_no_finding_and_one_real_path_beside_it_is():
    t, ci = (FIX / "p6_361r1" / "clock_mux.tsv").read_text(), (FIX / "p6_361r1" / "clock_interaction.rpt").read_text()
    assert "\tFalse Path\t1\t0\t" in t
    a, c = t.split("INTER\tu_core/u_clk_mux\tC", 1)                    # the other mode's register, read by an input clock's own
    r = CM.judge(a + "INTER\tu_core/u_clk_mux\tC" + c.replace("\tFalse Path\t1\t0\t", "\tFalse Path\t1\t2\t", 1), ci)
    assert r["verdict"] == "fail" and [f["code"] for f in r["findings"] if f["blocking"]] == ["CLKMUX-SRC-GROUPED"]


@pytest.mark.parametrize("case,words", [
    ("no_dump", "has no clock_mux_route.tsv"), ("empty", "missing or empty"), ("cut", "cut off"), ("no_interaction", "report_clock_interaction"),
    ("dump_error", "the clock-mux dump failed"), ("scan", "could not all be listed"), ("no_clock", "no clock reaches"), ("garbled", "cannot be read")])
def test_what_cannot_be_judged_is_said_and_is_neither_pass_nor_failure(tmp_path, case, words):
    b = build(tmp_path, None if case == "no_dump" else "a7_u_genphys")
    f = b / "clock_mux_route.tsv"
    t = f.read_text() if f.is_file() else ""
    if case == "empty":
        f.write_text("")
    elif case == "cut":
        f.write_text(t.replace("END\n", ""))
    elif case == "no_interaction":
        (b / "clock_interaction_route.rpt").unlink()
    elif case == "dump_error":
        f.write_text(t.replace("END\n", ""))
        (b / "clock_mux_route.not_run.txt").write_text("the clock-mux dump failed: x\n")
    elif case == "scan":
        f.write_text(re.sub(r"(HIDDENSCAN\t\S+\tA\t)ok\t-", r"\1failed\tan error", t))
    elif case == "no_clock":
        f.write_text(re.sub(r"(MUXOUT\t\S+\t)\S+", r"\1", re.sub(r"MUXOCLK.*\n", "", t)))
    elif case == "garbled":
        f.write_text(re.sub(r"(INTER\t\S+\tA\t)\d+", r"\1x", t))
    ok, r, warn = gate(b)
    assert ok is None and r["verdict"] == "not_judged", r
    notes = [w["note"] for w in warn if w["meaning"] == "not judged"]
    assert len(notes) == 1 and words in notes[0]
    assert suite(b)["status"] == "not_run"


def test_a_design_with_no_mux_has_no_gate_and_no_warning(tmp_path):
    b = build(tmp_path, "a7_pwr_bufgce")
    ok, r, warn = gate(b)
    assert ok is None and r["verdict"] == "none" and warn == [] and suite(b)["status"] == "pass"


def test_an_advisory_is_a_warning_and_never_fails(tmp_path):
    ok, _, warn = gate(build(tmp_path, "a7_u_case"))
    assert ok is True and "CLKMUX-CASE" in {w["name"] for w in warn}


def _evaluated(tmp_path: Path, arm: str | None) -> dict:
    b = build(tmp_path, arm)
    (b / "timing_summary_synth.rpt").unlink()
    for n in ("timing_summary", "check_timing", "utilization", "drc", "methodology", "cdc", "power"):
        shutil.copy(DATA / f"good_{n}.rpt", b / f"{n}.rpt")
    (b / "prepare.json").write_text(json.dumps({"top": "t1_dimmer_counter_top", "variant": "base", "build_stamp": "0"}))
    (b / "t1_dimmer_counter_top.bit").write_bytes(b"\0" * 16)
    return gates.evaluate(b)


def test_the_build_fails_on_it_and_only_when_the_dump_is_connected(tmp_path):
    bad = _evaluated(tmp_path / "a", "a7_u_srclog")
    assert bad["pass"] is False and bad["first_failed_stage"] == "post_route" and [g for g, ok in bad["gates"].items() if not ok] == ["clock_mux_clean"]
    assert _evaluated(tmp_path / "b", "a7_u_genphys")["gates"]["clock_mux_clean"] is True
    cut = _evaluated(tmp_path / "c", None)                          # the dump taken away: said, not passed over
    assert cut["pass"] is True and "clock_mux_clean" not in cut["gates"]
    assert [w for w in cut["warnings"] if w["name"] == "clock_mux_clean" and w["meaning"] == "not judged"]


def test_the_build_writes_the_dump_after_both_stages_and_a_resumed_build_keeps_it():
    t = (ROOT / "flow" / "build.tcl").read_text()
    for st in ("synth", "route"):
        assert t.index(f"$out/clock_interaction_{st}.rpt") < t.index(f"\n    fda_clock_mux $out {st}\n")
    assert "*_synth.tsv *_synth.not_run.txt" in t and "*_route.tsv *_route.not_run.txt" in t
    assert 'puts $fh "END"' in (ROOT / "flow" / "clock_mux_dump.tcl").read_text()


def test_a_lint_waiver_does_not_make_the_suite_disagree_with_the_gate(tmp_path):
    b = build(tmp_path, "a7_u_srclog")
    d = b.parent.parent
    (d / "lint").mkdir()
    (d / "lint" / "waivers.yaml").write_text("waivers:\n- {rule: HDL-CLK-04, match: 'clock_mux:', reason: a test, owner: me, date: 2026-12-30}\n")
    rep = checks.run(d, ["clock_mux"], "route", "standard")
    assert rep["checks"][0]["status"] == "fail" and gate(b)[0] is False


@pytest.mark.parametrize("arm,cause", [("a7_u_srclog", "constraints"), ("a7_u_none", "constraints"), ("a7_lut", "rtl"), ("a7_chain17", "rtl")])
def test_the_repair_visit_is_told_what_is_wrong_and_who_mends_it(tmp_path, arm, cause):
    for flow_stage, stage, reads in (("post_synth", "synth", (3, 4)), ("post_route", "route", (6,))):
        b = build(tmp_path / stage, arm, stage)
        ok, r, _ = gate(b, stage)
        rec = {"stages": {flow_stage: {"ran": True, "gates": {GATE[stage]: ok}, "clock_mux": r}}}
        passed, why = stages._stage_pass(rec, flow_stage)
        assert not passed and len(why) == 1
        for n in reads:
            assert stages._classify_text(stages.MACHINE[n], why) == cause, (n, why)
        assert failure_kind.line_kind(why[0]) == ("design", "tool_judged_design")
        assert "HDL-CLK-04" in why[0] and r["findings"][0]["where"] in why[0]
    if arm == "a7_u_srclog":          # which mux, which pair, what is hidden, and the constraint to write
        for x in ("g_bufgmux.u_mux", "clk0 -> clk1", "path end(s) outside a synchroniser", "r0_reg", "set_clock_groups -physically_exclusive -group [get_clocks clk0_mux]"):
            assert x in why[0], x


def test_the_constraints_stage_reads_the_gate_where_the_build_has_it():
    g = {"stages": {"post_synth": {"ran": True, "gates": {"post_synth_clock_mux_clean": False}}}}
    assert "post_synth_clock_mux_clean" in stages._with_exceptions(g, "post_synth", set())
    assert stages._with_exceptions({"stages": {"post_synth": {"gates": {}}}}, "post_synth", set()) == set()


def test_every_blocking_code_is_in_the_playbooks_gate_table():
    row = next(ln for ln in (ROOT / "docs" / "debug_playbook.md").read_text().splitlines() if ln.startswith("| `post_synth_clock_mux_clean`"))
    src = Path(CM.__file__).read_text()
    blocking = {c for cs in BLOCKING.values() for c in cs}
    assert set(re.findall(r"CLKMUX-[A-Z-]+[A-Z]", row)) == blocking and set(CM.RTL_CODES) <= blocking and all(c in src for c in blocking)
