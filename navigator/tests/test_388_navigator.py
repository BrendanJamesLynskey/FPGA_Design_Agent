"""Brief 388: a request of one's own, the queue for a heavy slot, the bitstream step and the Result page. No model, no Vivado, no network."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest

from navigator import bitstream as BS
from navigator import guards
from navigator import own as OW
from navigator import result as RS
from navigator.tests.test_103s2_navigator import TASK, FakeSpawner, make_rc, env   # noqa: F401  (env is a fixture)

ROOT = Path(__file__).resolve().parents[2]
BODY = "A push button toggles an LED on each press; the button is debounced for 10 ms. Board clock 100 MHz."
OWN = {"kind": "own", "name": "led_toggle", "request": BODY, "board": "nexys_a7_100t", "model": "claude-haiku-5-5", "harness": "claude_code", "max_usd": 2, "confirm": "start"}


@pytest.fixture(autouse=True)
def requests_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FDA_REQUESTS_DIR", str(tmp_path / "private_requests"))
    return tmp_path / "private_requests"


def test_a_typed_request_is_saved_outside_the_repository_where_git_cannot_see_it(requests_dir):
    f = OW.save(ROOT, "led_toggle", BODY)
    assert f == (requests_dir / "led_toggle" / "spec.md").resolve() and f.read_text() == BODY + "\n" and f.stat().st_mode & 0o077 == 0
    assert ROOT.resolve() not in f.parents
    assert not OW.base_dir().resolve().is_relative_to(ROOT.resolve())
    status = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True).stdout
    assert "led_toggle" not in status
    seen = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(f)], capture_output=True).returncode
    assert seen != 0, "check-ignore should not even apply: the file is outside the repository"


def test_the_default_folder_is_outside_the_repository(monkeypatch):
    monkeypatch.delenv("FDA_REQUESTS_DIR", raising=False)
    assert not OW.base_dir().resolve().is_relative_to(ROOT.resolve())


def test_a_folder_inside_the_repository_is_refused(monkeypatch):
    monkeypatch.setenv("FDA_REQUESTS_DIR", str(ROOT / "inputs" / "mine"))
    with pytest.raises(OW.OwnError, match="inside the repository"):
        OW.save(ROOT, "led_toggle", BODY)
    assert not (ROOT / "inputs" / "mine").exists()


@pytest.mark.parametrize("name", ["", "../x", "a/b", "A", "1abc", "x" * 41, None, "-n"])
def test_the_browser_sends_a_name_never_a_path(name):
    with pytest.raises(OW.OwnError):
        OW.save(ROOT, name, BODY)


@pytest.mark.parametrize("body", ["short", "x" * 9000, None])
def test_the_text_has_limits(body):
    with pytest.raises(OW.OwnError):
        OW.save(ROOT, "led_toggle", body)


def test_an_own_request_builds_the_run_command_with_the_interview_on(env, requests_dir):
    rc, _, sp = make_rc(env)
    argv, summary = rc.build({k: v for k, v in OWN.items() if k != "confirm"})
    assert argv[1:4] == ["-m", "agent", "run"] and argv[4] == str((requests_dir / "led_toggle" / "spec.md").resolve())
    for flag, value in (("--name", "led_toggle"), ("--interview", "on"), ("--stop-after", "8"), ("--docs", "off"), ("--verif-profile", "standard"), ("--permissions", "auto")):
        assert argv[argv.index(flag) + 1] == value, flag
    assert "--allow-fable" not in argv and summary["target"] == "led_toggle"


def test_an_own_request_can_ask_for_portable_rtl(env):
    """Brief 476: the Start page's Target choice, on Your request. FPGA is the default and adds nothing to the command."""
    rc, _, sp = make_rc(env)
    own = {k: v for k, v in OWN.items() if k != "confirm"}
    argv, summary = rc.build({**own, "target": "portable"})
    assert argv[argv.index("--target") + 1] == "portable" and summary["rtl_target"] == "portable"
    assert "--target" not in rc.build({**own, "target": "fpga"})[0] and "--target" not in rc.build(own)[0]
    r = rc.start({**OWN, "target": "asic"})
    assert r["started"] is False and "target must be one of" in r["refused"] and sp.calls == []


def test_a_busy_slot_queues_and_starts_later_and_can_be_cancelled(env):
    for n in ("heavy_slot.lock", "heavy_slot2.lock"):
        (env["handoff"] / n).write_text("other: a job, 10:00, expected end 11:30\n")
    rc, _, sp = make_rc(env)
    rc.queue_poll_s = 0.05
    r = rc.start({**TASK, "queue": True})
    assert r["started"] is False and r["queued"] is True and sp.calls == []
    assert [(h["who"], h["until"]) for h in r["holders"]] == [("other: a job, 10:00", "11:30")] * 2
    assert rc.records()[0]["status"] == "queued"
    assert rc.start({**TASK, "queue": True})["started"] is False                                        # one at a time, the queued one counts
    (env["handoff"] / "heavy_slot.lock").unlink()
    for _ in range(200):
        if sp.calls:
            break
        time.sleep(0.05)
    assert sp.calls and r["id"] not in rc.queued
    assert (env["handoff"] / "heavy_slot2.lock").read_text().startswith("other:")

    for p in sp.procs:
        p.finish()
    for t in rc.threads:
        t.join(5)
    (env["handoff"] / "heavy_slot.lock").write_text("other: again\n")
    r2 = rc.start({**TASK, "queue": True})
    assert r2["queued"] is True and rc.stop(r2["id"])["stopped"] is True
    (env["handoff"] / "heavy_slot.lock").unlink()
    time.sleep(0.3)
    assert len(sp.calls) == 1


def test_without_queue_a_busy_slot_still_refuses(env):
    for n in ("heavy_slot.lock", "heavy_slot2.lock"):
        (env["handoff"] / n).write_text("other: job\n")
    rc, _, sp = make_rc(env)
    r = rc.start(dict(TASK))
    assert r["started"] is False and "heavy slot" in r["refused"] and not rc.queued


def _finished(runs: Path, rid="20261224-000000-abcd", stop="done", drc=True, pending=False) -> Path:
    rd = runs / rid
    d = rd / "led_toggle"
    (d / "build" / "base").mkdir(parents=True)
    (d / "build" / "verif").mkdir()
    (d / "build.yaml").write_text("top: t\n")
    (d / "spec.md").write_text(BODY)
    (rd / "config.json").write_text(json.dumps({"name": "led_toggle", "board": "nexys_a7_100t", "run_limits": {"usd": 2.0}}))
    gl = {"clarify": True, "rtl-design-creation": True, "drc-closure": drc}
    (rd / "summary.json").write_text(json.dumps({"stop": stop, "gates_last": gl, "questions": {"questions": [
        {"text": "Active level of the button?", "answer": "high", "status": "defaulted", "by": "default"}]}}))
    (d / "build" / "base" / "gates.json").write_text(json.dumps({"gates": {"post_synth_drc_clean": True}, "timing": {"wns_ns": 1.2, "whs_ns": 0.1, "timing_met": True},
                                                                "check_timing": {"no_input_delay": 2}, "stages": {
        "post_synth": {"ran": True, "timing": {"wns_ns": -0.4, "whs_ns": 0.1, "timing_met": False}, "check_timing": {"no_input_delay": 0}},
        "post_place": {"ran": True, "timing": {"wns_ns": 0.9, "whs_ns": 0.1, "timing_met": True}}, "post_route": {"ran": True}}}))
    if pending:
        (rd / "pending.json").write_text(json.dumps({"paused": {"kind": "question"}}))
    return rd


@pytest.mark.parametrize("kw, built", [({}, True), ({"stop": "findings: 1"}, False), ({"drc": False}, False), ({"pending": True}, False)])
def test_the_bitstream_is_built_only_after_a_clean_end_with_drc_passed(env, kw, built):
    rc, _, sp = make_rc(env)
    rd = _finished(env["runs"], **kw)
    rc.recs["n-1"] = {"id": "n-1", "status": "running", "run_id": rd.name, "summary": {}}
    assert (rc._bitstream_design("n-1", 0) == rd / "led_toggle") is built
    assert rc._bitstream_design("n-1", 1) is None


def test_the_bitstream_step_only_runs_the_base_build_and_records_the_digest(tmp_path):
    d = tmp_path / "run" / "x"
    (d / "build" / "base").mkdir(parents=True)
    (d / "build" / "base" / "x_top.bit").write_bytes(b"bits")
    out = BS.record(d, 0, time.time() - 5)
    assert out["ok"] and len(out["sha256"]) == 64 and json.loads((tmp_path / "run" / BS.RECORD).read_text()) == out
    src = Path(BS.__file__).read_text()
    assert '"base"' in src and "program-ila" not in src and '"program"' not in src


def test_the_result_page_shows_the_routed_timing_and_names_an_estimate_as_one(tmp_path):
    rd = _finished(tmp_path)
    viv = RS.view(tmp_path, rd.name)["vivado"]
    assert viv["timing"] == {"at": "after routing", "wns_ns": 1.2, "whs_ns": 0.1, "met": True} and viv["not_timed"] == {"no_input_delay": 2}
    f = rd / "led_toggle" / "build" / "base" / "gates.json"
    g = json.loads(f.read_text())
    g.update(timing=None, check_timing=None)
    g["stages"].update(post_place={"ran": False}, post_route={"ran": False})
    f.write_text(json.dumps(g))
    viv = RS.view(tmp_path, rd.name)["vivado"]
    assert viv["timing"]["at"] == "an estimate after synthesis" and viv["timing"]["met"] is False and viv["not_timed"] == {}


def test_the_result_page_never_claims_what_was_not_checked(tmp_path):
    rd = _finished(tmp_path)
    v = RS.view(tmp_path, rd.name)
    states = {s["stage"]: s["state"] for s in v["stages"]}
    assert states["drc-closure"] == "passed" and states["synthesis"] == "not run" and states["configuration-and-debug"] == "not run"
    assert "No bitstream was written" in v["headline"] and "verified" not in v["headline"].lower() and "Not tried on a board" in v["headline"]
    assert v["assumed"][0]["by_you"] is False and v["vivado"]["timing"]["met"] is True
    assert any("board" in x for x in v["not_checked"])
    (rd / BS.RECORD).write_text(json.dumps({"ok": True, "sha256": "a" * 64, "file": "/x/t.bit"}))
    assert "a bitstream was written" in RS.view(tmp_path, rd.name)["headline"]
    s = json.loads((rd / "summary.json").read_text())
    s.update(stop="stopped: budget", gates_last={"clarify": True, "synthesis": False})
    (rd / "summary.json").write_text(json.dumps(s))
    v = RS.view(tmp_path, rd.name)
    assert v["headline"].startswith("Stopped without finishing") and v["failed_stages"] == ["synthesis"]


def test_holders_reads_only_the_lock_files(tmp_path):
    assert guards.holders(tmp_path) == []
    (tmp_path / "heavy_slot.lock").write_text("361: p6 run, 18:02, expected end +240min, peak 5.5G\n")
    assert guards.holders(tmp_path)[0]["until"] == "+240min"


@pytest.mark.parametrize("extra,level", [({}, "V2"), ({"switches": {"verif_level": "V3"}}, None), ({"switches": {"verif_level": "V1"}}, "V1")])
def test_an_own_request_asks_for_v2_unless_a_level_is_chosen(env, requests_dir, extra, level):
    rc, _, sp = make_rc(env)
    assert rc.start({**OWN, **extra})["started"]
    argv = sp.calls[0]["argv"]
    sets = [argv[i + 1] for i, a in enumerate(argv) if a == "--set"]
    assert sets == ([f"verif_level={level}"] if level else [])              # V3 is the profile's own value, so nothing is set
    assert argv[argv.index("--verif-profile") + 1] == "standard"
    from agent.graph import profiles as VP
    assert VP.from_cli("standard", sets)["cfg"]["verif_level"] == (level or "V3")


def test_the_result_page_shows_the_level_asked_for_and_never_fails_one_above_it(tmp_path):
    rd = tmp_path / "20261224-000000-abcd"
    d = rd / "d" / "build" / "verif"
    d.mkdir(parents=True)
    (rd / "config.json").write_text(json.dumps({"name": "d", "verif_level": "V2"}))
    bad = {"pass": False, "checks": {"mutation_score_pct": {"pass": False}}}
    (d / "verif_gates.json").write_text(json.dumps({"reached": "V2", "stages": {"V2": {"pass": True, "checks": {}}, "V3": bad}, "traceability": [
        {"requirement": "R1", "text": "x", "method": "hardware", "result": "pending"}]}))
    (rd / "summary.json").write_text(json.dumps({"stop": "stage 2 visited more than 5 times", "stop_detail": {"kind": "visit_limit", "failing_line": "V2 seeds_run: no seeds",
                                                                                                            "last_fails": ["V2 seeds_run: no seeds"], "owners_last_visit": ["tests"]}}))
    v = RS.view(tmp_path, rd.name)
    ver = v["verification"]
    assert ver["asked"] == "V2"
    assert [(x["level"], x["state"]) for x in ver["levels"] if x["level"] == "V3"] == [("V3", "not run")]
    assert v["why_stopped"].startswith("V2 seeds_run: no seeds") and "{" not in v["why_stopped"] and "kind" not in v["why_stopped"]


@pytest.mark.parametrize("gate,found", [(True, True), (False, False)])
def test_a_bitstream_the_runs_own_build_already_wrote_is_recorded(tmp_path, gate, found):
    import os
    b = tmp_path / "run" / "x" / "build" / "base"
    b.mkdir(parents=True)
    (b / "x.bit").write_bytes(b"bits")
    os.utime(b / "x.bit", (time.time() - 600, time.time() - 600))                                # written by the run, reused by the cache
    (b / "gates.json").write_text(json.dumps({"pass": gate, "bitstream": {"file": "x.bit"}, "stages": {"bitstream": {"pass": gate}}}))
    assert BS.record(b.parents[1], 0, time.time() - 5)["ok"] is found
