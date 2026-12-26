"""Brief 390 without a simulator: refusals, the judge's place in the model table, the parsers, the round and per-read limits, how a read is
counted, and that a long message reaches the CLI. No live model, no key."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("langgraph")

from agent.core import prompts  # noqa: E402
from agent.graph import judge  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.llm import Meter  # noqa: E402
from agent.graph.stages import RUN_LIMITS  # noqa: E402
from agent.models import claude_cli  # noqa: E402

ITEMS = [{"id": "CUST-01", "source": "request", "text": "The LED blinks at 2 Hz."}]
ALL = ("req", "design", "verif")


def cfg(**kw):
    return SimpleNamespace(**{"judge": "on", "services": ALL, "concurrency": "off", **kw})


def test_refused_while_the_pinned_prompts_have_no_judge(monkeypatch):
    def missing(name):
        raise prompts.PromptUnavailable(f"prompt {name!r} is not in the manifest")
    monkeypatch.setattr(judge, "_p", missing)
    why = judge.refusals(cfg())
    assert len(why) == 1 and "private prompts" in why[0] and "not in the manifest" in why[0]
    assert judge.refusals(cfg(judge="off", services=("verif",))) == []


def test_refused_with_a_service_off_or_with_concurrency(monkeypatch):
    monkeypatch.setattr(judge, "_p", lambda name: "x")
    assert judge.refusals(cfg()) == []
    assert "three services" in judge.refusals(cfg(services=("req", "design")))[0]
    assert "concurrency" in judge.refusals(cfg(concurrency="on"))[0]


def test_the_judge_is_a_purpose_of_its_own_whose_model_can_be_changed_alone(tmp_path):
    base = gr.Config(spec_md=tmp_path / "spec.md", name="x")
    e = base.model_table().entry("judge")
    assert (e.kind, e.model, e.options.get("effort")) == ("claude_code", "claude-sonnet-5-6", "high")
    other = gr.Config(spec_md=tmp_path / "spec.md", name="x", model_config={"purposes": {"judge": {"model": "claude-sonnet-5-5"}}})
    assert other.model_table().entry("judge").model == "claude-sonnet-5-5"
    assert other.model_table().entry("review").model == base.model_table().entry("review").model
    assert base.judge == "off"


@pytest.mark.parametrize("reply", ["{}", '{"verdicts": {}}', '{"verdicts": [{"id": "CUST-09", "verdict": "followed"}]}',
                                   '{"verdicts": [{"id": "CUST-01", "verdict": "pass"}]}', '{"verdicts": [1]}', "{broken"])
def test_a_design_answer_that_is_not_what_was_asked_is_no_judgement(reply):
    with pytest.raises(judge.NotJudged):
        judge.parse_design(reply, ITEMS)


def test_a_fenced_answer_is_read_and_a_bench_answer_needs_known_kinds():
    ok = '```json\n{"verdicts": [{"id": "CUST-01", "verdict": "followed"}]}\n```'
    assert judge.parse_design(ok, ITEMS)[0]["verdict"] == "followed"
    assert judge.parse_bench('{"findings": []}') == []
    with pytest.raises(judge.NotJudged):
        judge.parse_bench('{"findings": [{"kind": "style", "what": "names"}]}')


def test_comments_are_blanked_and_line_numbers_kept():
    py = 'x = 1  # meets the request\ndef f():\n    """It does."""\n    return "# not a comment"\n'
    out = judge.blank_python_comments(py)
    assert "meets" not in out and "It does" not in out and '"# not a comment"' in out and out.count("\n") == py.count("\n")


def make_rt(tmp_path, monkeypatch, replies, ids=("CUST-01",), visits_per_stage=4):
    design, run_dir = tmp_path / "design", tmp_path / "run"
    (design / "rtl").mkdir(parents=True)
    run_dir.mkdir()
    (design / "rtl" / "top.sv").write_text("module top; // AUTHOR\nendmodule\n")
    (design / "spec.md").write_text(" ".join(f"Output {k} shall be high after reset." for k in range(len(ids))) + "\n")
    meter = Meter({**RUN_LIMITS, "visits_per_stage": visits_per_stage})
    calls = []

    def reader(system, user):
        calls.append(user)
        return replies(len(calls), user)
    monkeypatch.setattr(judge, "_p", lambda name: name)
    monkeypatch.setattr(judge, "design_tests_pass", lambda rt, ev: True)
    monkeypatch.setattr(judge, "_log", lambda rt, event, **kw: None)
    entry = SimpleNamespace(model="m", options={}, endpoint="claude_code")
    rt = SimpleNamespace(design=design, run_dir=run_dir, meter=meter, judge_llm=reader, cfg=SimpleNamespace(run_limits=meter.run_limits, board="none"),
                         session=SimpleNamespace(root=tmp_path, stage="rtl-design-creation"), resolver=SimpleNamespace(entry=lambda *a: entry))
    return rt, calls


def flag_all(n, user):
    ids = [x.split("\t")[0] for x in user.split("=== statements.tsv ===\n")[1].split("\n===")[0].splitlines()[1:] if x]
    return json.dumps({"verdicts": [{"id": i, "verdict": "not_followed", "file": "rtl/top.sv", "line": 1, "reason": "r"} for i in ids]})


def test_at_most_two_reads_of_the_design_and_one_per_change(tmp_path, monkeypatch):
    rt, calls = make_rt(tmp_path, monkeypatch, flag_all)
    made = []
    monkeypatch.setattr(judge, "make_test", lambda rt, state, f: (made.append(f["id"]), f.update(status=judge.NO_TEST), (None, ""))[-1])
    state = {"visits": {"2": 1}}
    judge.gate_step(rt, state, {}, [])
    judge.gate_step(rt, state, {}, [])                                       # nothing changed: nothing read
    assert len(calls) == 1
    for k in range(3):
        (rt.design / "rtl" / "top.sv").write_text(f"module top; wire w{k}; endmodule\n")
        judge.gate_step(rt, state, {}, [])
    assert len(calls) == judge.MAX_ROUNDS == 2
    st = judge.load_state(rt)
    assert made == ["CUST-01"] and st["findings"][0]["raised_again"] == 2      # one test per statement; the second read adds none
    assert [f["id"] for f in judge.open_findings(st)] == ["CUST-01"]           # still listed after the last round


def test_more_findings_than_one_read_may_test_are_listed(tmp_path, monkeypatch):
    rt, _ = make_rt(tmp_path, monkeypatch, flag_all, ids=range(judge.MAX_TESTS_PER_ROUND + 2))
    made = []
    monkeypatch.setattr(judge, "make_test", lambda rt, state, f: (made.append(f["id"]), f.update(status=judge.NO_TEST), (None, ""))[-1])
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    found = judge.load_state(rt)["findings"]
    assert len(made) == judge.MAX_TESTS_PER_ROUND and len(found) == judge.MAX_TESTS_PER_ROUND + 2
    assert all("more than" in f["status"] for f in found[judge.MAX_TESTS_PER_ROUND:])


def test_a_run_limit_reached_is_not_judged_and_no_call_is_made(tmp_path, monkeypatch):
    rt, calls = make_rt(tmp_path, monkeypatch, flag_all)
    rt.meter.run["turns"] = RUN_LIMITS["turns"]
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    reads = judge.load_state(rt)["reads"]
    assert calls == [] and reads[0]["status"] == "not judged" and "a limit was reached" in reads[0]["why"]


def test_a_claude_code_reads_turns_and_cost_count_in_the_run_and_are_recorded_apart(tmp_path, monkeypatch):
    rt, _ = make_rt(tmp_path, monkeypatch, flag_all)
    monkeypatch.setattr(judge, "make_test", lambda rt, state, f: (None, ""))

    def cc(system, user):                                                    # as Resolver._cc_text logs a call
        (rt.run_dir / "claude_code_calls.jsonl").write_text(json.dumps(
            {"tag": "judge_design", "turns": 1, "tokens": 1234, "plan_cost_estimate_usd": 0.17, "is_error": False}) + "\n")
        return flag_all(1, user)
    rt.judge_llm = cc
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    assert (rt.meter.run["turns"], rt.meter.run["tokens"]) == (1, 1234)
    row = json.loads((judge.folder(rt) / "reads.jsonl").read_text().splitlines()[0])
    assert (row["turns"], row["tokens"], row["plan_cost_estimate_usd"], row["model"]) == (1, 1234, 0.17, "m") and "seconds" in row


def test_a_judge_that_breaks_never_stops_the_gate(tmp_path, monkeypatch):
    rt, _ = make_rt(tmp_path, monkeypatch, flag_all)
    monkeypatch.setattr(judge, "design_files", lambda rt, items: (_ for _ in ()).throw(OSError("disk")))
    ev: dict = {}
    judge.gate_step(rt, {"visits": {"2": 1}}, ev, [])
    assert ev == {} and "OSError" in judge.load_state(rt)["reads"][-1]["why"]


def test_a_long_message_goes_to_the_cli_on_standard_input(monkeypatch):
    from agent.claude_code_arm import arm
    seen = {}

    def fake(argv, *, cwd, env, timeout, input=None, **kw):
        seen.update(argv=argv, input=input)
        return SimpleNamespace(stdout='{"result": "ok"}')
    monkeypatch.setattr(claude_cli, "available", lambda: True)
    monkeypatch.setattr(claude_cli, "run", fake)
    monkeypatch.setattr(claude_cli, "login_source", lambda env, work: {})
    monkeypatch.setattr(arm, "oauth_token", lambda: "t")
    big = "x" * (claude_cli.ARGV_PROMPT_BYTES + 1)
    claude_cli.text_call("s", big, model="m")
    assert seen["input"] == big and big not in seen["argv"]
    claude_cli.text_call("s", "short", model="m")
    assert seen["input"] is None and "short" in seen["argv"]


def test_only_a_data_file_the_request_names_is_given(tmp_path, monkeypatch):
    rt, _ = make_rt(tmp_path, monkeypatch, flag_all)
    (rt.design / "data").mkdir()
    (rt.design / "data" / "gamma.csv").write_text("1,2\n")
    (rt.design / "data" / "generated.hex").write_text("ff\n")
    (rt.design / "spec.md").write_text("Use the table in data/gamma.csv.\n")
    got = judge.design_files(rt, ITEMS)
    assert "data/gamma.csv" in got and "data/generated.hex" not in got


# ---- amendment 2: the answer form, and findings matched by content --------------------------------------------------------------------

def answer(*bad, file="rtl/top.sv", line=1, reason="r", reverse=False, ids=("CUST-01", "CUST-02")):
    rows = [{"id": i, "verdict": "not_followed" if i in bad else "followed", "file": file, "line": line, "reason": reason} for i in ids]
    return json.dumps({"verdicts": rows[::-1] if reverse else rows})


def closed(monkeypatch, made):
    monkeypatch.setattr(judge, "make_test", lambda rt, state, f: (made.append(f["id"]), f.update(status=judge.CLOSED), (None, ""))[-1])


def test_an_unreadable_reply_twice_is_the_reader_did_not_answer_and_never_no_findings(tmp_path, monkeypatch):
    rt, calls = make_rt(tmp_path, monkeypatch, lambda n, user: "I found nothing wrong.")
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    rec = judge.load_state(rt)["reads"][0]
    assert len(calls) == judge.ASKS == 2 and calls[0] == calls[1]
    assert rec["status"] == "not judged" and rec["why"].startswith("the reader did not answer: malformed answer") and rec["asked"] == 2
    for page in ((judge.folder(rt) / "findings.html").read_text(), judge.section_html(rt)):
        assert "the reader did not answer" in page and "no read of the design was answered" in page and "<p>None.</p>" not in page
    assert len(list(judge.folder(rt).glob("design_r1.reply*.txt"))) == 2


def test_a_reply_that_is_readable_the_second_time_is_used_and_both_asks_are_counted(tmp_path, monkeypatch):
    rt, _ = make_rt(tmp_path, monkeypatch, flag_all, ids=range(2))
    made: list = []
    closed(monkeypatch, made)

    def cc(system, user):
        calls.append(user)
        with (rt.run_dir / "claude_code_calls.jsonl").open("a") as f:
            f.write(json.dumps({"tag": "judge_design", "turns": 1, "tokens": 100, "plan_cost_estimate_usd": 0.1}) + "\n")
        return "{cut" if len(calls) == 1 else answer("CUST-01")
    calls: list = []
    rt.judge_llm = cc
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    st = judge.load_state(rt)
    rec = st["reads"][0]
    assert (rec["status"], rec["asked"], rec["turns"], rec["tokens"], rec["plan_cost_estimate_usd"]) == ("read", 2, 2, 200, 0.2)
    assert made == ["CUST-01"] and rt.meter.run["tokens"] == 200 and st["design_reads"] == 1


def test_a_call_that_fails_is_not_asked_again(tmp_path, monkeypatch):
    def down(n, user):
        raise RuntimeError("service unavailable")
    rt, calls = make_rt(tmp_path, monkeypatch, down)
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    assert len(calls) == 1 and judge.load_state(rt)["reads"][0]["why"].startswith("the reader did not answer: RuntimeError")


def test_the_same_finding_renumbered_stays_closed_and_its_twin_stays_open(tmp_path, monkeypatch):
    # round two says it again in another order, at another line, in other words and with the path written differently; the twin is new
    replies = [answer("CUST-01"), answer("CUST-01", "CUST-02", file="./rtl/top.sv", line=2, reason="other words", reverse=True)]
    rt, _ = make_rt(tmp_path, monkeypatch, lambda n, user: replies[n - 1], ids=range(2))
    made: list = []
    monkeypatch.setattr(judge, "make_test", lambda rt, state, f: (made.append(f["id"]),
                                                                 f.update(status=judge.CLOSED if f["id"] == "CUST-01" else judge.NO_TEST), (None, ""))[-1])
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    (rt.design / "rtl" / "top.sv").write_text("module top; wire w; endmodule\n")
    judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    st = judge.load_state(rt)
    assert made == ["CUST-01", "CUST-02"]
    assert [(f["id"], f["status"]) for f in st["findings"]] == [("CUST-01", judge.CLOSED), ("CUST-02", judge.NO_TEST)]
    assert [f["id"] for f in judge.open_findings(st)] == ["CUST-02"]


def test_the_same_statement_in_another_file_is_another_finding(tmp_path, monkeypatch):
    replies = [answer("CUST-01"), answer("CUST-01", file="rtl/other.sv")]
    rt, _ = make_rt(tmp_path, monkeypatch, lambda n, user: replies[n - 1], ids=range(2))
    made: list = []
    closed(monkeypatch, made)
    for text in ("module top; endmodule\n", "module top; wire w; endmodule\n"):
        (rt.design / "rtl" / "top.sv").write_text(text)
        judge.gate_step(rt, {"visits": {"2": 1}}, {}, [])
    assert made == ["CUST-01", "CUST-01"]


def test_a_bench_finding_is_counted_once_however_the_reader_words_it(tmp_path, monkeypatch):
    def item(statement, what, line):
        return {"kind": "beyond_request", "file": "tests/t.py", "line": line, "what": what, "statement_id": statement, "reason": what}
    def bench(above):                                        # the same check, with lines added above it (brief 411: another check is another finding)
        (tmp_path / "tests" / "t.py").write_text("# note\n" * above + "def test_t():\n    assert n <= 3\n")
    (tmp_path / "tests").mkdir()
    st = {"bench": [], "bench_reads": 1}
    bench(8)
    judge._bench_findings(st, [item("CUST-01", "within 3 cycles", 10)], tmp_path)
    st["bench"][0]["delivered"] = True
    st["bench_reads"] = 2
    bench(12)
    judge._bench_findings(st, [item("CUST-02", "within 3 cycles", 10), item("CUST-01", "a three-cycle limit", 14)], tmp_path)
    assert [(b["statement_id"], b["delivered"], b.get("raised_again")) for b in st["bench"]] == [("CUST-01", True, 2), ("CUST-02", False, None)]


HEAD = "______ test_x ______\nE   SystemExit: 1\ntests/test_judge_x_rtl.py:2: SystemExit\n------ Captured stdout call ------\n"


@pytest.mark.parametrize("output, result", [
    ("** TESTS=1 PASS=0 FAIL=1 SKIP=0 **\nAssertionError: CUST-01: the word moved\nassert 3 == 4", "fail"),
    ("top.sv: error: parameter W is not a parameter of top\n>   assert proc.returncode == 0\nAssertionError", "broken"),     # the build stopped
    ("** TESTS=1 PASS=0 FAIL=1 SKIP=0 **\nAttributeError: top contains no child object named nothing\n# assert later", "broken"),
    ("collected 0 items", "broken"),
])
def test_only_an_assertion_that_failed_in_a_simulation_that_ran_is_a_fail(tmp_path, monkeypatch, output, result):
    rt, _ = make_rt(tmp_path, monkeypatch, flag_all)
    (rt.design / "tests").mkdir()
    (rt.design / "tests" / "test_judge_x_rtl.py").write_text("def test_x():\n    assert False, 'x'\n")
    rt.session.design = rt.design                               # brief 412: the scan of the design comes first
    rt.session.runner = SimpleNamespace(run=lambda *a, **k: SimpleNamespace(returncode=1, stdout=HEAD + output, stderr=""))
    assert judge.run_test(rt, "tests/test_judge_x_rtl.py")[0] == result
