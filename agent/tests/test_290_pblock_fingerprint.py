"""Brief 290: the 248 pblock runner counts distinct placements (brief 284's fingerprint), not setting names. A mocked runner stands in for Vivado: no Vivado is run."""
import json
import subprocess
from pathlib import Path

import pytest

from tools.pblock248 import distinct as D
from tools.pblock248 import run_matrix as RM
from tools.pblock248.plans import SEEDS

DESIGN = "b119_tcp_fast"


def dump(tag, wns=0.5):
    """A routed placement dump in the format of flow/placement_id.tcl (M header lines, C cell lines, N net lines)."""
    return f"M routed 1\nM wns_ns {wns}\nC u/a SLICE_X1Y1 AFF\nC u/b SLICE_X2Y2 BFF_{tag}\nN n1 ROUTE_{tag}\n"


class Mock:
    """Stands in for ``subprocess.run`` of the Vivado child: reads the job's Tcl for its working directory and writes what a run leaves behind."""
    def __init__(self, tag_of, fail=()):
        self.tag_of, self.fail, self.calls = tag_of, set(fail), []

    def __call__(self, cmd, **kw):
        tcl = next(c for c in cmd if str(c).endswith("run.tcl"))
        wd = Path(tcl).parent
        arm, seed = wd.name.split("_", 1)
        self.calls.append((arm, seed))
        if (arm, seed) in self.fail:
            return subprocess.CompletedProcess(cmd, 1)
        (wd / "done.txt").write_text("100\n")
        (wd / "placement_route.txt").write_text(dump(self.tag_of(arm, seed)))
        (wd / "placement_place.txt").write_text(dump(self.tag_of(arm, seed)).replace("M routed 1", "M routed 0"))
        return subprocess.CompletedProcess(cmd, 0)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(RM, "BUILD", tmp_path)
    monkeypatch.setattr(RM, "lut_need", lambda design: 200)
    (tmp_path / DESIGN / "synth").mkdir(parents=True)
    monkeypatch.setattr(RM.T, "vivado", lambda: "vivado")                     # the real one asks the version pin; no Vivado is needed here
    return tmp_path


def run(monkeypatch, mock, arms=("A", "B")):
    monkeypatch.setattr(RM.subprocess, "run", mock)
    return RM.run_design(DESIGN, list(arms), SEEDS, 4, False)[0]


def test_default_and_explore_the_same_placement_is_one_distinct_placement(sandbox, monkeypatch):
    rows = run(monkeypatch, Mock(lambda arm, seed: "x" if seed in ("Default", "Explore") else seed))
    by = {(r["arm"], r["seed"]): r for r in rows}
    assert by[("A", "Explore")]["duplicate_of"] == "Default" and by[("B", "Explore")]["duplicate_of"] == "Default"
    assert not by[("A", "Default")].get("duplicate_of")
    assert D.summary([r for r in rows if r["arm"] == "A"])["text"] == f"{len(SEEDS) - 1} distinct placements of {len(SEEDS)} runs (1 duplicate)"
    assert len(rows) == 2 * len(SEEDS)                                       # every run was made: a duplicate still uses its share of the budget


def test_all_distinct_settings_give_no_duplicate(sandbox, monkeypatch):
    rows = run(monkeypatch, Mock(lambda arm, seed: arm + seed))
    s = D.summary(rows)
    assert s["duplicates"] == 0 and s["distinct_placements"] == s["runs"] == 2 * len(SEEDS) and s["text"] == f"{s['runs']} distinct placements of {s['runs']} runs"


def test_the_same_placement_in_two_arms_is_not_a_duplicate(sandbox, monkeypatch):
    rows = run(monkeypatch, Mock(lambda arm, seed: seed))                     # arms A and B have the same hash for the same seed
    assert not any(r.get("duplicate_of") for r in rows)


def test_a_failed_run_is_a_run_not_a_placement_and_never_a_duplicate(sandbox, monkeypatch):
    mock = Mock(lambda arm, seed: "same", fail=[("A", SEEDS[0])])
    rows = run(monkeypatch, mock, arms=("A",))
    by = {r["seed"]: r for r in rows}
    assert by[SEEDS[0]]["status"] == "not_run" and by[SEEDS[0]]["fingerprint"] is None and not by[SEEDS[0]].get("duplicate_of")
    assert by[SEEDS[1]].get("duplicate_of") is None                           # the first finished run is the earlier entrant
    assert by[SEEDS[2]]["duplicate_of"] == SEEDS[1]
    s = D.summary(rows)
    assert s["runs"] == len(SEEDS) and s["ok"] == len(SEEDS) - 1 and s["distinct_placements"] == 1
    assert s["text"].startswith("1 distinct placements of 5 runs (3 duplicate)")


def test_the_run_writes_the_fingerprint_record_and_removes_the_dumps(sandbox, monkeypatch):
    run(monkeypatch, Mock(lambda arm, seed: seed), arms=("A",))
    wd = sandbox / DESIGN / f"A_{SEEDS[0]}"
    assert json.loads((wd / "placement_id.json").read_text())["route"]["cells"] == 2
    assert not (wd / "placement_route.txt").exists() and not (wd / "placement_place.txt").exists()
    tcl = (wd / "run.tcl").read_text()
    assert "placement_fingerprint" in tcl and tcl.count("placement_fingerprint ") == 2 and "placement_id.tcl" in tcl


def test_a_finished_run_is_read_back_on_resume_and_not_repeated(sandbox, monkeypatch):
    run(monkeypatch, Mock(lambda arm, seed: "x"), arms=("A",))
    mock2 = Mock(lambda arm, seed: "y")
    rows = run(monkeypatch, mock2, arms=("A",))
    assert mock2.calls == [] and sum(1 for r in rows if r.get("duplicate_of")) == len(SEEDS) - 1


def test_a_run_without_a_fingerprint_is_never_a_duplicate_and_the_text_says_so():
    rows = [{"design": "d", "arm": "A", "seed": s, "status": "ok", "fingerprint": None} for s in SEEDS]
    assert D.mark_duplicates(rows) == 0
    s = D.summary(rows)
    assert s["distinct_placements"] == len(SEEDS) and "without a fingerprint" in s["text"]


def test_the_earlier_seed_in_run_order_is_the_one_kept_whatever_the_row_order():
    rows = [{"design": "d", "arm": "A", "seed": s, "status": "ok", "fingerprint": "f"} for s in reversed(SEEDS)]
    D.mark_duplicates(rows)
    assert {r["seed"] for r in rows if not r.get("duplicate_of")} == {SEEDS[0]}


def test_the_recorded_248_results_are_untouched():
    rows = json.loads((RM.ROOT / "results" / "248_pblock" / "runs.json").read_text())
    assert len(rows) == 45 and not any("fingerprint" in r or "duplicate_of" in r for r in rows)


def test_the_decision_reports_distinct_placements_and_the_rule_is_unchanged():
    """The pre-registered rule is applied to the same rows; the fingerprints (here injected into copies of the recorded rows) only add the count."""
    from tools.pblock248 import collect as C
    rows = json.loads((RM.ROOT / "results" / "248_pblock" / "runs.json").read_text())
    for r in rows:
        r["fingerprint"] = f"{r['design']}{r['arm']}{'Default' if r['seed'] == 'Explore' else r['seed']}"      # Explore places as Default
    D.mark_duplicates(rows)
    dec = C.decide(rows)
    assert dec["distinct"]["text"] == "36 distinct placements of 45 runs (9 duplicate)"
    assert dec["designs"]["b96_kr260_10g"]["A"]["distinct"]["text"] == "4 distinct placements of 5 runs (1 duplicate)"
    old = json.loads((RM.ROOT / "results" / "248_pblock" / "decision.json").read_text())
    assert dec["pblock_helps"] == old["pblock_helps"] and dec["designs_where_B_helps"] == old["designs_where_B_helps"]
