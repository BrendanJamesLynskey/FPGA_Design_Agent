"""Brief 400: a prompt over ``ARGV_PROMPT_BYTES`` UTF-8 bytes goes to the CLI on standard input; a shorter one leaves the call unchanged."""
import sys

import pytest

from agent.models import claude_cli

# a stand-in for the CLI: prints its arguments after the script and what it read on standard input
ECHO = "import sys,json; d=sys.stdin.buffer.read(); print(json.dumps([sys.argv[1:], len(d), d.decode()[:5]]))"


def argv_for(prompt):
    return claude_cli.build_argv(system="s", prompt=prompt, model="m")


def test_at_and_over_the_limit():
    limit = claude_cli.ARGV_PROMPT_BYTES
    for n, long in ((limit - 1, False), (limit, False), (limit + 1, True)):
        a = argv_for("x" * n)
        out, data = claude_cli._route(a)
        assert (data is not None) is long
        if long:
            assert data == b"x" * n and out == a[:2] + a[3:]
        else:
            assert out == a


def test_bytes_not_characters():
    prompt = "\u00e9" * (claude_cli.ARGV_PROMPT_BYTES // 2 + 1)          # half as many characters as bytes
    _, data = claude_cli._route(argv_for(prompt))
    assert data == prompt.encode()


def test_short_and_standard_input_calls_are_unchanged():
    for a in (argv_for("hello"), claude_cli.build_argv(system="s" * 200_000, model="m")):
        assert claude_cli._route(a) == (a, None)


@pytest.mark.parametrize("watched", [False, True])
def test_both_start_paths_deliver_the_prompt(tmp_path, monkeypatch, watched):
    import json
    script = tmp_path / "echo.py"
    script.write_text(ECHO)
    prompt = "q" * 200_000                                  # more than one argument may hold
    argv = [sys.executable, "-p", prompt, "--model", "m"]
    real = claude_cli.subprocess.Popen

    def popen(a, **kw):                                     # run the stand-in in place of "claude", with the routed arguments
        return real([sys.executable, str(script), *a[1:]], **kw)

    monkeypatch.setattr(claude_cli.subprocess, "Popen", popen)
    kw = {"stdout_file": tmp_path / "out", "abort_check": lambda _: None} if watched else {}
    p = claude_cli.run(argv, cwd=tmp_path, env={}, timeout=60, **kw)
    args, n, head = json.loads(p.stdout)
    assert args == ["-p", "--model", "m"] and n == 200_000 and head == "qqqqq"
