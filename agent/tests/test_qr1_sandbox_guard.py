"""QR1, widened by brief 374: any run is refused when the sandbox image is missing (tools on model-written files would run on the host);
only the explicit opt-out gives the host, and the run's record says so."""
import json
from pathlib import Path

import pytest

from agent.core import runner as rn
from agent.core.runner import LocalRunner
from agent.graph import run as gr
from agent.graph.run import ArmBlocked

ROOT = Path(__file__).resolve().parents[2]
T1 = ROOT / "designs" / "t1_dimmer_counter"


def _cfg(tmp_path, hidden):
    h = tmp_path / "full.yaml"
    h.write_text((T1 / "spec.yaml").read_text())
    return gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", hidden_spec=h if hidden else None)


@pytest.fixture
def no_image(monkeypatch, tmp_path):
    monkeypatch.setattr(gr, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(rn, "container_available", lambda *a, **k: False)
    monkeypatch.setattr(gr, "container_available", lambda *a, **k: False)
    monkeypatch.delenv("FDA_ALLOW_HOST_SANDBOX", raising=False)


@pytest.mark.parametrize("hidden", [True, False])
def test_a_run_is_refused_without_the_image(no_image, tmp_path, hidden):
    with pytest.raises(ArmBlocked, match="fda-sim:2"):
        gr.new_runtime(_cfg(tmp_path, hidden), lambda *a, **k: None, run_id="g1")


def test_the_opt_out_uses_the_host_and_the_record_says_so(no_image, tmp_path, monkeypatch):
    monkeypatch.setenv("FDA_ALLOW_HOST_SANDBOX", "1")
    rt = gr.new_runtime(_cfg(tmp_path, True), lambda *a, **k: None, run_id="g2")
    assert isinstance(rt.session.runner, LocalRunner)
    assert "HOST, chosen by FDA_ALLOW_HOST_SANDBOX=1" in json.loads((rt.run_dir / "config.json").read_text())["isolation"]
