"""Brief 342: the standing gate-replay corpus. Written before the code (committed failing first).

Part 1 (always runs, CI included): a small synthetic run folder with a real LangGraph checkpoint file, to prove the tool's contract: it reproduces the recorded verdicts,
explains a recorded difference, flags a planted gate change that is not in ``--expect``, flags a predicted change that does not happen, and detects a changed folder.
Part 2 (local, skipped without the kept run folders): the real corpus at HEAD, and the catch of brief 340's defer bug by the pre-340 gate code.
"""
import json
import sqlite3
import subprocess
from pathlib import Path

import pytest
import yaml

pytest.importorskip("langgraph")
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer  # noqa: E402

from flow import gate_replay as GR  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SER = JsonPlusSerializer()


def _state(stage, visit, fails, gates, ev):
    return {"channel_values": {"fail_stage": stage, "visits": {str(stage): visit}, "fails": fails, "fail_gates": gates, "evidence": ev}}


def make_run(tmp: Path, name="synth") -> dict:
    """A run folder with two stage-0 gate evaluations: visit 1 fails (no signed spec), visit 2 passes."""
    run = tmp / "runs" / name
    (run / "d1").mkdir(parents=True)
    (run / "d1" / "spec.yaml").write_text("name: d1\n")
    (run / "config.json").write_text(json.dumps({"services": "('req', 'design', 'verif')"}))
    (run / "trace.jsonl").write_text("\n".join(json.dumps({"event": "stage_end", "stage": "clarify", "n": 0, "visit": v, "passed": v == 2}) for v in (1, 2)) + "\n")
    con = sqlite3.connect(run / "checkpoints.sqlite")
    con.execute("create table checkpoints (checkpoint_id text, type text, checkpoint blob)")
    for cid, st in (("1", _state(0, 1, ["spec.yaml missing, has open questions, or not signed off"], ["spec_signed"], {"spec": {}})),
                    ("2", _state(0, 2, [], [], {"spec": {"name": "d1"}, "signed_off": True}))):
        t, b = SER.dumps_typed(st)
        con.execute("insert into checkpoints values (?,?,?)", (cid, t, b))
    con.commit()
    con.close()
    return {"id": name, "path": str(run), "design": "d1", "evidence": GR.evidence_hashes(run, "d1"), "replayable": True}


def make_corpus(tmp: Path, extra=None) -> Path:
    c = tmp / "corpus.yaml"
    c.write_text(yaml.safe_dump({"baseline_commit": "test", "runs": [make_run(tmp), *(extra or [])]}))
    return c


def run_cli(tmp, *args):
    return GR.main(["--corpus", str(tmp / "corpus.yaml"), "--baseline", str(tmp / "baseline.json"), "--quiet", *args])


def test_reproduces_the_recorded_verdicts(tmp_path):
    make_corpus(tmp_path)
    out = tmp_path / "out.json"
    assert run_cli(tmp_path, "--write-baseline", "--json", str(out)) == 0
    res = json.loads(out.read_text())
    assert res["vs_recorded"] == []
    ev = res["events"]
    assert ev["synth/0.1"]["verdict"] == "failed" and ev["synth/0.1"]["first_failing_gate"] == "spec_signed"
    assert ev["synth/0.2"]["verdict"] == "passed"
    assert run_cli(tmp_path) == 0                                         # nothing changed against the baseline just written


def test_a_recorded_difference_is_listed_and_explained_by_the_corpus(tmp_path):
    con = make_corpus(tmp_path)
    c = yaml.safe_load(con.read_text())
    run = Path(c["runs"][0]["path"])
    sqlite3.connect(run / "checkpoints.sqlite").execute("delete from checkpoints where checkpoint_id='2'").connection.commit()
    t, b = SER.dumps_typed(_state(0, 2, ["spec.yaml missing"], ["spec_signed"], {"spec": {"name": "d1"}, "signed_off": True}))   # recorded: failed; evidence says pass
    cx = sqlite3.connect(run / "checkpoints.sqlite")
    cx.execute("insert into checkpoints values ('2',?,?)", (t, b))
    cx.commit()
    cx.close()
    c["runs"][0]["evidence"] = GR.evidence_hashes(run, "d1")
    con.write_text(yaml.safe_dump(c))
    out = tmp_path / "o.json"
    run_cli(tmp_path, "--write-baseline", "--json", str(out))
    rows = json.loads(out.read_text())["vs_recorded"]
    assert [r["key"] for r in rows] == ["synth/0.2"] and rows[0]["explained"] is None
    c["runs"][0]["explained"] = [{"key": "synth/0.2", "fields": ["verdict", "first_failing_gate"], "reason": "recorded before the fix"}]
    con.write_text(yaml.safe_dump(c))
    run_cli(tmp_path, "--json", str(out))
    assert json.loads(out.read_text())["vs_recorded"][0]["explained"] == "recorded before the fix"


def test_a_planted_gate_change_not_in_expect_exits_nonzero(tmp_path, monkeypatch):
    make_corpus(tmp_path)
    assert run_cli(tmp_path, "--write-baseline") == 0
    from agent.graph import stages as S
    real = S.exit_check
    monkeypatch.setattr(S, "exit_check", lambda st, ev: (True, []) if st.n == 0 else real(st, ev))   # a gate change that flips the stage-0 failure to a pass
    assert run_cli(tmp_path) == 1                                         # no --expect: any change fails
    (tmp_path / "expect_other.yaml").write_text(yaml.safe_dump({"expect": [{"key": "synth/0.2", "reason": "wrong key"}]}))
    assert run_cli(tmp_path, "--expect", str(tmp_path / "expect_other.yaml")) == 1
    (tmp_path / "expect_ok.yaml").write_text(yaml.safe_dump({"expect": [{"key": "synth/0.1", "fields": ["verdict", "first_failing_gate", "n_fails", "route"], "reason": "planted"}]}))
    assert run_cli(tmp_path, "--expect", str(tmp_path / "expect_ok.yaml")) == 0
    (tmp_path / "expect_narrow.yaml").write_text(yaml.safe_dump({"expect": [{"key": "synth/0.1", "fields": ["verdict"], "reason": "too narrow"}]}))
    assert run_cli(tmp_path, "--expect", str(tmp_path / "expect_narrow.yaml")) == 1   # a field changed that the prediction did not name


def test_a_predicted_change_that_does_not_happen_exits_nonzero(tmp_path):
    make_corpus(tmp_path)
    run_cli(tmp_path, "--write-baseline")
    (tmp_path / "e.yaml").write_text(yaml.safe_dump({"expect": [{"key": "synth/0.1", "reason": "I predict a flip"}]}))
    assert run_cli(tmp_path, "--expect", str(tmp_path / "e.yaml")) == 3


def test_a_changed_run_folder_is_detected_and_not_replayed(tmp_path):
    make_corpus(tmp_path)
    run_cli(tmp_path, "--write-baseline")
    run = tmp_path / "runs" / "synth"
    (run / "d1" / "spec.yaml").write_text("name: changed\n")
    out = tmp_path / "o.json"
    assert run_cli(tmp_path, "--json", str(out)) == 2
    assert json.loads(out.read_text())["events"] == {}
    assert run_cli(tmp_path, "--no-verify") == 0                          # explicitly allowed


def test_not_replayable_runs_are_listed_with_the_reason(tmp_path):
    make_corpus(tmp_path, [{"id": "old", "path": "/nonexistent", "design": "x", "replayable": False, "reason": "no checkpoints kept"}])
    out = tmp_path / "o.json"
    run_cli(tmp_path, "--write-baseline", "--json", str(out))
    assert json.loads(out.read_text())["not_replayable"] == {"old": "no checkpoints kept"}


def test_the_run_folder_is_never_written(tmp_path):
    make_corpus(tmp_path)
    before = GR.tree_digest(tmp_path / "runs" / "synth")
    run_cli(tmp_path, "--write-baseline")
    assert GR.tree_digest(tmp_path / "runs" / "synth") == before


# ------------------------------------------------------------------------------------------------ part 2: the real corpus (local only)
CORPUS = REPO / "results" / "gate_replay" / "corpus.yaml"
PRE_340 = "8c1128f6b"                                                      # main before brief 340's gate change


def _real_corpus():
    if not CORPUS.is_file():
        pytest.skip("no corpus manifest")
    c = yaml.safe_load(CORPUS.read_text())
    if not all(Path(r["path"]).expanduser().is_dir() for r in c["runs"] if r.get("replayable", True)):
        pytest.skip("the kept run folders are not on this machine (CI): the corpus is a local pre-merge step")
    return c


def test_real_corpus_reproduces_each_recorded_verdict_or_explains_it(tmp_path):
    _real_corpus()
    out = tmp_path / "o.json"
    assert GR.main(["--quiet", "--json", str(out)]) == 0                  # evidence unchanged, nothing changed against the baseline
    res = json.loads(out.read_text())
    assert res["events"]
    assert [r["key"] for r in res["vs_recorded"] if not r["explained"]] == []


def test_the_pre_340_gate_code_is_caught_on_338s_stage_2(tmp_path):
    _real_corpus()
    if subprocess.run(["git", "cat-file", "-e", PRE_340 + "^{commit}"], cwd=REPO).returncode:
        pytest.skip("the pre-340 commit is not in this clone")
    old = tmp_path / "pre340"
    old.mkdir()
    subprocess.run(f"git archive {PRE_340} flow agent knowledge | tar -x -C {old}", shell=True, check=True, cwd=REPO)
    out = tmp_path / "o.json"
    rc = GR.main(["--quiet", "--runs", "338_p6_glitchfree_mux_r7", "--json", str(out), "--code-root", str(old)])
    assert rc == 1                                                         # the old code's stage-2 customer gate differs from the baseline
    res = json.loads(out.read_text())
    lines = " ".join(l for c in res["vs_baseline"] for l in c.get("customer_lines", []))
    for rid in ("REQ-01", "REQ-03", "REQ-32"):
        assert rid in lines
    assert any(c["key"] == "338_p6_glitchfree_mux_r7/2.6" and "customer_ok" in c["fields"] for c in res["vs_baseline"])


def test_the_example_expect_file_is_exactly_what_brief_340_changes(tmp_path):
    _real_corpus()
    if subprocess.run(["git", "cat-file", "-e", PRE_340 + "^{commit}"], cwd=REPO).returncode:
        pytest.skip("the pre-340 commit is not in this clone")
    old = tmp_path / "pre340"
    old.mkdir()
    subprocess.run(f"git archive {PRE_340} flow agent knowledge | tar -x -C {old}", shell=True, check=True, cwd=REPO)
    assert GR.main(["--quiet", "--code-root", str(old), "--expect", str(REPO / "results" / "gate_replay" / "expect_example.yaml")]) == 0
