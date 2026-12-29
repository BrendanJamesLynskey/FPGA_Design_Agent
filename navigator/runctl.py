"""Start an agent run from the navigator with the CLI's guards, watch it, and stop it (its own process group only).

The command it starts is always one of the agent's own CLI forms, built here from validated fields, never from a string the browser sends:

    python -m agent run <task spec.md> --board B --harness H --cc-model M | --model M --cc-effort E --harness-arm A --max-usd N
    python -m agent resume designs/<managed project> "<request>" --scope c1,c2 --harness H ... --max-usd N
    python -m agent resume runs/<id>/<design> "<change>" [--from-stage N] --docs off --harness H ... --max-usd N

Guards, in this order, each of which refuses with its reason and starts nothing: the access gate (the server calls it on every request and again here), the
field checks (names looked up in lists the service builds, a budget cap, no Fable, no Opus, no OpenRouter model of Anthropic), at most one navigator run at a
time, the usage check (``_handoff/usage_check.sh``; a reading at or above the owner's stop refuses), and a heavy slot through ``_handoff/take_heavy_slot.sh``.
The slot is released when the process ends, on every path, only if the lock file still holds the exact text written.

A run is its own session and process group (``start_new_session``), so ``stop`` signals that group alone: SIGTERM, then SIGKILL after a grace period. It
only ever signals a process this module started and recorded (pid, start time and group are checked again before a signal). It never signals by process name.
The registry is a small JSON file so a restarted navigator still knows its runs and releases the slot of one that has gone.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from flow import portable_setting as PS
from agent.graph import profiles as VP
from agent.graph import requests as RQ
from agent.graph import settings as VS
from navigator import guards, redact
from navigator import bitstream as BS
from navigator import own as OW
from navigator import change as CH
from . import coverage as CV
from navigator import progress as P
from navigator import sources as S

MAX_USD = 10.0
DEFAULT_USD = 3.0
MAX_ACTIVE = 1                                  # navigator-started runs at once (the PC allows two heavy jobs in all, shared with other sessions)
RUN_HOURS = 6                                   # the agent's own wall limit per run (RUN_LIMITS seconds)
STOP_GRACE_S = 20
QUEUE_POLL_S = 60                               # brief 388: how often a queued start asks for a slot (take_heavy_slot.sh forgets a waiter after 420 s of silence)
EFFORTS = ("low", "medium", "high")
ARMS = ("H1", "H2", "H9")
CC_DEFAULTS = ("claude-haiku-5-5", "claude-sonnet-5-5")
FORBIDDEN_MODEL = re.compile(r"fable|opus|anthropic[/:.]", re.I)
MODEL_OK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:+-]{0,80}")
SEGMENT = re.compile(r"[A-Za-z0-9_.-]{1,80}")
START_ID = re.compile(r"n-\d{8}-\d{6}-[0-9a-f]{4}")



#: Planner, 2026-11-20 (103S2 review): a navigator-started run never reaches stage 9 (configuration-and-debug), the only stage
#: with board tools (program, bringup, debug capture). Those take the board, which is owner-run under _handoff/board.lock; the
#: navigator only holds a heavy slot for a run. agent/graph/run.py stops after the stage given by --stop-after passes.
NAV_STOP_AFTER = 8

#: Brief 261: the user's inputs area. A given specification, RTL folder or test folder is chosen from what is in here (the service lists it; a path the browser
#: sends is looked up in that list and never used as text), so nothing outside it can be handed to a run.
INPUTS_REL = ("inputs",)
INPUT_DEPTH = 4


class Refused(Exception):
    """A guard refused; the message is the reason shown to the owner. Nothing was started."""


class Proc:
    """What a spawner returns: the pid and a way to wait."""

    def __init__(self, popen: subprocess.Popen[bytes]):
        self.p, self.pid = popen, popen.pid

    def wait(self, timeout: float | None = None) -> int | None:
        try:
            return self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            return None

    def poll(self) -> int | None:
        return self.p.poll()


class Spawner:
    """The only place a run is started: a fixed argv (no shell), its own session, output to a log file under the run directory."""

    def spawn(self, argv: list[str], cwd: Path, env: dict[str, str], log: Path) -> Proc:
        log.parent.mkdir(parents=True, exist_ok=True)
        fh = open(log, "ab")
        try:
            p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
        finally:
            fh.close()
        return Proc(p)


def proc_start_time(pid: int) -> int | None:
    """Field 22 of /proc/<pid>/stat (clock ticks since boot): with the pid it identifies one process, so a reused pid is never signalled."""
    try:
        txt = Path(f"/proc/{pid}/stat").read_text()
        return int(txt.rsplit(")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def pgid_of(pid: int) -> int | None:
    try:
        return os.getpgid(pid)
    except OSError:
        return None


def now_s() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class NoSlot:
    """What an interview process holds: nothing (see ``RunControl.no_slot``)."""
    text, lock = "", None

    def take(self) -> None:
        pass

    def release(self) -> bool:
        return True


class RunControl:
    def __init__(self, root: Path, handoff: Path, runs_dir: Path, runner: Any, state_dir: Path, models_view: Callable[[], dict[str, Any]],
                 spawner: Spawner | None = None, killpg: Callable[[int, int], None] = os.killpg, python: str | None = None,
                 gate: Callable[[str], Any] | None = None, usage_stop: int | None = None, perm_file: Path | None = None):
        self.root, self.handoff, self.runs_dir = Path(root), Path(handoff), Path(runs_dir)
        self.perm_file = Path(perm_file) if perm_file else None        # brief 222: the saved permission settings (agent.core.permissions.config_path when None)
        self.runner, self.state_dir, self.models_view = runner, Path(state_dir), models_view
        self.spawner, self.killpg = spawner or Spawner(), killpg
        self.python = python or sys.executable
        self.gate, self.usage_stop = gate, usage_stop
        self.lock = threading.RLock()
        self.start_lock = threading.Lock()
        self.save_error: str | None = None
        self.recs: dict[str, dict[str, Any]] = {}
        self.slots: dict[str, guards.HeavySlot] = {}
        self.procs: dict[str, Proc] = {}
        self.queued: dict[str, dict[str, Any]] = {}            # brief 388: starts waiting for a heavy slot, in memory only (a restart drops them)
        self.queue_poll_s = QUEUE_POLL_S
        self.threads: list[threading.Thread] = []
        self.state_file = self.state_dir / "navigator_runs.json"
        self._load()

    # -- the registry ---------------------------------------------------------------------------------------------------------------
    def _load(self) -> None:
        try:
            d = json.loads(self.state_file.read_text())
            self.recs = {k: v for k, v in d.items() if START_ID.fullmatch(k) and isinstance(v, dict) and isinstance(v.get("pid"), int) and v["pid"] > 1 and isinstance(v.get("pgid"), int) and v["pgid"] > 1}
        except (OSError, ValueError, AttributeError):
            self.recs = {}

    def _save(self) -> None:
        """A registry that cannot be written must not stop a start or a release: the in-memory record is still right for this navigator's life (only restart recovery is lost)."""
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.recs, indent=1))
            tmp.replace(self.state_file)
            self.save_error = None
        except OSError as e:
            self.save_error = redact.brief(str(e), 120)

    def reconcile(self) -> None:
        """At start-up: a record still 'running' whose process is gone is ended and its slot released; one still alive gets a watcher again."""
        with self.lock:
            for sid, r in self.recs.items():
                if r.get("status") != "running":
                    continue
                if self._alive(r):
                    t = threading.Thread(target=self._watch_pid, args=(sid,), daemon=True)
                    t.start()
                    self.threads.append(t)
                else:
                    self._end(sid, None, "the process was gone when the navigator started")
            self._save()

    @staticmethod
    def _alive(r: dict[str, Any]) -> bool:
        pid = r.get("pid")
        return isinstance(pid, int) and proc_start_time(pid) == r.get("starttime") and r.get("starttime") is not None

    def _end(self, sid: str, code: int | None, why: str) -> None:
        r = self.recs[sid]
        if r.get("status") != "running":
            return
        r.update(status="ended", exit_code=code, ended=now_s(), ended_why=why)
        slot = self.slots.pop(sid, None)
        if slot is not None:
            released = slot.release()
        else:                                                                 # a restored record: release by the recorded file and text
            released = bool(r.get("slot_file")) and guards.release_if_ours(Path(r["slot_file"]), r.get("slot_text", ""))
        r["slot_released"] = released
        self._discover(sid)

    @staticmethod
    def group_alive(pg: int) -> bool:
        try:
            os.killpg(pg, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False

    def _reap_group(self, pg: int) -> None:
        """The leader has gone: its children (Vivado, claude) must be gone too before the heavy slot is released; any that ignore SIGTERM get SIGKILL after the grace period.
        Only a group this module created is probed, and only while it still has members."""
        end = time.time() + STOP_GRACE_S
        if self.group_alive(pg):
            try:
                self.killpg(pg, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                return
        while time.time() < end and self.group_alive(pg):
            time.sleep(0.3)
        if self.group_alive(pg):
            try:
                self.killpg(pg, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    def _watch(self, sid: str) -> None:
        try:
            proc = self.procs.get(sid)
            code = proc.wait() if proc else None
            self._reap_group(self.recs[sid]["pgid"])
            code = self._then_bitstream(sid, code)
        except BaseException:
            code = None
        finally:                                                # the slot is released and the record saved whatever happened above
            with self.lock:
                try:
                    self._end(sid, code, "the process ended")
                finally:
                    self._save()
            self._then_build(sid)

    def _then_build(self, sid: str) -> None:
        """Brief 388: an interview process that ended at the hold has settled the requirements: take a slot now (or queue for one) and carry on."""
        try:
            r = self.recs[sid]
            rid = r.get("run_id")
            if not r.get("no_slot") or r.get("stop_requested") or not rid:
                return
            rd = self.runs_dir / rid
            pend = json.loads((rd / "pending.json").read_text()).get("paused") or {}
            if pend.get("kind") != "paused" or not any(q["id"] == pend.get("id") and q.get("source") == RQ.HOLD for q in RQ.load(rd)):
                return
            with self.start_lock:
                out = self._start({"kind": "answer", "run": rid, "answer": "resume", "confirm": "start", "queue": True})
            if not (out.get("started") or out.get("queued")):
                self.recs[sid]["ended_why"] = "the build was not started: " + str(out.get("refused"))
                self._save()
        except (OSError, ValueError, KeyError, AttributeError):
            return

    def _bitstream_design(self, sid: str, code: int | None) -> Path | None:
        """The design folder to build a bitstream from: the run ended cleanly ('done', DRC closure passed, no question waiting) and was not stopped."""
        r = self.recs[sid]
        if code != 0 or r.get("stop_requested"):
            return None
        with self.lock:
            self._discover(sid)
        rid = r.get("run_id")
        if not rid:
            return None
        rd = self.runs_dir / rid
        try:
            s = json.loads((rd / "summary.json").read_text())
            name = json.loads((rd / "config.json").read_text())["name"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        design = rd / str(name)
        if s.get("stop") != "done" or (s.get("gates_last") or {}).get("drc-closure") is not True or (rd / "pending.json").exists():
            return None
        return design if SEGMENT.fullmatch(str(name)) and (design / "build.yaml").is_file() else None

    def _then_bitstream(self, sid: str, code: int | None) -> int | None:
        """Brief 388: after a run that passed DRC closure, write the bitstream in the same slot (navigator.bitstream: no board is touched)."""
        try:
            design = self._bitstream_design(sid, code)
            if design is None:
                return code
            argv = [self.python, "-m", "navigator.bitstream", str(design)]
            with self.lock:
                r = self.recs[sid]
                if r.get("stop_requested"):
                    return code
                held = self.slots.get(sid)
                proc = self._spawn(argv, self.runs_dir / "_navigator" / f"{sid}.log", slot=held.lock if held else None)
                self.procs[sid] = proc
                r.update(pid=proc.pid, pgid=pgid_of(proc.pid) or proc.pid, starttime=proc_start_time(proc.pid), argv_full=argv, step="writing the bitstream")
                self._save()
            proc.wait()
            self._reap_group(r["pgid"])
        except Exception as e:                              # the run itself ended as it did; the missing bitstream shows on the Result page
            self.recs[sid]["bitstream_error"] = redact.brief(str(e), 120)
        return code

    def _watch_pid(self, sid: str) -> None:
        while True:
            with self.lock:
                if self.recs[sid].get("status") != "running":
                    return
                if not self._alive(self.recs[sid]):
                    pg = self.recs[sid]["pgid"]
                    self.lock.release()
                    try:
                        self._reap_group(pg)
                    finally:
                        self.lock.acquire()
                    self._end(sid, None, "the process ended")
                    self._save()
                    return
            time.sleep(3)

    # -- what the form offers -------------------------------------------------------------------------------------------------------
    def tasks(self) -> dict[str, Path]:
        """Task specs a run may be started on: benchmark/course/tasks/*/spec.md (a course task; never the held-out sets)."""
        base = self.root / "benchmark" / "course" / "tasks"
        return {p.parent.name: p for p in sorted(base.glob("*/spec.md")) if SEGMENT.fullmatch(p.parent.name) and not p.is_symlink()} if base.is_dir() else {}

    def boards(self) -> list[str]:
        try:
            from flow import board_catalogue as cat
            return sorted(k for k, v in cat.load().items() if v.get("targetable") and SEGMENT.fullmatch(k))
        except Exception:
            return []

    def allowed_models(self) -> dict[str, list[str]]:
        mv = self.models_view() or {}
        rows = mv.get("table") or []
        cc = {r["model"] for r in rows if r.get("kind") == "claude_code" and r.get("model")} | set(CC_DEFAULTS)
        net = {r["model"] for r in rows if r.get("kind") in ("openrouter", "openai_compatible") and r.get("model")}
        ok = lambda ms: sorted(m for m in ms if MODEL_OK.fullmatch(m) and not FORBIDDEN_MODEL.search(m))          # noqa: E731
        return {"claude_code": ok(cc), "deepagents": ok(net)}

    @staticmethod
    def ask_form_option() -> dict[str, Any]:
        """Brief 487: on for a new design started here, when its prompts are in the pinned set."""
        from agent.graph import ask_form
        why = ask_form.missing_prompts()
        return {"on": not why, "why_not": "its prompts are not in the pinned set yet" if why else ""}

    def options(self) -> dict[str, Any]:
        mv = self.models_view() or {}
        proj = [p for p in S.project_list(self.root) if "error" not in p]
        comps = {}
        for p in proj:
            pr = S.load_project(self.root, p["name"])
            if pr is not None:
                comps[p["name"]] = [{"name": c.name, "ownership": c.ownership} for c in pr.components if c.ownership == "owned"]
        return {"tasks": sorted(self.tasks()), "projects": proj, "owned_components": comps, "boards": self.boards(), "arms": list(ARMS), "arm_note": "H1 is the CLI default; A0 (no arm) is chosen by ticking none; an arm applies to a task run (the resume command has no arm option)",
                "efforts": list(EFFORTS), "models": self.allowed_models(), "model_table": mv, "max_usd": MAX_USD, "default_usd": DEFAULT_USD,
                "profiles": self.profiles(), "switches": self.switches(),
                "target": {"choices": [{"value": "fpga", "label": "FPGA", "note": PS.NOTE["fpga"]}, {"value": "portable", "label": "Portable RTL for any system", "note": PS.NOTE["portable"]}], "default": "fpga"},
                "ask_form": self.ask_form_option(),
                "change": {"runs": CH.finished(self.runs_dir, self.boards()), "stages": CH.stage_choices(), "max_chars": CH.MAX_CHARS},
                "inputs": self.inputs(), "inputs_dir": "/".join(INPUTS_REL),
                "services": {"names": list(__import__("agent.graph.services", fromlist=["x"]).SERVICES), "supply": __import__("agent.graph.services", fromlist=["x"]).WHAT_YOU_SUPPLY,
                             "on": __import__("agent.graph.services", fromlist=["x"]).WHAT_HAPPENS_ON, "off": __import__("agent.graph.services", fromlist=["x"]).WHAT_HAPPENS_OFF},
                "permissions": self.permission_options(),
                "usage_stop_pct": guards.USAGE_STOP_PCT, "active_limit": MAX_ACTIVE, "never": "Fable, Opus, or an Anthropic model through OpenRouter; the owner's --allow-fable flag is never passed",
                "guards": ["access gate", "usage check at or above the stop refuses", "one navigator run at a time", "a heavy slot through take_heavy_slot.sh, released when the run ends"]}

    # -- the services switch and the given artefacts (brief 261) -------------------------------------------------------------------------
    def inputs_root(self) -> Path:
        return self.root.joinpath(*INPUTS_REL)

    def inputs(self) -> dict[str, list[str]]:
        """What the inputs area holds, as names relative to it: specification files, folders that hold RTL (``.sv``/``.v``/``.vhd`` only), folders that may hold tests (any folder,
        also an empty one: that is how a user says 'unverified'). No symbolic link is followed or listed."""
        from agent.graph import services as SV
        base = self.inputs_root()
        out: dict[str, list[str]] = {"specs": [], "rtl": [], "tests": []}
        if not base.is_dir() or base.is_symlink():
            return out
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(base)
            if len(rel.parts) > INPUT_DEPTH or p.is_symlink() or any(not SEGMENT.fullmatch(x) for x in rel.parts) or "__pycache__" in rel.parts:
                continue
            if p.is_file() and p.suffix.lower() in SV.SPEC_EXT and rel.name.lower().startswith("spec"):
                out["specs"].append(rel.as_posix())
            elif p.is_dir():
                if any(c.is_file() and not c.is_symlink() and c.suffix.lower() in SV.RTL_EXT for c in p.iterdir()):
                    out["rtl"].append(rel.as_posix())
                out["tests"].append(rel.as_posix())
        return out

    def build_given(self, p: dict[str, Any], argv: list[str], summary: dict[str, Any], mflag: list[str], usd: float, harness: str) -> None:
        """Kind ``given``: any combination of the three services. Every field is validated here and the argv holds names looked up in lists, never browser text."""
        from agent.graph import services as SV
        sv = p.get("services")
        if not isinstance(sv, dict) or set(sv) != set(SV.SERVICES) or not all(isinstance(v, bool) for v in sv.values()):
            raise Refused("services must be an object with req, design and verif, each true or false")
        svc = tuple(s for s in SV.SERVICES if sv[s])
        have = self.inputs()
        def pick(key: str, field: str, lst: str, flag: str) -> Path | None:
            if sv[key]:
                if p.get(field) not in (None, ""):
                    raise Refused(f"{field} is given but the {key} service is on: it would be rewritten; turn {key} off to keep it")
                return None
            v = p.get(field)
            if not isinstance(v, str) or v not in have[lst]:
                raise Refused(f"the {key} service is off, so you supply its artefact: choose {field} from what is in inputs ({flag})")
            return self.inputs_root() / v
        gs, gr_, gt = pick("req", "given_spec", "specs", "--given-spec"), pick("design", "given_rtl", "rtl", "--given-rtl"), pick("verif", "given_tests", "tests", "--given-tests")
        spec_rel = None
        if sv["req"]:
            v = p.get("spec_file")
            if not isinstance(v, str) or v not in have["specs"]:
                raise Refused("the requirements service is on: choose the plain-English specification to capture the requirements from, from inputs")
            spec_rel = (self.inputs_root() / v).relative_to(self.root).as_posix()
        elif p.get("spec_file") not in (None, ""):
            raise Refused("spec_file is given but the requirements service is off: use the given specification")
        given = SV.Given(gs, gr_, gt)
        why = SV.refusals(svc, given, areas=(self.inputs_root(),))
        if why:
            raise Refused("; ".join(why))
        board = p.get("board", "nexys_a7_100t")
        if not isinstance(board, str) or board not in self.boards():
            raise Refused("pick a board the agent can target")
        arms = p.get("arms", ["H1"])
        if not isinstance(arms, list) or not all(a in ARMS for a in arms) or len(set(arms)) != len(arms):
            raise Refused(f"arms must be a list of {', '.join(ARMS)} (empty for the A0 baseline)")
        lvl = p.get("verif_level", "V2")
        if lvl not in ("V1", "V2", "V3"):
            raise Refused("verif_level must be V1, V2 or V3")
        stop = SV.SIM_ONLY_LAST_STAGE if SV.sim_only(svc) else NAV_STOP_AFTER
        argv += ["run"] + ([spec_rel] if spec_rel else []) + ["--services", ",".join(svc) or "none", "--board", board, "--harness", harness, *mflag,
                                                                  "--harness-arm", ",".join(arms) if arms else "A0", "--max-usd", f"{usd:g}", "--stop-after", str(stop),
                                                                  "--verif-level", lvl, "--docs", "off", "--interview", "on" if sv["req"] else "off"]
        if sv["req"]:
            argv += self.ask_form_args(p, summary)
        for flag, v in (("--given-spec", gs), ("--given-rtl", gr_), ("--given-tests", gt)):
            if v is not None:
                argv += [flag, v.relative_to(self.root).as_posix()]
        if gr_ is not None or gt is not None:
            argv += ["--no-shell"]                                       # a given block or bench is simulated on its own, without the UART test shell
        argv += self.permission_args(p, "given_services", summary)
        summary.update(target="services:" + ",".join(svc), board=board, arm=",".join(arms) if arms else "A0", services=list(svc), what=SV.summary_line(svc),
                       given={k: v.relative_to(self.inputs_root()).as_posix() for k, v in (("spec", gs), ("rtl", gr_), ("tests", gt)) if v is not None},
                       hardware="no hardware: a run with a service off is simulation only and stops after stage 2 (the findings report)" if SV.sim_only(svc) else summary.get("hardware"))

    # -- permissions (brief 222) --------------------------------------------------------------------------------------------------------
    def saved_permissions(self, name: str | None) -> dict[str, Any]:
        """The settings saved for this project (or the default entry when ``name`` is None or has none), resolved with the Navigator's own default, Ask."""
        from agent.core import permissions as P
        spec = P.resolve(project=name, config_file=self.perm_file)
        saved = spec["source"].startswith("config file")
        if not saved:
            spec = {**spec, "mode": "ask", "source": "the Navigator's default (Ask): nothing is saved for this project"}
        return {**spec, "saved": saved}

    def permission_options(self) -> dict[str, Any]:
        from agent.core import permissions as P
        names = sorted({*(x["name"] for x in S.project_list(self.root) if "error" not in x), *self.tasks()})
        return {**P.view(), "projects": names, "defaults": {n or "": self.saved_permissions(n) for n in [None, *names]},
                "note": "A run started here passes its mode and overrides to the command line, so the run record says so. A run started here stops after stage 8, so it never reaches the board."}

    def permission_args(self, p: dict[str, Any], name: str | None, summary: dict[str, Any]) -> list[str]:
        """``--permissions``, ``--allow``, ``--deny``, ``--ask`` and ``--ask-above-usd`` from the request (or, absent, the settings saved for this project); raises Refused."""
        from agent.core import permissions as P
        req = p.get("permissions")
        if req is None:
            spec = self.saved_permissions(name)
        else:
            if not isinstance(req, dict) or set(req) - {"mode", "overrides", "ask_above_usd"}:
                raise Refused("permissions is an object with mode, overrides and ask_above_usd")
            if req.get("mode") not in P.MODES:
                raise Refused("pick a permission mode: " + ", ".join(P.MODE_ORDER))
            ov = req.get("overrides") or {}
            if not isinstance(ov, dict) or any(k not in P.BY_NAME or v not in P.VALUES for k, v in ov.items()):
                raise Refused("an override is one of the listed actions set to allow, ask or deny")
            ask_above = req.get("ask_above_usd", P.DEFAULT_ASK_ABOVE_USD)
            if isinstance(ask_above, bool) or not isinstance(ask_above, (int, float)) or ask_above < 0 or ask_above > MAX_USD:
                raise Refused(f"the ask-above amount is between 0 and ${MAX_USD:g}")
            spec = {"mode": req["mode"], "overrides": dict(ov), "ask_above_usd": float(ask_above), "source": "chosen on the Start page"}
        args = ["--permissions", spec["mode"], "--ask-above-usd", f"{float(spec['ask_above_usd']):g}"]
        for flag, val in (("--allow", P.ALLOW), ("--ask", P.ASK), ("--deny", P.DENY)):
            for k, v in sorted((spec.get("overrides") or {}).items()):
                if v == val and v != P.MODES[spec["mode"]]["actions"][k]:
                    args += [flag, k]
        summary["permissions"] = {"mode": spec["mode"], "overrides": {k: v for k, v in (spec.get("overrides") or {}).items() if v != P.MODES[spec["mode"]]["actions"][k]},
                                  "source": spec["source"], "ask_above_usd": float(spec["ask_above_usd"])}
        return args

    # -- verification profiles and confirmed settings (brief 194) ----------------------------------------------------------------------
    def profiles(self) -> list[dict[str, Any]]:
        """The picker's list, built here from agent.graph.profiles: a one-line summary, the switches, the extra time measured on the development design."""
        from agent.graph import assurance as AS
        return [{"name": n, "summary": VP.SUMMARY[n], "extra_time": AS.extra_time_text(n), "switches": VP.PROFILES[n], "not_wired": VP.resolve(n)["not_wired"]} for n in VP.PROFILES]

    def switches(self) -> list[dict[str, Any]]:
        """The drawer's controls: one per switch, with the allowed values (a range or a list), so the page invents none."""
        return [{"name": s.name, "kind": s.kind, "doc": s.doc, "choices": list(s.choices), "lo": s.lo, "hi": s.hi, "wired": s.wired, "consumer": s.consumer} for s in VP.SWITCHES]

    def verification(self, p: dict[str, Any], summary: dict[str, Any]) -> list[str]:
        """The validated ``--verif-profile`` and ``--set`` arguments from the request; raises Refused. Values come from the schema, never from free text."""
        name = p.get("profile", VP.DEFAULT_PROFILE)
        if name not in VP.PROFILES:
            raise Refused("pick a profile from the list")
        sw = p.get("switches", {})
        if not isinstance(sw, dict) or any(k not in VP.BY_NAME for k in sw):
            raise Refused("switches must be an object of switch names from the list")
        args = ["--verif-profile", name]
        sets: dict[str, Any] = {}
        try:
            for k, v in sw.items():
                if isinstance(v, bool):
                    v = "on" if v else "off"
                sets[k] = VP.parse_value(VP.BY_NAME[k], str(v))
            rec = VP.resolve(name, sets)
        except VP.ProfileError as e:
            raise Refused(str(e))
        for k in sw:
            if rec["effective"][k] != VP.PROFILES[name][k]:       # only a real change is passed
                v = rec["effective"][k]
                args += ["--set", f"{k}={'on' if v is True else 'off' if v is False else v}"]
        summary.update(profile=name, overrides=rec["overrides"])
        return args

    def target_args(self, p: dict[str, Any], summary: dict[str, Any]) -> list[str]:
        """Brief 268: the Target switch ("FPGA" / "Portable RTL for any system"): ``--target portable`` or nothing (fpga is the default). The value comes from the list, never from free text."""
        t = p.get("target", "fpga")
        if t not in PS.TARGETS:
            raise Refused("target must be one of " + ", ".join(PS.TARGETS))
        summary["rtl_target"] = t
        return ["--target", "portable"] if t == "portable" else []

    def settings_file(self, task: str, board: str, profile: str, summary: dict[str, Any]) -> dict[str, Any]:
        """The proposals the agent reads from the task folder (brief 194). They are the spec interview's input: the run asks one question per setting,
        with the proposed value as the default and its source as the reason, and the user answers on the Live page like any other question. This
        page builds no second confirmation screen. The explicit board and profile chosen above become the proposed values."""
        doc = VS.propose(self.tasks()[task].parent, board)
        doc = VS.apply_flags(doc, board, profile)
        summary["settings"] = "proposed to the interview: " + ", ".join(f"{k}={'ask' if e['status'] == 'ask' else 'proposed'}" for k, e in doc["settings"].items())
        return doc

    # -- validation -----------------------------------------------------------------------------------------------------------------
    def build(self, p: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
        """The argv and a safe summary, or Refused. Pure: starts nothing."""
        if not isinstance(p, dict):
            raise Refused("the request body must be a JSON object")
        kind = p.get("kind")
        if kind == "answer":
            return self.build_answer(p)
        if kind == "example":
            return self.build_example(p)
        if kind == "own":
            p = self.own_defaults(p)
        harness = p.get("harness", "claude_code")
        if harness not in ("claude_code", "deepagents"):
            raise Refused("harness must be claude_code or deepagents")
        model = p.get("model")
        allowed = self.allowed_models()[harness]
        if not isinstance(model, str) or not MODEL_OK.fullmatch(model):
            raise Refused("pick a model from the resolved table")
        if FORBIDDEN_MODEL.search(model):
            raise Refused("Fable, Opus and Anthropic models through OpenRouter are never started from the navigator")
        if model not in allowed:
            raise Refused(f"model {model!r} is not one the resolved table offers for {harness}")
        effort = p.get("effort", "medium")
        if effort not in EFFORTS:
            raise Refused(f"effort must be one of {', '.join(EFFORTS)}")
        usd = p.get("max_usd", DEFAULT_USD)
        if isinstance(usd, bool) or not isinstance(usd, (int, float)) or not (0 < float(usd) <= MAX_USD):
            raise Refused(f"the budget must be above 0 and at most ${MAX_USD:g}")
        usd = float(usd)
        argv = [self.python, "-m", "agent"]
        summary_hw = "no hardware: navigator runs stop after stage 8; stage 9 (configuration-and-debug: program, bringup, capture) needs board.lock and is run from the CLI by the owner"
        summary: dict[str, Any] = {"hardware": summary_hw, "kind": kind, "harness": harness, "model": model, "effort": effort, "max_usd": usd}
        mflag = ["--cc-model", model, "--cc-effort", effort] if harness == "claude_code" else ["--model", model]
        if kind == "task":
            t = p.get("task")
            specs = self.tasks()
            if not isinstance(t, str) or t not in specs:
                raise Refused("pick a task from the list")
            board = p.get("board", "nexys_a7_100t")
            if not isinstance(board, str) or board not in self.boards():
                raise Refused("pick a board the agent can target")
            arms = p.get("arms", ["H1"])
            if not isinstance(arms, list) or not all(a in ARMS for a in arms) or len(set(arms)) != len(arms):
                raise Refused(f"arms must be a list of {', '.join(ARMS)} (empty for the A0 baseline)")
            arg_arms = ",".join(arms) if arms else "A0"
            rel = specs[t].relative_to(self.root).as_posix()
            summary["settings_doc"] = self.settings_file(t, board, p.get("profile", VP.DEFAULT_PROFILE), summary)      # brief 194: the interview's input
            argv += ["run", rel, "--board", board, "--harness", harness, *mflag, "--harness-arm", arg_arms, "--max-usd", f"{usd:g}", "--stop-after", str(NAV_STOP_AFTER)]
            argv += self.verification(p, summary)
            argv += self.target_args(p, summary)
            argv += self.permission_args(p, t, summary)
            summary.update(target=t, board=board, arm=arg_arms, spec=rel)
        elif kind == "project":
            name = p.get("project")
            if not isinstance(name, str) or not SEGMENT.fullmatch(name) or name not in {x["name"] for x in S.project_list(self.root) if "error" not in x}:
                raise Refused("pick a managed project from the list")
            comps = p.get("components", [])
            if not isinstance(comps, list) or not all(isinstance(c, str) and SEGMENT.fullmatch(c) for c in comps):
                raise Refused("components must be a list of component names")
            req = p.get("request", "")
            if not isinstance(req, str):
                raise Refused("the change request must be text")
            req = re.sub(r"[\x00-\x1f\x7f]", " ", req).strip()
            if len(req) > 400 or req.startswith("-"):
                raise Refused("the change request is at most 400 characters and cannot start with '-'")
            if not req:
                raise Refused("write the change request: the agent resumes the design to make it")
            view = S.scope_view(self.root, name, comps, req)           # the agent's own resolution of the scope (managed.resolve_request)
            if view is None:
                raise Refused("no such managed project")
            if view.get("ask") or not view.get("will_touch"):
                raise Refused("the agent would ask first: " + str(view.get("ask") or "the request names no component"))
            if view["cannot_resume"]:                                   # brief 476: said here, not by a process that stops a moment after "Started"
                raise Refused(view["cannot_resume"])
            argv += ["resume", f"designs/{name}", req]       # a resume reads the design's own pinned settings; no profile flags here
            if comps:
                argv += ["--scope", ",".join(comps)]
            argv += ["--harness", harness, *mflag, "--max-usd", f"{usd:g}", "--stop-after", str(NAV_STOP_AFTER)]
            argv += self.permission_args(p, name, summary)
            summary.update(target=name, components=list(view["will_touch"]), request=req[:120])
        elif kind == "change":
            self.build_change(p, argv, summary, mflag, usd, harness)
        elif kind == "own":
            self.build_own(p, argv, summary, mflag, usd, harness)
        elif kind == "given":
            self.build_given(p, argv, summary, mflag, usd, harness)
        else:
            raise Refused("kind must be own, change, task, project or given")
        if any(a == "--allow-fable" for a in argv):                                  # never reachable; a tripwire
            raise Refused("--allow-fable is never passed")
        return argv, summary

    # -- the user's own request (brief 388) -----------------------------------------------------------------------------------------------
    def own_defaults(self, p: dict[str, Any]) -> dict[str, Any]:
        """For a request of one's own: the checking level is V2 unless one is chosen (the level
        the rate runs measure). When nothing is chosen and nothing is saved for this design, permissions are Auto within limits (board actions
        still ask, and the run stops before the board), so the run does not stop at every build to ask."""
        if p.get("profile", VP.DEFAULT_PROFILE) == VP.DEFAULT_PROFILE and isinstance(p.get("switches", {}), dict) and "verif_level" not in p.get("switches", {}):
            p = {**p, "switches": {**p.get("switches", {}), "verif_level": "V2"}}
        name = p.get("name")
        if p.get("permissions") is None and isinstance(name, str) and OW.NAME_RE.fullmatch(name) and not self.saved_permissions(name)["saved"]:
            return {**p, "permissions": {"mode": "auto", "overrides": {}}}
        return p

    def build_own(self, p: dict[str, Any], argv: list[str], summary: dict[str, Any], mflag: list[str], usd: float, harness: str) -> None:
        """Kind ``own``: a request the user typed in the page. It is saved outside the repository (navigator.own) and built with all three services:
        requirements interview, design, verification. The browser sends a name and the text, never a path."""
        name = p.get("name")
        board = p.get("board", "nexys_a7_100t")
        if not isinstance(board, str) or board not in self.boards():
            raise Refused("pick a board the agent can target")
        arms = p.get("arms", ["H1"])
        if not isinstance(arms, list) or not all(a in ARMS for a in arms) or len(set(arms)) != len(arms):
            raise Refused(f"arms must be a list of {', '.join(ARMS)} (empty for the A0 baseline)")
        try:
            extra = CV.extra_args(p.get("choices"), board, summary)
        except ValueError as e:
            raise Refused(str(e))
        try:
            spec = OW.save(self.root, name, p.get("request"))
        except (OW.OwnError, OSError) as e:
            raise Refused(str(e))
        argv += ["run", str(spec), "--name", name, "--board", board, "--harness", harness, *mflag, "--harness-arm", ",".join(arms) if arms else "A0",
                 "--max-usd", f"{usd:g}", "--stop-after", str(NAV_STOP_AFTER), "--interview", "on", "--docs", "off"]
        argv += extra
        argv += self.ask_form_args(p, summary)
        argv += self.verification(p, summary)
        argv += self.target_args(p, summary)
        argv += self.permission_args(p, name, summary)
        summary.update(target=name, board=board, arm=",".join(arms) if arms else "A0")

    # -- change a finished design (brief 477) ----------------------------------------------------------------------------------------------
    def change_command(self, p: dict[str, Any]) -> tuple[list[str], Path, str, int | None]:
        """The words after ``python -m agent`` that the plan and the start share. The run is looked up in the list built here, never named by path."""
        rid = p.get("run")
        if not isinstance(rid, str) or rid not in P.run_ids(self.runs_dir, 200):
            raise Refused("pick a finished run from the list")
        why = CH.cannot_change(self.runs_dir, rid, self.boards())
        if why:
            raise Refused(f"the design of {rid} cannot be changed: {why}")
        design = CH.design_dir(self.runs_dir, rid)
        try:
            req, stage = CH.words(p.get("request")), CH.start_stage(p.get("from_stage"))
        except ValueError as e:
            raise Refused(str(e))
        return CH.command(self.root, design, req, stage), design, req, stage

    def change_plan(self, p: dict[str, Any]) -> dict[str, Any]:
        """What the agent would do with the change: its own ``--dry-run``, which calls no model, writes nothing and needs no slot."""
        try:
            words, *_ = self.change_command(p)
        except Refused as e:
            return {"ok": False, "refused": str(e)}
        code, out, err = self.runner.run([self.python, "-m", "agent", *words, "--dry-run"], timeout=180, cwd=self.root)
        return {**CH.plan(code, out, err), "command": ["python", "-m", "agent", *words]}

    def build_change(self, p: dict[str, Any], argv: list[str], summary: dict[str, Any], mflag: list[str], usd: float, harness: str) -> None:
        words, design, req, stage = self.change_command(p)
        argv += [*words, "--docs", "off", "--harness", harness, *mflag, "--max-usd", f"{usd:g}", "--stop-after", str(NAV_STOP_AFTER)]
        if p.get("permissions") is None and not self.saved_permissions(design.name)["saved"]:
            p = {**p, "permissions": {"mode": "auto", "overrides": {}}}            # as for a request of one's own: it does not stop at every build to ask
        argv += self.permission_args(p, design.name, summary)
        summary.update(target=design.name, request=req[:120], changes=p["run"], from_stage=stage)

    def check_shown_plan(self, p: dict[str, Any]) -> None:
        """A change starts only at the stage the page showed: the plan is asked for again, and a different answer (or none) starts nothing."""
        now = self.change_plan(p)
        if not now["ok"]:
            raise Refused(str(now.get("refused") or now.get("asks")))
        if isinstance(p.get("shown_stage"), bool) or p.get("shown_stage") != now["stage"]:
            raise Refused(f"look at the plan first: the agent would start at {now['enters']}, which is not what the page showed")

    def build_example(self, p: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
        """Brief 195: re-run a reproducible example with its pinned setup. The browser sends the example's name and, optionally, a lower cost cap: model, effort, harness, arm
        and stop stage are the pins' (``agent/repro/examples.yaml``) and cannot be changed here, which is the point. The command is ``agent example run <name> --no-slot`` (the navigator
        holds the slot); the child runs the pre-flight again and refuses, naming the check, when a pin does not hold."""
        from agent.repro import registry as RR
        try:
            reg = RR.load()
        except Exception as e:                                           # noqa: BLE001
            raise Refused("the examples file cannot be read: " + redact.brief(str(e), 80))
        name = p.get("example")
        if not isinstance(name, str) or name not in {e["name"] for e in reg["examples"]}:
            raise Refused("pick an example from the list")
        cap = float(reg["pins"]["max_usd"])
        usd = p.get("max_usd", cap)
        if isinstance(usd, bool) or not isinstance(usd, (int, float)) or not (0 < float(usd) <= cap):
            raise Refused(f"the budget must be above 0 and at most the pinned ${cap:g}")
        argv = [self.python, "-m", "agent", "example", "run", name, "--no-slot", "--max-usd", f"{float(usd):g}"]
        return argv, {"kind": "example", "target": f"ex_{name}", "example": name, "max_usd": float(usd), "hardware": "no hardware: the pinned setup stops after timing closure (stage 6)",
                      "harness": reg["pins"]["harness"], "model": reg["pins"]["cc_model"], "effort": reg["pins"]["cc_effort"]}

    def run_cap(self, rid: str) -> list[str]:
        """``--max-usd`` of the run being resumed: without it a resume starts from the default cap, not the one the user chose."""
        try:
            v = float(json.loads((self.runs_dir / rid / "config.json").read_text())["run_limits"]["usd"])
        except (OSError, ValueError, KeyError, TypeError):
            return []
        return ["--max-usd", f"{v:g}"] if 0 < v <= MAX_USD else []

    @staticmethod
    def round_answers(given: Any, pend: dict[str, Any]) -> dict[str, Any]:
        """Brief 487: the page's answers to a round, held against the questions the run is waiting on: a number of a choice, own words, or "don't care"."""
        asked = {str(q.get("n")): q for q in pend.get("questions") or [] if isinstance(q, dict)}
        if not isinstance(given, dict) or not given or set(given) - set(asked):
            raise Refused("answer the questions the run is waiting on")
        out: dict[str, Any] = {}
        for n, v in given.items():
            if not isinstance(v, dict) or set(v) - {"pick", "words", "dont_care"}:
                raise Refused(f"question {n}: an answer is a choice, your own words or don't care")
            words, pick = v.get("words", ""), v.get("pick")
            if not isinstance(words, str) or len(words) > 400:
                raise Refused(f"question {n}: your own words are at most 400 characters")
            words = re.sub(r"[\x00-\x1f\x7f]", " ", words).strip()
            if v.get("dont_care") is True:
                out[n] = {"dont_care": True}
            elif pick is not None:
                if type(pick) is not int or not 1 <= pick <= len(asked[n].get("choices") or []):
                    raise Refused(f"question {n}: pick one of its choices")
                out[n] = {"pick": pick, "words": words}
            elif words:
                out[n] = {"words": words}
            else:
                raise Refused(f"question {n} has no answer")
        return out

    @staticmethod
    def ask_form_args(p: dict[str, Any], summary: dict[str, Any]) -> list[str]:
        """Brief 487: how the interview asks. The page sends its choice; without one the command line's default stands."""
        v = p.get("ask_form", "proposed")
        if v not in ("proposed", "choices"):
            raise Refused("ask_form must be proposed or choices")
        if v == "proposed":
            return []
        from agent.graph import ask_form
        if why := ask_form.missing_prompts():
            raise Refused("short questions with choices cannot be used here: " + redact.text(why)[:200])
        summary["ask_form"] = v
        return ["--ask-form", "choices"]

    def build_answer(self, p: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
        """Brief 182: resume a run that paused on a question of its own, with the user's answer: ``python -m agent resume <run id> --reply '{"answer": ...}'``.
        The run is looked up in the list of run directories the service built (never named by path); the answer is data in one argv element and cannot start a flag."""
        rid = p.get("run")
        if not isinstance(rid, str) or rid not in P.run_ids(self.runs_dir, 200):
            raise Refused("pick a run from the list")
        try:
            pend = json.loads((self.runs_dir / rid / "pending.json").read_text()).get("paused") or {}
        except (OSError, ValueError, AttributeError):
            pend = {}
        if pend.get("kind") == "permission":                        # brief 222: the question is a permission; the answer is allow or deny, never free text
            ans = p.get("answer")
            if ans not in ("allow", "deny"):
                raise Refused("a permission question is answered allow or deny")
            argv = [self.python, "-m", "agent", "resume", rid, "--reply", json.dumps({"decision": ans, "by": "you (Navigator)"}), *self.run_cap(rid)]
            return argv, {"kind": "answer", "target": rid, "run_id": rid, "hardware": "no hardware: the run resumes at its permission question", "answer": ans}
        if pend.get("kind") == "paused":                            # a pause (yours, or the hold after the interview): carry on
            if p.get("answer") != "resume":
                raise Refused("a paused run is answered with resume")
            argv = [self.python, "-m", "agent", "resume", rid, "--reply", json.dumps({"resume": True}), *self.run_cap(rid)]
            return argv, {"kind": "answer", "target": rid, "run_id": rid, "hardware": "no hardware: the run carries on from its pause", "answer": "resume"}
        if pend.get("kind") != "question":
            raise Refused("that run is not waiting for an answer to a question of its own")
        if pend.get("form") == "choices":                           # brief 487: a round is answered in one go
            given = self.round_answers(p.get("answers"), pend)
            argv = [self.python, "-m", "agent", "resume", rid, "--reply", json.dumps({"answers": given}), *self.run_cap(rid)]
            return argv, {"kind": "answer", "target": rid, "run_id": rid, "hardware": "no hardware: the run resumes at its questions", "answer": f"{len(given)} answers"}
        ans = p.get("answer")
        if not isinstance(ans, str):
            raise Refused("the answer must be text")
        ans = re.sub(r"[\x00-\x1f\x7f]", " ", ans).strip()
        if not ans or len(ans) > 400:
            raise Refused("the answer is 1 to 400 characters")
        argv = [self.python, "-m", "agent", "resume", rid, "--reply", json.dumps({"answer": ans}), *self.run_cap(rid)]
        return argv, {"kind": "answer", "target": rid, "run_id": rid, "hardware": "no hardware: the run resumes at its question", "answer": ans[:80]}

    # -- start, stop, list ----------------------------------------------------------------------------------------------------------
    def active(self) -> list[str]:
        return [k for k, r in self.recs.items() if r.get("status") == "running" and (k in self.procs or self._alive(r))]

    def start(self, p: dict[str, Any]) -> dict[str, Any]:
        """Guards, then spawn. The registry lock is held only to read or change the registry, never while the usage check or the slot script runs (they can take a minute),
        so the Live page keeps answering; a second start meanwhile is refused."""
        if not self.start_lock.acquire(blocking=False):
            return {"started": False, "refused": "another start is in progress"}
        try:
            return self._start(p)
        finally:
            self.start_lock.release()

    def past_clarify(self, rd: Path) -> bool:
        """Has the run got beyond stage 0 (requirements)? Unknown counts as yes: the next process then takes a slot."""
        try:
            name = json.loads((rd / "config.json").read_text())["name"]
        except (OSError, ValueError, KeyError, TypeError):
            return True
        if any(r.get("source") == RQ.HOLD and r.get("status") == "done" for r in RQ.load(rd)):
            return True
        return any(not f.name.startswith("00_") for f in (rd / str(name) / "build" / "review").glob("[0-9][0-9]_*.html"))

    def no_slot(self, p: dict[str, Any], summary: dict[str, Any]) -> bool:
        """May this start run without a heavy slot (brief 388)? Only the interview: reading a new request of your own, and answering while the run is
        still at stage 0. Such a process is told to stop before stage 1 (``agent.graph.requests.HOLD_ENV``), so no simulation and no Vivado starts in it."""
        if p.get("kind") == "own":
            return True
        if p.get("kind") != "answer" or summary.get("answer") == "resume":
            return False
        rid = summary.get("run_id")
        return bool(rid) and not self.past_clarify(self.runs_dir / rid)

    def _start(self, p: dict[str, Any]) -> dict[str, Any]:
        try:
            if not isinstance(p, dict) or p.get("confirm") != "start":
                raise Refused("a start needs the confirmation the form sends")
            if self.gate is not None:
                try:
                    self.gate("python -m navigator (start a run)")
                except Exception as e:                          # AccessDenied
                    raise Refused("access gate: " + redact.text(str(e))[:160])
            argv, summary = self.build(p)
            for row in (self.models_view() or {}).get("table") or []:      # the CLI applies the whole resolved table, not just the flag: refuse if a network purpose names a forbidden model
                if row.get("kind") in ("openrouter", "openai_compatible", "anthropic_api") and FORBIDDEN_MODEL.search(str(row.get("model") or "")):
                    raise Refused(f"the resolved model table sends purpose {row.get('name')!r} to a forbidden model ({row.get('model')}) over the network: fix the model files first")
            with self.lock:
                busy = self.active() + list(self.queued)
            if len(busy) >= MAX_ACTIVE:
                raise Refused(f"a navigator run is already going or queued ({', '.join(busy)}); one at a time")
            if p.get("kind") == "change":
                self.check_shown_plan(p)
            ok, why, reading = guards.usage_guard(self.handoff, self.runner, self.usage_stop)
            if not ok:
                raise Refused(why)
            sid = f"n-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
            doc = summary.pop("settings_doc", None)
            if doc is not None:                                  # brief 194: the run reads the confirmed settings from a file it will re-check
                import yaml
                sf = self.runs_dir / "_navigator" / f"{sid}.settings.yaml"
                sf.parent.mkdir(parents=True, exist_ok=True)
                sf.write_text(yaml.safe_dump(doc, sort_keys=False))
                argv = [*argv, "--settings", str(sf), "--interview", "on"]          # the questions go to the Live page, as any interview question does
            slot = NoSlot() if self.no_slot(p, summary) else self._slot(summary)
            try:
                slot.take()
            except guards.LockBusy as e:
                if p.get("queue") is True:
                    return self._enqueue(sid, argv, summary, reading, str(e))
                raise Refused(str(e))
        except Refused as e:
            return {"started": False, "refused": str(e)}
        return self._launch(sid, argv, summary, reading, slot)

    def _slot(self, summary: dict[str, Any]) -> guards.HeavySlot:
        text = guards.lock_text(f"agent run {summary.get('target', '')[:40]} (Vivado impl, peak 6G)", RUN_HOURS, guards.RUN_PREFIX)
        return guards.HeavySlot(self.handoff, self.runner, text)

    def _spawn(self, argv: list[str], log: Path, hold: bool = False, slot: Path | None = None) -> Proc:
        env = dict(os.environ)
        env.pop(RQ.HOLD_ENV, None)
        env.pop("FDA_HEAVY_SLOT", None)
        if slot is not None:                            # the flow's own heavy steps (Verilator coverage, mutants) run inside this slot and do not wait for it
            env["FDA_HEAVY_SLOT"] = str(slot)
        if hold:                                        # no slot is held: the run stops before stage 1
            env[RQ.HOLD_ENV] = "1"
        env.setdefault("FDA_VIVADO_MAX", "2")          # brief 388: the run holds a slot the admission script gave, so another slot's Vivado must not fail its build
        return self.spawner.spawn(argv, self.root, env, log)

    def _launch(self, sid: str, argv: list[str], summary: dict[str, Any], reading: dict[str, Any] | None, slot: guards.HeavySlot) -> dict[str, Any]:
        text = slot.text
        try:
            started = time.time()
            try:
                proc = self._spawn(argv, self.runs_dir / "_navigator" / f"{sid}.log", hold=isinstance(slot, NoSlot), slot=slot.lock)
            except BaseException:
                guards.release_all(slot)
                raise
        except Refused as e:
            return {"started": False, "refused": str(e)}
        try:
            with self.lock:
                self.slots[sid] = slot
                self.procs[sid] = proc
                rec = {"id": sid, "status": "running", "started": now_s(), "started_epoch": started, "pid": proc.pid, "pgid": pgid_of(proc.pid) or proc.pid,
                       "starttime": proc_start_time(proc.pid), "summary": summary, "argv_full": list(argv), "command": [Path(argv[0]).name if i == 0 else a for i, a in enumerate(argv)][:40],
                       "log": f"runs/_navigator/{sid}.log", "slot_file": str(slot.lock or ""), "slot_text": text, "no_slot": isinstance(slot, NoSlot), "run_id": summary.get("run_id"), "usage": {"percent": reading["percent"] if reading else None}}
                self.recs[sid] = rec
                self._save()
                t = threading.Thread(target=self._watch, args=(sid,), daemon=True)
                t.start()
                self.threads.append(t)
                return {"started": True, "id": sid, "record": self._public(rec)}
        except BaseException as e:                         # bookkeeping failed after the process started: stop its group and free the slot rather than leave it unwatched
            try:
                self.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
            with self.lock:
                self.recs.pop(sid, None)
                self.slots.pop(sid, None)
                self.procs.pop(sid, None)
            guards.release_all(slot)
            if isinstance(e, Exception):
                return {"started": False, "refused": "the run could not be registered, so it was stopped and its slot released: " + redact.brief(str(e), 100)}
            raise

    # -- the queue (brief 388) ---------------------------------------------------------------------------------------------------------
    def _enqueue(self, sid: str, argv: list[str], summary: dict[str, Any], reading: dict[str, Any] | None, why: str) -> dict[str, Any]:
        held = "; ".join(f"{h['who']} (expected to finish {h['until']})" for h in guards.holders(self.handoff))
        why = f"Held by: {held}." if held else why
        q = {"id": sid, "argv": list(argv), "summary": summary, "reading": reading, "since": now_s(), "why": why, "stop": threading.Event()}
        with self.lock:
            self.queued[sid] = q
        t = threading.Thread(target=self._wait_for_slot, args=(sid, q), daemon=True)
        t.start()
        self.threads.append(t)
        return {"started": False, "queued": True, "id": sid, "why": why, "holders": guards.holders(self.handoff),
                "note": f"Queued. It starts by itself when a slot is free (asked every {int(self.queue_poll_s)} s). Keep this Navigator running: a restart drops the queue."}

    def _wait_for_slot(self, sid: str, q: dict[str, Any]) -> None:
        try:
            self._wait(sid, q)
        except Exception as e:                              # an entry is never left "queued" with nothing asking for it
            self._drop(sid, "waiting for a slot failed: " + redact.brief(str(e), 120))

    def _wait(self, sid: str, q: dict[str, Any]) -> None:
        while not q["stop"].wait(self.queue_poll_s):
            ok, why, reading = guards.usage_guard(self.handoff, self.runner, self.usage_stop)
            if not ok:
                self._drop(sid, why)
                return
            slot = self._slot(q["summary"])
            try:
                slot.take()
            except guards.LockBusy as e:
                q["why"] = "; ".join(f"Held by: {h['who']} (expected to finish {h['until']})." for h in guards.holders(self.handoff)) or str(e)
                continue
            with self.start_lock:                          # not between a start's checks and its record
                with self.lock:
                    gone = q["stop"].is_set()
                    self.queued.pop(sid, None)
                if gone:
                    guards.release_all(slot)
                    return
                r = self._launch(sid, q["argv"], q["summary"], reading, slot)
            if not r.get("started"):
                self._drop(sid, r.get("refused") or "it could not be started")
            return

    def _drop(self, sid: str, why: str) -> None:
        with self.lock:
            q = self.queued.pop(sid, None)
            summary = q["summary"] if q else (self.recs.get(sid) or {}).get("summary", {})
            self.recs[sid] = {"id": sid, "status": "ended", "started": now_s(), "ended": now_s(), "ended_why": "not started: " + why, "summary": summary,
                              "run_id": summary.get("run_id"), "pid": 0, "pgid": 0}

    def stop(self, sid: str) -> dict[str, Any]:
        with self.lock:
            if isinstance(sid, str) and sid in self.queued:
                self.queued[sid]["stop"].set()
                self._drop(sid, "cancelled while it was queued")
                return {"stopped": True, "id": sid, "note": "removed from the queue: nothing had started"}
            r = self.recs.get(sid) if isinstance(sid, str) and START_ID.fullmatch(sid) else None
            if r is None:
                return {"stopped": False, "refused": "no such run started from this navigator: only a run it started can be stopped here"}
            if r.get("status") != "running":
                return {"stopped": False, "refused": "that run has already ended"}
            if not self._alive(r) and sid not in self.procs:
                return {"stopped": False, "refused": "the process is not the one that was started (gone, or its pid reused): nothing was signalled"}
            pid, pg = r["pid"], r["pgid"]
            if pid <= 1 or pid != pg or pgid_of(pid) != pg or proc_start_time(pid) != r["starttime"] or not self._cmdline_ok(r):
                return {"stopped": False, "refused": "the process is not the leader of its own group any more: nothing was signalled"}
            try:
                self.killpg(pg, signal.SIGTERM)
            except ProcessLookupError:
                return {"stopped": False, "refused": "the process had already gone"}
            r["stop_requested"] = now_s()
            self._save()
            t = threading.Thread(target=self._escalate, args=(sid, pid, pg, r["starttime"]), daemon=True)
            t.start()
            self.threads.append(t)
            return {"stopped": True, "id": sid, "note": f"SIGTERM sent to the run's process group; SIGKILL follows after {STOP_GRACE_S} s if it is still there"}

    @staticmethod
    def _cmdline_ok(r: dict[str, Any]) -> bool:
        """The process must still carry the argv this module started it with (a forged or stale registry entry naming another process fails here)."""
        try:
            got = Path(f"/proc/{r['pid']}/cmdline").read_bytes().split(b"\0")[:-1]
        except OSError:
            return False
        return [g.decode(errors="replace") for g in got] == list(r.get("argv_full") or ["\0"])

    def _escalate(self, sid: str, pid: int, pg: int, starttime: int | None) -> None:
        """After SIGTERM: SIGKILL the group if anything in it is still there when the grace period ends (the leader going is not enough)."""
        end = time.time() + STOP_GRACE_S
        while time.time() < end and self.group_alive(pg):
            time.sleep(0.5)
        if self.group_alive(pg):
            try:
                self.killpg(pg, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    def _discover(self, sid: str) -> None:
        """Find the run directory of a started run: the run id its output printed, else the one new directory created since the start (the task's own name)."""
        try:
            self._discover_inner(sid)
        except Exception:                                  # a malformed record file in the run directory must not break the watcher
            pass

    def _discover_inner(self, sid: str) -> None:
        r = self.recs[sid]
        if r.get("run_id"):
            return
        found = None
        try:
            txt = (self.root / r["log"]).read_text(errors="replace")[:200_000] if (self.root / r["log"]).is_file() else ""
            if not txt:
                txt = (self.runs_dir / "_navigator" / f"{sid}.log").read_text(errors="replace")[:200_000]
        except OSError:
            txt = ""
        for m in re.finditer(r'"run_id":\s*"([A-Za-z0-9][A-Za-z0-9_.-]{0,80})"', txt):
            if (self.runs_dir / m.group(1) / "config.json").is_file():
                found = m.group(1)
        if found is None:
            claimed = {x.get("run_id") for x in self.recs.values()}
            want = (r.get("summary") or {}).get("target")
            for rid in sorted(P.run_ids(self.runs_dir, 60)):
                cfgp = self.runs_dir / rid / "config.json"
                try:
                    fresh = cfgp.stat().st_mtime >= r["started_epoch"] - 2
                    cfg = json.loads(cfgp.read_text())
                    name = cfg.get("name") if isinstance(cfg, dict) else None
                except (OSError, ValueError):
                    continue
                if fresh and rid not in claimed and name == want:
                    found = rid
                    break
        if found:
            r["run_id"] = found

    def _public(self, r: dict[str, Any]) -> dict[str, Any]:
        keys = ("id", "status", "started", "ended", "exit_code", "ended_why", "summary", "command", "log", "run_id", "stop_requested", "slot_released", "pid", "step", "bitstream_error")
        out = {k: r.get(k) for k in keys if k in r}
        out["slot"] = {"job": "none: reading your request and asking questions need no slot" if r.get("no_slot") else r.get("slot_text"), "released": r.get("slot_released")}
        return out

    def records(self) -> list[dict[str, Any]]:
        with self.lock:
            for sid, r in self.recs.items():
                if r.get("status") == "running":
                    self._discover(sid)
            waiting = [{"id": k, "status": "queued", "started": q["since"], "summary": q["summary"], "run_id": q["summary"].get("run_id"), "why": q["why"]} for k, q in self.queued.items()]
            return waiting + [self._public(r) for _, r in sorted(self.recs.items(), reverse=True)]
