"""The checkpoint bus (brief 265): the roles of one run post typed, stamped checkpoints to append-only logs and read each other's, through the walls.

Why: with ``--concurrency on`` the Verifier (and the Modeller) work while the Designer writes, and verification of an RTL snapshot goes on while it is
synthesised. Each role needs to see the others' milestones ("RTL snapshot ``v`` is sim-ready", "tests ready", "results for ``v``") without seeing
the others' work. So the bus carries **milestones and identifiers, never working files**, and what each role may read is generated from the same read
lists as the file jail (``agent.graph.roles.ROLES``), not typed by hand:

* every checkpoint kind has a schema; each field has a *source artefact* (spec, rtl, model, tests, ...) and a *level*: ``meta`` (a hash, a count, an id,
  a name, a measured number: deliverable to any reader the kind lists) or ``content`` (derived from the artefact's text: deliverable only to a role
  whose jail may read that artefact);
* a role reads only what ``visible_to`` says; a field it may not see is removed from what it gets;
* a post is refused when its payload would carry text of an artefact one of its readers may not read (``leak guard``: any 20 consecutive
  characters of a line of that artefact's files, found in the payload), when its schema is not met, or when the poster may not post that kind;
* a refusal is logged (``refused.jsonl``) and never posted.

The log is ``build/checkpoints/<role>.jsonl`` (one line per checkpoint, written with a single ``O_APPEND`` write so two processes cannot interleave a
line), so the Claude Code MCP server (a separate process) and the run see the same bus. A snapshot is the SHA-256 (12 hex digits) of the design's own
RTL files; a checkpoint about a snapshot names it, and :meth:`Bus.credited` only credits a result whose snapshot is the one on disk and was never
superseded. :meth:`Bus.accept_bitstream` refuses a bitstream with no passing verification of its own snapshot.

Nothing here calls a model. The bus is off unless the run was started with ``--concurrency on``.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from agent.graph.roles import ROLES

DIR = ("build", "checkpoints")
#: the bus's own names for the roles; the jail's names map onto them
LANES = ("requirements", "modeller", "verifier", "designer")
ACTORS = (*LANES, "flow", "user")
JAIL_ROLE = {"clarify": "requirements", "model": "modeller", "tests": "verifier", "rtl": "designer"}
BUS_ROLE = {v: k for k, v in JAIL_ROLE.items()}
#: one representative path per artefact, to ask a role's read list whether it may read the artefact (the same patterns the file jail applies)
ARTEFACT_PATH = {"spec": "spec.yaml", "model": "model.py", "tests": "tests/test_bench_rtl.py", "rtl": "rtl/top.sv", "reports": "build/reports/utilization.rpt"}
#: the files of each artefact, for the leak guard (glob patterns under the design directory)
ARTEFACT_FILES = {"model": ("model.py",), "tests": ("tests/**/*", "verif/**/*", "hw_checks.py"), "rtl": ("rtl/**/*",), "spec": ("spec.yaml", "spec.md")}
LEAK_LINE = 20                 # a line of at least this many characters (after trimming) of a file one reader may not read is a leak when it is in a payload
MAX_TEXT = 300                 # the longest free-text field
PATIENCE_S = 3600.0


class BusRefused(Exception):
    """A post or an acceptance the bus will not make (the message says why)."""


def can_read(actor: str, artefact: str) -> bool:
    """May ``actor`` read ``artefact``? Same patterns as the jail (``RoleJail._ok`` over ``ROLES[..]["read"]``). The flow and the user read everything."""
    if actor in ("flow", "user"):
        return True
    return any(fnmatch.fnmatch(ARTEFACT_PATH[artefact], p) for p in ROLES[BUS_ROLE[actor]]["read"])


@dataclass(frozen=True)
class Field:
    type: str                  # str | int | float | bool | ids | names | hash | text
    source: str = "spec"       # the artefact the value is derived from
    level: str = "meta"        # meta | content
    required: bool = True


@dataclass(frozen=True)
class Kind:
    posters: tuple[str, ...]
    readers: tuple[str, ...]
    fields: dict[str, Field]
    doc: str = ""


_ALL = ACTORS
_H = Field("hash")
_IDS = Field("ids")
KINDS: dict[str, Kind] = {
    "spec_frozen": Kind(("requirements", "flow"), _ALL, {"spec_hash": _H, "requirement_ids": _IDS}, "the specification is frozen (its hash); the requirement ids it holds"),
    "port_list_frozen": Kind(("requirements", "flow"), _ALL, {"ports": Field("names")}, "the port list is frozen"),
    "requirement_changed": Kind(("requirements", "flow"), _ALL, {"ids": _IDS, "reason": Field("text")}, "a requirement was added or changed after a spec return"),
    "model_ready": Kind(("modeller",), ("verifier", "designer", "flow", "user"), {"model_hash": _H}, "the blind model is written (its hash, not its text)"),
    "test_plan_ready": Kind(("verifier",), ("designer", "verifier", "flow", "user"), {"requirement_ids": _IDS}, "the requirements the tests will cover"),
    "tests_compile_stub": Kind(("verifier", "flow"), ("verifier", "flow", "user"),
                               {"ok": Field("bool"), "problems": Field("text", "tests", "content", False)}, "the tests load against a port-only stub; the problems quote the bench, so the Designer is not a reader"),
    "tests_ready": Kind(("verifier",), _ALL, {"tests_hash": _H, "count": Field("int")}, "the tests are written (hash, count)"),
    "results": Kind(("verifier", "flow"), _ALL, {"passes": _IDS, "fails": _IDS, "all_pass": Field("bool"), "replay": Field("text", "rtl", "content", False)},
                    "pass or fail per requirement id against the snapshot named; the replay (the failing check's name and message, which can quote RTL) is delivered only to roles that may read the RTL"),
    "coverage_holes": Kind(("verifier", "flow"), ("designer", "verifier", "flow", "user"), {"holes": Field("names")}, "coverage bins not hit (names)"),
    "rtl_snapshot": Kind(("designer", "flow"), _ALL, {"state": Field("str"), "ports": Field("names"), "files": Field("int")},
                         "RTL snapshot `v` exists (state written | lint_clean | sim_ready) and its port list, never its text"),
    "synthesis_done": Kind(("designer", "flow"), _ALL, {"lut": Field("int", "reports", required=False), "ff": Field("int", "reports", required=False), "wns_ns": Field("float", "reports", required=False)}, "post-synthesis utilisation and timing"),
    "implementation_done": Kind(("designer", "flow"), _ALL, {"wns_ns": Field("float", "reports", required=False), "whs_ns": Field("float", "reports", required=False)}, "post-route timing"),
    "bitstream": Kind(("flow",), _ALL, {"verified_snapshot": _H}, "a bitstream, accepted only with a passing verification of the same snapshot"),
    "verification_started": Kind(("flow",), _ALL, {}, "verification of the snapshot named is running"),
    "implementation_started": Kind(("flow",), _ALL, {"stage": Field("str")}, "synthesis or implementation of the snapshot named is running"),
    "superseded": Kind(("flow",), _ALL, {"old": _H, "new": _H, "reason": Field("str"), "inflight": Field("names")},
                       "a new snapshot replaced `old`: in-flight work on `old` is not credited"),
    "note": Kind(ACTORS, ACTORS, {"text": Field("text", "spec", "meta")}, "a short question or note to one role or to the user; delivered only to the addressee"),
}


def visibility(kind: str, reader: str) -> str:
    """``full`` (every field), ``meta`` (the content-level fields removed) or ``none`` for ``reader`` on ``kind``: generated from the read lists, never typed."""
    k = KINDS[kind]
    if reader not in k.readers:
        return "none"
    return "full" if all(can_read(reader, f.source) for f in k.fields.values() if f.level == "content") else "meta"


def matrix() -> dict[str, dict[str, str]]:
    """The who-sees-which-checkpoint matrix: kind -> reader -> full | meta | none (what the Navigator page and the figure show)."""
    return {kind: {a: visibility(kind, a) for a in ACTORS} for kind in KINDS}


def snapshot_hash(design: Path) -> str:
    """The snapshot id: SHA-256 (12 hex digits) over the design's own RTL files (path and bytes), in name order."""
    from flow import sources
    h = hashlib.sha256()
    for p in sources.design_rtl(Path(design)):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()[:12]


def file_hash(design: Path, names: tuple[str, ...]) -> str:
    h = hashlib.sha256()
    for pat in names:
        for p in sorted(Path(design).glob(pat)):
            if p.is_file() and "__pycache__" not in p.parts:
                h.update(str(p.relative_to(design)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()[:12]


_WS = re.compile(r"\s+")


def _shingles(s: str) -> set[str]:
    return {s[i:i + LEAK_LINE] for i in range(max(0, len(s) - LEAK_LINE + 1))}


def _quotes(strings: list[str], corpus: set[str]) -> str | None:
    """The first corpus line a payload quotes: LEAK_LINE consecutive characters of it are in one of the payload's strings (a fragment of a line leaks too)."""
    sh = set().union(*(_shingles(x) for x in strings)) if strings else set()
    return next((ln for ln in sorted(corpus) if any(ln[i:i + LEAK_LINE] in sh for i in range(len(ln) - LEAK_LINE + 1))), None)


def _norm(s: str) -> str:
    return _WS.sub(" ", s).strip()


def _corpus(design: Path, artefact: str) -> set[str]:
    """The normalised lines of at least LEAK_LINE characters of an artefact's files, minus any line the specification also holds (a port name is not a leak)."""
    lines: set[str] = set()
    for pat in ARTEFACT_FILES.get(artefact, ()):
        for p in sorted(Path(design).glob(pat)):
            if p.is_file() and "__pycache__" not in p.parts and p.stat().st_size < 400_000:
                try:
                    lines.update(n for n in (_norm(x) for x in p.read_text(errors="replace").splitlines()) if len(n) >= LEAK_LINE)
                except OSError:
                    pass
    if artefact != "spec":
        spec = ""
        for f in ("spec.yaml", "spec.md"):
            if (Path(design) / f).is_file():
                spec += _norm((Path(design) / f).read_text(errors="replace")) + " "
        lines = {x for x in lines if x not in spec}
    return lines


def _strings(v: Any) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [s for x in v.values() for s in _strings(x)]
    if isinstance(v, (list, tuple)):
        return [s for x in v for s in _strings(x)]
    return []


def _check_type(name: str, f: Field, v: Any) -> None:
    ok = {"str": lambda x: isinstance(x, str) and len(x) <= 80, "int": lambda x: isinstance(x, int) and not isinstance(x, bool),
          "float": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool), "bool": lambda x: isinstance(x, bool),
          "hash": lambda x: isinstance(x, str) and re.fullmatch(r"[0-9a-f]{8,64}", x) is not None,
          "text": lambda x: isinstance(x, str) and len(x) <= MAX_TEXT,
          "ids": lambda x: isinstance(x, list) and len(x) <= 200 and all(isinstance(i, str) and len(i) <= 40 for i in x),
          "names": lambda x: isinstance(x, list) and len(x) <= 200 and all(isinstance(i, str) and len(i) <= 80 for i in x)}[f.type]
    if not ok(v):
        raise BusRefused(f"field {name!r} is not a valid {f.type}")


class Bus:
    """One run's checkpoint bus over ``<design>/build/checkpoints``."""

    def __init__(self, design: Path, now: Callable[[], float] = time.time):
        self.design, self.dir, self._now = Path(design), Path(design).joinpath(*DIR), now
        self._lock = threading.RLock()

    # ---- writing -------------------------------------------------------------------------------------------------
    def _append(self, name: str, row: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        data = (json.dumps(row, sort_keys=True) + "\n").encode()
        fd = os.open(self.dir / name, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, data)                                # one write: lines never interleave between processes
        finally:
            os.close(fd)

    def _refuse(self, actor: str, kind: str, why: str) -> None:
        self._append("refused.jsonl", {"ts": self._now(), "role": actor, "kind": kind, "why": why})
        raise BusRefused(why)

    def _guard(self, actor: str, kind: str, fields: dict, to: str | None) -> None:
        """The leak guard: no string of the payload may hold a line of an artefact one of its readers may not read."""
        hit = self._leak(kind, fields, to)
        if hit:
            self._refuse(actor, kind, f"the payload would carry text of the {hit[0]} files to {', '.join(hit[1])}, who may not read them (wall)")

    def _leak(self, kind: str, fields: dict, to: str | None) -> tuple[str, list[str]] | None:
        k = KINDS[kind]
        for n, v in fields.items():
            f = k.fields.get(n)
            if f is None or f.type in ("ids", "names"):
                continue                                          # identifiers, which RTL lines legitimately contain
            to_all = [to] if kind == "note" and to else list(k.readers)
            readers = [r for r in to_all if f.level == "meta" or can_read(r, f.source)]       # a content field is cut for the others
            strings = [_norm(x) for x in _strings(v)]
            for art in ("rtl", "tests", "model"):
                blocked = [r for r in readers if r in LANES and not can_read(r, art)]
                if blocked and strings and _quotes(strings, _corpus(self.design, art)):
                    return art, blocked
        return None

    def post(self, actor: str, kind: str, fields: dict | None = None, snapshot: str | None = None, to: str | None = None) -> dict:
        fields = dict(fields or {})
        if kind not in KINDS:
            raise BusRefused(f"unknown checkpoint kind {kind!r}")
        k = KINDS[kind]
        if actor not in k.posters:
            self._refuse(actor, kind, f"{actor} may not post {kind} (posters: {', '.join(k.posters)})")
        extra = sorted(set(fields) - set(k.fields))
        if extra:
            self._refuse(actor, kind, f"{kind} has no field {extra[0]!r}; checkpoints carry the fields of their schema and nothing else")
        for n, f in k.fields.items():
            if n not in fields:
                if f.required:
                    self._refuse(actor, kind, f"{kind} needs field {n!r}")
                continue
            try:
                _check_type(n, f, fields[n])
            except BusRefused as e:
                self._refuse(actor, kind, str(e))
        if kind == "note":
            if to not in ACTORS or to == actor:
                self._refuse(actor, kind, "a note is addressed to another role or the user")
        elif to is not None:
            self._refuse(actor, kind, "only a note is addressed")
        self._guard(actor, kind, fields, to)
        with self._lock:
            n = len(self.read_all(actor=actor)) + 1
            row = {"id": f"{actor}-{n}", "ts": round(self._now(), 3), "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "role": actor, "kind": kind,
                   **({"snapshot": snapshot} if snapshot else {}), **({"to": to} if to else {}), "fields": fields}
            self._append(f"{actor}.jsonl", row)
        return row

    # ---- reading -------------------------------------------------------------------------------------------------
    def read_all(self, actor: str | None = None) -> list[dict]:
        """Every row on the bus (or one poster's), oldest first. The run's own view; a role reads through :meth:`read`."""
        rows: list[dict] = []
        files = [self.dir / f"{actor}.jsonl"] if actor else sorted(self.dir.glob("*.jsonl")) if self.dir.is_dir() else []
        for f in files:
            if f.stem not in ACTORS or not f.is_file():                   # refused.jsonl and lanes.jsonl are not checkpoint logs
                continue
            for line in f.read_text().splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass                                      # a half-written line: not yet a checkpoint
        rows.sort(key=lambda r: (r["ts"], r["id"]))
        return rows

    def visible_to(self, reader: str, row: dict) -> dict | None:
        """``row`` as ``reader`` may see it, or None. A note is seen by its poster and its addressee (and the user and the flow); content fields are cut for a reader who may not read their source."""
        k = KINDS[row["kind"]]
        if reader not in k.readers:
            return None
        if row["kind"] == "note" and reader not in ("user", "flow") and reader not in (row["role"], row.get("to")):
            return None
        cut = {n for n, f in k.fields.items() if f.level == "content" and not can_read(reader, f.source)}
        return {**row, "fields": {n: v for n, v in row["fields"].items() if n not in cut}, **({"redacted": sorted(cut & set(row["fields"]))} if cut & set(row["fields"]) else {})}

    def read(self, reader: str, since: float = 0.0, kind: str | None = None, snapshot: str | None = None) -> list[dict]:
        out = []
        for r in self.read_all():
            if r["ts"] <= since or (kind and r["kind"] != kind) or (snapshot and r.get("snapshot") != snapshot):
                continue
            v = self.visible_to(reader, r)
            if v is not None:
                out.append(v)
        return out

    def wait(self, reader: str, kind: str, snapshot: str | None = None, timeout: float = PATIENCE_S, poll: float = 2.0,
             sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic, pred: Callable[[dict], bool] | None = None) -> dict | None:
        """Wait for a checkpoint ``reader`` may see; None on timeout (never blocks forever: the caller decides what a missing checkpoint means)."""
        t_end = clock() + timeout
        while True:
            got = [r for r in self.read(reader, kind=kind, snapshot=snapshot) if pred is None or pred(r)]
            if got:
                return got[-1]
            if clock() >= t_end:
                return None
            sleep(poll)                                       # a post may come from another process (the MCP server): poll the log

    # ---- snapshots, supersession, credit -------------------------------------------------------------------------
    def snapshots(self) -> list[dict]:
        return [r for r in self.read_all() if r["kind"] == "rtl_snapshot"]

    def superseded(self) -> set[str]:
        """Snapshots replaced by a later one. A snapshot the RTL went back to (A, B, A) is current again: a supersession older than its latest snapshot row is void."""
        rows = self.read_all()
        out: set[str] = set()
        for r in rows:
            if r["kind"] == "superseded":
                old = r["fields"]["old"]
                if not any(x["kind"] == "rtl_snapshot" and x.get("snapshot") == old and (x["ts"], x["id"]) > (r["ts"], r["id"]) for x in rows):
                    out.add(old)
        return out

    def post_snapshot(self, actor: str, state: str, ports: list[str], files: int) -> str:
        """Post ``rtl_snapshot`` for the RTL on disk. When the RTL differs from the last posted snapshot, that snapshot is superseded first (recorded, with the
        work still in flight on it), so nothing run on the old one is credited to the new one."""
        snap = snapshot_hash(self.design)
        with self._lock:
            seen = [r.get("snapshot") for r in self.snapshots()]
            prev = seen[-1] if seen else None
            if prev and prev != snap and prev not in self.superseded():
                started = {(r["kind"], r.get("fields", {}).get("stage", "")) for r in self.read_all() if r.get("snapshot") == prev
                           and r["kind"] in ("verification_started", "implementation_started")}
                done = {r["kind"] for r in self.read_all() if r.get("snapshot") == prev and r["kind"] in ("results", "synthesis_done", "implementation_done")}
                inflight = sorted(f"{k}:{s}" if s else k for k, s in started if not ((k == "verification_started" and "results" in done)
                                                                                  or (k == "implementation_started" and ("implementation_done" in done or "synthesis_done" in done))))
                self.post("flow", "superseded", {"old": prev, "new": snap, "reason": "the RTL changed", "inflight": inflight}, snapshot=snap)
            self.post(actor, "rtl_snapshot", {"state": state, "ports": ports, "files": files}, snapshot=snap)
        return snap

    def verification(self, snapshot: str) -> str:
        """``passed`` | ``failed`` | ``superseded`` | ``stale`` (not the RTL on disk) | ``none``: the credited verification state of ``snapshot``."""
        if snapshot in self.superseded():
            return "superseded"
        res = [r for r in self.read_all() if r["kind"] == "results" and r.get("snapshot") == snapshot]
        if not res:
            return "none"
        if snapshot != snapshot_hash(self.design):
            return "stale"
        return "passed" if res[-1]["fields"]["all_pass"] else "failed"

    def credited(self, row: dict) -> bool:
        """Is this results row credited: for the snapshot on disk, never superseded?"""
        return row["kind"] == "results" and self.verification(row.get("snapshot", "")) in ("passed", "failed")

    def accept_bitstream(self, snapshot: str) -> dict:
        """Post ``bitstream`` for ``snapshot`` only when its own verification passed (and it is the RTL on disk, not superseded)."""
        st = self.verification(snapshot)
        if st != "passed":
            self._refuse("flow", "bitstream", f"no bitstream is accepted for snapshot {snapshot}: its verification is {st} (a bitstream needs a passing verification of the same snapshot)")
        return self.post("flow", "bitstream", {"verified_snapshot": snapshot}, snapshot=snapshot)

    # ---- the record ----------------------------------------------------------------------------------------------
    def summary(self) -> dict:
        rows = self.read_all()
        ref = (self.dir / "refused.jsonl")
        refused = [json.loads(x) for x in ref.read_text().splitlines() if x.strip()] if ref.is_file() else []
        by_kind: dict[str, int] = {}
        for r in rows:
            by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        snaps = [r.get("snapshot") for r in rows if r["kind"] == "rtl_snapshot"]
        return {"checkpoints": len(rows), "by_kind": dict(sorted(by_kind.items())), "snapshots": len(dict.fromkeys(snaps)), "superseded": len(self.superseded()),
                "notes": by_kind.get("note", 0), "refused_posts": len(refused), "wall_breaches": self.audit_walls()}

    def audit_walls(self) -> int:
        """Re-check every posted row against the walls (a row a reader may not see would show a field of an artefact it cannot read to a reader that is not in the
        kind's reader list). Expected 0: the same rules as the post-time guard, applied to the whole log."""
        n = 0
        for r in self.read_all():
            k = KINDS.get(r["kind"])
            if k is None or r["role"] not in k.posters or set(r["fields"]) - set(k.fields):
                n += 1
                continue
            if self._leak(r["kind"], r["fields"], r.get("to")):
                n += 1
        return n


def for_runtime(rt: Any) -> Bus | None:
    """The run's bus, or None when ``--concurrency`` is off (nothing in the run then touches the bus)."""
    if getattr(getattr(rt, "cfg", None), "concurrency", "off") != "on":
        return None
    b = getattr(rt, "bus", None)
    if b is None:
        b = Bus(rt.design)
        try:
            rt.bus = b
        except AttributeError:
            pass
    return b
