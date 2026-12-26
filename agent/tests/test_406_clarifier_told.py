"""Brief 406: what fails the stage-0 gate reaches the Clarifier. In the first live run of the frozen version the omission check failed four visits
and its lines never entered the Clarifier's message; these tests read the message the role is given, not the check's return."""
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core.runner import RunResult
from agent.graph import omission
from agent.graph import run as gr

ROOT = Path(__file__).resolve().parents[2]


class Clean:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    made = gr.new_runtime(gr.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="lap", interview="off"), lambda *a, **k: None, runner=Clean())
    monkeypatch.setattr(gr, "_rt", lambda state: made)
    yield made
    shutil.rmtree(runs, ignore_errors=True)


def _spec(rt, count: int, compound: bool = False) -> list[str]:
    """A valid specification in which only the first of ``count`` requirements says what it creates."""
    full = yaml.safe_load((ROOT / "designs" / "t1_dimmer_counter" / "spec.yaml").read_text())
    full.pop("open_questions", None)
    ids = [f"REQ-{i:02d}" for i in range(1, count + 1)]
    full["requirements"] = [{"id": i, "text": f"The lamp shows step {n}.", "proof": ["simulation"]} for n, i in enumerate(ids)]
    full["requirements"][0]["creates"] = [{"port": full["ports"][0]["name"]}]
    if compound:
        full["requirements"][1]["text"] = "The lamp is lit and the buzzer is silent."
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(full))
    return ids[1:]


def _next_message(rt, monkeypatch) -> tuple[dict, str]:
    """The gate's result, and the message the Clarifier gets on the visit after it."""
    state = {"stage": 0, "visits": {"0": 1}, "design": str(rt.design)}
    out = gr._node_gate(state)
    seen: list[str] = []
    monkeypatch.setattr(gr, "run_role", lambda rt_, role, message, *a, **k: seen.append(message) if role == "clarify" else None)
    monkeypatch.setattr(gr, "tell_clarifier_pin_widths", lambda *a, **k: None)
    gr.node_work({**state, **out})
    assert len(seen) == 1
    return out, seen[0]


@pytest.mark.parametrize("count, compound", [(3, False), (45, False), (45, True)])
def test_the_clarifier_is_told_every_requirement_that_failed_the_gate(rt, monkeypatch, count, compound) -> None:
    owed = _spec(rt, count, compound)
    out, message = _next_message(rt, monkeypatch)
    assert out["fail_gates"] == ["spec_signed"]
    told = message.split("Gate message:")[1]
    assert "creates" in told and all(i in told for i in owed), told
    assert not compound or "REQ-02 is compound" in told


def test_a_register_the_map_lacks_is_told_whole() -> None:
    lines = ["omission: CUST-02 names the register STATUS at offset 0x04; spec.yaml registers.map has no such register",
             "omission: requirement REQ-7 does not say what it creates (creates: [{port|register|signal: NAME}])"]
    told = omission.told(lines)
    assert lines[0] in told and "REQ-7" in told and omission.told([]) == ""


def test_the_compact_line_reads_what_the_check_writes(tmp_path) -> None:
    spec = {"requirements": [{"id": "REQ-1", "creates": [{"port": "led"}]}, {"id": "REQ-2"}]}
    lines = omission.spec_errors(tmp_path, spec)
    assert len(lines) == 1 and omission.told(lines).startswith("omission: 1 requirement(s)") and "REQ-2" in omission.told(lines)
