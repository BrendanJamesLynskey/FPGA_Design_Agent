"""Each requirement line is broken on purpose, and the design's own bench must notice (brief 461, docs/customer_pages.md).

Runs after stage 2 has passed, behind ``--customer-pages on``. It is not a gate and stops no run: what it finds goes on page 2.

For each settled line that a simulation can judge: a fault is made in a **copy** of the RTL, by code where the line's figure stands in one place, else by a
model that is given the line, the RTL and the interface and **never the bench** (which is hashed before the first fault is asked for). The same input sequence
is run on both designs. The fault counts only when that shows a difference at the ports *and* a fresh call, which sees neither design, reads the recorded
difference as breaking the line. Then the design's own bench runs on the faulty copy, all its seeds, stopping at the first failure. A line with a time, a
count, a limit or a wait gets a second fault, the smallest one.

Everything is kept in ``<run>/customer_pages/faults/<line>/<first|small>/``. At a limit (:data:`LIMITS`) the lines that are left are recorded as not tried."""

from __future__ import annotations

import difflib
import errno
import hashlib
import json
import re
import shutil
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from agent.core import cut
from agent.core.prompts import load as _p
from flow import design_guard, planned_fault, py_scan, witness

PURPOSE = "judge"                      # the model table's purpose for a fresh, tool-less read: no new entry, so the table's hash is as before
EFFORT = "medium"
SYSTEM, JUDGE = "graph/customer_pages/fault_system", "graph/customer_pages/judge_system"
DONE, SMALL, AGAIN = "graph/customer_pages/fault_done", "graph/customer_pages/fault_small", "graph/customer_pages/fault_again"
PROMPTS = (SYSTEM, JUDGE, DONE, SMALL, AGAIN)

#: per run: model calls, simulations, minutes for the whole step (docs/customer_pages.md)
LIMITS = {"calls": 90, "simulations": 160, "minutes": 300}
KINDS = ("first", "small")
TRIES = 2
WITNESS_S = 300
#: the bench's time limit on a faulty copy: this many times what it took on the delivered design, and at least BENCH_MIN_S
BENCH_TIMES, BENCH_MIN_S = 3, 600
BENCH_FIRST_S = 1800                   # the bench on the delivered design
WORK = ("build", "shown_to_fail")

NO_ANSWER = "the model gave no usable answer"
NOT_SENT = "the question could not be put to the model (our fault, not its)"


class Limit(Exception):
    """A limit of the step (or the run's cost limit) is reached: nothing more is tried."""


class HarnessFault(Exception):
    """What was run is not what was meant to be run. The step fails, by name, and nothing it found is used."""


class NoAnswer(Exception):
    pass


class NotSent(NoAnswer):
    """The call failed before a model saw it (brief 492): page 2 must not blame the model."""


def _silence(e: NoAnswer) -> str:
    """Why no answer came, with whose fault it was, once."""
    return str(e) if str(e).startswith((NO_ANSWER, NOT_SENT)) else f"{NOT_SENT if isinstance(e, NotSent) else NO_ANSWER}: {e}"


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def _tree_sha(files: list[tuple[str, bytes]]) -> str | None:
    return sha(json.dumps([(n, sha(b)) for n, b in sorted(files)])) if files else None


def rtl_sha(design: Path) -> str | None:
    """The delivered RTL, with the memory contents (``data/``) it loads."""
    design = Path(design)
    files = [p for d in ("rtl", "data") if (design / d).is_dir() for p in (design / d).rglob("*") if p.is_file()]
    return _tree_sha([(p.relative_to(design).as_posix(), p.read_bytes()) for p in files]) if (design / "rtl").is_dir() else None


def bench_sha(design: Path) -> str | None:
    """The design's own bench: its tests, its verification files and its model."""
    design, files = Path(design), []
    for d in ("tests", "verif"):
        files += [p for p in (design / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts] if (design / d).is_dir() else []
    files += [p for p in (design / "model.py",) if p.is_file()]
    return _tree_sha([(p.relative_to(design).as_posix(), p.read_bytes()) for p in files])


def line_sha(line: dict) -> str:
    """What a line's row rests on: its words, its check, its quotes and its figures. A changed line has another one, so its row is void."""
    return sha(json.dumps([line.get(k) for k in ("line", "judge", "check", "must_fail_if", "quotes", "facts")], sort_keys=True))


def line_text(x: dict) -> str:
    return (f"{x['id']}: {x['line']}\n   check: {x['check']}\n   must fail if: {x['must_fail_if']}\n   rests on: "
            + " / ".join(f'"{q}"' for q in x.get("quotes") or []))


def _write(p: Path, value: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value if isinstance(value, str) else json.dumps(value, indent=1) + "\n")


def read(p: Path) -> Any:
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def tries(line: dict) -> list[str]:
    """Which faults a line gets."""
    if line["kind"] != "settled" or line["judge"] != "simulation":
        return []
    return ["first", "small"] if planned_fault.wants_small(line) else ["first"]


# ---- the step --------------------------------------------------------------------------------------------------------------------------

class Step:
    """One pass over the lines of a page 1. ``llm(system, user, tag) -> text`` replaces the model calls (tests, replay)."""

    def __init__(self, rt: Any, folder: Path, lines: list[dict], used: dict, limits: dict | None = None, llm: Callable[[str, str, str], str] | None = None,
                 log: Callable[..., None] = lambda *a, **k: None, save: Callable[[], None] = lambda: None):
        self.rt, self.folder, self.lines = rt, Path(folder), lines
        self.used, self.limits, self.llm = used, {**LIMITS, **(limits or {})}, llm
        for k in ("calls", "simulations", "seconds", "tokens"):
            used.setdefault(k, 0)
        self.log, self.save = log, save
        self.design, self.root = Path(rt.design), Path(rt.session.root)
        self.work = self.design.joinpath(*WORK)
        self.t0 = time.monotonic()
        self.before = used["seconds"]

    # -- limits, calls, simulations

    def _tick(self) -> None:
        self.used["seconds"] = round(self.before + time.monotonic() - self.t0, 1)
        self.save()

    def _room(self, what: str) -> None:
        self._tick()
        if self.used["seconds"] >= 60 * self.limits["minutes"]:
            raise Limit(f"the limit of {self.limits['minutes']} minutes was reached")
        if self.used[what] >= self.limits[what]:
            raise Limit(f"the limit of {self.limits[what]} {'model calls' if what == 'calls' else what} was reached")

    def ask(self, name: str, user: str, tag: str) -> str:
        self._room("calls")
        self.used["calls"] += 1
        text = call(self.rt, _p(name), user, tag, self.used, self.llm)
        self._tick()
        return text

    def simulate(self, argv: list[str], limit_s: int, env: dict[str, str]) -> Any:
        from agent.core.tools import PY
        self._room("simulations")
        self.used["simulations"] += 1
        full = [PY, str(self.root / "flow" / "sim_watchdog.py"), "--limit", str(limit_s), "--stall", str(limit_s), "--root", str(self.root), "--", PY, *argv]
        t = time.monotonic()
        r = self.rt.session.runner.run("simulate", full, self.root, {"SIM": "icarus", **env}, timeout=limit_s + 90)
        self._tick()
        return SimpleNamespace(rc=r.returncode, text=(r.stdout or "") + (r.stderr or ""), seconds=round(time.monotonic() - t, 1))

    # -- copies

    def copy(self, edits: dict[str, str] | None) -> Path:
        """A copy of the delivered design in the sandbox's scratch folder, with ``edits`` written into its RTL. What stands in the copy afterwards is compared
        with what was meant: every edited file holds its new text and every other file is the delivered one."""
        dst = self.work / ("fault" if edits else "delivered") / self.design.name
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(self.design, dst, ignore=lambda d, names: [n for n in names if n == "__pycache__" or (Path(d) == self.design and n == "build")])
        for rel, text in (edits or {}).items():
            (dst / "rtl" / rel).write_text(text)
        base = self.design / "rtl"
        have = {p.relative_to(dst / "rtl").as_posix(): p.read_bytes() for p in (dst / "rtl").rglob("*") if p.is_file()}
        want = {p.relative_to(base).as_posix(): (edits or {})[r].encode() if (r := p.relative_to(base).as_posix()) in (edits or {}) else p.read_bytes()
                for p in base.rglob("*") if p.is_file()}
        if have != want or any(want.get(r) == (base / r).read_bytes() for r in edits or {}):
            raise HarnessFault("the copy of the design does not hold the edits that were written")
        return dst

    def bench(self, copy: Path, out: Path, limit_s: int) -> dict:
        """The design's own bench by its own test files, on ``copy``. The record says which RTL and which bench ran."""
        entries = [str(p.relative_to(self.root)) if p.is_relative_to(self.root) else str(p) for p in sorted((copy / "tests").glob("test_*_rtl.py"))]
        results = copy / "build" / "results"
        shutil.rmtree(results, ignore_errors=True)
        ran_rtl, ran_bench = rtl_sha(copy), bench_sha(copy)
        r = self.simulate(["-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *entries], limit_s,
                          {"FDA_SIM_BUILD_ROOT": str(copy / "build" / "sim"), "FDA_SIM_RESULTS_DIR": str(results)})
        passed, failed = _results(results)
        status = ("time limit" if "\nFDA_HANG " in r.text or r.rc == 124 else "fail" if failed and r.rc else
                  "pass" if r.rc == 0 and passed and not failed else "did not run")
        rec = {"status": status, "returncode": r.rc, "seconds": r.seconds, "passed": sorted(passed), "failed": sorted(failed), "rtl_sha": ran_rtl,
               "bench_sha": ran_bench, "entries": [Path(e).name for e in entries]}
        _write(out / "bench.json", rec)
        _write(out / "bench.log", cut.log(r.text, 40_000))
        return rec

    def witness(self, copy: Path, code: str, params: dict) -> tuple[list | None, str]:
        """The recording of one input sequence on ``copy``, or None with the end of the log."""
        job = witness.prepare(copy, code, params)
        r = self.simulate([str(self.root / "flow" / "witness.py"), str(job)], WITNESS_S, {"FDA_SIM_BUILD_ROOT": str(copy / "build" / "sim")})
        rows = read(job.parent / witness.RECORD)
        return (rows if isinstance(rows, list) and rows else None), "\n".join(r.text.splitlines()[-25:])

    # -- one fault

    def _given(self, line: dict) -> str:
        from flow import srcorder
        rtl = "\n".join(f"// ===== FILE: {p.relative_to(self.design / 'rtl')}\n{p.read_text()}" for p in witness.rtl_files(self.design))
        shell = "" if srcorder.no_shell(self.design) else "\n# THE TEST SHELL'S SERIAL PROTOCOL\n\n" + (self.root / "shell" / "PROTOCOL.md").read_text()
        kit = (self.root / "flow" / "tbkit.py").read_text()
        return (f"# THE LINE\n\n{line_text(line)}\n\n# THE DESIGN'S RTL\n\n{rtl}\n\n# INTERFACE SHEET\n\n{witness.sheet(self.design)}{shell}"
                f"\n# THE HELPER MODULE tbkit (import tbkit)\n\n```python\n{kit}```\n")

    def attempt(self, line: dict, kind: str, n: int, before: tuple[str, str] | None, first: str) -> dict:
        """One try at a fault and its input sequence. ``ok`` in the record: it built, it ran and it differs at the ports."""
        out = self.folder / line["id"] / kind / f"try{n}"
        rec: dict[str, Any] = {"try": n, "ok": False, "by": "model"}
        user, tag = self._given(line), f"fault_{line['id']}_{kind}{n}"
        made = planned_fault.by_code(line, self.design) if kind == "first" and n == 1 else None
        try:
            if made:
                rec["by"], (edits, said) = "code", made
                changed = "\n".join(self._diff(edits))
                answer = self.ask(SYSTEM, user + _p(DONE).replace("{changed}", changed), tag)
            else:
                ask = user + (_p(SMALL).replace("{first}", first) if kind == "small" else "")
                if before:
                    ask += _p(AGAIN).replace("{answer}", before[0]).replace("{why}", before[1])
                answer = self.ask(SYSTEM, ask, tag)
            _write(out / "answer.txt", answer)
            if not made:
                edits, said, rec["edits"] = planned_fault.read_edits(answer, self.design)
            code, params = witness.fragment_of(answer)
            if bad := self._refused(edits, code):
                raise ValueError("refused: it reaches outside the simulator:\n" + "\n".join(bad[:5]))
            rec["fault"] = said
            _write(out / "fault.diff", "\n".join(self._diff(edits)) + "\n")
            a, la = self.witness(self.copy(None), code, params)
            changed_copy = self.copy(edits)
            rec["rtl_sha"] = rtl_sha(changed_copy)
            b, lb = self.witness(changed_copy, code, params)
            _write(out / "witness.py", code)
            if a is None:
                raise ValueError("the witness did not run on the delivered design:\n" + la)
            if b is None:
                raise ValueError("the changed design did not build or run:\n" + lb)
            how, why = witness.ended(a)
            if how != "finished" and not re.match(r"(AssertionError|ShellError)", why):
                raise ValueError(f"the witness {how} on the delivered design: {why}")
            _write(out / "delivered.json", a)
            _write(out / "changed.json", b)
            differs = witness.difference(a, b, witness.interface(self.design)["uart_out"])
            if not differs:
                raise ValueError("no difference: every output port behaved the same on both designs through the whole witness")
            _write(out / "difference.txt", differs + "\n")
            rec.update(ok=True, edited=sorted(edits))
            self._edits = edits
        except NoAnswer as e:
            rec["why"] = _silence(e)
        except (ValueError, witness.NoInterface) as e:
            rec["why"] = cut.clip(str(e), cut.FIELD_CHARS)
        _write(out / "try.json", rec)
        return rec

    def _diff(self, edits: dict[str, str]) -> list[str]:
        return [x for f, text in edits.items() for x in difflib.unified_diff((self.design / "rtl" / f).read_text().splitlines(), text.splitlines(), f, f, lineterm="", n=2)]

    def _refused(self, edits: dict[str, str], code: str) -> list[str]:
        """The scans every file of a model goes through before a tool reads it."""
        from agent.core.tools import _SV_BAD
        bad = py_scan.findings("witness.py", code)
        for f, text in edits.items():
            bad += design_guard.hdl_refusals(f"rtl/{f}", text, self.root, self.design)
            bad += [f"rtl/{f}:{n}: {x.strip()[:100]}" for n, x in enumerate(text.splitlines(), 1) if _SV_BAD.search(x.split("//", 1)[0])]
        return bad

    def judge(self, line: dict, out: Path) -> dict:
        """A fresh call: does what was recorded on the changed design break the line? It sees neither design, and not what the fault was meant to be."""
        a, b = read(out / "delivered.json"), read(out / "changed.json")
        user = (f"# THE LINE\n\n{line_text(line)}\n\n# INTERFACE SHEET\n\n{witness.sheet(self.design)}\n# THE INPUT SEQUENCE (the same on both designs)\n\n```python\n"
                f"{(out / 'witness.py').read_text()}```\n\n# RECORDED ON THE DELIVERED DESIGN (notes and register accesses, in order)\n\n{witness.notes(a)}"
                f"\n\n# RECORDED ON THE CHANGED DESIGN\n\n{witness.notes(b)}\n\n# OUTPUT PORTS THAT DIFFER (bit patterns, 10 ns clocks)\n\n"
                + (out / "difference.txt").read_text()[:9000])
        tag = f"judge_{out.parent.parent.name}_{out.parent.name}{out.name[-1]}"
        try:
            text = self.ask(JUDGE, user, tag)
        except NoAnswer:
            text = self.ask(JUDGE, user, tag)                 # once more; a second silence leaves the line "not tried"
        i, j = text.find("{"), text.rfind("}")
        try:
            d = json.loads(text[i:j + 1])
            assert d["breaks_line"] in ("yes", "no", "cannot tell")
        except (ValueError, KeyError, TypeError, AssertionError):
            d = {"breaks_line": "cannot tell", "why": "the answer could not be read"}
        rec = {"breaks_line": d["breaks_line"], "why": cut.clip(str(d.get("why") or ""), cut.FIELD_CHARS)}
        _write(out / "judge.json", rec)
        return rec

    def fault(self, line: dict, kind: str, delivered: dict) -> dict:
        """Everything about one line's fault, from the first try to the bench on it. A finished record of the same line, RTL and bench is used again."""
        out = self.folder / line["id"] / kind
        key = {"line_sha": line_sha(line), "rtl_sha": delivered["rtl_sha"], "bench_sha": delivered["bench_sha"]}
        old = read(out / "fault.json")
        if old and all(old.get(k) == v for k, v in key.items()):
            return old
        if out.exists():
            n = 1
            while (gone := out.with_name(f"{kind}.old{n}")).exists():
                n += 1
            out.rename(gone)
        first = (read(out.parent / "first" / "fault.json") or {}).get("fault") or "none"
        rec: dict[str, Any] = {"line": line["id"], "kind": kind, **key}
        before = None
        for n in range(1, TRIES + 1):
            t = self.attempt(line, kind, n, before, first)
            rec.update(status="no fault made", by=t["by"], fault=t.get("fault"), why=t.get("why"), **{"try": n})
            folder = out / f"try{n}"
            if t["ok"]:
                j = self.judge(line, folder)
                rec.update(judge=j, why=j["why"], status="counted" if j["breaks_line"] == "yes" else "uncounted")
                if j["breaks_line"] == "yes":
                    break
            answer = (folder / "answer.txt").read_text() if (folder / "answer.txt").is_file() else "(none)"
            if t["by"] == "code":
                answer = f"(the fault was made by code: {t.get('fault')})\n\n{answer}"
            if n == TRIES and str(t.get("why")).startswith((NO_ANSWER, NOT_SENT)):
                raise NoAnswer(str(t["why"]))                 # not stored: nothing was learned about the line, and a later pass tries it again
            before = (answer, t.get("why") or f"A reader who saw only the recordings did not find the line broken ({rec['judge']['breaks_line']}): {rec['judge']['why']}")
        if rec["status"] == "counted":
            c = self.copy(self._edits)
            rec["changed_rtl_sha"] = rtl_sha(c)
            b = self.bench(c, out, max(BENCH_MIN_S, int(BENCH_TIMES * delivered["seconds"])))
            if b["rtl_sha"] != rec["changed_rtl_sha"] or b["rtl_sha"] == delivered["rtl_sha"] or b["bench_sha"] != delivered["bench_sha"]:
                raise HarnessFault(f"{line['id']}: the bench did not run on the faulty copy, or was not the design's own bench")
            rec["bench"] = b["status"]
        _write(out / "fault.json", rec)
        return rec

    # -- all of them

    def run(self) -> dict:
        """``{"status": "done"|"stopped at a limit"|"not run"|"harness fault", "why", "rtl_sha", "bench_sha", "not_tried": {"L05/first": why}}``. Never raises."""
        todo = [(x, k) for k in KINDS for x in self.lines if k in tries(x)]
        res: dict[str, Any] = {"status": "done", "why": "", "rtl_sha": rtl_sha(self.design), "bench_sha": bench_sha(self.design), "not_tried": {},
                               "limits": self.limits}
        left = list(todo)
        try:
            witness.interface(self.design)
            if res["bench_sha"] is None or not list((self.design / "tests").glob("test_*_rtl.py")):
                raise ValueError("the design has no bench of its own")
            delivered = read(self.folder / "delivered" / "bench.json")
            if not delivered or (delivered["rtl_sha"], delivered["bench_sha"], delivered["status"]) != (res["rtl_sha"], res["bench_sha"], "pass"):
                delivered = self.bench(self.copy(None), self.folder / "delivered", BENCH_FIRST_S)
            if (delivered["rtl_sha"], delivered["bench_sha"]) != (res["rtl_sha"], res["bench_sha"]):
                raise HarnessFault("the bench that ran in the copy is not the design's own")
            if delivered["status"] != "pass":
                raise ValueError(f"the design's own bench does not pass on a copy of the delivered design ({delivered['status']}), so a failure on a fault would show nothing")
            silent = 0
            for x, k in todo:
                try:
                    r = self.fault(x, k, delivered)
                except NoAnswer as e:
                    silent += 1
                    why = _silence(e)
                    self.log("fault_step_line", line=x["id"], kind=k, status="no answer", why=why[:200], used=dict(self.used))
                    if silent >= 2:
                        raise Limit(f"two lines in a row got no answer from the model ({why[:160]})") from None
                    left.remove((x, k))
                    res["not_tried"][f"{x['id']}/{k}"] = why[:200]
                    continue
                silent = 0
                left.remove((x, k))
                self.log("fault_step_line", line=x["id"], kind=k, status=r["status"], bench=r.get("bench"), used=dict(self.used))
            if (rtl_sha(self.design), bench_sha(self.design)) != (res["rtl_sha"], res["bench_sha"]):
                raise HarnessFault("the design or its bench changed while the faults were made")
        except Limit as e:
            res.update(status="stopped at a limit", why=str(e))
        except HarnessFault as e:
            res.update(status="harness fault", why=str(e))
        except (ValueError, witness.NoInterface) as e:
            res.update(status="not run", why=str(e))
        except Exception as e:                                # noqa: BLE001 (the step must never stop a run; it is said on the page)
            res.update(status="harness fault", why=f"{type(e).__name__}: {str(e)[:300]}")
        finally:
            shutil.rmtree(self.work, ignore_errors=True)
            self._tick()
        res["not_tried"].update({f"{x['id']}/{k}": res["why"] for x, k in left})
        return res


def _results(folder: Path) -> tuple[set[str], set[str]]:
    """Names of the tests that passed and failed, over every seed, from the simulator's own result files."""
    passed, failed = set(), set()
    for f in sorted(Path(folder).glob("seed*/results.xml")) if Path(folder).is_dir() else []:
        try:
            cases = list(ET.parse(f).getroot().iter("testcase"))
        except ET.ParseError:
            continue
        for c in cases:
            if c.find("skipped") is None:
                (failed if c.find("failure") is not None or c.find("error") is not None else passed).add(str(c.get("name")))
    return passed - failed, failed


# ---- one model call --------------------------------------------------------------------------------------------------------------------

def _kind(e: Exception) -> type[NoAnswer]:
    """Whose fault a failed call is: a request that no program can be started with is ours."""
    ours = isinstance(e, TypeError | UnicodeEncodeError) or (isinstance(e, ValueError) and "null byte" in str(e)) or (isinstance(e, OSError) and e.errno == errno.E2BIG)
    return NotSent if ours else NoAnswer


def call(rt: Any, system: str, user: str, tag: str, used: dict, llm: Callable[[str, str, str], str] | None = None) -> str:
    """One tool-less call. Its tokens and cost count in the run; its turn does not, so that the stages after it keep the turns they had."""
    user = user.replace("\0", "\\0")                         # brief 492: a recorded text may hold one, and no program can be started with it
    llm = llm or getattr(rt, "pages_llm", None)
    if llm is not None:
        try:
            return llm(system, user, tag)
        except Exception as e:                                # noqa: BLE001
            raise _kind(e)(f"{type(e).__name__}: {str(e)[:200]}") from None
    for k, name in (("usd", "cost"), ("tokens", "token")):    # the run's own limits: no call of the step starts past them
        cap = rt.meter.run_limits.get(k)
        if cap is not None and rt.meter.run.get(k, 0) >= cap:
            raise Limit(f"the run's {name} limit was reached")

    def counted(r: Any) -> None:
        rt.meter.add(r)
        rt.meter.add_turns(-1, 0)
        used["tokens"] += r.prompt_tokens + r.completion_tokens
    log = Path(rt.run_dir) / "claude_code_calls.jsonl"
    before = len(log.read_text().splitlines()) if log.is_file() else 0
    try:
        e = rt.resolver.entry(PURPOSE, rt.session.stage)
        over = {"effort": EFFORT} if e.kind == "claude_code" else None
        text = rt.resolver.text(PURPOSE, rt.session.stage, overrides=over, label=tag, claude_log=log, on_reply=counted)(system, user)
    except Exception as ex:                                   # noqa: BLE001 (no login, a timeout, a refused endpoint)
        raise _kind(ex)(f"{type(ex).__name__}: {str(ex)[:200]}") from None
    finally:
        rows = [json.loads(x) for x in log.read_text().splitlines()[before:]] if log.is_file() else []
        mine = [r for r in rows if r.get("tag") == tag]
        if mine:
            rt.meter.add_turns(0, int(mine[-1].get("tokens") or 0))
            used["tokens"] += int(mine[-1].get("tokens") or 0)
    if mine and mine[-1].get("is_error"):
        raise NoAnswer("the call ended in an error: " + " ".join(str(text).split())[:160])
    if not str(text).strip():
        raise NoAnswer("an empty reply")
    return text
