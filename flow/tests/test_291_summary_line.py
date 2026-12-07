"""Brief 291: the traceability summary line states "with no passing evidence" once, and the stale wording is singular for one item."""
from flow import trace_v1 as T


def _s(states):
    n = sum(states.values())
    return {"requirements": n, "by_kind": {"functional": n}, "by_state": states, "external": 0, "external_hardware_done": 0,
            "performance_board": 0, "performance_sim_only": 0, "performance_timing": 0, "verified_on_delegated": 0,
            "agreement": {"agreed_human": n, "agreed_delegated": 0, "draft": 0}, "own_tests_only": 0, "human_reviews": 0,
            "delegated_reviews": 0, "lean": {"items": 0}}


def test_no_passing_evidence_is_stated_once_for_not_run():
    line = T.summary_line(_s({"verified": 2, "not_run": 1}))
    assert line.count("with no passing evidence") == 1 and "1 with no passing evidence" in line


def test_no_passing_evidence_counts_not_run_not_in_run_and_skipped_together_once():
    line = T.summary_line(_s({"verified": 1, "not_run": 2, "not_in_run": 1, "skipped": 1}))
    assert line.count("with no passing evidence") == 1 and "4 with no passing evidence (1 not in the recorded run, 1 skipped in the recorded run)" in line


def test_the_stale_wording_is_singular_for_one_item():
    from flow import verified as V
    src = open(V.__file__).read()
    assert "'item is' if len(stale) == 1" in src and "'item' if m == 1" in src
