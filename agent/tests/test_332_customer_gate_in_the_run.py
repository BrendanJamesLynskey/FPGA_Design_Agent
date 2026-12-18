"""Brief 332: the customer requirements gate as the run wires it: the ledger written at run start, extended with answers, the gate's record, and its
effect on the stage-2 exit. (The module name holds 332, so the conftest's context-everything switch is off here.)"""
import json
from pathlib import Path
from types import SimpleNamespace

from agent.graph import run as gr
from agent.graph.stages import MACHINE, exit_check
from flow import customer_ledger as CL

T1 = Path(__file__).resolve().parents[2] / "designs" / "t1_dimmer_counter"


def test_new_runtime_writes_the_ledger_from_the_request(tmp_path, monkeypatch):
    monkeypatch.setattr(gr, "RUNS", tmp_path / "runs")
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off")
    rt = gr.new_runtime(cfg, None, run_id="b332")
    led = CL.load_ledger(rt.design)
    assert led and led["entries"] and led["entries"][0]["id"] == "CUST-01"
    assert all(e["source"] == "request" for e in led["entries"])
    assert any(e["kind"] == "requirement" for e in led["entries"])


def test_the_run_record_and_the_stage_2_exit(tmp_path):
    CL.write_ledger(tmp_path, "- Register ID at 0x000 reads 0x20910001.\n- There is no UART on this board.\n", None)
    (tmp_path / "spec.yaml").write_text("requirements:\n- {id: REQ-01, text: ID reads, proof: [simulation]}\n")
    (tmp_path / "build" / "trace").mkdir(parents=True, exist_ok=True)
    (tmp_path / "build" / "trace" / "trace.json").write_text(json.dumps({"defer": [], "requirements": [
        {"id": "REQ-01", "methods": [{"method": "simulation", "status": "pass"}]}]}))
    rt = SimpleNamespace(design=tmp_path, cfg=SimpleNamespace(services=("req", "design", "verif")))
    g = gr._customer_gate(rt)
    assert not g["ok"] and "CUST-01" in g["problems"][0]
    assert json.loads((tmp_path / "build" / "trace" / "customer_gate.json").read_text())["problems"] == g["problems"]
    st2 = [s for s in MACHINE if s.n == 2][0]
    import dataclasses
    ok, fails = exit_check(dataclasses.replace(st2, gates=("customer_reqs",)), {"customer_reqs": g})
    assert not ok and "CUST-01" in fails[0]
    # the Clarifier links it: the gate passes
    (tmp_path / "spec.yaml").write_text("requirements:\n- {id: REQ-01, text: ID reads, proof: [simulation], from: [CUST-01]}\n")
    assert gr._customer_gate(rt)["ok"]


def test_with_given_tests_or_no_design_service_the_gate_does_not_apply(tmp_path):
    CL.write_ledger(tmp_path, "- Register ID at 0x000 reads 0x20910001.\n", None)
    (tmp_path / "spec.yaml").write_text("requirements: []\n")
    rt = SimpleNamespace(design=tmp_path, cfg=SimpleNamespace(services=("req", "design")))     # the tests are given
    assert gr._customer_gate(rt)["applies"] is False


def test_answers_join_the_ledger_after_the_request(tmp_path):
    CL.write_ledger(tmp_path, "- Register ID at 0x000 reads 0x20910001.\n", None)
    rt = SimpleNamespace(design=tmp_path)
    gr._customer_ledger_refresh(rt, {"questions": [{"id": "q1", "status": "answered", "by": "oracle", "answer": "SCRATCH reads back what was written."}]})
    ids = [(e["id"], e["source"]) for e in CL.load_ledger(tmp_path)["entries"]]
    assert ids == [("CUST-01", "request"), ("CUST-02", "answer q1")]
