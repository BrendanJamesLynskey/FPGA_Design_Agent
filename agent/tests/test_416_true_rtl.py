"""Brief 416 through the graph: the turn reserve is held only for a role still to run, and a finding that no test judged is said to be open. The
scaffolding is brief 390's (scripted stand-ins, real Icarus simulations, no model, no key).

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py``."""

from __future__ import annotations

import json

from agent.graph import document, judge
from agent.graph import run as gr
from agent.tests.test_390_judge_rtl import ASKED, FAULT, Reader, area, held_test, run, stage2, why  # noqa: F401 (fixtures)
from agent.tests.test_412_refused_rtl import plan
from flow import handover as H

LIMIT = 80          # stage 2's turns (agent/graph/stages.py)


def spend_after_the_designer(monkeypatch, used: int) -> None:
    """The stage-2 meter stands at ``used`` turns once the Designer's first call is over, as a long visit leaves it."""
    real = gr.run_subagent
    done: list = []

    def spent(rt, role, prompt, *a, **k):
        out = real(rt, role, prompt, *a, **k)
        if role == "rtl" and rt.session.stage == "rtl-design-creation" and not done:
            done.append(1)
            rt.meter.add_turns(used - int(rt.meter.stage["turns"]), 0)
        return out
    monkeypatch.setattr(gr, "run_subagent", spent)


def write_report(rt) -> None:
    """The report the gate's trace step writes, with the testplan the real verification gate accepts (the scripted Verifier's is not read)."""
    plan(rt)
    assert "error" not in gr.trace_record(rt.design, rt.session.root, 2)


def judge_turns(rt) -> list[dict]:
    rows = [json.loads(x) for x in (rt.run_dir / "role_usage.jsonl").read_text().splitlines()]
    first = next(k for k, r in enumerate(rows) if r["role"] == "rtl" and r["stage"] == "rtl-design-creation")
    return [r for r in rows[first:] if r["role"] == "tests" and r["visit"] == 1]


def test_the_judges_test_is_written_with_what_is_left_of_the_stage_and_reaches_the_designer(run, monkeypatch) -> None:
    spend_after_the_designer(monkeypatch, 55)
    reader = Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)], []])
    rt, st, seen = run(reader, fault=FAULT, test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    turn = judge_turns(rt)[0]
    assert turn["turns_allowed"] == LIMIT - 55 and turn["turns"] > 0, turn
    assert stage2(st) == [False, True], why(st)
    repair = [x for x in seen if x["role"] == "rtl"][-1]
    assert "the word changed while it waited" in repair["system"] + repair["user"]
    assert gr.summary(rt, st)["judge"]["findings_untested"] == {"count": 0, "ids": []}


def test_a_verifier_given_no_turn_is_not_said_to_have_chosen_and_the_doubt_is_open(run, monkeypatch) -> None:
    real = judge._read

    def read(rt, st, kind, files, parse):
        rows = real(rt, st, kind, files, parse)
        if kind == "design":                                   # the read itself takes what was left
            rt.meter.add_turns(LIMIT - int(rt.meter.stage["turns"]), 0)
        return rows
    monkeypatch.setattr(judge, "_read", read)
    rt, st, seen = run(Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)]]), test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    assert stage2(st) == [True], why(st)                        # it fails no gate
    f = judge.load_state(rt)["findings"][0]
    assert f["status"] == "not tested: the Verifier was given no turn (the turn budget was used up): for you to check", f
    assert not any("STUB-TESTNOTE" in x["system"] for x in seen)
    s = gr.summary(rt, st)["judge"]
    assert s["findings_untested"] == {"count": 1, "ids": ["CUST-05"]} and s["findings_open"] == 0
    write_report(rt)
    report = (rt.design / "REQUIREMENTS_REPORT.md").read_text()
    row = next(x for x in report.splitlines() if x.startswith("| R7 "))
    assert "an independent reader doubted CUST-05; it was not tested" in row, row
    assert "## Doubted by an independent reader and not tested" in report and ASKED[:-1] in report and "was given no turn" in report
    h, required = document.draft(rt.design, rt.run_dir, run_id=rt.run_id, board=rt.cfg.board, gates_last=None, stop=None)
    gap = next(g for g in h["gaps"] if g["about"] == "doubted_CUST-05")
    assert "doubted_CUST-05" in required and "independent reader doubted" in gap["text"] and "was not tested" in gap["text"]
    assert gap["text"] in H.render_readme(h, rt.design, {}, H.render_svgs(h, rt.design))


def test_a_status_decided_after_the_report_was_written_reaches_it(run) -> None:
    """``after_charge`` gives a finding its status after the gate's trace step has written the report."""
    rt, st, _ = run(Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)]]), test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    write_report(rt)
    assert "Doubted by" not in (rt.design / "REQUIREMENTS_REPORT.md").read_text()
    state = judge.load_state(rt)
    state["findings"][0].update(status=judge.NO_VISIT_UNLESS, awaits_charge=True)
    judge.save_state(rt, state)
    judge.after_charge(rt, False)
    assert judge.NO_VISIT in (rt.design / "REQUIREMENTS_REPORT.md").read_text()
    assert json.loads((rt.design / "build" / "requirements" / "report.json").read_text())["doubted"][0]["status"] == judge.NO_VISIT
