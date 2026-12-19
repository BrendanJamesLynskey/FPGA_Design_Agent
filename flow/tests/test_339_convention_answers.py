"""Brief 339: naming and convention answers, stable answer ids, and the structured gaps. Written before the code (committed failing first)."""
import json

from agent.graph.stages import MACHINE, classify, route_failure
from flow import customer_ledger as CL

# the statements 333's p2 run stopped on, as the ledger split them (results/339_gate_answer_timing/replay.json holds the full list)
CONVENTIONS = [
    "The top module is named `p2_bram_rom_top` in `rtl/p2_bram_rom_top.sv`.",
    "The register-port core is a separate module, `p2_bram_rom_core`, in `rtl/p2_bram_rom_core.sv`.",
    "Files are SystemVerilog (`.sv`).",
]
BEHAVIOUR = [
    "The fault is injected in the checker's compare at address 5, not at word 341 in element 2 as proposed.",
    "Each pass adds 1 to MARCH_ERRS, so the count is max(1, MARCH_PASSES), or 1 for a single pass and 3 for 3 passes.",
    "On the first pass MARCH_FIRST_ERR is set to 5, not 341.",
    "Host RAM_DATA writes are ignored and RAM_DATA reads return 0 while the march test is BUSY, because the test owns the RAM.",
    "MARCH_PASSES=0 is treated as 1; the register keeps the written value 0, and the pass count used is max(1, value).",
    "The stored RAM data is never altered, so the RAM ends all zero.",
]


def test_naming_and_convention_statements_are_conventions():
    assert [CL.classify_statement(t) for t in CONVENTIONS] == ["convention"] * 3


def test_behavioural_answers_stay_requirements():
    assert [CL.classify_statement(t) for t in BEHAVIOUR] == ["requirement"] * len(BEHAVIOUR)


def _ledger(texts, source="answer q2"):
    return {"entries": [{"id": f"CUST-{i + 1:02d}", "text": t, "source": source, "kind": CL.classify_statement(t)} for i, t in enumerate(texts)]}


def test_a_convention_the_spec_names_needs_no_link():
    led = _ledger(CONVENTIONS)
    spec = {"top": "p2_bram_rom_top", "requirements": [], "notes": "core module p2_bram_rom_core"}
    assert CL.link_problems(led, spec) == []


def test_a_convention_the_spec_does_not_name_is_a_problem_naming_the_id_and_the_field():
    led = _ledger(CONVENTIONS[:1])
    probs = CL.link_problems(led, {"top": "other_top", "requirements": []})
    assert len(probs) == 1 and probs[0].startswith("customer convention CUST-01 ") and "p2_bram_rom_top" in probs[0] and "top" in probs[0]
    assert classify(MACHINE[2], probs) == "spec" and route_failure(MACHINE[2], "spec") == 0


def test_a_convention_can_be_linked_or_declined_instead():
    led = _ledger(CONVENTIONS[:1])
    linked = {"top": "other_top", "requirements": [{"id": "REQ-01", "text": "x", "proof": ["simulation"], "from": ["CUST-01"]}]}
    assert CL.link_problems(led, linked) == []
    declined = {"top": "other_top", "requirements": [], "declined_customer_requirements": [{"id": "CUST-01", "reason": "the board shell fixes the top module name"}]}
    assert CL.link_problems(led, declined) == []


def test_a_language_convention_is_checked_against_the_spec_language():
    led = _ledger(["Files are SystemVerilog (`.sv`)."])
    assert CL.link_problems(led, {"requirements": []}) == []                                  # absent: SystemVerilog
    assert CL.link_problems(led, {"requirements": [], "language": "systemverilog"}) == []
    assert len(CL.link_problems(led, {"requirements": [], "language": "vhdl"})) == 1


def test_a_behavioural_answer_still_needs_a_link():
    led = _ledger(BEHAVIOUR[:1])
    probs = CL.link_problems(led, {"top": "p2_bram_rom_top", "requirements": []})
    assert len(probs) == 1 and probs[0].startswith("customer requirement CUST-01 has no spec requirement")


def test_the_gate_does_not_ask_a_test_of_a_convention():
    led = _ledger(CONVENTIONS)
    g = CL.gate(led, {"top": "p2_bram_rom_top", "requirements": [], "notes": "p2_bram_rom_core"}, {"defer": [], "requirements": []})
    assert g["ok"] and g["problems"] == []


def test_link_gaps_are_structured_and_match_the_problem_lines():
    led = _ledger(CONVENTIONS[:1] + BEHAVIOUR[:2])
    spec = {"top": "p2_bram_rom_top", "requirements": []}
    gaps = CL.link_gaps(led, spec)
    assert [g["id"] for g in gaps] == ["CUST-02", "CUST-03"] and gaps[0]["kind"] == "requirement" and gaps[0]["source"] == "answer q2"
    assert [p.split()[2] for p in CL.link_problems(led, spec)] == [g["id"] for g in gaps]


def test_extend_ledger_keeps_the_ids_of_answers_already_there(tmp_path):
    CL.write_ledger(tmp_path, "- Register ID at 0x000 reads 0x20910001.\n", None)
    a = lambda i, t: {"id": i, "status": "answered", "by": "oracle", "answer": t}      # noqa: E731
    CL.extend_ledger(tmp_path, [a("q3", "SCRATCH reads back what was written.")])
    first = CL.load_ledger(tmp_path)
    # an earlier question's answer arrives later (a readiness round): it is appended, nothing moves
    CL.extend_ledger(tmp_path, [a("q1", "The register bus runs on clk_ref."), a("q3", "SCRATCH reads back what was written.")])
    second = CL.load_ledger(tmp_path)
    assert second["entries"][: len(first["entries"])] == first["entries"]
    assert [(e["id"], e["source"]) for e in second["entries"]][-1] == ("CUST-03", "answer q1")
    raw = (tmp_path / CL.LEDGER).read_text()
    CL.extend_ledger(tmp_path, [a("q1", "The register bus runs on clk_ref."), a("q3", "SCRATCH reads back what was written.")])
    assert (tmp_path / CL.LEDGER).read_text() == raw                                    # nothing new: the same bytes
