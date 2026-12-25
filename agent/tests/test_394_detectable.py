"""Brief 394: the smallest detectable change is computed, not asserted. Planted data with a known answer, then the two rounds."""
import json

from agent.core.session import ROOT
from flow import detectable as D


def test_no_noise_sees_any_change_and_more_noise_needs_more():
    assert D.smallest_change([(0.0, 1)] * 16, 16, 1) == 0
    quiet = D.smallest_change([(0.1, 1), (-0.1, 1)] * 8, 16, 1)
    loud = D.smallest_change([(0.5, 1), (-0.5, 1)] * 8, 16, 1)
    assert 0 < quiet < loud and abs(loud - 5 * quiet) < 0.02
    assert D.smallest_change([(0.5, 1), (-0.5, 1)] * 8, 16, 4) < 0.6 * loud          # four runs halve the noise
    # the normal approximation: (1.96 + 0.84) x 0.5 / sqrt(16) = 0.35
    assert 0.30 < loud < 0.40


def test_the_per_case_rule():
    assert D.case_rule([3, 0], [3, 2]) == (True, True)
    assert D.case_rule([3, 0], [1, 2]) == (False, True)          # a stable pass fell to 1 of 3
    assert D.case_rule([3, 0], [2, 1]) == (True, False)          # 2 of 3 is not yet a fall, 1 of 3 is not yet a fix
    assert D.case_rule([2, 1], [0, 3]) == (True, False)          # an unstable case says nothing
    sure = D.simulate_rule([1.0, 0.0], 1.0, trials=200)
    assert sure == {"called_a_regression": 0.0, "promoted": 1.0, "stable_cases": 2.0}
    assert D.simulate_rule([1.0, 0.0], 0.0, trials=200)["promoted"] == 0.0


def test_the_committed_figures_are_what_the_records_give():
    obs = D.observations()
    assert len(obs) == 22 and sum(d["set"] == "pilot" for d in obs.values()) == 6
    assert [sum(sum(d["own"][n]) for d in obs.values()) for n in (1, 2)] == [24, 25]
    rep = D.report()
    assert rep == json.loads((ROOT / "results/394_detectable/figures.json").read_text())
    assert D.tables(rep) in (ROOT / "results/394_detectable/README.md").read_text()
