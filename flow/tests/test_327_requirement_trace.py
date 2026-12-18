"""Brief 327: the requirement trace (tools/requirement_trace/trace.py) on a hand-made tiny run.

The fixture (fixtures/requirement_trace/tiny) is built to contain, on purpose: a name kept word for word (GATE_LEN), a name
changed by a paraphrase (sfp_tx_disable -> sfp_txdisable in the RTL), a constant kept by value (1,000 -> 1000), an exception
that reaches the spec but not the build (clamped is in the RTL comment; 'ignored while BUSY' is nowhere in the spec), and a
hidden-spec line the customer never stated (Unmapped addresses read 0: not elicited, never lost).
"""
from pathlib import Path

import pytest

from tools.requirement_trace import trace as T

FX = Path(__file__).parent / "fixtures" / "requirement_trace" / "tiny"


def _trace():
    return T.trace_run(FX / "run", FX / "request.md", FX / "hidden.md")


def _atom(tr, needle):
    hits = [a for a in tr["atoms"] if needle in a["text"]]
    assert len(hits) == 1, (needle, [a["text"] for a in tr["atoms"]])
    return hits[0]


def test_split_atoms_one_statement_each():
    atoms = T.split_atoms((FX / "request.md").read_text())
    assert "The gate length is set by register GATE_LEN, default 156,250,000 cycles." in atoms
    assert "STATUS.BUSY is 1 while a measurement runs." in atoms
    assert not any(a.startswith("#") for a in atoms)


def test_named_items_kinds():
    items = {(i["text"], i["kind"]) for i in T.named_items("A write of GATE_LEN below 1,000 is stored as 1,000 (clamped).")}
    assert ("GATE_LEN", "name") in items
    assert ("1,000", "number") in items
    assert ("clamped", "exception") in items
    sig = {(i["text"], i["kind"]) for i in T.named_items("sfp_tx_disable is driven 1 from reset on, always.")}
    assert ("sfp_tx_disable", "name") in sig
    assert ("0x20910001", "number") in {(i["text"], i["kind"]) for i in T.named_items("Design ID register 0x000 reads 0x20910001.")}


def test_stated_atoms_are_request_plus_answers_only():
    tr = _trace()
    sources = {a["source"] for a in tr["atoms"]}
    assert sources == {"request", "answer"}
    # the defaulted question is the agent's own default, not something the customer stated
    assert not any("32 bits" in a["text"] for a in tr["atoms"])


def test_not_elicited_is_counted_apart_never_as_lost():
    tr = _trace()
    assert [n["text"] for n in tr["not_elicited"]] == ["Unmapped addresses read 0."]
    assert not any("Unmapped" in a["text"] for a in tr["atoms"])
    c = T.counts(tr)
    assert c["not_elicited"] == 1
    assert c["stated"] == len(tr["atoms"]) == c["carried"] + c["changed"] + c["lost"]


def test_name_verbatim_and_value_kept_by_value():
    a = _atom(_trace(), "The gate length is set by register GATE_LEN")
    byt = {i["text"]: i for i in a["items"]}
    assert byt["GATE_LEN"]["build"] == "verbatim"
    assert byt["156,250,000"]["build"] == "verbatim"          # 156250000 in the RTL: same value
    assert a["stages"]["spec"]["status"] == "carried"
    assert a["stages"]["build"]["status"] == "carried"


def test_name_paraphrased_in_build():
    a = _atom(_trace(), "sfp_tx_disable is driven 1")
    byt = {i["text"]: i for i in a["items"]}
    assert byt["sfp_tx_disable"]["spec"] == "verbatim"
    assert byt["sfp_tx_disable"]["build"] == "paraphrased"
    assert a["stages"]["build"]["status"] == "changed"
    assert a["first_change"] == "build"


def test_exception_lost_at_spec_with_evidence():
    a = _atom(_trace(), "while BUSY is ignored")
    assert a["stages"]["interview"]["status"] == "carried"
    assert a["stages"]["summary"]["status"] == "carried"
    assert a["stages"]["spec"]["status"] == "lost"
    assert a["first_change"] == "spec"
    assert a["final"] == "lost"
    assert {i["text"]: i["build"] for i in a["items"]}["ignored"] == "dropped"
    # every decision cites a line
    assert a["stages"]["summary"]["evidence"]
    assert a["stages"]["interview"]["evidence"]


def test_request_atoms_skip_interview_and_summary():
    a = _atom(_trace(), "STATUS.BUSY is 1")
    assert a["stages"]["interview"]["status"] == "n/a"
    assert a["stages"]["summary"]["status"] == "n/a"


def test_stage_not_reached_is_not_counted(tmp_path):
    import shutil
    run = tmp_path / "run"
    shutil.copytree(FX / "run", run)
    shutil.rmtree(run / "design" / "rtl")
    shutil.rmtree(run / "design" / "tests")
    tr = T.trace_run(run, FX / "request.md", FX / "hidden.md")
    assert tr["reached"]["build"] is False
    a = _atom(tr, "sfp_tx_disable is driven 1")
    assert a["stages"]["build"]["status"] == "not reached"
    assert a["final"] == a["stages"]["spec"]["status"]


def test_counts_json_fields_and_intervals():
    c = T.counts(_trace())
    for k in ("stated", "carried", "changed", "lost", "not_elicited", "items_given", "items_verbatim", "items_paraphrased",
              "items_dropped", "first_change_by_stage"):
        assert k in c
    assert set(c["first_change_by_stage"]) == {"interview", "summary", "spec", "build"}
    lo, hi = T.wilson(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.32
    lo, hi = T.wilson(5, 10)
    assert 0.23 < lo < 0.24 and 0.76 < hi < 0.77


def test_judged_column_is_separate_and_never_in_counts():
    tr = _trace()
    first = tr["atoms"][0]["id"]
    T.merge_judged(tr, {first: {"verdict": "carried", "why": "x"}})
    assert tr["atoms"][0]["judged"]["verdict"] == "carried"
    assert T.counts(tr) == T.counts(_trace())          # the judged column never moves a deterministic count


def test_deterministic():
    assert _trace() == _trace()


def test_dotted_name_is_one_item_and_parts_make_it_paraphrased():
    items = {(i["text"], i["kind"]) for i in T.named_items("STATUS.BUSY is 1 while a measurement runs.")}
    assert items == {("STATUS.BUSY", "name")}
    a = _atom(_trace(), "STATUS.BUSY is 1")
    assert a["items"][0]["spec"] == "paraphrased"


def test_width_given_in_bits_is_kept_when_written_as_a_bit_range():
    """Amendment 2: '32 bits' is the same value as [31:0] or 32'd0; a different width is not."""
    it = {"text": "32 bits", "kind": "number"}
    assert T.item_status(it, [("a.sv", 1, "logic [31:0] data;")])[0] == "verbatim"
    assert T.item_status(it, [("a.sv", 1, "localparam [31:0] X = 32'd5;")])[0] == "verbatim"
    assert T.item_status(it, [("a.sv", 1, "logic [15:0] data;")])[0] == "dropped"
