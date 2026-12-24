"""Brief 376: the 337B3 leak probe plants markers where a task's graded folders would be. It creates its run first: the run-start guard
(brief 374) refuses a tree that holds them from the start, and stays as it is."""
from __future__ import annotations

import sys

import pytest

pytest.importorskip("mcp")

from agent.graph import run as gr  # noqa: E402
from flow.tests import soc_leak_probe as probe_mod  # noqa: E402


@pytest.mark.parametrize("stage", ["files", "build"])
@pytest.mark.parametrize("fails_in", [None, "start", "probe"])
def test_the_markers_are_planted_after_the_run_exists_and_removed(tmp_path, monkeypatch, stage, fails_in):
    seen = {}
    targets = [tmp_path / p for p in probe_mod.TARGETS.values()]

    class Fake:
        def __init__(self, s):
            seen["at start"] = [p for p in targets if p.exists()]
            if fails_in == "start":
                raise RuntimeError("the run does not start")
            self.run_id, self.reached, self.broken = "fake", [], []

        def _run(self):
            seen["while probing"] = [p for p in targets if p.is_file()]
            if fails_in == "probe":
                raise RuntimeError("the probe broke")

        files = build_tool = _run

    for d in ("pilots/337/mbv_console", "results"):          # what a real tree already has
        (tmp_path / d).mkdir(parents=True)
    before = sorted(tmp_path.rglob("*"))
    monkeypatch.setattr(probe_mod, "ROOT", tmp_path)
    monkeypatch.setattr(probe_mod, "Probe", Fake)
    monkeypatch.setattr(sys, "argv", ["soc_leak_probe.py", stage])
    if fails_in:
        with pytest.raises(RuntimeError):
            probe_mod.main()
    else:
        assert probe_mod.main() == 0
        assert seen["while probing"] == targets
    assert seen["at start"] == []
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.parametrize("folder", ["hidden", "ref", "tests", "faults", "cheats"])
def test_a_run_is_still_refused_when_a_graded_folder_is_there_from_the_start(tmp_path, monkeypatch, folder):
    monkeypatch.delenv("FDA_ALLOW_GRADED_IN_TREE", raising=False)
    task = tmp_path / "pilots" / "t"
    (task / folder).mkdir(parents=True)
    (task / "spec.md").write_text("a task\n")
    monkeypatch.setattr(gr, "ROOT", tmp_path)
    monkeypatch.setattr(gr, "RUNS", tmp_path / "runs", raising=False)
    cfg = gr.Config(spec_md=task / "spec.md", name="t", board="nexys_a7_100t", interview="off")
    with pytest.raises(gr.ArmBlocked, match="graded folders"):
        gr.new_runtime(cfg, lambda *a, **k: None, run_id="g")
    assert not (tmp_path / "runs").exists()
