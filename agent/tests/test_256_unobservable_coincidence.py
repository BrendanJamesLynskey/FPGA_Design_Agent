"""Brief 256 item 1: a gap report whose corner needs two register writes in one clock, on a port with one write strobe and one write latency, is rejected
without a model call. The case is brief 255 arm C (``results/255_gap_report_reach/records/C_r1``): the Verifier reported the clause "INIT wins over a PUSH4 or
PUSH_N in the same clock" as ambiguous and the checker, which reads only the requirement rows, confirmed a gap."""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

from agent.graph import specreturn as S

REC = Path(__file__).resolve().parents[2] / "results" / "255_gap_report_reach" / "records" / "C_r1" / "spec.yaml"
ORIGINAL_REQ_11 = "INIT wins over a PUSH4 or PUSH_N in the same clock; the push is dropped."   # the record holds version 2; this is the version-1 wording (spec behaviour.control)

# the report as the Verifier wrote it (run 20261130-233334-5687, G1)
REPORT = {"kind": "not_covered", "ids": ["REQ-10", "REQ-11"],
          "situation": "A push (PUSH4/PUSH_N) in the clock immediately after the CTRL INIT write. Reading A: INIT clears at the write edge (visible the next clock), so the push in "
                       "the next clock is counted. Reading B: INIT is a pending flag applied one clock later, and wins over (drops) a push in that clock. A single bus cannot "
                       "present INIT and a push in the same clock, so \"same clock\" is ambiguous.",
          "why_blocks": "the RTL and the model may differ on this one-clock case", "proposed": "Reading A (as model.py); test_init_vs_push asserts it",
          "evidence": "tests/p3_bench.py test_init_vs_push; model.py write_reg"}


def spec_v1():
    spec = yaml.safe_load(REC.read_text())
    for r in spec["requirements"]:
        if r["id"] == "REQ-11":
            r["text"] = ORIGINAL_REQ_11
    return spec


def gap():
    return S.Gap(id="G1", stage=2, raised_by="tests", origin="role", **REPORT)


class Llm:
    calls = 0

    def __call__(self, system, user):
        Llm.calls += 1
        return '{"verdict": "gap", "why": "neither says"}'


def test_the_checker_alone_called_it_a_gap_before_the_fix():
    # what 255 saw: with only the rows, the model verdict is "gap"; the pure check_gap path is unchanged by this brief
    assert S.check_gap(Llm(), gap(), spec_v1()).verdict == "gap"


def test_255_arm_c_report_is_refused_by_the_port_facts():
    why = S.unobservable_coincidence(gap(), spec_v1())
    assert why and "REQ-11" in why and "one write strobe" in why and "INIT" in why and "PUSH4" in why


def test_handle_rejects_it_with_no_model_call(tmp_path):
    (tmp_path / S.GAP_FILE).write_text(yaml.safe_dump([REPORT]))
    Llm.calls = 0
    out = S.handle(tmp_path, spec_v1(), 2, [], None, llm=Llm(), loose=True, raised_by="tests")
    assert out.action == "rejected" and "cannot occur" in out.note and Llm.calls == 0
    st = S.read_state(tmp_path)
    assert st["events"][-1]["verdict"] == "impossible" and not st.get("pending") and st.get("returns", 0) == 0
    assert S.summary(tmp_path)["claims_rejected"] == 1      # planner, 2026-12-01: run Y1's record showed 0 although the log has the rejection


def test_the_version_2_rewording_is_not_refused():
    # the amended row no longer says "same clock": nothing to refuse
    spec = yaml.safe_load(REC.read_text())
    assert S.unobservable_coincidence(gap(), spec) is None


def test_two_fields_of_one_register_can_coincide():
    spec = spec_v1()
    spec["registers"]["map"].append({"offset": "0x030", "name": "MODE", "access": "RW", "bits": "0 INIT2 x; 1 FLUSH y"})
    for r in spec["requirements"]:
        if r["id"] == "REQ-11":
            r["text"] = "INIT2 wins over FLUSH in the same clock."
    assert S.unobservable_coincidence(gap(), spec) is None


def test_a_port_with_two_write_strobes_is_not_refused():
    spec = copy.deepcopy(spec_v1())
    spec["ports"].append({"name": "h2_we", "direction": "input", "width": 1})
    assert S.unobservable_coincidence(gap(), spec) is None


def test_a_read_only_register_is_not_a_write():
    spec = spec_v1()
    for r in spec["requirements"]:
        if r["id"] == "REQ-11":
            r["text"] = "INIT wins over a CRC update in the same clock."
    assert S.unobservable_coincidence(gap(), spec) is None
