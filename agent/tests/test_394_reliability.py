"""Brief 394: reliability beside the pooled rate. Planted: a design that passes two of three, which the pooled count hides; a design run once,
which must get no figure; and the two rounds' own records against the published pooled counts."""
import json

from agent.core.session import ROOT
from flow import reliability as R


def _records(tmp_path, runs):
    for design, run, kind, passed in runs:
        d = tmp_path / f"{design}_r{run}"
        d.mkdir()
        (d / "run_record.json").write_text(json.dumps({"design": design, "run": run, "kind": kind, "primary_success": passed}))
    return tmp_path


def test_all_and_at_least_one_and_the_three_counts(tmp_path):
    rec = _records(tmp_path, [("a", 1, "pilot", True), ("a", 2, "pilot", True), ("a", 3, "pilot", True),
                              ("b", 1, "pilot", True), ("b", 2, "pilot", False), ("b", 3, "pilot", True),
                              ("c", 1, "pilot", False), ("c", 2, "pilot", False), ("c", 3, "pilot", False),
                              ("t", 1, "bench", True)])
    fk = tmp_path / "fk.json"
    fk.write_text(json.dumps({"rows": [{"design": "b", "run": 2, "kind": "our_flow"}, {"design": "c", "run": 1, "kind": "tool_infrastructure"},
                                       {"design": "c", "run": 2, "kind": "design"}, {"design": "a", "run": 1, "kind": "our_flow"}]}))
    f = R.figures(R.read_runs(rec, fk))
    assert f["pilot"] == {"runs": 9, "faults": 2, "scored": 7, "passed": 5, "designs": 3, "run_once": 0, "repeated": 3, "repeats": [3],
                          "passed_all": 1, "passed_at_least_one": 2}            # a passed run with a fault is not a fault
    assert (f["bench"]["passed_all"], f["bench"]["passed_at_least_one"], f["bench"]["run_once"]) == (None, None, 1)
    assert "one run each" in R.table([("x", R.read_runs(rec, fk))])


def test_the_two_rounds_from_their_records():
    got = {}
    for label, folder, fk in (("r1", "333_rate_baseline", "round1"), ("r2", "361_rate_round2", "round2")):
        got[label] = R.figures(R.read_runs(ROOT / "results" / folder / "records", ROOT / "results/394_failure_kinds" / f"{fk}.json"))
    assert [(got[r]["pilot"]["passed"], got[r]["pilot"]["passed_all"], got[r]["pilot"]["passed_at_least_one"]) for r in ("r1", "r2")] == [(13, 2, 6), (14, 3, 6)]
    assert [(got[r]["pilot"]["runs"], got[r]["pilot"]["faults"], got[r]["bench"]["runs"], got[r]["bench"]["faults"]) for r in ("r1", "r2")] == [(18, 2, 16, 1), (18, 3, 16, 3)]
    assert got["r1"]["bench"]["passed"] == got["r2"]["bench"]["passed"] == 11 and got["r2"]["bench"]["passed_all"] is None
    text = (ROOT / "results/394_reliability/README.md").read_text() + (ROOT / "docs/success_rate.md").read_text()
    assert R.table([("round 1", R.read_runs(ROOT / "results/333_rate_baseline/records", ROOT / "results/394_failure_kinds/round1.json"))]).splitlines()[-1] in text
