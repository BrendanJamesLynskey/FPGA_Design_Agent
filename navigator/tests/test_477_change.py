"""Brief 477: change a finished design from the page. One test for each connection: the list, the page to the command, the agent's dry run to the page, the
chosen stage to the entry stage, the start's guards, and what changed on the Result page. The dry runs are the real command; no model, no Vivado."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest

from navigator import change as CH
from navigator import health as H
from navigator import result as RS
from navigator import server as SV
from navigator.tests.test_103s2_navigator import FakeRunner, FakeSpawner, MODELS, TOKEN, locks_in, env   # noqa: F401  (env is a fixture)
from navigator import runctl as R

ROOT = Path(__file__).resolve().parents[2]
RID, NAME = "20261229-000000-abcd", "t1_dimmer_counter"
PINS = "Change the pin constraints: add 0.3 ns of clock uncertainty for setup. Do not change the RTL."
STAGES8 = ["clarify", "board-and-device-planning", "rtl-design-creation", "constraints", "synthesis", "implementation", "timing-closure", "power-closure", "drc-closure"]


class Runner(FakeRunner):
    """The usage check and the slot script are stand-ins; the agent's own dry run is real."""

    def run(self, argv, timeout=20, cwd=None, env=None):
        if "agent" in argv and "--dry-run" in argv:
            self.calls.append(list(argv))
            return H.Runner().run(argv, timeout=timeout, cwd=cwd, env=env)
        return super().run(argv, timeout, cwd, env)


@pytest.fixture
def finished(env):  # noqa: F811
    """A runs folder inside the repository (git ignores it) that holds one finished run of a committed design."""
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    d = runs / RID / NAME
    shutil.copytree(ROOT / "designs" / NAME, d, ignore=shutil.ignore_patterns("build", "__pycache__"))
    old, new = f"designs/{NAME}", d.relative_to(ROOT).as_posix()
    for f in d.rglob("*"):
        if f.suffix in (".yaml", ".md", ".py"):
            f.write_text(f.read_text().replace(old, new))
    from flow import handover as HO
    h = HO.load(d)
    h["files"] = [{**x, "sha256": HO.sha256(ROOT / x["path"])} for x in h["files"]]
    h.setdefault("state", {}).update(gates={s: "pass" for s in STAGES8}, vivado=HO.VIVADO, evidence_vivado="current")
    for e in h["evidence"]:
        e["how"] = "record"                                                 # CI does not run a copy's tests
    (d / "handover.yaml").write_text(HO.dump(h))
    HO.write(d, build_id=False)
    from agent.graph.snapshot import manifest
    (runs / RID / "snapshots.json").write_text(json.dumps([{"stage": 8, "manifest": manifest(d)}]))
    (runs / RID / "config.json").write_text(json.dumps({"name": NAME, "board": "nexys_a7_100t", "verif_level": "V2"}))
    (runs / RID / "summary.json").write_text(json.dumps({"stop": "done", "gates_last": {s: True for s in STAGES8}}))
    yield runs
    shutil.rmtree(runs, ignore_errors=True)


def make(env, runs):  # noqa: F811
    sp, rn = FakeSpawner(), Runner(env["handoff"])
    return R.RunControl(ROOT, env["handoff"], runs, rn, env["state"], lambda: MODELS, spawner=sp), rn, sp


REQ = {"run": RID, "request": PINS, "from_stage": None}
START = {**REQ, "kind": "change", "model": "claude-haiku-5-5", "harness": "claude_code", "max_usd": 2, "shown_stage": 3, "confirm": "start"}


# -- the list ---------------------------------------------------------------------------------------------------------------------------
def test_the_list_greys_what_the_agent_would_refuse(env, finished):  # noqa: F811
    rc, _, _ = make(env, finished)
    row = lambda: rc.options()["change"]["runs"][0]          # noqa: E731
    assert row() == {"id": RID, "name": NAME, "board": "nexys_a7_100t", "built": True, "cannot": None}
    d = finished / RID / NAME
    (d / "spec.yaml").rename(d / "gone")
    assert "no spec.yaml" in row()["cannot"]
    assert "no spec.yaml" in rc.change_plan(REQ)["refused"] and "no spec.yaml" in rc.start(START)["refused"]
    (d / "gone").rename(d / "spec.yaml")
    (d / "AGENT.md").unlink()
    assert "before there was a design to hand over" in row()["cannot"]
    (finished / RID / "summary.json").unlink()
    assert "no end record" in row()["cannot"]


@pytest.mark.parametrize("bad", [{"run": "../designs/x"}, {"run": f"{RID}/{NAME}"}, {"run": None}, {"request": "--allow-fable now"}, {"request": ""}, {"request": 5},
                                 {"request": "x" * 1001}, {"from_stage": 9}, {"from_stage": "3"}, {"from_stage": True}, {"from_stage": -1}])
def test_the_browser_sends_an_id_words_and_a_listed_stage_only(env, finished, bad):  # noqa: F811
    rc, rn, sp = make(env, finished)
    assert rc.change_plan({**REQ, **bad})["ok"] is False and rc.start({**START, **bad})["started"] is False
    assert rn.calls == [] and sp.calls == []


# -- the agent's dry run, to the page -------------------------------------------------------------------------------------------------
def test_a_constraints_request_is_planned_at_constraints_by_the_real_command(env, finished):  # noqa: F811
    rc, _, sp = make(env, finished)
    seen = lambda: {f: (f.stat().st_size, f.stat().st_mtime_ns) for f in finished.rglob("*") if f.is_file()}          # noqa: E731
    before = seen()
    p = rc.change_plan(REQ)
    assert seen() == before                                                                                     # a plan writes nothing
    assert p["ok"] and p["stage"] == 3 and p["enters"] == "Constraints", p
    assert p["again"] == ["Constraints", "Synthesis", "Place and route", "Timing", "Power", "Design-rule checks"] and p["kept"] == ["Requirements", "Architecture", "Design and tests"]
    assert any("a change to the constraints" in w for w in p["why"]) and p["notes"] == [] and sp.calls == []
    assert rc.change_plan({**REQ, "request": "Fix the bug where the counter wraps early"})["enters"] == "Design and tests"


def test_an_edited_file_moves_the_start_and_is_named(env, finished):  # noqa: F811
    f = finished / RID / NAME / "rtl" / "debounce.sv"
    f.write_text(f.read_text() + "// edited\n")
    p = make(env, finished)[0].change_plan(REQ)
    assert p["enters"] == "Design and tests" and any("rtl/debounce.sv" in w for w in p["why"])


@pytest.mark.parametrize("stage", [0, 2, 3, 5, 8])
def test_the_chosen_stage_is_the_entry_stage(env, finished, stage):  # noqa: F811
    p = make(env, finished)[0].change_plan({**REQ, "from_stage": stage})
    assert p["ok"] and p["stage"] == stage and p["enters"] == CH.STAGE_NAMES[stage] and p["command"][-2:] == ["--from-stage", str(stage)]
    assert any("later than the agent would" in n for n in p["notes"]) == (stage > 3)        # never later than the rule without saying so


def test_a_new_clock_speed_says_what_is_not_worked_out_again(env, finished):  # noqa: F811
    p = make(env, finished)[0].change_plan({**REQ, "request": "Change the clock to 50 MHz"})
    assert p["enters"] == "Constraints" and any("count clocks to measure time" in n and "Design and tests" in n for n in p["notes"])
    assert make(env, finished)[0].change_plan({**REQ, "request": "Change the clock constraint to 50 MHz"})["enters"] == "Design and tests"


def test_words_the_agent_cannot_place_become_a_question_not_a_guess(env, finished):  # noqa: F811
    p = make(env, finished)[0].change_plan({**REQ, "request": "make it better please"})
    assert p["ok"] is False and "cannot tell what kind of change" in p["asks"]


def test_a_command_that_gives_no_plan_is_a_refusal():
    assert CH.plan(2, "", "resume: the handover cannot be read")["refused"] == "the handover cannot be read"
    assert "exit status 1" in CH.plan(1, "", "")["refused"]
    assert "do not hold together" in CH.plan(2, json.dumps({"errors": ["E1 missing"]}), "")["refused"]
    assert CH.plan(0, json.dumps({"entry": {"stage": 9, "reasons": []}}), "")["ok"] is False
    n = CH.plan(0, json.dumps({"entry": {"stage": 5, "reasons": [], "notes": ["--from-stage 5 is later than the rule's stage 2: skipped reasons: file changed since the handover: "
                                                                          "runs/r/d/rtl/a.sv; build ID of today's sources 1 differs from the handover's 2"]}}), "")["notes"][0]
    assert "would start at Design and tests" in n and "rtl/a.sv" in n and "build must be made again" in n


# -- the start -----------------------------------------------------------------------------------------------------------------------
def test_the_start_runs_the_planned_command_with_the_usual_guards(env, finished):  # noqa: F811
    rc, rn, sp = make(env, finished)
    plan = rc.change_plan(REQ)
    assert rc.start(START)["started"]
    argv = sp.calls[0]["argv"]
    assert argv[1:3] == ["-m", "agent"] and argv[3:3 + len(plan["command"]) - 3] == plan["command"][3:] == ["resume", f"{finished.relative_to(ROOT)}/{RID}/{NAME}", PINS]
    for flag, v in (("--docs", "off"), ("--stop-after", "8"), ("--max-usd", "2"), ("--cc-model", "claude-haiku-5-5"), ("--permissions", "auto")):
        assert argv[argv.index(flag) + 1] == v, flag
    assert "--from-stage" not in argv and "--dry-run" not in argv and len(locks_in(env)) == 1        # it holds a heavy slot
    from agent.__main__ import build_parser
    a = build_parser().parse_args(argv[3:])
    assert a.change == PINS and a.stop_after == 8
    assert any(c[0] == "bash" and c[1].endswith("usage_check.sh") for c in rn.calls)
    assert "one at a time" in rc.start(START)["refused"]
    sp.procs[0].finish()


def test_a_chosen_stage_reaches_the_started_command(env, finished):  # noqa: F811
    rc, _, sp = make(env, finished)
    assert rc.start({**START, "from_stage": 4, "shown_stage": 4})["started"]
    argv = sp.calls[0]["argv"]
    assert argv[argv.index("--from-stage") + 1] == "4"
    sp.procs[0].finish()


@pytest.mark.parametrize("shown", [None, 2, "3", True])
def test_no_start_without_the_plan_the_agent_would_follow(env, finished, shown):  # noqa: F811
    rc, _, sp = make(env, finished)
    r = rc.start({**START, "shown_stage": shown})
    assert r["started"] is False and "look at the plan first" in r["refused"] and sp.calls == [] and locks_in(env) == []


def test_a_busy_slot_queues_the_change(env, finished):  # noqa: F811
    for n in ("heavy_slot.lock", "heavy_slot2.lock"):
        (env["handoff"] / n).write_text("other: a job, 10:00, expected end 11:30\n")
    rc, _, sp = make(env, finished)
    r = rc.start({**START, "queue": True})
    assert r["queued"] and sp.calls == [] and rc.stop(r["id"])["stopped"]


def test_the_plan_route_needs_the_same_post_checks_and_starts_nothing(env, finished):  # noqa: F811
    sp = FakeSpawner()
    app = SV.App(ROOT, env["handoff"], runs_dir=finished, gate=lambda e: None, health=H.Health(ROOT, env["handoff"], runner=Runner(env["handoff"])), token=TOKEN,
                 state_dir=env["state"], config_dir=env["cfg"], spawner=sp)
    st, _, body, _ = app.post("/api/change/plan", REQ)
    d = json.loads(body)
    assert st == 200 and d["ok"] and d["enters"] == "Constraints" and d["command"][3] == "resume" and sp.calls == []
    assert app.post("/api/change/plan", None)[0] == 400


# -- the result ----------------------------------------------------------------------------------------------------------------------
def test_the_result_says_what_changed_and_what_was_kept(env, finished):  # noqa: F811
    from agent.graph import pickup
    new = finished / "20261229-010000-beef"
    src, dst = finished / RID / NAME, new / NAME
    pickup.copy_design(src, dst)
    (new / "config.json").write_text(json.dumps({"name": NAME, "board": "nexys_a7_100t"}))
    (new / "resume.json").write_text(json.dumps({"design": src.relative_to(ROOT).as_posix(), "change": PINS, "entry": {"stage": 3}}))
    (new / "summary.json").write_text(json.dumps({"stop": "done", "gates_last": {s: True for s in STAGES8[3:]}, "gates_carried": STAGES8[:3]}))
    v = RS.view(finished, new.name)
    assert v["changed"]["files"] == [] and v["changed"]["entered"] == "Constraints" and v["changed"]["asked"] == PINS       # the rewritten paths are no change
    x = dst / "design.xdc"
    x.write_text(x.read_text() + "set_clock_uncertainty -setup 0.3 [get_clocks sys_clk_pin]\n")
    v = RS.view(finished, new.name)
    assert [(f["file"], f["state"]) for f in v["changed"]["files"]] == [("design.xdc", "changed")]
    assert "+set_clock_uncertainty -setup 0.3 [get_clocks sys_clk_pin]" in v["changed"]["files"][0]["lines"]
    g = {r["group"]: r["changed"] for r in v["changed"]["groups"]}
    assert g["RTL"] == 0 and g["model and tests"] == 0 and g["constraints"] == 1
    assert [s["state"] for s in v["stages"]] == ["kept"] * 3 + ["passed"] * 6 + ["not run"]
    (dst / "rtl" / "debounce.sv").write_text("// other\n")
    assert {r["group"]: r["changed"] for r in RS.view(finished, new.name)["changed"]["groups"]}["RTL"] == 1
    shutil.rmtree(finished / RID)
    assert RS.view(finished, new.name)["changed"]["missing"] is True
    assert RS.view(finished, "20261229-020000-aaaa") is None


def test_the_answers_of_the_earlier_run_stay_the_customers(env, finished):  # noqa: F811
    s = json.loads((finished / RID / "summary.json").read_text())
    s["questions"] = {"questions": [{"text": "Which edge?", "answer": "rising", "by": "human", "status": "answered"}]}
    (finished / RID / "summary.json").write_text(json.dumps(s))
    new = finished / "20261229-010000-beef"
    shutil.copytree(finished / RID / NAME, new / NAME)
    (new / "config.json").write_text(json.dumps({"name": NAME}))
    (new / "summary.json").write_text(json.dumps({"stop": "done"}))
    (new / "resume.json").write_text(json.dumps({"design": (finished / RID / NAME).relative_to(ROOT).as_posix(), "change": PINS, "entry": {"stage": 3}}))
    assert RS.view(finished, new.name)["assumed"] == [{"asked": "Which edge?", "used": "rising", "by_you": True}]


def test_a_run_that_is_not_a_change_has_no_such_section(env, finished):  # noqa: F811
    assert RS.view(finished, RID)["changed"] is None


def test_the_designer_is_told_to_leave_the_rtl(monkeypatch):
    """The request reaches the role that owns the constraints stage, with the rule that nothing else changes; an RTL request does not carry it."""
    from types import SimpleNamespace

    from agent.graph import pickup
    d = ROOT / "designs" / NAME
    run = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    try:
        rt = SimpleNamespace(design=run / NAME, run_dir=run, run_id="x")
        s = pickup.prepare(d, rt, {"stage": 3, "kind": "constraints"}, PINS)
        assert s["stage"] == 3 and s["note"].startswith(PINS) and "leave the RTL" in s["note"] and s["note_role"] == "rtl" and "owners" not in s
        assert "constraints only" not in pickup.prepare(d, rt, {"stage": 2, "kind": "rtl"}, "Fix the bug")["note"]
    finally:
        shutil.rmtree(run, ignore_errors=True)
