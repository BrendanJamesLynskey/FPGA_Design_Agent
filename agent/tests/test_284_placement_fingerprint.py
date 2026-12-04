"""Brief 284: placement fingerprints (flow/placement_id.py and .tcl), the duplicate check in the closure search, and the retro-count. No Vivado:
dumps are written by hand and the search runner is mocked."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from agent.graph import closure_recipes as R
from agent.graph import closure_search as S
from flow import placement_id as P
from flow import result_hash as RH

ROOT = Path(__file__).resolve().parents[2]
CTX7 = R.Context(family="7series")


def dump(path: Path, cells: list[tuple[str, str, str]], nets: list[tuple[str, str]] | None = None, wns: str = "0.100") -> Path:
    L = [f"M wns_ns {wns}", f"M routed {1 if nets is not None else 0}"]
    L += [f"C {c} {loc} {bel}" for c, loc, bel in cells]
    L += [f"N {n} {r}" for n, r in (nets or [])]
    L.append("M dump_ms 12")
    path.write_text("\n".join(L) + "\n")
    return path


CELLS = [("a", "SLICE_X1Y1", "A6LUT"), ("b", "SLICE_X1Y2", "AFF"), ("c", "DSP48_X0Y3", "DSP48E1")]
NETS = [("n1", "{CLBLL_R_X3Y1/x EE2BEG0}"), ("n2", "{CLBLL_R_X3Y2/y}")]


def test_tcl_is_present_and_the_flow_calls_it():
    t = (ROOT / "flow" / "placement_id.tcl").read_text()
    assert "proc placement_fingerprint" in t and "get_property LOC" in t and "ROUTE" in t
    for f in ("flow/build.tcl", "flow/ipchar.tcl"):
        s = (ROOT / f).read_text()
        assert "placement_id.tcl" in s
        assert s.index("placement_fingerprint $") < s.index("route_design")      # a placed fingerprint comes before routing
        assert re.search(r"placement_fingerprint \$\S+placement_route\.txt 1", s)
    assert "placement_id.py\" record" in (ROOT / "flow" / "run_vivado.sh").read_text()


def test_fingerprint_is_order_independent_and_matches_result_hash(tmp_path):
    a = dump(tmp_path / "a.txt", CELLS, NETS)
    b = dump(tmp_path / "b.txt", CELLS[::-1], NETS[::-1])
    fa, fb = P.fingerprint(a), P.fingerprint(b)
    assert fa["placement_sha256"] == fb["placement_sha256"] and fa["routing_sha256"] == fb["routing_sha256"]
    assert fa["cells"] == 3 and fa["nets"] == 2 and fa["wns_ns"] == 0.1 and fa["dump_s"] == 0.012
    rh = RH.result_hash(a)                                    # the same line hash as brief 33's reader
    assert (rh["placement_sha256"], rh["routing_sha256"]) == (fa["placement_sha256"], fa["routing_sha256"])


def test_one_moved_cell_changes_the_hash(tmp_path):
    a = dump(tmp_path / "a.txt", CELLS)
    b = dump(tmp_path / "b.txt", [CELLS[0], ("b", "SLICE_X1Y3", "AFF"), CELLS[2]])
    assert P.fingerprint(a)["placement_sha256"] != P.fingerprint(b)["placement_sha256"]
    assert P.fingerprint(a)["routing_sha256"] is None         # a placed-only dump has no routing hash


def test_record_writes_json_removes_dumps_and_keeps_an_old_record(tmp_path):
    dump(tmp_path / "placement_place.txt", CELLS)
    dump(tmp_path / "placement_route.txt", CELLS, NETS, wns="-0.2")
    rec = P.record(tmp_path)
    assert rec["place"]["routing_sha256"] is None and rec["route"]["nets"] == 2
    assert json.loads((tmp_path / "placement_id.json").read_text()) == rec
    assert not (tmp_path / "placement_place.txt").exists() and not (tmp_path / "placement_route.txt").exists()
    assert P.record(tmp_path) is None and P.load(tmp_path) == rec          # no dumps: the record stays


def _rec(tmp_path, name, cells, nets=None, wns="0.1"):
    d = tmp_path / name
    d.mkdir()
    dump(d / "placement_place.txt", cells, None, wns)
    if nets is not None:
        dump(d / "placement_route.txt", cells, nets, wns)
    return P.record(d)


def test_same_and_distinct(tmp_path):
    a = _rec(tmp_path, "a", CELLS, NETS)
    b = _rec(tmp_path, "b", CELLS, NETS, wns="0.3")                     # same placement and routing, WNS read differently: still the same
    c = _rec(tmp_path, "c", CELLS, NETS[:1] + [("n2", "{other}")])      # same placement, other routing
    d = _rec(tmp_path, "d", [CELLS[0], CELLS[1], ("c", "DSP48_X0Y4", "DSP48E1")], NETS)
    assert P.compare(a, b)["verdict"] == "same placement and routing" and P.compare(a, b)["result_same"]
    cc = P.compare(a, c)
    assert cc["placement_same"] and cc["routing_same"] is False and not cc["result_same"]
    assert P.compare(a, d)["verdict"] == "different placement"
    assert P.distinct([a, b, c, d]) == 2 and P.distinct([a, b, c, d], by="result") == 3
    assert P.identity(a) == P.identity(b) != P.identity(c)
    assert P.distinct([a, {"schema": P.SCHEMA}, {}]) == 3                # runs without a fingerprint each count as one


def test_without_a_routing_hash_the_wns_decides_the_result_and_a_missing_stage_is_unknown(tmp_path):
    a = _rec(tmp_path, "a", CELLS, None, "0.1")
    b = _rec(tmp_path, "b", CELLS, None, "0.1")
    c = _rec(tmp_path, "c", CELLS, None, "0.2")
    assert P.compare(a, b)["result_same"] is True and P.compare(a, c)["result_same"] is False and P.compare(a, c)["placement_same"]
    assert P.compare(a, {"schema": P.SCHEMA})["placement_same"] is None
    assert P.main(["same", str(tmp_path / "a"), str(tmp_path / "b")]) == 0
    assert P.main(["same", str(tmp_path / "a"), str(tmp_path / "zzz")]) == 2


def test_cli_distinct(tmp_path, capsys):
    _rec(tmp_path, "a", CELLS)
    _rec(tmp_path, "b", CELLS)
    _rec(tmp_path, "c", CELLS[:2])
    assert P.main(["distinct", *(str(tmp_path / x) for x in "abc")]) == 0
    assert json.loads(capsys.readouterr().out)["distinct"] == 2


# ---- the renderer and its guard ---------------------------------------------------------------------------------------------------------
TCL = "/x/flow/placement_id.tcl"


def test_render_adds_fingerprint_lines_only_when_asked():
    plan = R.ImplPlan(directives=(("place", "Explore"),))
    plain = R.render_impl_tcl(plan, "/d/post_synth.dcp", "/o")
    assert "placement_fingerprint" not in plain and "source" not in plain          # the default render is unchanged
    t = R.render_impl_tcl(plan, "/d/post_synth.dcp", "/o", fingerprint_tcl=TCL).splitlines()
    i = [k for k, ln in enumerate(t) if ln.startswith("placement_fingerprint")]
    assert t[1 + t.index("set t0 [clock seconds]")].startswith("open_checkpoint") and f"source {{{TCL}}}" in t
    assert t[i[0] - 1].startswith("place_design") or t[i[0] - 1].startswith("phys_opt")
    assert t[i[0] + 1].startswith("route_design") and "placement_route.txt} 1" in t[i[1]] and "placement_place.txt} 0" in t[i[0]]


@pytest.mark.parametrize("line", ["source {/tmp/evil.tcl}", "source {/x/flow/placement_id.tcl} ; exec ls", "source [pwd]/a.tcl",
                                  "source {/x/flow/placement_id.tcl.evil}"])
def test_guard_still_refuses_any_other_source(line):
    with pytest.raises(R.FreeFormTclRefused):
        R.guard_rendered_tcl("open_checkpoint {x}\n" + line + "\n")


# ---- the duplicate check in the search ------------------------------------------------------------------------------------------------
def ok(wns, pid=None, **kw):
    r = {"status": "ok", "wns_ns": wns, "whs_ns": 0.05, "lut": 100, "ff": 100, "clock_ns": 5.0, **kw}
    if pid is not None:
        r["placement_id"] = {"schema": P.SCHEMA, "place": None, "route": {"placement_sha256": pid[0], "routing_sha256": pid[1], "cells": 9, "wns_ns": wns}}
    return r


def test_a_run_with_an_earlier_fingerprint_is_a_duplicate_and_counts_against_the_budget():
    root = ok(-0.5, ("p0", "r0"))
    calls = []

    def runner(plan, nid):
        calls.append(nid)
        return ok(-0.2, ("p0", "r0")) if len(calls) <= 2 else ok(-0.45, (f"p{len(calls)}", f"r{len(calls)}"))   # runs 1 and 2 reproduce the root

    res = S.search(root, S.Features(wns_ns=-0.5), CTX7, runner, budget=4, beam=3)
    dups = [n for n in res.nodes if n.duplicate_of]
    assert [n.duplicate_of for n in dups] == ["n0", "n0"] and all(not n.kept for n in dups)
    assert res.runs == 4 == len(calls)                                  # the duplicates were Vivado runs: they used the budget
    assert res.duplicates == 2 and res.distinct == 3 and res.distinct_placements == 3     # the root and the two new ones
    assert res.best.id == "n0"                                          # a duplicate's better WNS is never kept
    d = res.to_dict()
    assert d["duplicates"] == 2 and [x["duplicate_of"] for x in d["nodes"] if x["duplicate_of"]] == ["n0", "n0"]
    assert sum(1 for r in res.journal.rows if r["verdict"] == "duplicate") == 2 and res.journal.rolled_back() >= 2


def test_a_duplicate_does_not_fill_a_beam_place():
    root = ok(-0.5, ("p0", "r0"))
    n = [0]

    def runner(plan, nid):
        n[0] += 1
        return ok(-0.4, ("p0", "r0")) if n[0] == 1 else ok(-0.45, (f"p{n[0]}", f"r{n[0]}"))

    res = S.search(root, S.Features(wns_ns=-0.5), CTX7, runner, budget=3, beam=2)
    level1 = [x for x in res.nodes[1:] if x.parent == "n0"]
    assert sum(1 for x in level1 if not x.duplicate_of) == 2 and res.duplicates == 1


def test_same_placement_different_routing_is_a_result_not_a_duplicate():
    root = ok(-0.5, ("p0", "r0"))

    def runner(plan, nid):
        return ok(-0.1, ("p0", "r1"))                                     # a route directive moved the routing, not the placement

    res = S.search(root, S.Features(wns_ns=-0.5), CTX7, runner, budget=2)
    n1 = res.nodes[1]
    assert n1.duplicate_of is None and n1.same_placement_as == "n0" and n1.kept
    assert res.distinct == 2 and res.distinct_placements == 1


def test_runs_without_fingerprints_are_never_duplicates():
    res = S.search(ok(-0.5), S.Features(wns_ns=-0.5), CTX7, lambda plan, nid: ok(-0.5), budget=3)
    assert res.duplicates == 0 and res.distinct == res.runs + 1


def test_recipe_runner_records_the_fingerprint(tmp_path, monkeypatch):
    from flow import closure_recipe_run as CR
    wd = tmp_path / "n1"

    def fake_run(cmd, **kw):                                               # stands in for the Vivado batch: writes the reports and the dumps
        wd.mkdir(parents=True, exist_ok=True)
        (wd / "done.txt").write_text("3\n")
        (wd / "utilization.rpt").write_text("| Slice LUTs | 10 | 0 | 0 | 100 | 0.1 |\n| Slice Registers | 5 | 0 | 0 | 100 | 0.1 |\n")
        (wd / "timing_summary.rpt").write_text("")
        dump(wd / "placement_place.txt", CELLS)
        dump(wd / "placement_route.txt", CELLS, NETS)

        class C:
            returncode = 0
        return C()

    monkeypatch.setattr(CR.subprocess, "run", fake_run)
    monkeypatch.setattr(CR.T, "_child_cmd", lambda *a, **k: ["true"])
    out = CR.run_one(R.ImplPlan(), tmp_path / "x.dcp", wd, 2.0, 5.0)
    assert out["status"] == "ok" and out["placement_id"]["route"]["cells"] == 3 and out["fingerprint"] == P.identity(out["placement_id"])
    assert "source {" + str(ROOT / "flow" / "placement_id.tcl") + "}" in (wd / "run.tcl").read_text()


# ---- managed projects: "at least two placements" means two distinct fingerprints --------------------------------------------------------
from agent.tests.test_102_stage2 import proj  # noqa: E402,F401  (the fixture of the managed-project tests)


def test_managed_trust_counts_distinct_placements_when_recorded_else_the_count_tried(proj):
    from agent.core import managed as M
    p = M.load(proj)
    c = p.component("blk")
    M.write_evidence(p, c, "verified", {"passed": True})
    M.write_evidence(p, c, "built", {"gates_clean": True})
    M.write_evidence(p, c, "placement", {"passed": True, "placements_tried": 3, "placements_distinct": 1})   # three runs, one placement
    t, why = M.trust(p, c)
    assert t == "verified" and "two distinct placements" in why[0]
    M.write_evidence(p, c, "placement", {"passed": True, "placements_tried": 3, "placements_distinct": 2})
    assert M.trust(p, c) == ("built", [])
    M.write_evidence(p, c, "placement", {"passed": True, "placements_tried": 2, "placements_distinct": None})   # older evidence: no fingerprints
    assert M.trust(p, c) == ("built", [])
