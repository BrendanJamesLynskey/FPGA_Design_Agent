"""Brief 504: the flow bounds a pair of asynchronous clocks both ways; a design that crosses one way only must be able to pass, and nothing else may slip through with it.

``fixtures/oneway_504/records``: what Vivado 2026.1 reported after synthesis on the designs of ``fixtures/oneway_504/make_designs.py``, one planted case or clean twin each. No Vivado here."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import exceptions_check as E  # noqa: E402
from flow import gates  # noqa: E402
from flow import known_constraints as KC  # noqa: E402
sys.path.insert(0, str(ROOT / "flow" / "tests" / "fixtures" / "oneway_504"))
import make_designs as M  # noqa: E402

REC = ROOT / "flow" / "tests" / "fixtures" / "oneway_504" / "records"
NO_PATH = "EXC-IGNORED-FLOW-PAIR-NO-PATH"


def judge(d: Path) -> dict:
    return E.evaluate(d, "synth", [d / "design.xdc"])


def entries(r: dict) -> list[dict]:
    return [i for i in r["info"] if i["rule"] == NO_PATH]


def test_a_design_that_crosses_one_way_passes_and_the_unused_line_is_on_record():
    r = judge(REC / "oneway")
    assert r["pass"], r["failures"]
    (i,) = entries(r)
    assert i["file"] == "known_post.xdc" and i["declared"] == [] and "from sys to b" in i["note"]
    assert gates._no_path_warnings(r, "post_synth") == []          # nothing is missing: no warning


def test_a_declared_crossing_the_netlist_lacks_is_a_warning_that_names_it():
    r = judge(REC / "declared_absent")
    assert r["pass"], r["failures"]
    (w,) = gates._no_path_warnings(r, "post_synth")
    assert w["name"] == "declared_crossing_no_path"
    assert "sys_count through xpm_cdc_gray" in w["note"] and "from sys to b" in w["note"]


def test_a_build_without_the_record_of_directions_warns(tmp_path):
    d = shutil.copytree(REC / "oneway", tmp_path / "b")
    plan = json.loads((d / "clock_groups.json").read_text())
    for row in plan["written"]:
        row.pop("directions")
    (d / "clock_groups.json").write_text(json.dumps(plan))
    r = judge(d)
    assert r["pass"] and "no record" in gates._no_path_warnings(r, "post_synth")[0]["note"]


@pytest.mark.parametrize("case, line", [("own_line", "set_max_delay"), ("own_line_var", "-from $A -to $B"), ("own_false_path", "set_false_path")])
def test_planted_the_designs_own_line_over_no_path_still_fails(case, line):
    r = judge(REC / case)
    assert not r["pass"]
    assert any(f["rule"] == "EXC-IGNORED" and f["file"] == "design.xdc" and line in f["text"] for f in r["failures"]), r["failures"]


def test_planted_the_designs_bound_through_variables_fails_where_the_macro_covers_the_direction():
    r = judge(REC / "both_own_line_var")
    assert not r["pass"] and any(f["file"] == "design.xdc" and "-from $A -to $B" in f["text"] for f in r["failures"]), r


@pytest.mark.parametrize("last", [False, True])
def test_two_domains_on_one_clock_keep_what_either_declares(tmp_path, last):
    d = shutil.copytree(REC / "declared_absent", tmp_path / "b")
    plan = json.loads((d / "clock_groups.json").read_text())
    other = json.loads(json.dumps(plan["written"][0]))
    for w in other["directions"]:
        w["declared"] = []
    plan["written"].insert(1 if last else 0, other)
    (d / "clock_groups.json").write_text(json.dumps(plan))
    assert "sys_count" in gates._no_path_warnings(judge(d), "post_synth")[0]["note"]


def test_a_crossing_nobody_declared_is_bounded():
    """Registers read from the other clock with no synchroniser: the flow's line is in use there (the structural CDC gates refuse the design)."""
    d = REC / "undeclared_raw"
    used = E.parse_exceptions((d / "exceptions_synth.rpt").read_text())
    assert any("CLK100MHZ" in x["From"] and "CLK_B" in x["To"] and x["Setup"].startswith("max_dpo=") for x in used)
    assert not entries(judge(d))


@pytest.mark.parametrize("case", ["both", "undeclared_gray"])
def test_both_directions_present_are_both_bounded_as_before(case):
    r = judge(REC / case)
    assert r["pass"] and [i["rule"] for i in r["info"]] == ["EXC-IGNORED-FLOW-PAIR-BOUND"] * 2


@pytest.mark.parametrize("change", [{"Status": "Totally overridden path by CG 2"}, {"Status": "Invalid endpoint"}, {"Setup": "max=10"}, {"Through": "[get_pins x/O]"}, {"To": "[get_clocks other]"}])
def test_any_other_row_is_not_excused(change):
    d = REC / "oneway"
    rows = E.parse_exceptions((d / "exceptions_ignored_synth.rpt").read_text())
    row = next(x for x in rows if x["Status"] == "Non-existent path")
    post = (d / "known_post.xdc").read_text()
    assert E.is_flow_bound_no_path(row, post, set(), rows)
    assert not E.is_flow_bound_no_path({**row, **change}, post, set(), rows)
    assert not E.is_flow_bound_no_path(row, "", set(), rows)          # the flow wrote no such line


def directions(tmp_path: Path, crossings: list[dict]) -> dict[tuple[str, str], int]:
    """(from, to) -> how many crossings the record says are declared that way."""
    import yaml
    d = M.write(tmp_path, "both")
    a = yaml.safe_load((d / "architecture.yaml").read_text())
    (d / "architecture.yaml").write_text(yaml.safe_dump({**a, "crossings": crossings}))
    (d / "rtl" / "more.sv").write_text("module more (input logic a, input logic b);\n  xpm_fifo_async u_f (.wr_clk(a), .rd_clk(b));\n  xpm_cdc_handshake u_h (.src_clk(a), .dest_clk(b));\nendmodule\n")
    cfg = yaml.safe_load((d / "build.yaml").read_text())
    cfg["sources"] = [str(d / "rtl" / "*.sv")]
    plan = KC.clock_group_plan(KC.Ctx(d, tmp_path, cfg=cfg), [("design.xdc", (d / "design.xdc").read_text())])
    (w,) = plan["written"]
    assert w["line"].splitlines() == [x["line"] for x in w["directions"]] and len(w["directions"]) == 2          # both are always written
    return {(x["from"], x["to"]): len(x["declared"]) for x in w["directions"]}


def test_the_record_says_which_way_the_architecture_declares(tmp_path):
    x = {"from": "b", "to": "sys", "signal": "s"}
    assert directions(tmp_path / "1", [{**x, "primitive": "xpm_cdc_gray"}]) == {("b", "sys"): 1, ("sys", "b"): 0}
    for i, p in enumerate(("xpm_fifo_async", "xpm_cdc_handshake")):          # declared once, and a pointer or an acknowledge comes back
        assert directions(tmp_path / f"f{i}", [{**x, "primitive": p}]) == {("b", "sys"): 1, ("sys", "b"): 1}
