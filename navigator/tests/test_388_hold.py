"""Brief 388: answering the interview never waits for a heavy slot; the slot is taken once, when the build starts; and no simulation or Vivado can start
in a process that holds no slot.

The last test runs the real agent with a stand-in model and shims in place of the simulators and Vivado. It needs the access key and the private prompts, so it
runs on a set-up machine only and is skipped elsewhere. All slot files are temporary ones."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from agent.graph import requests as RQ
from agent.graph.stages import MACHINE
from navigator import runctl as R
from navigator.tests.test_103s2_navigator import FakeSpawner, make_rc, env   # noqa: F401  (env is a fixture)

ROOT = Path(__file__).resolve().parents[2]
BODY = "A push button toggles an LED on each press; the button is debounced for 10 ms. Board clock 100 MHz."
OWN = {"kind": "own", "name": "led_toggle", "request": BODY, "board": "nexys_a7_100t", "model": "claude-haiku-5-5", "harness": "claude_code", "max_usd": 2, "confirm": "start"}
TOOLS = ("vivado", "iverilog", "vvp", "verilator", "yosys", "ghdl", "sby", "xvlog", "xsim", "xelab")


@pytest.fixture(autouse=True)
def requests_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FDA_REQUESTS_DIR", str(tmp_path / "private_requests"))


class EnvSpawner(FakeSpawner):
    def spawn(self, argv, cwd, env, log):
        p = super().spawn(argv, cwd, env, log)
        self.calls[-1]["env"] = dict(env)
        return p


def held(handoff: Path) -> None:
    for n in ("heavy_slot.lock", "heavy_slot2.lock"):
        (handoff / n).write_text("other: a job, 10:00, expected end 11:30\n")


def wait_for(cond, seconds=10.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def settle(rc, sp, i: int) -> None:
    sp.procs[i].finish()
    assert wait_for(lambda: not rc.active())


def test_a_dozen_questions_with_both_slots_held_then_one_slot_for_the_build(env, monkeypatch):
    held(env["handoff"])
    sp = EnvSpawner()
    rc, _, _ = make_rc(env, spawner=sp)
    rc.queue_poll_s = 0.05
    rid = "20261224-000000-abcd"
    rd = env["runs"] / rid
    monkeypatch.setattr(rc, "_discover", lambda sid: rc.recs[sid].__setitem__("run_id", rid) if not rc.recs[sid].get("run_id") else None)
    monkeypatch.setattr(R.P, "run_ids", lambda *a, **k: [rid])

    r = rc.start(dict(OWN))
    assert r["started"] is True, r
    (rd / "led_toggle").mkdir(parents=True)
    (rd / "config.json").write_text(json.dumps({"name": "led_toggle", "run_limits": {"usd": 2.0}}))
    for i in range(12):
        (rd / "pending.json").write_text(json.dumps({"paused": {"kind": "question", "id": f"q{i + 1}"}}))
        settle(rc, sp, i)
        a = rc.start({"kind": "answer", "run": rid, "answer": f"answer {i}", "confirm": "start", "queue": True})
        assert a["started"] is True, (i, a)
    assert not rc.queued and all(c["env"].get(RQ.HOLD_ENV) == "1" for c in sp.calls) and len(sp.calls) == 13
    assert sorted(p.name for p in env["handoff"].glob("*.lock")) == ["heavy_slot.lock", "heavy_slot2.lock"]   # nothing taken, nothing released
    # the last answer settles the requirements: the process ends at the hold, and the build queues for a slot by itself
    RQ.submit(rd, control="pause", source=RQ.HOLD)
    (rd / "pending.json").write_text(json.dumps({"paused": {"kind": "paused", "id": "r001", "stage": 0}}))
    sp.procs[12].finish()
    assert wait_for(lambda: bool(rc.queued))
    assert len(sp.calls) == 13
    (env["handoff"] / "heavy_slot.lock").unlink()
    assert wait_for(lambda: len(sp.calls) == 14)
    build = sp.calls[13]
    assert RQ.HOLD_ENV not in build["env"] and json.loads(build["argv"][build["argv"].index("--reply") + 1]) == {"resume": True}
    assert (env["handoff"] / "heavy_slot.lock").read_text().startswith("navigator-run:")


def test_an_answer_after_stage_0_takes_a_slot(env):
    rc, _, _ = make_rc(env)
    rd = env["runs"] / "x"
    (rd / "led_toggle" / "build" / "review").mkdir(parents=True)
    (rd / "config.json").write_text(json.dumps({"name": "led_toggle"}))
    (rd / "led_toggle" / "build" / "review" / "00_clarify.html").write_text("")
    assert rc.no_slot({"kind": "answer"}, {"run_id": "x", "answer": "yes"}) is True
    (rd / "led_toggle" / "build" / "review" / "01_board-and-device-planning.html").write_text("")
    assert rc.no_slot({"kind": "answer"}, {"run_id": "x", "answer": "yes"}) is False
    assert rc.no_slot({"kind": "answer"}, {"run_id": "nothing-known", "answer": "yes"}) is False           # unknown: take a slot
    for kind in ("task", "project", "example", "given"):
        assert rc.no_slot({"kind": kind}, {}) is False


def test_stage_0_has_no_tool_that_simulates_or_builds():
    heavy = {"lint", "simulate", "formal", "build", "check_constraints", "board_constraints", "gates", "check", "report", "program", "bringup"}
    assert MACHINE[0].name == "clarify" and not heavy & set(MACHINE[0].tools)


class _Paused(Exception):
    pass


class _Rt:
    def __init__(self, d: Path):
        self.run_dir, self.design, self.run_id = d, d, "x"


@pytest.mark.parametrize("hold, state, waits", [("1", {"stage": 0}, True), (None, {"stage": 0}, False), ("1", {"stage": 0, "fails": ["x"]}, False),
                                                ("1", {"stage": 0, "stop": "requirements"}, False), ("1", {"stage": 1}, False)])
def test_the_hold_stops_the_run_before_stage_1(tmp_path, monkeypatch, hold, state, waits):
    import langgraph.types

    def interrupt(payload):
        raise _Paused(payload)

    monkeypatch.setattr(langgraph.types, "interrupt", interrupt)
    monkeypatch.delenv(RQ.HOLD_ENV, raising=False)
    if hold:
        monkeypatch.setenv(RQ.HOLD_ENV, hold)
    advanced = []
    try:
        RQ.safe_point(_Rt(tmp_path), state, lambda rt, n, s: advanced.append(n) or {"stage": n + 1})
    except _Paused:
        assert waits and not advanced
        assert RQ.counts(tmp_path)["user_interventions"] == 0
    else:
        assert not waits and advanced


def _ready() -> bool:
    try:
        from agent import access
        access.require("test_388_hold")
        from agent.core import prompts  # noqa: F401
    except Exception:                                      # noqa: BLE001
        return False
    kb = os.environ.get("FDA_KNOWLEDGE") or str(ROOT.parent / "FPGA_Design_Agent_Knowledge")
    return (Path(kb) / "prompts").is_dir()


@pytest.mark.skipif(not _ready(), reason="needs the access key and the private prompts")
def test_the_real_interview_starts_no_simulator_and_no_vivado(tmp_path):
    shim, log = tmp_path / "bin", tmp_path / "started.log"
    shim.mkdir()
    for n in TOOLS:
        # being asked for its version is not being started: without the sandbox image the tool list asks the host's Verilator (agent/core/tools.py)
        (shim / n).write_text(f'#!/bin/sh\n[ "$*" = "--version" ] || echo "{n} $*" >> "{log}"\nexit 1\n')
        (shim / n).chmod(0o755)
    donor = ROOT / "designs" / "t1_dimmer_counter"
    subprocess.run([sys.executable, str(ROOT / "navigator" / "tests" / "standin_claude.py"), "--install", str(shim), "--donor", str(donor), "--questions", "12"], check=True, capture_output=True)
    env = {**os.environ, "PATH": f"{shim}{os.pathsep}{os.environ['PATH']}", "CLAUDE_CODE_OAUTH_TOKEN": "rehearsal-not-a-token", "VIVADO": str(shim / "vivado"), RQ.HOLD_ENV: "1"}
    spec = tmp_path / "req" / "spec.md"
    spec.parent.mkdir()
    spec.write_text((donor / "spec.md").read_text())
    py = [sys.executable, "-m", "agent"]
    opts = ["--harness", "claude_code", "--cc-model", "claude-haiku-5-5"]
    out = subprocess.run([*py, "run", str(spec), "--name", "hold_test", "--interview", "on", "--stop-after", "8", "--docs", "off", "--verif-profile", "standard",
                          "--permissions", "auto", *opts], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
    ids = [ln for ln in out.stdout.splitlines() if "run_id" in ln]
    assert ids, out.stdout[-2000:] + out.stderr[-2000:]
    rid = out.stdout.split('"run_id": "')[1].split('"')[0]
    rd = ROOT / "runs" / rid
    try:
        asked, last = 0, out
        for _ in range(40):
            assert (rd / "pending.json").is_file(), (asked, last.stdout[-800:], last.stderr[-800:])
            pend = json.loads((rd / "pending.json").read_text())["paused"]
            if pend["kind"] != "question":
                break
            asked += 1
            last = subprocess.run([*py, "resume", rid, "--reply", json.dumps({"answer": pend.get("default") or "yes"})], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        assert asked >= 12, asked
        assert pend["kind"] == "paused" and pend["stage"] == 0, pend
        assert not log.exists(), log.read_text()
    finally:
        import shutil
        shutil.rmtree(rd, ignore_errors=True)


def test_an_answer_a_person_gave_is_kept_past_the_question_limit():
    from agent.graph.interview import Interview, Question

    class Person:
        name = "human"

        def answer(self, q):
            return "use 8 bits", None

    class Oracle(Person):
        name = "oracle"

    for who, by in ((Person(), "human"), (Oracle(), "limit")):
        iv = Interview(max_questions=1)
        for i in range(2):
            q = iv.ask(Question(id=f"q{i}", text=f"How wide is count {i}?", default="16 bits", reason="not said"), who)
        assert q.by == by, (q.by, by)


def test_an_audit_row_without_a_tool_is_not_shown_as_none(tmp_path):
    from navigator import progress as P
    rd = tmp_path / "20261224-000000-abcd"
    (rd / "d" / "build").mkdir(parents=True)
    (rd / "config.json").write_text(json.dumps({"name": "d"}))
    (rd / "d" / "build" / "audit.jsonl").write_text(json.dumps({"t": 1.0, "event": "access", "entry": "owner"}) + "\n" + json.dumps({"t": 2.0, "tool": "write_file", "ok": True}) + "\n")
    v = P.run_progress(tmp_path, rd.name)
    assert [r["tool"] for r in v["audit_tail"]] == ["write_file"]


def test_a_run_with_a_slot_names_it_so_the_flow_does_not_wait_for_it(env, monkeypatch):
    """A live run stopped at verification level V3 because the coverage step waited for the lock the run itself held."""
    from flow import mutate as MU
    from navigator.tests.test_103s2_navigator import TASK
    monkeypatch.setenv("FDA_HEAVY_SLOT", "/nowhere/stale")
    sp = EnvSpawner()
    rc, _, _ = make_rc(env, spawner=sp)
    assert rc.start(dict(TASK))["started"]
    lock = env["handoff"] / "heavy_slot.lock"
    assert sp.calls[0]["env"]["FDA_HEAVY_SLOT"] == str(lock) and lock.is_file()
    monkeypatch.setenv("FDA_HEAVY_SLOT", str(lock))
    monkeypatch.setenv("FDA_HEAVY_LOCK", str(lock))
    assert MU.take_lock("coverage", 0.1, 60) == (None, "")
    sp2 = EnvSpawner()
    rc2, _, _ = make_rc({**env, "runs": env["tmp"] / "r2", "state": env["tmp"] / "s2"}, spawner=sp2)
    assert rc2.start(dict(OWN))["started"] and "FDA_HEAVY_SLOT" not in sp2.calls[0]["env"]                  # no slot, none named


#: what a run does in the coverage and mutation steps, run in the environment the page gave it; the simulator itself is stood in (no simulation)
REHEARSE = r"""
import json, shutil, sys, time
from pathlib import Path
from types import SimpleNamespace
import agent.core.tools as T
import agent.graph.run as R
from flow import mutate as MU
design = Path(sys.argv[1]) / "d"
shutil.copytree(Path("designs/t1_dimmer_counter"), design, ignore=shutil.ignore_patterns("build", "__pycache__"))
T.available_sims = lambda: ["icarus", "verilator"]
MU.run_bench = lambda *a, **k: ("fail", 0.0)          # the baseline stops here: reaching it means the lock did not
MU.choose_sim = lambda *a, **k: "icarus"
R.V3_MUTATION_ARGS["lock_wait_s"] = 1
calls = []
def dispatch(session, name, args):
    calls.append(name)
    if name != "mutate":
        return {"ok": True}
    sys.argv = ["mutate.py", str(design), "--generic", "--sandbox", "host", "--lock-wait-s", "1"]
    calls.append(MU.main())
    return {"ok": False, "busy": calls[-1] == MU.EX_BUSY, "output": "stub"}
R.dispatch = dispatch
t = time.monotonic()
st = R.v3_evidence(SimpleNamespace(design=design, session=None), True)
print(json.dumps({"coverage": st["coverage"].get("ok"), "busy": bool(st["coverage"].get("busy")), "calls": calls, "s": time.monotonic() - t}))
"""


def rehearse(env_of_run: dict, work: Path, lock: Path) -> dict:
    work.mkdir(parents=True)
    r = subprocess.run([sys.executable, "-c", REHEARSE, str(work)], cwd=ROOT, env={**env_of_run, "FDA_HEAVY_LOCK": str(lock)},
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("inherited", [None, "/nowhere/stale.lock"])
def test_coverage_and_mutation_of_a_run_from_the_page_do_not_wait_for_its_own_slot(env, tmp_path, monkeypatch, inherited):
    from flow import mutate as MU
    from navigator.tests.test_103s2_navigator import TASK
    if inherited:
        monkeypatch.setenv("FDA_HEAVY_SLOT", inherited)
    else:
        monkeypatch.delenv("FDA_HEAVY_SLOT", raising=False)
    sp = EnvSpawner()
    rc, _, _ = make_rc(env, spawner=sp)
    assert rc.start(dict(TASK))["started"]
    lock = env["handoff"] / "heavy_slot.lock"
    assert lock.is_file()
    got = rehearse(sp.calls[0]["env"], tmp_path / "with", lock)
    assert got["coverage"] is True and got["calls"] == ["simulate", "mutate", 3] and got["s"] < 60      # 3: past the lock, stopped at the baseline
    bare = {k: v for k, v in sp.calls[0]["env"].items() if k != "FDA_HEAVY_SLOT"}
    for stale in ({}, {"FDA_HEAVY_SLOT": "/nowhere/stale.lock"}):                                            # the fault: no name, or a stale one
        got = rehearse({**bare, **stale}, tmp_path / f"without{len(stale)}", lock)
        assert got["busy"] is True and got["calls"] == []
    assert MU.EX_BUSY != 3
