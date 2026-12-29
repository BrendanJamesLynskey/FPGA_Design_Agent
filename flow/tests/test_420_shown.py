"""Brief 420, amendment 1: a gate that passes shows only what it looks at. A requirement that rests on another gate reads "not shown" in the report and is a known gap;
where the names in a statement were found in the elaborated design, that is its evidence. The trace, and so every gate, is as before."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest
import yaml

from agent.graph import document as D
from agent.graph import omission
from flow import handover
from flow import requirements_report as RR

TIMING, RES = "post_route:setup", "post_synth:post_synth_resources_in_range"
RTL = """module blink_top #(parameter int CLKS_PER_BIT = 868, parameter int TICK_CYCLES = 10) (input logic CLK100MHZ, output logic [1:0] LED);
  localparam int LAST_TICK = TICK_CYCLES - 1;
  logic [1:0] n;
  always_ff @(posedge CLK100MHZ) n <= n + 2'(LAST_TICK != 0);
  assign LED = n;
endmodule
"""
PORT_NAMES = "The top module is named blink_top with ports named as in the board master XDC."
PARAMS = "The top module has parameters CLKS_PER_BIT and TICK_CYCLES."


def req(rid: str, *methods: tuple) -> dict:
    ms = [{"method": m, "status": r, "verifications": [{"artefact": a, "via": "testplan proof", "result": r, "detail": ""}]} for m, a, r in methods]
    st = "fail" if any(m["status"] == "fail" for m in ms) else "pending" if any(m["status"] == "pending" for m in ms) else "pass"
    return {"id": rid, "text": "", "methods": ms, "status": st}


def report(d, text: str, *methods: tuple, **extra) -> tuple[dict, str]:
    """The one row of a design with this statement and this proof, and the page."""
    t = {"requirements": [{**req("REQ-01", *methods), "text": text}], "artefacts": [], "evidence_sources": {"gates": "build/base/gates.json"}, "pass": True}
    spec = {"top": "blink_top", "requirements": [{"id": "REQ-01", "text": text, "proof": ["analysis"], **extra}]}
    (d / "spec.yaml").write_text(yaml.safe_dump(spec))
    (d / "spec.md").write_text("")
    rep = RR.build_report(d, t, spec, "")
    return rep["requirements"][0], RR.to_markdown(rep)


@pytest.fixture
def built(tmp_path):
    """A design whose names the stage-2 check has read in the elaborated design."""
    if not shutil.which("iverilog"):
        pytest.skip("iverilog")
    d, root = tmp_path / "blink", tmp_path / "root"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "blink_top.sv").write_text(RTL)
    (d / "spec.yaml").write_text(yaml.safe_dump({"top": "blink_top", "requirements": [{"id": "REQ-01", "text": PORT_NAMES, "creates": [{"port": "LED"}]}]}))
    (root / "boards" / "b").mkdir(parents=True)
    (root / "boards" / "b" / "b.xdc").write_text("get_ports { CLK100MHZ }\nget_ports { LED[0] }\n")

    def run(argv):
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr
    got = omission.design_check(d, root, "b", "blink_top", run)
    assert {k: got[k] for k in ("problems", "not_checked", "checked")} == {"problems": [], "not_checked": "", "checked": 1}          # what the gate reads is as before
    return d


@pytest.mark.parametrize("gate, text", [(TIMING, PORT_NAMES), (RES, PARAMS), (TIMING, "The 25 MHz clock input is on pin C3."), (RES, "BUILD_STAMP defaults to 0."),
                                        (TIMING, "The I2C setup time is 4.7 us."), (TIMING, "The writer logic runs on the 25 MHz C3 clock."), (RES, "The design uses at most 500 LUTs.")])
def test_a_gate_that_does_not_look_at_the_statement_does_not_show_it(tmp_path, gate, text) -> None:
    row, page = report(tmp_path, text, ("analysis", gate, "pass"))
    assert row["result"] == "not shown" and "analysis: pass" not in page and "0 of 1 requirements shown by a test" in page and "1 with no check that looks at them" in page
    assert f"[{gate}](" in page and "gates.json) pass, but it looks at" in page and "does not show this statement by itself" in page, page


@pytest.mark.parametrize("gate, text", [(TIMING, "Timing closes with WNS at or above 0 ns on clk."), (TIMING, "The datapath clock runs at 156.25 MHz."),
                                        (RES, "The design fits the planned LUT and DSP budget."), ("post_synth:post_synth_cdc_structure_clean", "The count crosses to clk_ref through a handshake."),
                                        ("post_synth:post_synth_resets_clean", "The release of the reset is synchronised to the clock."), ("stage:some_other_gate", "Anything at all.")])
def test_a_gate_that_looks_at_the_statement_passes_it(tmp_path, gate, text) -> None:
    row, page = report(tmp_path, text, ("analysis", gate, "pass"))
    assert row["result"] == "pass" and "analysis: pass" in page and "not shown" not in page


def test_another_proof_still_shows_it_and_pending_and_failed_stay(tmp_path) -> None:
    row, page = report(tmp_path, PARAMS, ("simulation", "test_a", "pass"), ("analysis", TIMING, "pass"))
    assert row["result"] == "pass" and row["word"] == "test passed, not shown to fail" and "simulation: test passed, not shown to fail" in page and "analysis: not shown" in page
    assert report(tmp_path, PARAMS, ("hardware", "uart_tests", "pending"), ("analysis", TIMING, "pass"))[0]["result"] == "pending"
    assert report(tmp_path, PARAMS, ("analysis", TIMING, "fail"))[0]["result"] == "fail"


@pytest.mark.parametrize("text", [PORT_NAMES, PARAMS, "CLKS_PER_BIT is a top-level parameter.", "The top module is named blink_top.", "The top-level ports carry the names of the board master XDC."])
def test_names_found_in_the_elaborated_design_are_the_evidence(built, text) -> None:
    row, page = report(built, text, ("analysis", TIMING, "pass"))
    assert row["result"] == "pass" and "names in the elaborated design" in page and "names.json" in page, page


@pytest.mark.parametrize("text", ["The top module is named blink_core.", "The top module has parameters CLKS_PER_BIT and FLOOR_CYCLES.", "TICK_CYCLES is 10.",
                                  "LAST_TICK is a top-level parameter.", "The top module is blink_top in rtl/blink_top.sv.", "The ports are CLK100MHZ and LED[7:0].",
                                  "The top module has the port CLKS_PER_BIT."])
def test_names_do_not_show_what_they_do_not_say(built, text) -> None:
    assert report(built, text, ("analysis", TIMING, "pass"))[0]["result"] == "not shown"


def test_a_name_read_in_other_rtl_is_no_evidence(built) -> None:
    f = built / "rtl" / "blink_top.sv"
    f.write_text(f.read_text() + "// changed\n")
    assert report(built, PARAMS, ("analysis", TIMING, "pass"))[0]["result"] == "not shown"


def test_the_handover_lists_it_among_the_known_gaps(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(handover, "ROOT", tmp_path)
    d = tmp_path / "blink"
    (d / "build" / "requirements").mkdir(parents=True)
    (tmp_path / "rd").mkdir()

    def gaps() -> dict:
        return {g["about"]: g["text"] for g in D.draft(d, tmp_path / "rd", run_id="20261227-0", board="nexys_a7_100t", gates_last={}, stop="done")[0]["gaps"]}
    for text, listed in ((PARAMS, True), ("Timing closes with WNS at or above 0 ns.", False)):
        spec = {"requirements": [{"id": "REQ-01", "text": text}]}
        t = {"requirements": [{**req("REQ-01", ("analysis", TIMING, "pass")), "text": text}], "artefacts": [], "pass": True}
        (d / "build" / "requirements" / "report.json").write_text(json.dumps(RR.build_report(d, t, spec, "")))
        got = gaps()
        assert ("requirements_not_shown" in got) == listed
        assert not listed or "REQ-01" in got["requirements_not_shown"]


# ---- where a requirement came from ---------------------------------------------------------------------------------------------------------------

def test_the_origin_is_the_statement_the_requirement_is_linked_to(tmp_path) -> None:
    (tmp_path / "build" / "trace").mkdir(parents=True)
    (tmp_path / "build" / "trace" / "customer_ledger.json").write_text(json.dumps({"entries": [
        {"id": "CUST-01", "text": "A press steps the count once.", "source": "request", "kind": "requirement"},
        {"id": "CUST-02", "text": "A coincident press and automatic step move it one step only.", "source": "answer q7", "kind": "requirement"}]}))
    text, request = "A press and an automatic step at the same time move the count one step.", "x\nA press steps the count once.\n"

    def origin(**kw) -> dict:
        spec = {"requirements": [{"id": "REQ-01", "text": text, **kw}], **({"resolved_questions": kw.pop("rq")} if "rq" in kw else {})}
        return RR.build_report(tmp_path, {"requirements": [{**req("REQ-01"), "text": text}]}, spec, request)["requirements"][0]["origin"]
    a = origin(**{"from": ["CUST-02"]})
    assert a["kind"] == "answered" and a["detail"].startswith("the answer to question q7 (CUST-02): ") and "one step only" in a["detail"]
    b = origin(**{"from": ["CUST-01"]})
    assert b["kind"] == "spec" and b["detail"] == 'your request, line 2 (CUST-01): "A press steps the count once."'
    assert "CUST-01" in origin(**{"from": ["CUST-01", "CUST-02"]})["detail"] and "q7" in origin(**{"from": ["CUST-01", "CUST-02"]})["detail"]
    by_words = RR.origin_of({"text": text}, {}, request)
    assert origin() == by_words == origin(**{"from": ["CUST-99"]})                       # no link, or one that is not on record: as before
    # brief 485: the link comes before a default that is only alike in words; with no link the default is still found, and a figure that only the default holds keeps the mark
    q = [{"question": "A press and an automatic step at the same time: how does the count move?", "answer": "one step", "status": "defaulted", "by": "default", "risk": "high"}]
    linked = origin(**{"from": ["CUST-01"], "rq": q})
    assert linked["kind"] == "spec" and not linked["unconfirmed"] and "nobody" not in linked["detail"]
    assert origin(rq=q)["kind"] == "default" and origin(rq=q)["unconfirmed"]
    text = "A press and an automatic step at the same time move the count one step within 7 clocks."
    q[0]["answer"] = "one step, within 7 clocks"
    seven = origin(**{"from": ["CUST-01"], "rq": q})
    assert seven["kind"] == "spec" and seven["unconfirmed"] and "7 is not in the customer's words" in seven["detail"]
