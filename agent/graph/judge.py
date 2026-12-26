"""``--judge on`` (brief 390): two fresh reads of a stage-2 visit, each a tool-less model call over a folder made for it. docs/judge.md.

- The **design read**, once the design's own tests and hard checks pass: the request and the customer's statements against the RTL and the
  constraints (comments blanked). It never sees the plan, the specification, the model, the tests or a gate result. A statement it reads as
  not followed goes to the Verifier, which is given that statement's words and nothing of the read's, and writes a test for it alone.
- The **bench read**, whenever the bench has run: the request against the agent's own tests and model. It never sees the RTL, and what it
  finds never goes to the Designer.

The judge passes and fails nothing: only a test does. A read that does not answer, answers something else than it was asked for or runs into a
limit is recorded as "not judged" and the run goes on. Records are kept in ``<run>/judge/``, outside the design, where no role can read.
Nothing here runs when the switch is off."""

from __future__ import annotations

import ast
import hashlib
import html
import io
import json
import re
import shutil
import time
import tokenize
from pathlib import Path
from typing import Any

import yaml

from agent.core import cut
from agent.core.prompts import load as _p
from agent.graph import requirement_record, switches
from flow import customer_ledger, py_scan, sources

PURPOSE = "judge"
PROMPTS = ("graph/judge/design_system", "graph/judge/bench_system", "graph/judge/test_note", "graph/judge/test_fix", "graph/judge/bench_note")
#: reads of each kind a run may make; findings tested per design read; repairs of a test that does not run
MAX_ROUNDS = 2
MAX_TESTS_PER_ROUND = 5
TEST_REPAIRS = 1
TEST_CAP_S = 600
FILE_BYTES = 60_000
ASKS = 2                  # an answer that cannot be read is asked for once more
UNANSWERED = "the reader did not answer"
VERDICTS = ("followed", "not_followed", "cannot_tell", "no_requirement")
BENCH_KINDS = ("beyond_request", "unsettled_guess")

FAILS = "its test fails: sent to the Designer"
REPAIRED = "repaired: its test passes now"
CLOSED = "its test passes; the case named was not shown to be covered"      # brief 411: the test may not drive the case the read named
CLOSED_BEFORE_411 = "closed: its test passes on the design as read"         # the same status in the record of an older run
NO_TEST = "no test can express it: for you to check"
REFUSED = "not tested: the source scan refused its test: for you to check"      # brief 412
OPEN_FAILS = "open: its test still fails, for you to decide"      # brief 396: the test is out of the gate (agent/graph/judge_settle.py)


def on(cfg: Any) -> bool:
    return getattr(cfg, "judge", "off") == "on"


def refusals(cfg: Any) -> list[str]:
    """Why a run cannot start with ``--judge on`` (empty: it can). Until the pinned prompts include the judge's, this is one of the reasons."""
    if not on(cfg):
        return []
    why = []
    if tuple(cfg.services) != ("req", "design", "verif"):
        why.append("--judge on needs all three services (a finding becomes the Verifier's test and the Designer's repair)")
    if getattr(cfg, "concurrency", "off") != "off":
        why.append("--judge on cannot run with --concurrency on (not built or tested with its snapshots)")
    try:
        for name in PROMPTS:
            _p(name)
    except Exception as e:                                   # noqa: BLE001
        why.append(f"--judge on needs its private prompts, which the pinned knowledge commit does not give: {e}")
    return why


# ---- records ----------------------------------------------------------------------------------------------------------------------

def folder(rt: Any) -> Path:
    return Path(rt.run_dir) / "judge"


def load_state(rt: Any) -> dict:
    try:
        return json.loads((folder(rt) / "state.json").read_text())
    except (OSError, ValueError):
        return {"design_reads": 0, "bench_reads": 0, "design_key": None, "bench_key": None, "findings": [], "bench": [], "reads": []}


def save_state(rt: Any, st: dict) -> None:
    folder(rt).mkdir(parents=True, exist_ok=True)
    (folder(rt) / "state.json").write_text(json.dumps(st, indent=1) + "\n")
    (folder(rt) / "findings.html").write_text(_full_html(st))
    _record_doubts(rt, st)


def untested(st: dict) -> list[dict]:
    """Brief 416: findings against a statement of the customer's that no test judged: refused, broken, not expressible, or never written."""
    return [f for f in st["findings"] if f["status"] not in (FAILS, REPAIRED, CLOSED, CLOSED_BEFORE_411, OPEN_FAILS)]


def _record_doubts(rt: Any, st: dict) -> None:
    """The design's own copy of the untested findings, which the requirements report and the handover read. Never raises."""
    design = getattr(rt, "design", None)
    if design is None:
        return
    try:
        from flow import requirements_report as RR
        RR.record_doubts(Path(design), [{"id": f["id"], "statement": f["statement"], "status": f["status"] or "not tested",
                                          "tested": f["status"] == OPEN_FAILS} for f in [*untested(st), *open_failing(st)]])
    except Exception as e:                                    # noqa: BLE001 (the judge must never stop a run)
        _log(rt, "judge_error", error=f"doubts: {type(e).__name__}: {e}"[:300])


def _log(rt: Any, event: str, **kw: Any) -> None:
    from agent.graph.run import log_routing_event
    log_routing_event(rt, event, **kw)


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---- what a read is given ----------------------------------------------------------------------------------------------------------

def blank_python_comments(text: str) -> str:
    """Comments and docstrings blanked, line numbers kept. A file that does not parse is given as it is."""
    try:
        lines = text.split("\n")
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                row, col = tok.start
                lines[row - 1] = lines[row - 1][:col].rstrip()
        for node in ast.walk(ast.parse("\n".join(lines))):
            body = getattr(node, "body", None)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and body:
                first = body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                    for i in range(first.lineno - 1, first.end_lineno):
                        lines[i] = ""
        return "\n".join(lines)
    except (SyntaxError, ValueError, tokenize.TokenError, IndexError):
        return text


def _blank_hdl(path: Path) -> str:
    lang = "vhdl" if sources.language(path) == "vhdl" else "sv"
    return sources.strip_comments(path.read_text(errors="replace"), lang)


def _blank_tcl(text: str) -> str:
    return "\n".join("" if line.lstrip().startswith("#") else re.sub(r";\s*#.*$", "", line) for line in text.split("\n"))


def statements(design: Path, state: dict) -> list[dict]:
    """The customer's numbered statements: the request's, then the answers the customer gave (``flow/customer_ledger.py``)."""
    led = customer_ledger.load_ledger(design)
    if not led:
        sm = design / "spec.md"
        led = customer_ledger.build_ledger(sm.read_text(errors="replace") if sm.is_file() else "",
                                           list((state.get("interview") or {}).get("questions") or []))
    return [e for e in led.get("entries") or [] if str(e.get("text") or "").strip()]


def _common(design: Path, items: list[dict]) -> dict[str, str]:
    req = (design / "spec.md").read_text(errors="replace") if (design / "spec.md").is_file() else ""
    rows = "".join(f"{e['id']}\t{e['source']}\t{' '.join(str(e['text']).split())}\n" for e in items)
    return {"request.md": req, "statements.tsv": "id\tsource\ttext\n" + rows}


def design_files(rt: Any, items: list[dict]) -> dict[str, str]:
    """Everything the design read gets, by path in its folder."""
    from agent.graph.spectest import DATA_INLINE_BYTES
    design, root = rt.design, rt.session.root
    out = _common(design, items)
    rtl = [p for p in sorted((design / "rtl").rglob("*")) if p.is_file() and sources.language(p)] if (design / "rtl").is_dir() else []
    for p in rtl:
        out[str(p.relative_to(design))] = _blank_hdl(p)
    for name in ("design.xdc", "design.sdc"):
        if (design / name).is_file():
            out[name] = _blank_tcl((design / name).read_text(errors="replace"))
    from flow.softcpu import agent as soc_agent
    if soc_agent.is_soc(design):                             # the program of a supplied processor is part of what was delivered
        for p in sorted((design / "fw").rglob("*")):
            if p.is_file():
                out[str(p.relative_to(design))] = _blank_hdl(p)
    if (design / "data").is_dir():
        for p in sorted(x for x in (design / "data").rglob("*") if x.is_file() and x.name in out["request.md"]):    # only what the request names
            text = p.read_text(errors="replace")
            if len(text) > DATA_INLINE_BYTES:
                text = "\n".join(text.splitlines()[:20]) + f"\n[cut here: the file has {p.stat().st_size} bytes]\n"
            out[str(p.relative_to(design))] = text
    if switches.on(rt.cfg, "record") and (text := requirement_record.judge_file(design, out["request.md"] + out["statements.tsv"])):
        out["open_points.txt"] = text                        # brief 396: a reading a role says it chose is never settled by RTL and model agreeing
    if re.search(r"(?i)\bmaster\s+(xdc|constraint)", out["request.md"]):
        for p in sorted((root / "boards" / str(rt.cfg.board)).glob("*Master.xdc"))[:1]:
            out[f"board/{p.name}"] = p.read_text(errors="replace")
    return out


def _bench_sources(design: Path) -> list[Path]:
    """The agent's own bench: its tests, verification files and reference model. The tests written for the judge's findings are left out."""
    found = []
    for d in ("tests", "verif"):
        if (design / d).is_dir():
            found += [p for p in sorted((design / d).rglob("*")) if p.is_file() and "__pycache__" not in p.parts
                      and not p.name.startswith(("test_judge_", "judge_"))]
    return found + ([design / "model.py"] if (design / "model.py").is_file() else [])


def bench_files(rt: Any, items: list[dict]) -> dict[str, str]:
    """Everything the bench read gets. No RTL, no constraints."""
    design = rt.design
    out = _common(design, items)
    try:
        spec = yaml.safe_load((design / "spec.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        spec = {}
    rows = []
    for q in spec.get("resolved_questions") or []:
        if isinstance(q, dict):
            said = "answered by the customer" if q.get("status") == "answered" else "NOT answered by the customer; the agent's own default"
            rows.append(f"- {' '.join(str(q.get('question') or q.get('text') or '').split())}\n  [{said}] {' '.join(str(q.get('answer') or '').split())}")
    out["questions.txt"] = "\n".join(rows) or "(no question was put to the customer)"
    for p in _bench_sources(design):
        text = p.read_text(errors="replace")[:FILE_BYTES]
        if p.suffix == ".py":
            text = blank_python_comments(text)
        elif sources.language(p):
            text = sources.strip_comments(text, "vhdl" if sources.language(p) == "vhdl" else "sv")
        out[str(p.relative_to(design))] = text
    return out


def _key(files: dict[str, str]) -> str:
    return _sha(json.dumps({k: v for k, v in files.items() if k not in ("request.md", "statements.tsv", "questions.txt")}, sort_keys=True).encode())


def stage_folder(rt: Any, name: str, files: dict[str, str]) -> tuple[Path, str]:
    """The read's folder, written afresh, and the message made **from the folder alone**: what is listed there is what was sent."""
    top = folder(rt) / name
    shutil.rmtree(top, ignore_errors=True)
    for rel, text in files.items():
        p = top / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    parts = []
    for p in sorted(x for x in top.rglob("*") if x.is_file()):
        rel, text = str(p.relative_to(top)), p.read_text(errors="replace")
        if rel not in ("request.md", "statements.tsv", "questions.txt", "open_points.txt"):
            text = "\n".join(f"{i:4d}  {line}" for i, line in enumerate(text.split("\n"), 1))
        parts.append(f"=== {rel} ===\n{text}")
    return top, "\n\n".join(parts)


# ---- the call ----------------------------------------------------------------------------------------------------------------------

class NotJudged(Exception):
    pass


def _unanswered(why: str) -> NotJudged:
    return NotJudged(f"{UNANSWERED}: {why}")


def _json_of(reply: str) -> dict:
    text = (reply or "").strip()
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise _unanswered("malformed answer: no JSON object" if text else "an empty reply")
    try:
        d = json.loads(text[a:b + 1])
    except ValueError:
        raise _unanswered("malformed answer: the JSON does not parse") from None
    if not isinstance(d, dict):
        raise _unanswered("malformed answer: not a JSON object")
    return d


def _place(r: dict) -> tuple[str, int]:
    line = r.get("line")
    line = line[0] if isinstance(line, list) and line else line
    try:
        line = int(line)
    except (TypeError, ValueError):
        line = 0
    return str(r.get("file") or "")[:200], line


def parse_design(reply: str, items: list[dict]) -> list[dict]:
    """One verdict for every statement, exactly; anything else is no judgement at all."""
    rows = _json_of(reply).get("verdicts")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise _unanswered("malformed answer: no list of verdicts")
    ids = [str(r.get("id")) for r in rows]
    if sorted(ids) != sorted(e["id"] for e in items):
        raise _unanswered(f"malformed answer: {len(ids)} verdicts for {len(items)} statements, or for other statements")
    if bad := [r for r in rows if r.get("verdict") not in VERDICTS]:
        raise _unanswered(f"malformed answer: unknown verdict {str(bad[0].get('verdict'))[:40]!r}")
    return rows


def parse_bench(reply: str) -> list[dict]:
    rows = _json_of(reply).get("findings")
    if not isinstance(rows, list) or not all(isinstance(r, dict) and r.get("kind") in BENCH_KINDS and str(r.get("what") or "").strip() for r in rows):
        raise _unanswered("malformed answer: no list of findings, or a finding without a known kind and text")
    return rows


def _call(rt: Any, label: str, system: str, user: str, used: dict) -> str:
    """One tool-less call by the ``judge`` purpose. Its turns, tokens and cost count in the run's meter and are written into ``used``."""
    from agent.graph.llm import BudgetExceeded
    try:
        rt.meter.check()
    except BudgetExceeded as e:
        raise NotJudged(f"a limit was reached before the read: {e}") from None
    log = Path(rt.run_dir) / "claude_code_calls.jsonl"
    before = len(log.read_text().splitlines()) if log.is_file() else 0

    def counted(r: Any) -> None:                             # a chat endpoint: the reply itself is what the meter counts
        rt.meter.add(r)
        used.update(turns=1, tokens=r.prompt_tokens + r.completion_tokens, cost_usd=r.cost)
    t0 = time.monotonic()
    try:
        e = rt.resolver.entry(PURPOSE, rt.session.stage)
        used.update(model=e.model, effort=e.options.get("effort"), endpoint=e.endpoint)
        llm = rt.judge_llm or rt.resolver.text(PURPOSE, rt.session.stage, label=label, claude_log=log, on_reply=counted)
        reply = llm(system, user)
    except Exception as ex:                                  # noqa: BLE001 (a timeout, no login, a budget, a refused endpoint: all "not judged")
        if type(ex).__name__ == "TimeoutExpired":
            raise _unanswered("no answer within the time limit") from None
        raise _unanswered(f"{type(ex).__name__}: {str(ex)[:200]}") from None
    finally:
        used["seconds"] = round(time.monotonic() - t0, 1)
        rows = [json.loads(x) for x in log.read_text().splitlines()[before:]] if log.is_file() else []
        if mine := [r for r in rows if r.get("tag") == label]:       # a Claude Code call: the meter has not seen it yet
            r = mine[-1]
            turns = int(r.get("turns") or 1)
            rt.meter.add_turns(turns, int(r.get("tokens") or 0))
            used.update(turns=turns, tokens=r.get("tokens"), plan_cost_estimate_usd=r.get("plan_cost_estimate_usd"), is_error=r.get("is_error"))
    if used.get("is_error"):
        raise _unanswered("the call ended in an error (its own limit, or the service): " + " ".join(str(reply).split())[:160])
    return reply


def _read(rt: Any, st: dict, kind: str, files: dict[str, str], parse) -> list[dict] | None:
    """Stage the folder, make the call, parse. None: not judged (recorded with the reason)."""
    n = st[f"{kind}_reads"] + 1
    st[f"{kind}_reads"], st[f"{kind}_key"] = n, _key(files)
    top, user = stage_folder(rt, f"{kind}_r{n}", files)
    rec = {"kind": kind, "round": n, "status": "read", "why": "",
           "files": {str(p.relative_to(top)): _sha(p.read_bytes()) for p in sorted(top.rglob("*")) if p.is_file()}}
    rows, asked = None, []
    try:
        system = _p(f"graph/judge/{kind}_system")
        for k in range(ASKS):
            used: dict = {}
            asked.append(used)
            reply = _call(rt, f"judge_{kind}", system, user, used)      # a call that fails is not asked again
            (folder(rt) / f"{kind}_r{n}.reply{k + 1 if k else ''}.txt").write_text(reply)
            try:
                rows = parse(reply)
                break
            except NotJudged:                                           # the reply cannot be read: the same question once more
                if k + 1 == ASKS:
                    raise
    except NotJudged as e:
        rec.update(status="not judged", why=str(e))
    except Exception as e:                                    # noqa: BLE001 (a prompt, a disk: the run goes on, and says so)
        rec.update(status="not judged", why=f"{type(e).__name__}: {str(e)[:200]}")
    rec["asked"] = sum("seconds" in u for u in asked)
    for u in asked:                                           # the cost of every ask is the read's cost
        for key, value in u.items():
            add = key in ("seconds", "turns", "tokens", "cost_usd", "plan_cost_estimate_usd") and isinstance(value, (int, float))
            rec[key] = round(rec.get(key, 0) + value, 6) if add else value
    st["reads"].append(rec)
    with (folder(rt) / "reads.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")
    _log(rt, "judge_read", read=kind, round=n, status=rec["status"], why=rec["why"][:200])
    return rows


# ---- a finding's test ---------------------------------------------------------------------------------------------------------------

def _tree(design: Path) -> dict[str, bytes]:
    out = {}
    for d in ("tests", "verif"):
        if (design / d).is_dir():
            out.update({str(p.relative_to(design)): p.read_bytes() for p in (design / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts})
    for name in ("hw_checks.py", "model.py"):
        if (design / name).is_file():
            out[name] = (design / name).read_bytes()
    return out


def _keep_only(design: Path, before: dict[str, bytes], allowed: tuple[str, ...]) -> list[str]:
    """Undo everything the Verifier's turn did to the bench besides the files of this one finding."""
    now, undone = _tree(design), []
    for rel in sorted(set(before) | set(now)):
        if rel in allowed or before.get(rel) == now.get(rel):
            continue
        if rel in before:
            (design / rel).parent.mkdir(parents=True, exist_ok=True)
            (design / rel).write_bytes(before[rel])
        else:
            (design / rel).unlink()
        undone.append(rel)
    return undone


def _verifier_turn(rt: Any, state: dict, note: str, allowed_files: tuple[str, ...]) -> str:
    """One Verifier call for a finding. Returns why it was cut short (brief 416: ``run.cut_short``), "" when it ended by itself."""
    from agent.graph import run as gr
    fmt = {"board": rt.cfg.board, "name": rt.cfg.name, "stage": 2, "stage_name": rt.session.stage, "allowed": ", ".join(gr.MACHINE[2].tools),
           "fails": "none", "note": "none", "design_rel": str(rt.design.relative_to(rt.session.root)), "no_shell": rt.cfg.no_shell, "hdl": rt.cfg.hdl}
    conv = gr.tests_conventions_text(fmt)
    if gr.transport_of(rt) == "jtag_bus":
        conv += gr.JTAG_NOTE.replace("{design_rel}", fmt["design_rel"])
    before = _tree(rt.design)
    mark = gr.turn_mark(rt)
    try:
        gr.run_writing_role(rt, "tests", gr.role_prompt("tests", rt.cfg.board).format(**fmt) + note + conv, gr.role_allowed("tests", 2), True)
        return gr.cut_short(rt, "tests", mark)
    finally:
        if undone := _keep_only(rt.design, before, allowed_files):
            _log(rt, "judge_test_turn_changes_undone", files=undone[:12])


def run_test(rt: Any, rel: str) -> tuple[str, dict | None, str]:
    """One test file alone: ``("pass"|"fail"|"broken", first failure, text)``. Only an assertion that failed in a simulation that ran is a fail:
    a build that stops, or any other error, says nothing about the design (the ordinary classifier calls what it does not know an RTL fault).
    ``"refused"``: the source scan of ``simulate`` refuses the design's files, this test among them or not, and nothing was run (brief 412)."""
    from agent.core import cocotb_lint
    from agent.core.tools import PY, first_failure, scan_sources
    from agent.graph.repair import classify_sim
    from flow.softcpu import agent as soc_agent
    design, root = rt.design, rt.session.root
    path = design / rel
    if bad := scan_sources(rt.session, python=True, hdl=True):
        return "refused", None, "refused: calls that reach outside the simulator or tool:\n" + "\n".join(bad)
    if found := cocotb_lint.unbounded_waits(path):
        return "broken", None, cocotb_lint.refusal_text(found, design)
    if cocotb_lint.no_assertion_bench(path):
        return "broken", None, "the test asserts nothing, so it passes whatever the design does"
    if soc_agent.is_soc(design):
        fw = soc_agent.prepare_sim(design, root)
        if not fw["ok"]:
            return "broken", None, "the processor's program does not compile: " + str(fw.get("errors"))[:600]
    work = design / "build" / "judge_sim"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    argv = [PY, str(root / "flow" / "sim_watchdog.py"), "--limit", str(TEST_CAP_S), "--stall", str(TEST_CAP_S), "--root", str(root),
            "--progress", str(work / "progress.json"), "--", PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(path.relative_to(root))]
    r = rt.session.runner.run("simulate", argv, root, {"SIM": "icarus", "FDA_SIM_RESULTS_DIR": str((work / "results").relative_to(root))},
                              timeout=TEST_CAP_S + 90)
    text = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        if re.search(r"\b[1-9]\d* passed", text):
            return "pass", None, cut.log(text)
        return "broken", None, "no test ran:\n" + cut.log(text)
    ff = first_failure(text)
    simulated = re.search(r"TESTS=\d+ PASS=\d+ FAIL=[1-9]", text)          # cocotb's own total: the simulator built the design and ran the test
    if ff and simulated and "AssertionError" in text and classify_sim(ff, text) == ("rtl", "mismatch"):
        return "fail", ff, cut.log(text)
    return "broken", ff, cut.log(text)


def _slug(finding: dict) -> str:
    return re.sub(r"[^a-z0-9]+", "_", finding["id"].lower()) + f"_r{finding['round']}"


def reject(rt: Any, test: str) -> None:
    """Take a test that may not or cannot run out of the bench; the judge's folder keeps it."""
    if (rt.design / test).is_file():
        kept = folder(rt) / "rejected" / Path(test).name
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(rt.design / test), kept)


def make_test(rt: Any, state: dict, finding: dict) -> tuple[dict | None, str]:
    """The Verifier writes a test of this one statement and the harness runs it alone. Sets the finding's status; returns
    ``(first failure, log)`` when the test fails on the design."""
    slug = _slug(finding)
    test, none = f"tests/test_judge_{slug}_rtl.py", f"verif/judge_{slug}.notest"
    note = _p("graph/judge/test_note").format(id=finding["id"], statement=finding["statement"], test_file=test, notest_file=none)
    result, ff, text, short = "broken", None, "", ""
    for attempt in range(1 + TEST_REPAIRS):
        extra = _p("graph/judge/test_fix").format(test_file=test, error=cut.clip(text)) if attempt else ""
        try:
            short = _verifier_turn(rt, state, note + extra, (test, none))
        except Exception as e:                                # noqa: BLE001 (no turns left, no login, a cut reply: no test, and the run goes on)
            finding["status"] = f"not tested: the Verifier's turn did not finish ({type(e).__name__}): for you to check"
            break
        if (rt.design / none).is_file():
            finding.update(status=NO_TEST, note=(rt.design / none).read_text(errors="replace")[:600])
            (rt.design / test).unlink(missing_ok=True)
            return None, ""
        if not (rt.design / test).is_file() and (lines := py_scan.refused_write(rt.design, test)):      # brief 420: it wrote one, and the write was refused
            result, text = "refused", "refused: calls that reach outside the simulator:\n" + "\n".join(lines)
            continue
        if not (rt.design / test).is_file():
            finding["status"] = f"not tested: the Verifier {short or 'wrote no test'}: for you to check"
            return None, ""
        try:
            result, ff, text = run_test(rt, test)
        except Exception as e:                                # noqa: BLE001
            result, ff, text = "broken", None, f"the test could not be run: {type(e).__name__}: {str(e)[:300]}"
        if result not in ("broken", "refused"):
            break
    if result in ("broken", "refused"):                       # a test that does not run judges nothing and must not stand in the gate
        reject(rt, test)
        if not finding.get("status"):
            why = "its test did not run" + (f", and the Verifier {short}" if short else "")
            finding.update(status=REFUSED if result == "refused" else f"not tested: {why}: for you to check", note=text[-600:])
        return None, ""
    finding.update(test=test, test_sha256=_sha((rt.design / test).read_bytes()), status=CLOSED if result == "pass" else FAILS)
    return (ff, text) if result == "fail" else (None, "")


# ---- the gate's step ----------------------------------------------------------------------------------------------------------------

def design_tests_pass(rt: Any, ev: dict) -> bool:
    """The design's own tests and hard checks, by the gate's own rule, without the two gates that need a synthesis."""
    from dataclasses import replace

    from agent.graph.stages import MACHINE, exit_check
    st = MACHINE[2]
    ok, _ = exit_check(replace(st, gates=tuple(g for g in st.gates if g not in ("stage_rtl", "report_gates"))), ev)
    return ok and not (ev.get("spec_test") or {}).get("blocks")


def _visits_left(rt: Any, state: dict) -> bool:
    from agent.graph.stages import entry_limit
    return int((state.get("visits") or {}).get("2", 1)) < entry_limit(2, rt.cfg.run_limits, False)


def _refresh(rt: Any, st: dict, ev: dict) -> None:
    """Findings whose test failed earlier, now that the whole bench passes; a test changed or removed since it was written is said so."""
    for f in st["findings"]:
        if not f.get("test") or f.get("moved_to"):
            continue
        p = rt.design / f["test"]
        if not p.is_file():
            f["test_changed"] = "the test was removed after it was written"
        elif _sha(p.read_bytes()) != f.get("test_sha256"):
            f["test_changed"] = "the test was changed after it was written"
        if f["status"] == FAILS and (ev.get("simulate") or {}).get("ok") and p.is_file():
            f["status"] = REPAIRED


def gate_step(rt: Any, state: dict, ev: dict, detail: list) -> None:
    """Called by the stage-2 gate after its simulation and hard checks, before the synthesis. A failing test of a finding is put into ``ev`` as a
    failed simulation, and from there the ordinary routing takes it to the Designer. Never raises."""
    try:
        _gate_step(rt, state, ev, detail)
    except Exception as e:                                    # noqa: BLE001 (the judge must never stop a run)
        _log(rt, "judge_error", error=f"{type(e).__name__}: {e}"[:300])
        try:
            st = load_state(rt)
            st["reads"].append({"kind": "step", "round": 0, "status": "not judged", "why": f"{type(e).__name__}: {str(e)[:200]}"})
            save_state(rt, st)
        except OSError:
            pass


def _gate_step(rt: Any, state: dict, ev: dict, detail: list) -> None:
    sim = ev.get("simulate") or {}
    st = load_state(rt)
    _refresh(rt, st, ev)
    ran = sim.get("sim") not in (None, "none") and sim.get("kind") not in ("import_error", "firmware", "blocks")
    items = statements(rt.design, state)
    if not items:
        st["reads"].append({"kind": "step", "round": 0, "status": "not judged", "why": "no statement of the customer's was found"})
        save_state(rt, st)
        return
    if ran and st["bench_reads"] < MAX_ROUNDS and _bench_sources(rt.design):
        files = bench_files(rt, items)
        if _key(files) != st["bench_key"]:
            _bench_findings(st, _read(rt, st, "bench", files, parse_bench) or [], rt.design)
            save_state(rt, st)
    held = [f for f in st["findings"] if f.get("untested")]                # brief 395: their visit was given back
    if held and design_tests_pass(rt, ev):
        for f in held:
            f.pop("untested")
            f["status"] = ""
        _test_findings(rt, state, ev, detail, st, held)
    if design_tests_pass(rt, ev) and st["design_reads"] < MAX_ROUNDS and sources.design_rtl(rt.design):
        files = design_files(rt, items)
        if _key(files) != st["design_key"]:
            _design_round(rt, state, ev, detail, st, items, files)
    save_state(rt, st)


def _same(entry: dict, statement: str, file: str) -> bool:
    """A finding is the one already known when it is about the same statement of the customer's and the same file. The reader's numbering, its
    order, its wording and the line it points at play no part."""
    return entry["statement_key"] == statement and Path(entry["file"]).name == Path(file).name


def _code_at(design: Path | None, file: str, line: int) -> str:
    """The check a bench finding points at: its function and its line of code, so that moved lines do not make it another one. "" when the file
    does not say."""
    from agent.graph.judge_settle import _function_at
    path = next((p for p in _bench_sources(design) if p.name == Path(file).name), None) if design else None
    try:
        src = path.read_text(errors="replace") if path else ""
        code = " ".join(src.split("\n")[line - 1].split()) if line > 0 else ""
        at = _function_at(ast.parse(src), line) if code and path.suffix == ".py" else None
    except (OSError, SyntaxError, IndexError, ValueError):
        return ""
    return f"{at.name if at else ''}: {code}" if code else ""


def _same_check(entry: dict, code: str, line: int) -> bool:
    """Brief 411: two findings on one statement and file are one only when they point at one check. A record without the code (an older run, or a
    line that is not in the file) is compared by its line."""
    return entry["code"] == code if entry.get("code") and code else int(entry.get("line") or 0) == line


def _bench_findings(st: dict, rows: list[dict], design: Path | None = None) -> None:
    """Add one bench read's findings. One that an earlier read made (same kind, statement, file and check; the line when no statement is named) is
    counted once: it keeps what was done with it. When it had been sent, it is sent once more, marked, and then stays open for the person."""
    earlier = list(st["bench"])
    for r in rows:
        file, line = _place(r)
        statement = str(r.get("statement_id") or "")
        key = statement or f"line {line}"
        code = _code_at(design, file, line)
        if old := next((b for b in earlier if b["kind"] == r["kind"] and _same(b, key, file) and _same_check(b, code, line)), None):
            old["raised_again"] = st["bench_reads"]
            if old["delivered"] and int(old.get("sent") or 1) < 2:
                old.update(line=line, send_again=True)
            continue
        st["bench"].append({"round": st["bench_reads"], "kind": r["kind"], "file": file, "line": line, "statement_key": key, "code": code,
                            "what": cut.clip(str(r["what"]), cut.FIELD_CHARS),
                            "statement_id": statement, "reason": cut.clip(str(r.get("reason") or ""), cut.FIELD_CHARS), "delivered": False})


def _design_round(rt: Any, state: dict, ev: dict, detail: list, st: dict, items: list[dict], files: dict[str, str]) -> None:
    rows = _read(rt, st, "design", files, lambda reply: parse_design(reply, items))
    save_state(rt, st)
    words = {e["id"]: " ".join(str(e["text"]).split()) for e in items}
    new = []
    for r in rows or []:
        if r["verdict"] != "not_followed":
            continue
        file, line = _place(r)
        if old := next((f for f in st["findings"] if _same(f, str(r["id"]), file)), None):   # its test (or your check) already stands
            old["raised_again"] = st["design_reads"]
            continue
        new.append({"id": str(r["id"]), "statement_key": str(r["id"]), "round": st["design_reads"], "statement": words[str(r["id"])], "file": file, "line": line,
                    "reason": cut.clip(str(r.get("reason") or ""), cut.FIELD_CHARS), "status": ""})
    st["findings"] += new
    _test_findings(rt, state, ev, detail, st, new)


def _test_findings(rt: Any, state: dict, ev: dict, detail: list, st: dict, new: list[dict]) -> None:
    failed = []
    left = _visits_left(rt, state)
    for k, f in enumerate(new):
        if not left:
            f.update(status=NO_VISIT_UNLESS, awaits_charge=True)      # brief 395: this visit is not charged yet (after_charge)
        elif k >= MAX_TESTS_PER_ROUND:
            f["status"] = f"not tested: more than {MAX_TESTS_PER_ROUND} findings in one read: for you to check"
        else:
            f["at"] = len(state.get("history") or [])                     # brief 396: this gate's place in the history; visit numbers start again
            ff, text = make_test(rt, state, f)
            if ff:
                failed.append((f, ff, text))
        save_state(rt, st)
    if failed:
        heads = "".join(f"[{f['test']}: the customer's statement {f['id']}: {f['statement']}]\n" for f, _, _ in failed)
        ev["simulate"] = {"ok": False, "first_failure": failed[0][1], "sim": "icarus", "judge": [f["id"] for f, _, _ in failed],
                          "text": (heads + "\n".join(t[-1200:] for _, _, t in failed))[-3000:],
                          "log": heads + "\n".join(_failed_log(ff, t, cut.LOG_CHARS // len(failed)) for _, ff, t in failed)}
        detail.append("[simulate] " + ev["simulate"]["log"])


def _failed_log(ff: dict, text: str, limit: int) -> str:
    """One failed test for the Designer: what failed first, then its log."""
    return f"{ff.get('test')}: " + " | ".join(ff.get("message") or []) + "\n" + cut.log(text, limit)


NO_VISIT = "not tested: no stage-2 visit is left to repair it: for you to check"
NO_VISIT_UNLESS = "not tested: no stage-2 visit is left unless this one is not charged: for you to check"


def after_charge(rt: Any, refunded: bool) -> None:
    """Findings the gate could not test for want of a visit, once that visit's charge is decided. Never raises."""
    try:
        st = load_state(rt)
        held = [f for f in st["findings"] if f.get("awaits_charge")]
        for f in held:
            f.pop("awaits_charge")
            if refunded:
                f.update(untested=True, status="not tested yet: the visit was not charged, so it is tested at the next stage-2 gate")
            else:
                f["status"] = NO_VISIT
        if held:
            save_state(rt, st)
    except Exception as e:                                    # noqa: BLE001 (the judge must never stop a run)
        _log(rt, "judge_error", error=f"after_charge: {type(e).__name__}: {e}"[:300])


#: how a bench finding stands in the Verifier's list of failures; the private note that explains them is added once, where the message is written
STATED_NOWHERE = "[stated nowhere] "
REPEATED = " [a repeat: this was sent to you before, and the check is still there]"


def row(b: dict) -> str:
    return f"{b['file']} line {b['line']}: {b['what']} ({b['reason']})" + (REPEATED if b.get("send_again") else "")


def _to_send(st: dict) -> list[dict]:
    return [b for b in st["bench"] if b["kind"] == "beyond_request" and (not b["delivered"] or b.get("send_again"))]


def deliver_bench(rt: Any, owners: dict[str, list[str]]) -> dict[str, list[str]]:
    """The bench read's "stated nowhere" findings join the Verifier's repair list of a failed stage-2 visit, one reason each. Nobody else's.
    They count as sent when they were in the message (:func:`delivered`), not here."""
    todo = _to_send(load_state(rt))
    if not todo or not owners:
        return owners
    try:
        _p("graph/judge/bench_note").format(findings="")
    except Exception as e:                                    # noqa: BLE001
        _log(rt, "judge_error", error=f"{type(e).__name__}: {e}"[:300])
        return owners
    return {**owners, "tests": [*owners.get("tests", []), *[STATED_NOWHERE + row(b) for b in todo]]}


def with_note(reasons: list[str]) -> list[str]:
    """The reasons of a message with the bench findings together under their private note, last."""
    found = [r[len(STATED_NOWHERE):] for r in reasons if r.startswith(STATED_NOWHERE)]
    if not found:
        return list(reasons)
    return [*[r for r in reasons if not r.startswith(STATED_NOWHERE)],
            _p("graph/judge/bench_note").format(findings="\n".join(f"- {x}" for x in found))]


def delivered(rt: Any, role: str, prompt: str) -> None:
    """Marks the bench findings that are in the message the Verifier was given."""
    if role != "tests" or not on(rt.cfg):
        return
    st = load_state(rt)
    there = [b for b in _to_send(st) if row(b) in prompt]
    for b in there:
        b.update(delivered=True, sent=int(b.get("sent") or (1 if b["delivered"] else 0)) + 1)
        b.pop("send_again", None)
    if there:
        save_state(rt, st)


# ---- what is shown ------------------------------------------------------------------------------------------------------------------

def summary(rt: Any) -> dict:
    """For the run's summary. There is no count of statements "followed": a read that found nothing has checked nothing."""
    st = load_state(rt)
    reads = [{k: v for k, v in r.items() if k != "files"} for r in st["reads"]]
    return {"reads": reads, "findings": st["findings"], "bench": st["bench"], "page": str(folder(rt) / "findings.html"),
            "findings_open": len(open_failing(st)),
            "findings_untested": {"count": len(untested(st)), "ids": [f["id"] for f in untested(st)]},       # brief 416: open too, and counted apart
            "findings_not_shown_covered": {"count": len(not_shown(st)), "ids": [f["id"] for f in not_shown(st)]},
            "seconds": round(sum(r.get("seconds") or 0 for r in reads), 1), "turns": sum(r.get("turns") or 0 for r in reads),
            "tokens": sum(r.get("tokens") or 0 for r in reads)}


def open_findings(st: dict) -> list[dict]:
    """Everything without a passing test; :func:`not_shown` lists the ones with a test that passed at once."""
    return [f for f in st["findings"] if f["status"] != REPAIRED and f not in not_shown(st)]


def not_shown(st: dict) -> list[dict]:
    """Brief 411: findings whose test passed on the design as it was read. Whether that test drives the case the read named is for a person to check."""
    return [f for f in st["findings"] if f["status"] in (CLOSED, CLOSED_BEFORE_411)]


def _e(x: Any) -> str:
    return html.escape(str(x))


def _list(rows: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{r}</li>" for r in rows) + "</ul>" if rows else "<p>None.</p>"


def _answered(st: dict, kind: str) -> bool:
    return any(r["kind"] == kind and r["status"] == "read" for r in st["reads"])


def open_failing(st: dict) -> list[dict]:
    """Brief 396: findings whose test still fails and was taken out of the gate."""
    return [f for f in st["findings"] if f["status"] == OPEN_FAILS]


def outcome_note(rt: Any) -> str:
    """"N findings open" when N findings were taken out of the gate with their tests failing; "" otherwise. Brief 416: it no longer says that the
    run's own gates passed, which nothing here has looked at (a later stage can still fail)."""
    n = len(open_failing(load_state(rt))) if on(rt.cfg) else 0
    return f"{n} finding{'s' if n != 1 else ''} open" if n else ""


def section_html(rt: Any) -> str:
    """The part of a review page: what is open from the read of the design (which may name RTL lines), and where the rest is. Nothing of the
    bench read's text: the Designer can read these pages."""
    st = load_state(rt)
    if not st["reads"]:
        return ""
    not_judged = [f"{_e(r['kind'])} read {r['round']}: <b>not judged</b>: {_e(r['why'])}" for r in st["reads"] if r["status"] != "read"]
    def line(f: dict) -> str:
        return f"{_e(f['id'])} \"{_e(f['statement'])}\" ({_e(f['file'])} line {f['line']}): {_e(f['status'])}"
    rows, passed = [line(f) for f in open_findings(st)], [line(f) for f in not_shown(st)]
    found = _list(rows) if rows or _answered(st, "design") else "<p>Not judged: no read of the design was answered.</p>"
    bench = len(st["bench"]) if _answered(st, "bench") else "not judged (no read of the bench was answered)"
    banner = "".join(f"<p><b>{_e(x)}</b></p>" for x in [outcome_note(rt)] if x)
    return (banner + "<h2>A second read of the request (--judge)</h2><p>Not a check: it passes and fails nothing, and finding nothing means nothing.</p>"
            + (_list(not_judged) if not_judged else "") + "<p>Open:</p>" + found
            + (f"<p>For you to check, {len(passed)}: the test passes, and nothing shows that it drives the case the read named:</p>" + _list(passed) if passed else "")
            + f"<p>Notes on the agent's own bench: {bench}. All findings: <code>{_e(folder(rt) / 'findings.html')}</code></p>")


def _sent(b: dict) -> str:
    if not b["delivered"]:
        return "for you to check"
    if int(b.get("sent") or 1) > 1:
        return "sent to the Verifier twice: open, for you to check"
    return "sent to the Verifier" + ("; raised again since: for you to check" if b.get("send_again") else "")


def _full_html(st: dict) -> str:
    reads = [f"{_e(r['kind'])} read {r['round']}: {_e(r['status'])}" + (f": {_e(r['why'])}" if r["why"] else "")
             + (f" ({_e(r.get('model'))}, {r.get('seconds')} s, {r.get('tokens')} tokens)" if r.get("model") else "") for r in st["reads"]]
    found = [f"{_e(f['id'])} \"{_e(f['statement'])}\" ({_e(f['file'])} line {f['line']}): <b>{_e(f['status'])}</b>"
             + (f"; {_e(f['test'])}" if f.get("test") else "") + (f"; {_e(f['test_changed'])}" if f.get("test_changed") else "")
             + (f"; now at judge/{_e(f['moved_to'])}<br>failure: {_e(f['failure'])}" if f.get("moved_to") else "")
             + (f"<br>{_e(f['reason'])}" if f.get("reason") else "") for f in st["findings"]]
    limit = [f"{_e(b['file'])} line {b['line']}: {_e(b['what'])} ({_e(b['reason'])}): "
             + _sent(b) for b in st["bench"] if b["kind"] == "beyond_request"]
    ask = [f"{_e(b['what'])} ({_e(b['file'])} line {b['line']}; {_e(b['reason'])})" for b in st["bench"] if b["kind"] == "unsettled_guess"]
    def shown(rows: list[str], kind: str) -> str:
        return _list(rows) if rows or _answered(st, kind) else f"<p>Not judged: no read of the {kind} was answered.</p>"
    return ("<!doctype html><meta charset=\"utf-8\"><title>Second read</title><h1>A second read of the request (--judge)</h1>"
            "<p>Not a check: it passes and fails nothing, and finding nothing means nothing.</p><h2>Reads</h2>" + _list(reads)
            + "<h2>Statements read as not followed</h2>" + shown(found, "design") + "<h2>Limits in the agent's own bench that the request does not state</h2>"
            + shown(limit, "bench") + "<h2>Questions: points the request does not settle and the agent guessed</h2>" + shown(ask, "bench"))
