"""The Claude Code arm (brief 05c): one sub-agent turn as one headless ``claude -p`` call, configured to approximate
a plain API call. The stage machine, gates, review pages and rewind are the same graph as the Deep Agents agent
(``agent.graph.run``); only :func:`run_subagent_cc` replaces ``run_subagent``.

Anthropic models only, on the owner's Max plan, through the documented headless CLI (not the Agent SDK; never
OpenRouter). Every flag below is in the CLI reference (https://code.claude.com/docs/en/cli-reference, read
2026-11-02, CLI 2.1.316):

``--print/-p``                 headless run.
``--output-format stream-json --verbose``   one JSON event per line (the init event lists tools, MCP servers, skills).
``--system-prompt``            REPLACES Claude Code's default system prompt with ours (the stage-machine prompt).
``--tools ""``                 disables every built-in tool (Bash, Read, Edit, Write, Glob, Grep, WebFetch, WebSearch,
                               Task...). The stage machine needs none: file access, lint, simulate, build, gates and
                               docs all come from our MCP tools, which carry the role jail and the audit log. No web.
``--mcp-config`` + ``--strict-mcp-config``  only our MCP server (05a: ``python -m agent.mcp_server``), no other.
``--allowedTools mcp__fda__<name>``   exactly the stage's tool names (permission rules).
``--permission-mode dontAsk``  anything not allowed is denied, never asked (headless, nobody to ask).
``--setting-sources ""``       load no user/project/local settings files.
``--disable-slash-commands``   no skills or commands.
``--no-session-persistence``   nothing saved to disk for resume.
``--model`` / ``--effort``     pinned model id and effort level.
``--max-turns``                the Deep Agents stage limit (stages.MACHINE limits.turns, less what the stage used).
Plus the environment: an empty ``HOME`` and ``CLAUDE_CONFIG_DIR`` (no user settings, CLAUDE.md, skills, hooks, MCP),
the working directory an empty temp directory outside the repo (no CLAUDE.md found by walking up), and
``CLAUDE_CODE_OAUTH_TOKEN`` from ``claude setup-token`` (the documented headless subscription login; ``--bare`` does
not read it, so it is not used).

Not available, nearest equivalent: no temperature control (Deep Agents uses 0.2); no ``--max-budget-usd`` use (it is
for API billing; the plan has no per-call cost); the wall cap is the subprocess timeout; there is no flag to turn off
context compaction (``--autocompact`` only sets its window).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from agent.core.session import ROOT
from agent.core.trace import Trace

PINNED_CLI = "2.1.316"
ACCEPTED_CLI = (PINNED_CLI, "2.1.317", "2.1.318", "2.1.319", "2.1.321")  # 05f: the CLI auto-updated; 2.1.317 accepted; 2.1.318 accepted 2026-11-04, 2.1.319 2026-11-08 and 2.1.321 2026-11-14 (MCP text check run each time); the version of every call is recorded
MCP_NAME = "fda"
TOKEN_FILE = Path.home() / ".config" / "fpga_design_agent" / "claude_code_oauth.env"
MODELS = {"haiku": "claude-haiku-5-5", "opus": "claude-opus-5-5"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")


def oauth_token() -> str | None:
    """CLAUDE_CODE_OAUTH_TOKEN from the environment or the mode-600 local file; never printed."""
    t = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    if t:
        return t.strip()
    try:
        if TOKEN_FILE.stat().st_mode & 0o077:
            raise ValueError(f"{TOKEN_FILE} must be readable by its owner only (chmod 600)")
        for line in TOKEN_FILE.read_text().splitlines():
            if line.startswith("CLAUDE_CODE_OAUTH_TOKEN="):
                return line.split("=", 1)[1].strip().strip("\"'") or None
    except FileNotFoundError:
        return None
    return None


def tool_ids(plan: dict[str, Any]) -> list[str]:
    """The MCP tool names Claude Code sees (``mcp__fda__<tool>``): the stage's core tools plus the role's file tools."""
    names = list(dict.fromkeys([*plan["file_tools"], *plan["core_tools"]]))
    return [f"mcp__{MCP_NAME}__{n}" for n in names]


#: the switches of the person who started the run that the tool server's own code, or a tool it starts, reads: handed on by name when set (brief 412; the
#: CLI starts the server without this process's environment, so a switch that is missing here is off in the graph and on in the role's tools).
#: agent/tests/test_412_refused.py compares the list with what that code reads. Never a key: the access key goes as a reference, below
SERVER_SWITCHES = (
    "FDA_TOOLS_FILE", "FDA_BOARDS_FILE", "FDA_KNOWLEDGE", "FDA_SKILL_INDEX_URL", "FDA_ALLOW_HOST_SANDBOX", "FDA_OSS_CAD",
    # brief 334: a Vivado build the model starts through this server records its heavy-slot wait (call_hints.slot_wait_s) only when it knows the slot's
    # prefix; 331's p6 r5 had slot_wait_s null on 28 of 46 call-hint lines because this server never got the variable
    "FDA_SLOT_PREFIX", "FDA_CALL_HINTS",
    "FDA_SEAL_HOST_TOOLS", "FDA_SEAL_RO", "FDA_SEAL_RW", "FDA_DEFAULT_DENY",       # brief 395
    # brief 412: what a check or a tool does
    "FDA_SIM_REASONS", "FDA_KNOWN_XDC", "FDA_STALE", "FDA_SIM_WALL_CAP_S", "FDA_VIVADO_WAIT_S", "FDA_VIVADO_POLL_S", "FDA_VIVADO_MAX", "FDA_DELAY_MODEL",
    "FDA_PREDICT_SHADOW", "FDA_RAPIDWRIGHT", "FDA_NO_SYSTEMD_CAP", "FDA_HEAVY_LOCK", "FDA_HEAVY_SLOT", "FDA_SKILLS_UNPINNED", "FDA_SKILL_EMBED",
    "FDA_WORK_MACHINE", "FDA_FW_HOST", "MEM_MAX", "MIN_AVAIL_GB", "HW_MIN_AVAIL_GB",
    # brief 412: where a person's setup keeps a tool or a file
    "FDA_PERMISSIONS_FILE", "FDA_DOCS_DIR", "FDA_LAB_FILE", "FDA_QUARTUS_ROOT", "FDA_QUARTUS_PGM_BIN", "FDA_GHDL", "FDA_FW_IMAGE", "FDA_RW_JAVA_HOME",
    "FDA_SOC_CACHE", "FDA_BD_COMPONENTS", "VIVADO",
    "HW_SERVER", "BOARD_LOCK", "PORT_VERILATORS", "MUTATE_PYTHON", "MUTATION_PYTHON", "RISCV_PREFIX", "XDG_CONFIG_HOME", "FASTEMBED_CACHE_PATH")


def mcp_config(rt, plan: dict[str, Any]) -> dict[str, Any]:
    """The strict MCP config: our server only, jailed to this role and stage, exposing only the stage's tools."""
    names = list(dict.fromkeys([*plan["file_tools"], *plan["core_tools"]]))
    env = {"PYTHONPATH": str(ROOT), "PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")}
    if getattr(rt, "run_dir", None):
        env["FDA_RUN_DIR"] = str(rt.run_dir)                      # brief 182: the live console: the server's tool runs leave console/<step>.log
    env.update({k: os.environ[k] for k in SERVER_SWITCHES if os.environ.get(k)})
    tf = Path.home() / ".config" / "fpga_design_agent" / "tools.yaml"
    env.setdefault("FDA_TOOLS_FILE", str(tf))
    if os.environ.get("FDA_ACCESS_KEY"):                          # brief 94: a reference, never the value, in the config file
        env["FDA_ACCESS_KEY"] = "${FDA_ACCESS_KEY}"
    if getattr(rt.cfg, "skill_routing", "off") != "off":        # brief 36: only when on, so the off path is unchanged
        env["FDA_SKILL_ROUTING"] = rt.cfg.skill_routing
    return {"mcpServers": {MCP_NAME: {
        "command": sys.executable,
        "args": ["-m", "agent.mcp_server", "--design", str(rt.design), "--board", rt.cfg.board,
                 "--role", plan["role"], "--stage", plan["stage"], "--tools", ",".join(names)],
        "env": env}}}


def cli_argv(rt, plan: dict[str, Any], mcp_file: Path, model: str, effort: str, max_turns: int) -> list[str]:
    from agent.models import claude_cli
    return claude_cli.build_argv(system=plan["system_prompt"], prompt=plan["user_message"], model=model, output_format="stream-json",
                                 verbose=True, effort=effort, max_turns=max_turns, mcp_file=mcp_file, allowed_tools=tool_ids(plan))


def isolated_env(home: Path, token: str) -> dict[str, str]:
    """Nothing from the user's environment but PATH: an empty HOME and config dir, the plan's token."""
    key = {"FDA_ACCESS_KEY": os.environ["FDA_ACCESS_KEY"]} if os.environ.get("FDA_ACCESS_KEY") else {}   # brief 94: only the MCP tools run, no shell
    return {**key, "PATH": os.environ.get("PATH", os.defpath), "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude"),
            "CLAUDE_CODE_OAUTH_TOKEN": token, "DISABLE_AUTOUPDATER": "1",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "LANG": os.environ.get("LANG", "C.UTF-8")}


def _add_split(split: dict[str, int], usage: dict) -> None:
    for key, name in (("input", "input_tokens"), ("output", "output_tokens"), ("cache_write", "cache_creation_input_tokens"),
                      ("cache_read", "cache_read_input_tokens")):
        split[key] += int(usage.get(name) or 0)


def _refusal_rule(body: Any) -> str | None:
    """The rule of a tool result our server refused (its structured result), or None for any other error."""
    try:
        r = json.loads(body)
    except (ValueError, TypeError):
        return None
    return str(r.get("rule")) if isinstance(r, dict) and r.get("refused") else None


def usage_from_streams(run_dir: Path) -> dict[str, Any]:
    """A run's token split and its tool calls by role, read again from the raw streams (``claude_code/<tag>.jsonl``) of the calls that
    ``claude_code_calls.jsonl`` charged (an aborted call is not charged; a text call without tools is in neither total). For checking a record against its logs."""
    split = {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
    tools: dict[str, dict[str, int]] = {}
    for line in (Path(run_dir) / "claude_code_calls.jsonl").read_text().splitlines():
        rec = json.loads(line)
        if rec.get("aborted"):
            continue
        if not isinstance(rec.get("tokens"), dict):          # a text call (no tools, no stream): not in the run's ``tokens`` either
            continue
        info = parse_stream((Path(run_dir) / "claude_code" / f"{rec['tag']}.jsonl").read_text().splitlines(), None, rec.get("stage") or "")
        for k, v in info["token_split"].items():
            split[k] += v
        mine = tools.setdefault(rec["role"], {})
        for k, v in info["tools"].items():
            mine[k] = mine.get(k, 0) + v
    return {"token_split": split, "tools_by_role": tools}


def parse_stream(lines: list[str], trace: Trace | None, stage: str, seconds: float = 0.0) -> dict[str, Any]:
    """Claude Code's stream-json -> the shared trace (05a format) and a summary. Cost is never reported by the
    plan: ``cost_usd`` is the string "unreported"; Claude Code's own estimate is kept as plan_cost_estimate_usd."""
    init, result, pending, served, seen = None, None, {}, set(), set()
    tokens = {"input": 0, "output": 0}
    n_tools = 0
    used: dict[str, int] = {}                # brief 374: the tools by name and the refusals by rule, for the run's records
    refused: dict[str, int] = {}
    split = {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
    usage_seen = False
    for line in lines:
        try:
            ev = json.loads(line)
        except (ValueError, TypeError):
            continue
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            init = ev
        elif t == "assistant":
            msg = ev.get("message") or {}
            u = msg.get("usage") or {}
            tin = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            tout = int(u.get("output_tokens") or 0)
            usage_seen = usage_seen or bool(u)
            # Real streams (2.1.316) split ONE API message into several assistant events (thinking, text, each
            # tool_use) that all repeat the same id and usage: count each message once.
            mid = msg.get("id")
            if mid is None or mid not in seen:
                seen.add(mid)
                tokens["input"] += tin
                tokens["output"] += tout
                _add_split(split, u)
                if msg.get("model"):
                    served.add(msg["model"])
                    if trace:
                        trace.model(msg["model"], {"input": tin, "output": tout}, "unreported", stage)
            for c in msg.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    pending[c["id"]] = (str(c.get("name", "")).removeprefix(f"mcp__{MCP_NAME}__"), c.get("input") or {})
                    n_tools += 1
                    name = pending[c["id"]][0]
                    used[name] = used.get(name, 0) + 1
        elif t == "user":
            for c in (ev.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("tool_use_id") in pending:
                    name, args = pending.pop(c["tool_use_id"])
                    body = c.get("content")
                    if isinstance(body, list):
                        body = "".join(x.get("text", "") for x in body if isinstance(x, dict))
                    rule = _refusal_rule(body) if c.get("is_error") else None
                    if rule:
                        refused[rule] = refused.get(rule, 0) + 1
                    if trace:
                        trace.tool(name, args, {"ok": not c.get("is_error"), "output": str(body)[:6000]}, stage)
        elif t == "result":
            result = ev
    ru = (result or {}).get("usage") or {}
    if ru:   # the result's usage is the run total (streamed per-message output counts are partial); it wins
        tokens = {"input": sum(int(ru.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens",
                                                              "cache_creation_input_tokens")),
                  "output": int(ru.get("output_tokens") or 0)}
        split = {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
        _add_split(split, ru)
    return {"token_split": split, "tools": used, "refused": refused, "init": init, "result": result, "tokens": tokens, "tool_calls": n_tools, "served_models": sorted(served),
            "usage_source": "result" if ru else ("assistant" if usage_seen else None)}     # brief 282: where the tokens came from; None = no usage event in the stream


def init_report(init: dict | None) -> dict[str, Any]:
    """What Claude Code says it loaded (evidence that no user config came in)."""
    i = init or {}
    return {k: i.get(k) for k in ("tools", "mcp_servers", "slash_commands", "skills", "plugins", "agents", "model",
                                  "permissionMode", "claude_code_version", "apiKeySource", "output_style") if k in i}


def mcp_fault(init: dict | None, allow_pending: bool = False) -> dict[str, Any] | None:
    """Brief 280: the first tool server the session init record says is not connected, as ``{"server", "status", "error", "servers"}``; None when
    every server is connected or the record is absent (no init event is a different problem, found when the call ends). Every server in the
    record is ours and required: the call is made with ``--strict-mcp-config``. Brief 282: ``allow_pending`` (``--allow-mcp-pending``) lets a
    server whose status is ``pending`` through; ``failed``, ``needs-auth``, ``disabled`` and any other status are still a fault."""
    servers = (init or {}).get("mcp_servers")
    if not isinstance(servers, list):
        return None
    rows = [{"server": str(s.get("name")), "status": str(s.get("status"))} for s in servers if isinstance(s, dict)]
    bad = [r for r in rows if r["status"] != "connected" and not (allow_pending and r["status"] == "pending")]
    if not bad:
        return None
    err = next((s.get("error") for s in servers if isinstance(s, dict) and str(s.get("name")) == bad[0]["server"] and s.get("error")), None)
    return {**bad[0], "error": str(err)[:300] if err else None, "servers": rows}


def mcp_fault_message(fault: dict[str, Any], interpreter: str | None = None, cli_version: str | None = None) -> str:
    """The plain message for the harness fault: the server, its status and the likely cause. Brief 282: a ``pending`` status gets its own text
    (the CLI version, what the status means, what to do), because the CLI sends no later status event that could say the server came up."""
    py = interpreter or sys.executable
    head = (f"the tool server {fault['server']!r} did not start (status {fault['status']!r}"
            + (f", error {fault['error']!r}" if fault.get("error") else "") + "). This is a fault of the harness, not of the design. ")
    if fault["status"] == "pending":
        return (head + f"'pending' means the CLI had not finished connecting the server when it wrote the session init record (Claude Code {cli_version or 'version unknown'}); "
                "that CLI writes no later status event, so the run cannot tell a server that is slow from one that never starts, and stops. "
                "Re-run the call; if it recurs, check with `python -m agent doctor` that the Python that starts the server "
                f"({py}) can import 'mcp' and 'agent', and report the CLI version. To let a run continue past `pending` (the model then finds out from its own "
                "tool calls whether the server is up), start it with --allow-mcp-pending.")
    return (head + f"Likely cause: the Python that starts the server ({py}) cannot import 'mcp' or 'agent' (a broken or wrong virtual environment, "
            "or the extras not installed). Check with `python -m agent doctor`, fix the environment, then resume the run.")


def _stream_fault(text: str, allow_pending: bool = False) -> str | None:
    """The abort check for a live stream: the reason when the init event is in the text so far and a server is not connected."""
    for line in text.splitlines():
        if '"mcp_servers"' not in line:
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            f = mcp_fault(ev, allow_pending)
            return f"{f['server']}:{f['status']}" if f else None
    return None


def _stream_fault_allow_pending(text: str) -> str | None:
    return _stream_fault(text, True)


def aborted_usage(info: dict[str, Any]) -> dict[str, Any]:
    """Brief 282: what an aborted call cost, from the stream it left. ``tokens`` and ``plan_cost_estimate_usd`` are the numbers the stream shows
    (the result event's run total, else the assistant events' own usage) or None, never 0, when no usage event came before the abort; ``why_null``
    says why. The estimate is Claude Code's own (the arm computes no cost from tokens); it needs a result event. The visit stays uncharged."""
    src = info.get("usage_source")
    est = (info.get("result") or {}).get("total_cost_usd")
    out: dict[str, Any] = {"source": src, "tokens": dict(info["tokens"]) if src else None, "plan_cost_estimate_usd": est}
    why = []
    if not src:
        why.append("no usage event (assistant message or result) was in the stream before the call was ended: the CLI ended the init record and nothing more")
    if est is None:
        why.append("no result event, so Claude Code reported no cost estimate" if not info.get("result") else "the result event carried no total_cost_usd")
    out["why_null"] = "; ".join(why) or None
    return out


_TAG_LOCK = threading.Lock()


def run_subagent_cc(rt, plan: dict[str, Any]) -> dict[str, str]:
    """One sub-agent turn through ``claude -p``. Raises ArmBlocked when it cannot run at all."""
    from agent.access import require_or_exit
    require_or_exit("claude_code_arm")
    from agent.graph.run import ArmBlocked, drop_superseded
    from agent.graph import role_start
    from agent.models import claude_cli
    if not claude_cli.available():
        raise ArmBlocked("the claude CLI is not on PATH")
    ver = claude_cli.version()
    if not ver.startswith(ACCEPTED_CLI):
        raise ArmBlocked(f"Claude Code {ver!r} is not a tested version {ACCEPTED_CLI}")
    token = oauth_token()
    if not token:
        raise ArmBlocked("CLAUDE_CODE_OAUTH_TOKEN is not set and the token file is missing (owner: run "
                         f"`claude setup-token`, save it to {TOKEN_FILE}, chmod 600)")
    rt.meter.check()
    lim = plan["limits"]
    left = max(1, int(plan["turns_left"]) if "turns_left" in plan else int(lim.get("turns", 30) - rt.meter.stage["turns"]))
    wall = max(30.0, float(lim.get("seconds", 1800)) - rt.meter.stage["seconds"])
    before = {str(p): p.stat().st_mtime for p in rt.design.rglob("*") if p.is_file()}
    tests_before = [p for d in ("tests", "verif") for p in sorted((rt.design / d).rglob("*"))
                    if p.is_file() and "__pycache__" not in p.parts and p.name != "__init__.py"] \
        if plan["role"] == "tests" and not plan.get("repair") else []     # 05g: a repair edits; it never deletes
    out_dir = rt.run_dir / "claude_code"
    out_dir.mkdir(exist_ok=True)
    with _TAG_LOCK:                                              # brief 265: two lanes call at once: the number is taken and the file claimed under one lock
        n = len(list(out_dir.glob("*.jsonl"))) + 1
        tag = f"{n:03d}_{plan['role']}_{plan['stage']}"
        (out_dir / f"{tag}.jsonl").touch()
    work = Path(tempfile.mkdtemp(prefix="fda_cc_"))              # HOME, config dir and cwd: all empty, outside the repo
    mcp_file = work / "mcp.json"
    mcp_file.write_text(json.dumps(mcp_config(rt, plan)))
    # 05f: the model and effort of this role (plan), else the run's single arm settings; effort None = the CLI default
    model = plan.get("model") or rt.cfg.cc_model
    effort = plan["effort"] if "effort" in plan else rt.cfg.cc_effort
    argv = cli_argv(rt, plan, mcp_file, model, effort, left)
    shown = claude_cli.redacted(argv, f"<user message: sha256 in {out_dir.name}/{tag}.prompt.json>",
                                f"<system prompt: sha256 in {out_dir.name}/{tag}.prompt.json>")
    (out_dir / f"{tag}.argv.json").write_text(json.dumps(shown, indent=1))
    # brief 99: the prompts are private; a record keeps their hashes and the pin, not the text
    from agent.core import prompts as _prompts
    (out_dir / f"{tag}.prompt.json").write_text(json.dumps(
        _prompts.record(user_message=plan["user_message"], system_prompt=plan["system_prompt"]), indent=1))
    t0, timed_out = time.time(), False
    from agent.core import console as _console           # brief 182: the live console follows the stream as it is written
    live = _console.begin(rt.run_dir, f"model: {plan['role']}", tag, kind="claude_stream", stage=plan["stage"])
    try:
        p = claude_cli.run(argv, cwd=work, env=isolated_env(work, token), timeout=wall, stdout_file=live,
                           abort_check=_stream_fault_allow_pending if getattr(rt.cfg, "allow_mcp_pending", False) else _stream_fault)           # brief 280, 282: a tool server that did not start ends the call at once
        out, err = p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        timed_out = True
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = ""
    finally:
        shutil.rmtree(work, ignore_errors=True)
    role_start.launched()                                        # brief 400: the process ran
    secs = round(time.time() - t0, 1)
    _console.end(rt.run_dir, tag, secs)
    lines = out.splitlines()
    trace = Trace(rt.run_dir / "trace.jsonl", harness="claude_code")
    info = parse_stream(lines, trace, plan["stage"], secs)
    res = info["result"] or {}
    (out_dir / f"{tag}.jsonl").write_text("\n".join(lines) + "\n")
    fault = mcp_fault(info["init"], getattr(rt.cfg, "allow_mcp_pending", False))
    if fault:                                                    # brief 280: before the turns, tokens or the role's message are counted
        from agent.graph.run import HarnessFault
        msg = mcp_fault_message(fault, cli_version=ver)
        used = aborted_usage(info)                               # brief 282: what the aborted call cost, when the stream shows it; the meter is not charged
        with (rt.run_dir / "claude_code_calls.jsonl").open("a") as f:
            f.write(json.dumps({"tag": tag, "role": plan["role"], "stage": plan["stage"], "harness_fault": {**fault, "message": msg}, "aborted": True,
                                "turns": 0, "tool_calls": 0, "tokens": used["tokens"], "cost_usd": "unreported", "aborted_usage": used,
                                "plan_cost_estimate_usd": used["plan_cost_estimate_usd"], "claude_code_version": ver, "wall_s": secs, "init": init_report(info["init"]), "stderr_tail": err[-500:]}) + "\n")
        raise HarnessFault(msg, {"role": plan["role"], "server": fault["server"], "server_status": fault["status"], "message": msg,
                                 "interpreter": sys.executable, "call": tag, "wall_s": secs, "aborted": True, "aborted_usage": used})
    text = str(res.get("result", ""))
    from agent.graph.run import record_role_message
    record_role_message(rt, plan["role"], text if not res.get("is_error") else "")      # brief 82P6 (P3)
    from agent.core import model_faults                       # brief 317: a usage or rate limit, an overloaded reply, a call that hung: the model service's, not the design's
    mfault = model_faults.classify(res, text, err, timed_out, not info["tool_calls"] and not (info["tokens"]["input"] + info["tokens"]["output"]))
    if mfault is None and res.get("is_error") and any(k in text.lower() + err.lower() for k in ("login", "authenticat", "oauth", "401")):
        raise ArmBlocked("Claude Code could not authenticate: " + text[:200])
    turns = int(res.get("num_turns") or 0)
    rt.meter.add_turns(turns, info["tokens"]["input"] + info["tokens"]["output"])     # brief 265: under the meter's lock
    rec = {"tag": tag, "role": plan["role"], "stage": plan["stage"], "model_requested": model,
           "models_served": info["served_models"], "effort": effort or "cli-default", "claude_code_version": ver,
           "turns": turns, "max_turns": left, "tool_calls": info["tool_calls"], "wall_s": secs, "timed_out": timed_out,
           "subtype": res.get("subtype"), "is_error": res.get("is_error"), "tokens": info["tokens"],
           "cost_usd": "unreported", "plan_cost_estimate_usd": res.get("total_cost_usd"),
           "token_split": info["token_split"], "tools": info["tools"], "refused": info["refused"],
           "init": init_report(info["init"]), "stderr_tail": err[-500:], **({"harness_fault": mfault} if mfault else {})}
    from agent.models.config import ROLE_PURPOSE
    ent = rt.resolver.entry(ROLE_PURPOSE[{"firmware": "rtl", "blocktests": "tests"}.get(plan["role"], plan["role"])], plan["stage"])           # brief 108: which table entry made this call
    rec.update(purpose=ent.purpose, endpoint=ent.endpoint, entry_hash=ent.hash, table_hash=rt.resolver.table.hash)
    with (rt.run_dir / "claude_code_calls.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")
    rt.resolver.log_text_call(ent, secs, tokens=info["tokens"]["input"] + info["tokens"]["output"])
    if mfault:                                                   # brief 317: stop at once; the visit is given back by the node (visits_charged 0), the tokens are in the meter
        from agent.graph.run import HarnessFault
        raise HarnessFault(mfault["message"], {"role": plan["role"], "cause": mfault["cause"], "message": mfault["message"], "call": tag, "wall_s": secs,
                                               "model": model, "claude_code_version": ver})
    written = {str(p.relative_to(rt.design)): "" for p in rt.design.rglob("*")
               if p.is_file() and "build" not in p.parts and "__pycache__" not in p.parts
               and p.stat().st_mtime > before.get(str(p), 0)}
    if tests_before and written:
        from agent.graph.roles import RoleJail
        drop_superseded(rt.design, RoleJail(rt.session.jail, "tests"), tests_before, written)
    return written
