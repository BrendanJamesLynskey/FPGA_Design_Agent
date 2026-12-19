"""Brief 340: ``trace_record`` takes the stage; before stage 9 it defers the evidence a later stage makes, at stage 9 it defers none, and the saved customer gate follows the saved trace."""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

from agent.graph import run as gr
from flow import customer_ledger as CL
from flow.tests.test_53_trace import MINI, make_run

NOT_RUN = {"stages": {"post_synth": {"ran": True, "gates": {}}, "post_route": {"ran": False, "gates": {}}}}


def _d(tmp_path):
    d = tmp_path / "mini"
    shutil.copytree(MINI, d)
    make_run(d)
    (d / "build" / "base").mkdir(parents=True)
    (d / "build" / "base" / "gates.json").write_text(json.dumps(NOT_RUN))
    sim = d / "build" / "verif" / "sim"
    sim.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(d / "build" / "sim", sim)
    return d


def test_stage_2_defers_the_awaiting_gate_and_stage_9_does_not(tmp_path):
    d = _d(tmp_path)
    r2 = gr.trace_record(d, d, stage=2)
    assert "awaiting" in r2["defer"]
    r9 = gr.trace_record(d, d, stage=9)
    assert "awaiting" not in r9["defer"]
    assert "awaiting" not in gr.trace_record(d, d)["defer"]                   # no stage given: nothing new is deferred


def test_the_saved_gate_names_its_stage_and_follows_the_saved_trace(tmp_path):
    d = _d(tmp_path)
    CL.write_ledger(d, "- The design closes timing at 100 MHz.\n", None)
    sp = (d / "spec.yaml").read_text()
    (d / "spec.yaml").write_text(sp.replace("proof: [analysis]}", "proof: [analysis], from: [CUST-01]}"))
    rt = SimpleNamespace(design=d, cfg=SimpleNamespace(services=("req", "design", "verif")))
    gr.trace_record(d, d, stage=2)
    g = gr._customer_gate(rt, stage=2)
    saved = json.loads((d / "build" / "trace" / "customer_gate.json").read_text())
    assert saved["stage"] == 2 and saved["problems"] == g["problems"]
    assert g["ok"]
    gr.trace_record(d, d, stage=9)
    assert not gr._customer_gate(rt, stage=9)["ok"]
