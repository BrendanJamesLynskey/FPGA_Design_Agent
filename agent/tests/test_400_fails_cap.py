"""Brief 400: the list of failures in the stage 9 hardware-tests instructions is capped; a short list is as it was."""
from __future__ import annotations

import shutil
import uuid

import pytest

from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import prompt_cap
from agent.graph import run as gr

T1 = ROOT / "designs" / "t1_dimmer_counter"


def test_a_short_list_is_joined_as_before_and_writes_nothing(tmp_path):
    assert prompt_cap.fails_text(["a", "b"], tmp_path / "all.txt") == "a; b" and not (tmp_path / "all.txt").exists()


def test_a_long_list_keeps_the_first_failures_whole_and_counts_the_rest(tmp_path):
    problems = [f"check {i}: " + "x" * 90 for i in range(100)]
    text = prompt_cap.fails_text(problems, tmp_path / "all.txt", limit=1000)
    kept = [p for p in problems if p in text]
    assert kept == problems[:len(kept)] and 0 < len(kept) < 100 and f"check {len(kept)}:" not in text
    assert f"{100 - len(kept)} of 100 failures left out" in text and str(tmp_path / "all.txt") in text
    assert all(p in (tmp_path / "all.txt").read_text() for p in problems)


def test_one_failure_over_the_limit_keeps_both_ends(tmp_path):
    text = prompt_cap.fails_text(["HEAD " + "x" * 5000 + " TAIL", "second"], tmp_path / "all.txt", limit=200)
    assert text.startswith("HEAD ") and " TAIL [" in text and "characters cut" in text and len(text) < 600
    assert "1 of 2 failures left out" in text


class Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def stage9(monkeypatch):
    """node_work at stage 9 with the role calls recorded instead of made: returns the instructions the Verifier was sent."""
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    from flow import hw_dry_check
    from hil import lab_bringup
    monkeypatch.setattr(lab_bringup, "apply_to_design", lambda *a: None)
    sent: dict[str, str] = {}
    monkeypatch.setattr(gr, "run_role", lambda rt, role, prompt, *a, **k: sent.update({role: prompt}) or {})

    def go(problems):
        monkeypatch.setattr(hw_dry_check, "check_design", lambda *a: {"ok": False, "problems": problems})
        rt = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter"), lambda *a, **k: None, runner=Runner())
        (rt.design / "spec.yaml").write_text("name: x\n")
        out = gr.node_work({"run_id": rt.run_id, "stage": 9})
        assert "stop" not in out, out
        return rt, sent["tests"]
    yield go
    shutil.rmtree(runs, ignore_errors=True)


def test_a_long_dry_check_list_is_capped_in_the_instructions(stage9):
    problems = [f"hw_checks.py: problem {i} " + "y" * 200 for i in range(1000)]           # 200,000 characters joined
    rt, prompt = stage9(problems)
    assert len(prompt.encode()) < 100_000 and problems[0] in prompt and problems[-1] not in prompt
    full = rt.run_dir / "hwtests_fails_visit1.txt"
    assert str(full) in prompt and problems[-1] in full.read_text()


def test_twin_a_short_dry_check_list_is_sent_whole(stage9):
    rt, prompt = stage9(["hw_checks.py: one problem", "hw_checks.py: another"])
    assert "hw_checks.py: one problem; hw_checks.py: another" in prompt and "left out" not in prompt
    assert not list(rt.run_dir.glob("hwtests_fails_*"))
