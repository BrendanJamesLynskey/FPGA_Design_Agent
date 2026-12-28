"""Brief 455: ``--sim-only`` (stage 2 without Vivado, all services on) and ``--max-tokens``. No model, no simulator, no Vivado."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("langgraph")

from agent import __main__ as cli  # noqa: E402
from agent.graph.llm import BudgetExceeded, Meter  # noqa: E402
from agent.graph.stages import MACHINE  # noqa: E402
from flow import gate_replay  # noqa: E402

ALL = ("req", "design", "verif")


@pytest.mark.parametrize("stop", [[], ["--stop-after", "3"]])
def test_sim_only_is_refused_when_the_run_would_go_on_to_a_build(tmp_path, capsys, monkeypatch, stop):
    monkeypatch.setattr("agent.access.require_or_exit", lambda *a, **k: None)
    spec = tmp_path / "x" / "spec.md"
    spec.parent.mkdir()
    spec.write_text("a request\n")
    with pytest.raises(SystemExit):
        cli.main(["run", str(spec), "--name", "x", "--sim-only", *stop])
    assert "--sim-only ends at stage 2" in capsys.readouterr().err


def test_a_token_limit_stops_the_next_call_and_is_absent_by_default():
    m = Meter({"turns": 300})
    m.add_turns(3, 9_000_000)
    m.check()                                                        # no limit was set
    m.run_limits["tokens"] = 8_000_000
    with pytest.raises(BudgetExceeded, match="^run tokens limit 8000000 reached"):
        m.check()


def test_the_replay_leaves_out_the_same_two_gates_and_no_other(tmp_path):
    st = MACHINE[2]
    assert gate_replay._checked_stage(st, 2, {}, ALL) == st
    left = gate_replay._checked_stage(st, 2, {}, ALL, no_vivado=True).gates
    assert set(st.gates) - set(left) == {"stage_rtl", "report_gates"}
    (tmp_path / "config.json").write_text(json.dumps({"sim_only": "True"}))
    assert gate_replay._asked_sim_only(tmp_path)
    (tmp_path / "config.json").write_text(json.dumps({"sim_only": "False"}))
    assert not gate_replay._asked_sim_only(tmp_path) and not gate_replay._asked_sim_only(tmp_path / "none")
