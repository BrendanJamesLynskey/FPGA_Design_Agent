"""The one place that builds and runs a headless ``claude -p`` call (brief 108).

Every Claude Code call in the repository (the sub-agent arm, the interview oracle, the spec tests, the DOC step, the
review judge, the RapidWright experiment) takes its argv from :func:`build_argv` and runs it through :func:`run`, so the
isolation flags and the environment are one definition. The gate test ``agent/tests/test_108_model_config.py`` fails when
any other file spells out a ``claude`` argv. The Max-plan token comes from ``agent.claude_code_arm.arm.oauth_token``
(an environment variable or a mode-600 file) and is never written to a record.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Sequence

EXE = "claude"


def build_argv(*, system: str, model: str, prompt: str | None = None, output_format: str = "json", verbose: bool = False,
               effort: str | None = None, max_turns: int = 1, mcp_file: Path | str | None = None,
               allowed_tools: Sequence[str] | None = None, strict_mcp: bool = True, exe: str = EXE) -> list[str]:
    """The argv of one isolated headless call: no built-in tools, no settings, no slash commands, nothing saved.

    ``prompt`` None means the prompt goes on standard input (the review judge). ``mcp_file`` adds ``--mcp-config``
    (with ``--strict-mcp-config``) and ``allowed_tools`` the ``--allowedTools`` list (the sub-agent arm)."""
    argv = [exe, "-p", *([prompt] if prompt is not None else []), "--output-format", output_format,
            *(["--verbose"] if verbose else []), "--system-prompt", system, "--tools", ""]
    if mcp_file is not None:
        argv += ["--mcp-config", str(mcp_file)]
    if strict_mcp:
        argv += ["--strict-mcp-config"]
    if allowed_tools is not None:
        argv += ["--allowedTools", *allowed_tools]
    argv += ["--permission-mode", "dontAsk", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
             "--model", model, *(["--effort", effort] if effort else []), "--max-turns", str(max_turns)]
    return argv


def redacted(argv: list[str], user_ref: str, system_ref: str) -> list[str]:
    """The argv as it is recorded: the user message and the system prompt (private) replaced by references to their hashes."""
    shown = list(argv)
    shown[2], shown[argv.index("--system-prompt") + 1] = user_ref, system_ref
    return shown


def available(exe: str = EXE) -> bool:
    return shutil.which(exe) is not None


def version(exe: str = EXE) -> str:
    return subprocess.run([shutil.which(exe) or exe, "--version"], capture_output=True, text=True).stdout.strip()


def _run_watched(argv: list[str], *, cwd: Path, env: dict[str, str], timeout: float, stdout_file: Path,
                 abort_check: Callable[[str], str | None], poll_s: float = 0.2) -> subprocess.CompletedProcess:
    """Brief 280: as :func:`run` with a stream file, but the stream is read while the call runs; when ``abort_check(text so far)`` returns a
    reason the process is terminated at once (killed after 5 s if it does not stop) and the result's ``aborted`` attribute is that reason."""
    import time
    Path(stdout_file).parent.mkdir(parents=True, exist_ok=True)
    err_path = Path(str(stdout_file) + ".stderr")
    t0, reason = time.monotonic(), None
    with open(stdout_file, "w") as fo, open(err_path, "w") as fe:
        proc = subprocess.Popen(argv, cwd=cwd, env=env, text=True, stdin=subprocess.DEVNULL, stdout=fo, stderr=fe)
        try:
            while proc.poll() is None:
                if time.monotonic() - t0 > timeout:
                    proc.kill()
                    proc.wait()
                    out = Path(stdout_file).read_text(errors="replace")
                    raise subprocess.TimeoutExpired("claude -p (argv withheld)", timeout, output=out, stderr=b"")
                fo.flush()
                reason = abort_check(Path(stdout_file).read_text(errors="replace"))
                if reason:
                    proc.terminate()
                    try:
                        proc.wait(5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                    break
                time.sleep(poll_s)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    p = subprocess.CompletedProcess(argv, proc.returncode, Path(stdout_file).read_text(errors="replace"),
                                    err_path.read_text(errors="replace"))
    err_path.unlink(missing_ok=True)
    p.aborted = reason                                      # type: ignore[attr-defined]
    return p


def run(argv: list[str], *, cwd: Path, env: dict[str, str], timeout: float, input: str | None = None,
        stdout_file: Path | None = None, abort_check: Callable[[str], str | None] | None = None) -> subprocess.CompletedProcess:
    """Run one call in its isolated working directory and environment (``arm.isolated_env``). Raises ``subprocess.TimeoutExpired``.

    ``stdout_file`` (brief 182): the stream is written to this file as the call runs, so the navigator's live console can follow it; the
    returned ``stdout`` is the file's text, as without it. ``abort_check`` (brief 280, needs ``stdout_file``): called with the stream so far
    while the call runs; a reason it returns stops the call at once (see :func:`_run_watched`)."""
    if abort_check is not None and stdout_file is not None and input is None:
        return _run_watched(argv, cwd=cwd, env=env, timeout=timeout, stdout_file=stdout_file, abort_check=abort_check)
    kw: dict = {"input": input} if input is not None else {"stdin": subprocess.DEVNULL}
    f = None
    try:
        if stdout_file is not None:
            Path(stdout_file).parent.mkdir(parents=True, exist_ok=True)
            f = open(stdout_file, "w")
            kw.update(stdout=f, stderr=subprocess.PIPE)
        else:
            kw["capture_output"] = True
        try:
            p = subprocess.run(argv, cwd=cwd, env=env, text=True, timeout=timeout, **kw)
        except subprocess.TimeoutExpired as e:        # its message would carry the whole argv, prompt included
            out = e.output
            if f is not None and out is None:
                f.flush()
                out = Path(stdout_file).read_text(errors="replace")
            raise subprocess.TimeoutExpired("claude -p (argv withheld)", e.timeout, output=out, stderr=e.stderr) from None
        if f is not None and p.stdout is None:
            f.flush()
            p.stdout = Path(stdout_file).read_text(errors="replace")
        return p
    finally:
        if f is not None:
            f.close()


def text_call(system: str, user: str, *, model: str, effort: str | None = None, timeout_s: float = 900,
              prefix: str = "fda_cc_") -> dict[str, Any]:
    """One tool-less single-turn call; returns the parsed ``--output-format json`` result (``{}`` when it was not JSON).
    Raises ``ArmBlocked`` when the CLI or the token is missing."""
    import json
    import tempfile

    from agent.claude_code_arm import arm
    from agent.graph.run import ArmBlocked
    if not available():
        raise ArmBlocked("the claude CLI is not on PATH")
    token = arm.oauth_token()
    if not token:
        raise ArmBlocked("CLAUDE_CODE_OAUTH_TOKEN is not set and the token file is missing")
    work = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        p = run(build_argv(system=system, prompt=user, model=model, effort=effort), cwd=work,
                env=arm.isolated_env(work, token), timeout=timeout_s)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {}
