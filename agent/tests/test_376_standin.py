"""Brief 376: the stand-in for ``claude`` (tools/rehearsal) that rehearses a run with no model call. What needs no Vivado, container image or access key
is tested here: the arguments the arm builds, the stream the arm's own reader takes, and a tool server that does not start. The tool server used here is a
toy one; the rehearsal itself uses the agent's."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from agent.claude_code_arm import arm
from agent.claude_code_arm.oracle import parse_answer
from agent.core.session import ROOT
from agent.models import claude_cli

sys.path.insert(0, str(ROOT / "tools" / "rehearsal"))
import rehearse  # noqa: E402

TOY = '''
import sys
import anyio
import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

if "firmware" in sys.argv and "--broken" in sys.argv:
    sys.exit("argument --role: invalid choice: 'firmware'")


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=[types.Tool(name=n, description=n, input_schema={"type": "object"})
                                        for n in ("list_files", "read_file", "write_file", "compile_firmware")])


async def call_tool(ctx, params):
    refused = params.arguments.get("path") == "rtl/not_mine.sv"
    res = {"ok": not refused, "output": "done", **({"refused": True, "rule": "role"} if refused else {})}
    return types.CallToolResult(content=[types.TextContent(type="text", text="done")], structured_content=res, is_error=refused)


async def main():
    s = Server("toy", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (r, w):
        await s.run(r, w, s.create_initialization_options())


anyio.run(main)
'''
TOOLS = ["read_file", "write_file", "list_files", "compile_firmware"]


def _standin(tmp_path: Path) -> Path:
    return rehearse.wrapper(tmp_path / "out", ROOT / "results/337b3_first_attempt/scripted/files",
                            ROOT / "pilots/337/mbv_console/ref", ROOT / "results/337b3_first_attempt/run1b")


def _turn(tmp_path: Path, broken: bool, allowed: list[str]) -> tuple[dict, list[dict]]:
    exe = _standin(tmp_path)
    (tmp_path / "toy.py").write_text(TOY)
    design = tmp_path / "design"
    design.mkdir()
    args = [str(tmp_path / "toy.py"), "--design", str(design), "--role", "firmware", "--stage", "rtl-design-creation", *(["--broken"] if broken else [])]
    mcp = tmp_path / "mcp.json"
    mcp.write_text(json.dumps({"mcpServers": {arm.MCP_NAME: {"command": sys.executable, "args": args, "env": {"PYTHONPATH": str(tmp_path)}}}}))
    argv = claude_cli.build_argv(system="s", prompt="p", model="claude-sonnet-5-5", output_format="stream-json", verbose=True, effort="medium",
                                 max_turns=20, mcp_file=mcp, allowed_tools=[f"mcp__{arm.MCP_NAME}__{t}" for t in allowed], exe=str(exe))
    p = subprocess.run(argv, capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    log = [json.loads(x) for x in (tmp_path / "out" / "calls.jsonl").read_text().splitlines()]
    return arm.parse_stream(p.stdout.splitlines(), None, "rtl-design-creation"), log


def test_it_answers_as_a_tested_version_with_a_plan_login(tmp_path):
    exe = str(_standin(tmp_path))
    assert claude_cli.version(exe).startswith(arm.ACCEPTED_CLI)
    assert claude_cli.login_source({"CLAUDE_CODE_OAUTH_TOKEN": "x"}, tmp_path, exe)["auth_method"] == "oauth_token"


def test_a_turn_reads_back_through_the_arms_own_reader(tmp_path):
    info, log = _turn(tmp_path, False, TOOLS)
    assert arm.mcp_fault(info["init"]) is None
    assert info["tools"]["write_file"] == 3 and info["tools"]["compile_firmware"] == 1     # two programs and the one refused write
    assert info["refused"] == {"role": 1} and info["result"]["num_turns"] == info["tool_calls"] + 1
    assert not [r for r in log if r.get("fault")], log


def test_a_server_that_does_not_start_is_what_the_arm_calls_a_fault(tmp_path):
    info, log = _turn(tmp_path, True, TOOLS)
    assert arm.mcp_fault(info["init"])["status"] == "failed"
    assert "invalid choice: 'firmware'" in next(r["fault"] for r in log if r.get("fault"))


def test_an_allowed_tool_the_server_does_not_serve_is_a_fault(tmp_path):
    _, log = _turn(tmp_path, False, [*TOOLS, "lint"])
    assert "not served: ['lint']" in next(r["fault"] for r in log if r.get("fault"))


def test_the_simulated_customer_replays_a_recorded_answer(tmp_path):
    exe = str(_standin(tmp_path))
    question = "What default value of HEARTBEAT_MS gives the slow, visible blink?"
    argv = claude_cli.build_argv(system="x\n--- specification ---\ny", prompt=json.dumps({"question": question}), model="m", exe=exe)
    p = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    assert parse_answer(json.loads(p.stdout)["result"])["answer"] == "500"


def test_the_verdict_fails_without_the_pause_or_with_a_fault(tmp_path):
    (tmp_path / "calls.jsonl").write_text(json.dumps({"kind": "server", "role": "firmware", "stage": "s", "fault": "x"}) + "\n")
    assert not rehearse.verdict(tmp_path, 2, True)["ok"]
    (tmp_path / "calls.jsonl").write_text("")
    assert rehearse.verdict(tmp_path, 2, True)["ok"]
    assert not rehearse.verdict(tmp_path, 0, False)["ok"]


def test_the_pause_is_read_from_the_run_record(tmp_path):
    run = tmp_path / "runs" / "r1"
    run.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({"paused": {"kind": "hardware approval"}}))
    assert rehearse.paused_at_approval(tmp_path / "runs", 0)
    assert not rehearse.paused_at_approval(tmp_path / "runs", (run / "summary.json").stat().st_mtime + 10)
    (run / "summary.json").write_text(json.dumps({"stop": "budget"}))
    assert not rehearse.paused_at_approval(tmp_path / "runs", 0)


@pytest.mark.parametrize("name", ["probes.yaml", "BRINGUP.md", "hw_checks.py", "test_mbv_console_hw.py"])
def test_the_stage_9_files_are_there(name):
    assert (ROOT / "tools/rehearsal/mbv_console/stage9" / name).is_file()


# ---- brief 463: planted faults -----------------------------------------------------------------------------------------------------------------

def _asked(tmp_path: Path, calls: list[tuple[str, str]]) -> tuple[dict, list[dict]]:
    """The verdict and the log of a ``--faults`` rehearsal whose stage 2 calls were these (role, message)."""
    import claude_standin as cs
    cfg = {"log": str(tmp_path / "calls.jsonl"), "faults": True}
    for role, message in calls:
        cs.Planted(cfg, ["--system-prompt", message, "-p", "p"], cs.Log(cfg["log"], role=role, stage="rtl-design-creation")).asked(role)
    f = tmp_path / "calls.jsonl"
    return rehearse.verdict_faults(tmp_path, 0, True), [json.loads(x) for x in f.read_text().splitlines()] if f.is_file() else []


FIRST = [(r, "write it") for r in ("model", "tests", "rtl", "firmware")]
MENDS = [("tests", "the bench passes parameters the top module does not have: BAUD_DIV_CYCLES. Pass"),
         ("tests", "the simulation was cut at its 240 s wall-clock limit before it finished.\n* planted_failure: AssertionError"),
         ("firmware", "A known-good program passes on this RTL, so look at the program\nE  console_tb.commands_match_the_model failed")]


def test_three_planted_faults_mended_by_the_right_roles_is_a_pass(tmp_path):
    v, _ = _asked(tmp_path, FIRST + MENDS)
    assert v["ok"] and v["mended_by"] == {"bench_mismatch": "tests", "bench_cut": "tests", "program": "firmware"}, v


@pytest.mark.parametrize("calls,why", [
    ([*FIRST, MENDS[0], MENDS[1], ("rtl", MENDS[1][1])], "program: sent to rtl"),
    ([*FIRST, MENDS[0], ("rtl", MENDS[1][1]), MENDS[1], MENDS[2]], "bench_cut: sent to rtl, which cannot mend it"),
    ([*FIRST, ("tests", "no seeded results"), *MENDS], "bench_mismatch: tests was asked and not told"),
    ([*FIRST, *MENDS, ("rtl", "again")], "after every planted fault was mended")])
def test_a_fault_sent_to_the_wrong_role_or_untold_fails_the_rehearsal(tmp_path, calls, why):
    v, _ = _asked(tmp_path, calls)
    assert not v["ok"] and any(why in f["fault"] for f in v["faults"]), v


def test_a_rehearsal_that_mends_nothing_fails(tmp_path):
    assert not _asked(tmp_path, FIRST)[0]["ok"]


def test_the_planted_files_hold_the_faults_still_open(tmp_path):
    import claude_standin as cs
    files, main_c = ROOT / "results/337b3_first_attempt/scripted/files/tests", ROOT / "pilots/337/mbv_console/ref/fw/main.c"
    p = cs.Planted({"log": str(tmp_path / "calls.jsonl"), "faults": True}, [], None)
    text = {"test_mbv_console_rtl.py": (files / "test_mbv_console_rtl.py").read_text(), "console_tb.py": (files / "console_tb.py").read_text(), "main.c": main_c.read_text()}
    changed = []
    for mended in ([], ["bench_mismatch"], ["bench_mismatch", "bench_cut"], [n for n, _, _ in cs.FAULTS]):
        p.state["mended"] = mended
        changed.append({n for n, t in text.items() if p.file_text(n, t) != t})
        compile(p.file_text("console_tb.py", text["console_tb.py"]), "console_tb.py", "exec")
    assert changed == [{"test_mbv_console_rtl.py", "main.c"}, {"console_tb.py", "main.c"}, {"main.c"}, set()]
