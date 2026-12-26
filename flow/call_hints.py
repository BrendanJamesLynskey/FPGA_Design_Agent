"""Brief 328: a resource hint before each heavy tool call, and the actuals after it (stdlib only, so a shell script can run it).

``CallHint`` and ``CallActuals`` mirror, field for field (same names, units and defaults), the two models of the same names in
a partner project's resource-hints module at commit 6d52cac (its RH1 study). Nothing here imports or depends on that project.
Differences from that file, all on purpose: they are plain dataclasses (checked in ``__post_init__``, ``ValueError`` on a bad value), and
``CallActuals.peak_mem_mb`` may be ``None`` (a peak Linux did not give is unknown, not 0). ``CallActuals.slot_wait_s`` is an EXTRA field beyond
the partner project's: the seconds the call waited for a heavy slot (the monitor's ``SLOT_WAIT`` row to the matching ``SLOT_WAIT_END``/``SLOT_TAKE`` row in
``_handoff/fpga_agent/resources/vivado_samples.csv``, 5 s resolution), ``None`` when the call named no slot prefix.

A hint is a forecast with a stated quantile (default 0.9), never a promise: the heavy-slot rule's reserve stays whatever a hint says. The journal
``call_hints.jsonl`` (outside the repo; ``$FDA_CALL_HINTS`` overrides the path, ``/dev/null`` turns it off) holds one ``hint`` line before the call
and one ``actuals`` line after it, joined by ``call_id``. A write failure never fails the call.

    python -m flow.call_hints begin  --tool vivado --key <key> --state <file>        (prints the call id)
    python -m flow.call_hints finish --state <file> --exit-code N --wall-s S [--peak-mib M] [--time-file F] [--slot-prefix P]
    python -m flow.call_hints run    --tool xsim --key <key> [--slot-prefix P] -- <command ...>   (runs it, exits with its code)
    python -m flow.call_hints backfill [--samples CSV]                                (offline: what the hints would have said)
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import os
import re
import resource
import shutil
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

SOURCES = ("own_history", "few_runs", "pooled", "default", "declared")
DEFAULT_PEAK_MB = 4096.0          # the partner project's defaults (Vivado is the tool they were set for)
DEFAULT_WALL_S = 600.0
SIM_DEFAULT_PEAK_MB = 1024.0      # ours, not measured: a small simulation. Used only until a simulator has a recorded call.
SIM_DEFAULT_WALL_S = 120.0
SIM_TOOLS = ("icarus", "verilator", "xsim")
MARGIN_FEW = 1.2                  # with one or two earlier runs: this times the largest (the partner project's rule)
ROOT = Path(__file__).resolve().parents[1]      # this repository (the release stamp names its HEAD)
SANDBOX = Path.home() / "Claude_sandbox"
RESOURCES = SANDBOX / "_handoff" / "fpga_agent" / "resources"
SAMPLES_CSV = RESOURCES / "vivado_samples.csv"
DEFAULT_JOURNAL = RESOURCES / "call_hints.jsonl"


# ---- the two records (fields as in the partner project's resource_hints.py, commit 6d52cac) ---------------------------------------------------
@dataclass(kw_only=True)
class CallHint:
    tool: str
    key: str
    peak_mem_mb: float
    cores: float = 1.0
    wall_s: float                               # expected computing time at the stated quantile
    overhead_factor: float = 1.0                # expected total over computing, machine dependent
    bytes_up: float = 0
    bytes_down: float = 0
    can_wait_s: float = 3600.0
    quantile: float = 0.9
    source: str = "declared"                    # own_history | few_runs | pooled | default | declared
    n_history: int = 0

    def __post_init__(self) -> None:
        if not self.peak_mem_mb > 0 or not self.wall_s > 0 or not self.cores > 0:
            raise ValueError("peak_mem_mb, wall_s and cores must be above 0")
        if not 0 < self.quantile <= 1:
            raise ValueError("quantile must be in (0, 1]")
        if self.overhead_factor < 1.0 or min(self.bytes_up, self.bytes_down, self.can_wait_s, self.n_history) < 0:
            raise ValueError("overhead_factor is at least 1; sizes, waits and counts are not negative")
        if self.source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")

    @property
    def expected_total_s(self) -> float:
        return self.wall_s * self.overhead_factor


@dataclass(kw_only=True)
class CallActuals:
    """Recorded after a call. Everything beyond tool, key, peak and wall is what Linux gave without root; a value it did not give is None."""
    tool: str
    key: str
    peak_mem_mb: float | None                   # partner: float. Here None when no peak was available
    wall_s: float
    cpu_pct: float | None = None                # average since start, 100 = one core
    utime_s: float | None = None
    stime_s: float | None = None
    majflt: int | None = None                   # major page faults: memory that had to be read back from disk
    read_bytes: int | None = None
    write_bytes: int | None = None
    psi_mem_stall_us_before: int | None = None  # /proc/pressure/memory "some" total
    psi_mem_stall_us_after: int | None = None
    psi_cpu_stall_us_before: int | None = None  # /proc/pressure/cpu "some" total
    psi_cpu_stall_us_after: int | None = None
    queue_wait_s: float | None = None
    startup_s: float | None = None
    transfer_s: float | None = None
    transfer_bytes: float | None = None
    computing_s: float | None = None
    busy_at_start: bool | None = None           # local load over the core count when the call started
    bytes_up: float = 0
    bytes_down: float = 0
    slot_wait_s: float | None = None            # EXTRA (not in the partner project's model): seconds waiting for a heavy slot, None when unknown

    def computing_or_wall(self) -> float:
        return self.computing_s if self.computing_s is not None else self.wall_s

    def overhead_s(self) -> float:
        return max(0.0, self.wall_s - self.computing_or_wall())

    def memory_stall_s(self) -> float | None:
        if self.psi_mem_stall_us_before is None or self.psi_mem_stall_us_after is None:
            return None
        return (self.psi_mem_stall_us_after - self.psi_mem_stall_us_before) / 1e6

    def cpu_stall_s(self) -> float | None:
        if self.psi_cpu_stall_us_before is None or self.psi_cpu_stall_us_after is None:
            return None
        return (self.psi_cpu_stall_us_after - self.psi_cpu_stall_us_before) / 1e6


# ---- statistics (the partner project's nearest rank) ------------------------------------------------------------------------------------------
def _qnr(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[max(0, min(len(s) - 1, math.ceil(q * len(s)) - 1))]


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def _defaults(tool: str) -> tuple[float, float]:
    return (SIM_DEFAULT_PEAK_MB, SIM_DEFAULT_WALL_S) if tool in SIM_TOOLS else (DEFAULT_PEAK_MB, DEFAULT_WALL_S)


def _cores(hs: list[CallActuals]) -> float:
    return max(1.0, _median([h.cpu_pct / 100 for h in hs if h.cpu_pct] or [1.0]))


def hint_for(tool: str, key: str, history: list[CallActuals] | None = None, *, quantile: float = 0.9,
             declared_peak_mb: float | None = None, path: Path | None = None) -> CallHint:
    """The hint for a call about to start, from this machine's recorded calls (``history``, default: the journal).

    3 or more earlier calls with this key: the nearest-rank ``quantile`` of their peak memory and wall time (source own_history). 1 or 2: 1.2 times
    the largest (few_runs). None: ``declared_peak_mb`` (the existing estimate, vivado_peak.py) for memory with the pooled or default wall time
    (declared); else the quantile over every earlier call of the same tool (pooled); else the default."""
    hist = load_history(path) if history is None else history
    hist = [h for h in hist if h.tool == tool and h.peak_mem_mb is not None]
    mine = [h for h in hist if h.key == key]
    if len(mine) >= 3:
        return CallHint(tool=tool, key=key, peak_mem_mb=_qnr([h.peak_mem_mb for h in mine], quantile),
                        wall_s=_qnr([h.computing_or_wall() for h in mine], quantile), cores=_cores(mine), quantile=quantile,
                        source="own_history", n_history=len(mine))
    if mine:
        return CallHint(tool=tool, key=key, peak_mem_mb=MARGIN_FEW * max(h.peak_mem_mb for h in mine),
                        wall_s=MARGIN_FEW * max(h.computing_or_wall() for h in mine), cores=_cores(mine), quantile=quantile,
                        source="few_runs", n_history=len(mine))
    dpeak, dwall = _defaults(tool)
    if hist:
        pk, wl, cores, src = _qnr([h.peak_mem_mb for h in hist], quantile), _qnr([h.computing_or_wall() for h in hist], quantile), _cores(hist), "pooled"
    else:
        pk, wl, cores, src = dpeak, dwall, 1.0, "default"
    if declared_peak_mb:
        pk, src = float(declared_peak_mb), "declared"
    return CallHint(tool=tool, key=key, peak_mem_mb=pk, wall_s=wl, cores=cores, quantile=quantile, source=src, n_history=0)


def wall_summary(history: list[CallActuals], key: str, quantile: float = 0.9) -> dict[str, Any]:
    """Wall time of this machine's earlier calls with the same key: count, median and the ``quantile`` (None with no calls)."""
    w = [h.computing_or_wall() for h in history if h.key == key]
    return {"n": len(w), "median_s": _median(w) if w else None, "q_s": _qnr(w, quantile) if w else None, "quantile": quantile}


# ---- the journal ---------------------------------------------------------------------------------------------------------------
def journal_path() -> Path | None:
    """``$FDA_CALL_HINTS`` if set; else the default file when its folder exists (so a machine without the shared folder writes nothing)."""
    e = os.environ.get("FDA_CALL_HINTS")
    if e:
        return Path(e)
    return DEFAULT_JOURNAL if DEFAULT_JOURNAL.parent.is_dir() else None


def _append(path: Path | None, rec: dict) -> None:
    if path is None:
        return
    try:
        with open(path, "a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
    except Exception:       # a journal problem never fails the call (brief 328)
        pass


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def load_history(path: Path | None = None, tool: str | None = None) -> list[CallActuals]:
    """The recorded actuals of calls that finished with exit code 0 (a failed call's wall time is not the tool's), oldest first."""
    path = path if path is not None else journal_path()
    out: list[CallActuals] = []
    if path is None:
        return out
    names = {f.name for f in dataclasses.fields(CallActuals)}
    try:
        for line in Path(path).read_text().splitlines():
            try:
                r = json.loads(line)
                if r.get("event") != "actuals" or not r.get("ok"):
                    continue
                a = CallActuals(**{k: v for k, v in r["actuals"].items() if k in names})
                if tool is None or a.tool == tool:
                    out.append(a)
            except Exception:
                continue
    except OSError:
        pass
    return out


# ---- what Linux gives without root ---------------------------------------------------------------------------------------------
def read_proc_stat(pid: int | str = "self", proc: Path = Path("/proc")) -> dict | None:
    """utime, stime, and those of reaped children (seconds), major faults, pgrp and rss (MiB) from /proc/<pid>/stat; None when unreadable."""
    try:
        txt = (proc / str(pid) / "stat").read_text()
        f = txt[txt.rindex(")") + 2:].split()
        tick = os.sysconf("SC_CLK_TCK")
        return {"ppid": int(f[1]), "pgrp": int(f[2]), "majflt": int(f[9]), "cmajflt": int(f[10]), "utime_s": int(f[11]) / tick, "stime_s": int(f[12]) / tick,
                "cutime_s": int(f[13]) / tick, "cstime_s": int(f[14]) / tick, "rss_mb": int(f[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20}
    except (OSError, ValueError, IndexError):
        return None


def read_proc_io(pid: int | str = "self", proc: Path = Path("/proc")) -> dict | None:
    """read_bytes and write_bytes from /proc/<pid>/io (the process's own, bytes that reached the disk); None when not readable."""
    try:
        d = dict(l.split(": ") for l in (proc / str(pid) / "io").read_text().splitlines() if ": " in l)
        return {"read_bytes": int(d["read_bytes"]), "write_bytes": int(d["write_bytes"])}
    except (OSError, KeyError, ValueError):
        return None


def read_psi(kind: str, proc: Path = Path("/proc")) -> int | None:
    """Total microseconds of "some" stall from /proc/pressure/<kind> (memory or cpu); None when the file is absent."""
    try:
        for l in (proc / "pressure" / kind).read_text().splitlines():
            if l.startswith("some"):
                return int(dict(p.split("=") for p in l.split()[1:])["total"])
    except (OSError, KeyError, ValueError):
        pass
    return None


def _psi(proc: Path = Path("/proc")) -> dict:
    return {"memory_us": read_psi("memory", proc), "cpu_us": read_psi("cpu", proc)}


def _busy_now() -> bool | None:
    try:
        return os.getloadavg()[0] > (os.cpu_count() or 1)
    except OSError:
        return None


def _kv(path: Path) -> dict[str, int]:
    out: dict[str, int] = {}
    for l in path.read_text().splitlines():
        p = l.split()
        if len(p) == 2 and p[1].lstrip("-").isdigit():
            out[p[0]] = int(p[1])
    return out


def parse_time_v(text: str) -> dict:
    """The figures of ``/usr/bin/time -v``: user and system seconds, major faults, and file-system blocks in/out (512-byte units)."""
    def num(label: str) -> float | None:
        m = re.search(re.escape(label) + r":\s*([0-9.]+)", text)
        return float(m.group(1)) if m else None
    out: dict[str, Any] = {"utime_s": num("User time (seconds)"), "stime_s": num("System time (seconds)")}
    mf, bi, bo = num("Major (requiring I/O) page faults"), num("File system inputs"), num("File system outputs")
    out["majflt"] = int(mf) if mf is not None else None
    out["read_bytes"] = int(bi * 512) if bi is not None else None
    out["write_bytes"] = int(bo * 512) if bo is not None else None
    return out


def actuals_from_scope(tool: str, key: str, *, wall_s: float, peak_mem_mb: float | None = None, cgroup: str | None = None,
                       cgroup_root: Path = Path("/sys/fs/cgroup"), time_text: str | None = None, sampler: dict | None = None,
                       psi_before: dict | None = None, slot_wait_s: float | None = None, busy_at_start: bool | None = None,
                       startup_s: float | None = None, proc: Path = Path("/proc")) -> CallActuals:
    """The actuals of a finished call from what Linux gives without root, each source optional; what no source gave stays None.

    Order of preference for CPU: the systemd scope's ``cpu.stat`` (the whole tree), then ``/usr/bin/time -v`` text, then the ``sampler`` result
    (a :class:`ProcSampler`). ``peak_mem_mb``: the caller's figure, else the scope's ``memory.peak``, else the sampler's tree RSS. The pressure
    totals after the call are read now, from ``proc``."""
    u = s = mf = rb = wb = None
    if cgroup:
        try:
            cg = cgroup_root / cgroup.lstrip("/")
            st = _kv(cg / "cpu.stat")
            if "user_usec" in st and "system_usec" in st:
                u, s = st["user_usec"] / 1e6, st["system_usec"] / 1e6
            if peak_mem_mb is None:
                peak_mem_mb = int((cg / "memory.peak").read_text()) / 2**20
        except (OSError, ValueError):
            pass
    if time_text:
        t = parse_time_v(time_text)
        if u is None and t["utime_s"] is not None and t["stime_s"] is not None:
            u, s = t["utime_s"], t["stime_s"]
        mf, rb, wb = t["majflt"], t["read_bytes"], t["write_bytes"]
    if sampler:
        if u is None and sampler.get("utime_s") is not None:
            u, s = sampler["utime_s"], sampler["stime_s"]
        mf = mf if mf is not None else sampler.get("majflt")
        rb = rb if rb is not None else sampler.get("read_bytes")
        wb = wb if wb is not None else sampler.get("write_bytes")
        if peak_mem_mb is None:
            peak_mem_mb = sampler.get("peak_rss_mb")
    pb = psi_before or {}
    pa = _psi(proc)
    return CallActuals(tool=tool, key=key, peak_mem_mb=peak_mem_mb, wall_s=wall_s,
                       cpu_pct=(100.0 * (u + s) / wall_s if u is not None and s is not None and wall_s > 0 else None),
                       utime_s=u, stime_s=s, majflt=mf, read_bytes=rb, write_bytes=wb,
                       psi_mem_stall_us_before=pb.get("memory_us"), psi_mem_stall_us_after=pa["memory_us"],
                       psi_cpu_stall_us_before=pb.get("cpu_us"), psi_cpu_stall_us_after=pa["cpu_us"],
                       startup_s=startup_s, busy_at_start=busy_at_start, slot_wait_s=slot_wait_s)


class ProcSampler:
    """Polls a process group every ``interval`` seconds while it runs: the leader's CPU time (own plus reaped children), major faults, and, summed
    over the group's live processes, resident memory and ``/proc/<pid>/io``. Each figure is the largest seen, a lower bound within one interval
    (a process that starts and ends between two polls, or a child still running at the last poll, is not counted)."""

    def __init__(self, pid: int, interval: float = 1.0, proc: Path = Path("/proc"), children_only: bool = False):
        # children_only (brief 330): ``pid`` is a process that is not a group leader (a pytest run that starts a simulator); count only its direct
        # children's memory and I/O, never its own, and leave CPU and faults to the caller (``resource.getrusage(RUSAGE_CHILDREN)``)
        self.pid, self.interval, self.proc, self.children_only = pid, interval, proc, children_only
        self.best: dict[str, Any] = {"utime_s": None, "stime_s": None, "majflt": None, "read_bytes": None, "write_bytes": None, "peak_rss_mb": None}
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> "ProcSampler":
        self._t.start()
        return self

    def _hi(self, k: str, v: float | int | None) -> None:
        if v is not None and (self.best[k] is None or v > self.best[k]):
            self.best[k] = v

    def sample(self) -> None:
        lead = read_proc_stat(self.pid, self.proc)
        if lead is None:
            return
        self._hi("utime_s", lead["utime_s"] + lead["cutime_s"])
        self._hi("stime_s", lead["stime_s"] + lead["cstime_s"])
        self._hi("majflt", lead["majflt"] + lead["cmajflt"])
        rss, rb, wb, io_ok = 0.0, 0, 0, False
        try:
            names = [n for n in os.listdir(self.proc) if n.isdigit()]
        except OSError:
            names = [str(self.pid)]
        for n in names:
            st = lead if n == str(self.pid) else read_proc_stat(n, self.proc)
            if st is None:
                continue
            if self.children_only:
                if n == str(self.pid) or st.get("ppid") != self.pid:
                    continue
            elif n != str(self.pid) and st["pgrp"] != self.pid:
                continue
            rss += st["rss_mb"]
            io = read_proc_io(n, self.proc)
            if io:
                io_ok, rb, wb = True, rb + io["read_bytes"], wb + io["write_bytes"]
        self._hi("peak_rss_mb", round(rss, 1))
        if io_ok:
            self._hi("read_bytes", rb)
            self._hi("write_bytes", wb)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.sample()
            except Exception:
                pass
            self._stop.wait(self.interval)

    def stop(self) -> dict:
        self._stop.set()
        self._t.join(timeout=5)
        try:
            self.sample()
        except Exception:
            pass
        return dict(self.best)


# ---- the heavy-slot wait -------------------------------------------------------------------------------------------------------
def _epoch(iso: str) -> float:
    return time.mktime(time.strptime(iso, "%Y-%m-%dT%H:%M:%S"))


def slot_wait_from_samples(csv_path: Path, prefix: str | None, call_start_epoch: float, tol_s: float = 10.0) -> float | None:
    """Seconds the call spent waiting for its heavy slot, from the monitor's rows (5 s resolution; the monitor writes them, this reads only).

    ``prefix`` is the slot text's prefix before the first colon (the key of ``slot_waiters/``). The slot is the last ``SLOT_TAKE`` of that prefix
    at or before the call's start. The wait is from the latest ``SLOT_WAIT`` row of the prefix before that take to its ``SLOT_WAIT_END``, counted only
    when that end is within ``tol_s`` of the take (an older wait belongs to an earlier slot); no wait row means the slot was free: 0.0.
    ``None`` when there is no prefix, no samples, or no take of this prefix (the call never held a slot: unknown, not 0)."""
    if not prefix:
        return None
    take = wait_t = end_t = None
    try:
        with open(csv_path, newline="") as f:
            rows = [r for r in csv.DictReader(f) if r.get("kind") in ("SLOT_WAIT", "SLOT_WAIT_END", "SLOT_TAKE")]
    except OSError:
        return None
    pre = prefix.strip()
    for r in rows:
        try:
            t = _epoch(r["time"])
        except (KeyError, ValueError):
            continue
        h = (r.get("hint") or "").strip()
        if r["kind"] == "SLOT_TAKE" and t <= call_start_epoch + tol_s:
            body = h.split(": ", 1)[1] if ": " in h else h        # "heavy_slot.lock: <prefix>: <job>; ..."
            if body.startswith(pre + ":"):
                take = t
    if take is None:
        return None
    for r in rows:
        try:
            t = _epoch(r["time"])
        except (KeyError, ValueError):
            continue
        h = (r.get("hint") or "").strip()
        if r["kind"] == "SLOT_WAIT" and t <= take and h.split(" ")[0] == pre:
            wait_t, end_t = t, None
        elif r["kind"] == "SLOT_WAIT_END" and wait_t is not None and end_t is None and h == pre:
            end_t = t
    if wait_t is not None and end_t is not None and abs(end_t - take) <= tol_s:
        return float(end_t - wait_t)
    return 0.0


# ---- the release stamp (brief 330) -----------------------------------------------------------------------------------------------------
_RELEASE_CACHE: dict[Any, Any] = {}
_VERSION_RES = {"vivado": ("vivado", r"Vivado v\.?(\d{4}\.\d+(?:\.\d+)?)"), "xsim": ("xsim", r"Simulator v\.?(\d{4}\.\d+(?:\.\d+)?)"),
                "verilator": ("verilator", r"Verilator\s+(\d+\.\d+)"), "icarus": ("iverilog", r"Icarus Verilog version\s+(\d+\.\d+)"),
                "iverilog": ("iverilog", r"Icarus Verilog version\s+(\d+\.\d+)")}


def parse_tool_version(tool: str, text: str | None) -> str | None:
    """``"<name> <version>"`` from the first lines of a tool's version text or a Vivado log header, else None (never a guess)."""
    spec = _VERSION_RES.get(tool)
    if not spec or not text:
        return None
    m = re.search(spec[1], text)
    return f"{spec[0]} {m.group(1)}" if m else None


def _run_text(argv: list[str], timeout: float = 10.0) -> str | None:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=ROOT)
        return ((r.stdout or "") + (r.stderr or ""))[:2000] or None
    except Exception:
        return None


def _vivado_bin_dir() -> Path | None:
    try:
        from flow import version_pin
        return Path(version_pin.vivado_path()).parent
    except Exception:
        return None


def _tool_version_text(tool: str, log: Path | str | None = None) -> str | None:
    """The text that names the tool's version: a Vivado log's header (no process started), else the tool's own version command (cheap ones only: no
    Vivado process is started; for Vivado without a log, the install path of the pinned binary, whose folder is the version)."""
    if tool == "vivado":
        try:
            if log and Path(log).is_file():
                with open(log, errors="replace") as f:
                    head = f.read(4096)
                if re.search(_VERSION_RES["vivado"][1], head):
                    return head
        except OSError:
            pass
        b = _vivado_bin_dir()
        m = re.search(r"/(\d{4}\.\d)/", str(b)) if b else None
        return f"Vivado v{m.group(1)}" if m else None
    if tool == "xsim":
        b = _vivado_bin_dir()
        exe = (str(b / "xsim") if b and (b / "xsim").is_file() else None) or shutil.which("xsim")        # the pinned Vivado's first: the scripts source its settings
        return _run_text([exe, "-version"]) if exe else None
    if tool == "verilator":
        return _run_text(["verilator", "--version"])
    if tool in ("icarus", "iverilog"):
        t = _run_text(["iverilog", "-V"])
        return t.splitlines()[0] if t else None
    return None


def _git_text(*args: str) -> str | None:
    """The output of ``git -C <this repository> <args>`` (``""`` for a command that succeeded and printed nothing, such as ``status`` of a clean tree); None when git failed."""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=10.0)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None


def release_info(tool: str, log: Path | str | None = None) -> dict[str, Any]:
    """``{"tool": "<name> <version>", "agent_sha": <HEAD of this repository>, "agent_dirty": <tracked files modified>}``; a part that is unknown is None.
    Cached per process (the tool by name and log, the repository once)."""
    tk = ("tool", tool, str(log) if tool == "vivado" and log else None)
    if tk not in _RELEASE_CACHE:
        _RELEASE_CACHE[tk] = parse_tool_version(tool, _tool_version_text(tool, log))
    if "agent" not in _RELEASE_CACHE:
        sha = (_git_text("rev-parse", "HEAD") or "").strip()
        st = _git_text("status", "--porcelain", "--untracked-files=no")
        _RELEASE_CACHE["agent"] = (sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None, None if st is None or not sha else bool(st.strip()))
    sha, dirty = _RELEASE_CACHE["agent"]
    return {"tool": _RELEASE_CACHE[tk], "agent_sha": sha, "agent_dirty": dirty}


def slot_prefix(text: str | None) -> str | None:
    """The prefix of a heavy-slot lock text (before the first colon; a text with no colon is the prefix itself)."""
    return (text.split(":", 1)[0].strip() or None) if text else None


# ---- wrappers for callers (brief 330) -----------------------------------------------------------------------------------------------------
def recording_on() -> bool:
    """True when a real journal is set (``$FDA_CALL_HINTS`` a path other than ``/dev/null``, or the default folder exists)."""
    p = journal_path()
    return p is not None and str(p) != os.devnull


def _tick_since(before: Any) -> dict[str, Any]:
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"utime_s": ru.ru_utime - before.ru_utime, "stime_s": ru.ru_stime - before.ru_stime, "majflt": ru.ru_majflt - before.ru_majflt,
            "read_bytes": (ru.ru_inblock - before.ru_inblock) * 512, "write_bytes": (ru.ru_oublock - before.ru_oublock) * 512}


def _finish_measured(st: dict, tool: str, key: str, rc: int, wall: float, tick: dict, got: dict, slot_pref: str | None) -> None:
    try:
        if got.get("peak_rss_mb"):
            tick = {**tick, "peak_rss_mb": got["peak_rss_mb"]}
        sw = slot_wait_from_samples(SAMPLES_CSV, slot_pref or os.environ.get("FDA_SLOT_PREFIX"), st["t0_epoch"])
        act = actuals_from_scope(tool, key, wall_s=wall, sampler=tick, psi_before=st.get("psi_before"), busy_at_start=st.get("busy_at_start"), slot_wait_s=sw)
        finish_call(st, exit_code=rc, wall_s=wall, actuals=act)
    except Exception:
        pass


def hinted_function(tool: str, key_fn: Callable[..., str], fn: Callable[..., Any]) -> Callable[..., Any]:
    """``fn`` wrapped so each call writes a hint and its actuals (used for a cocotb run started from pytest; children's CPU from ``getrusage``,
    memory from the direct children of this process, once a second). Off (``fn`` called as it is) unless :func:`recording_on`. A failure of
    ``fn`` is recorded as a failed call and raised again; a failure of the recording never reaches the caller."""
    def wrapper(*a: Any, **k: Any) -> Any:
        if not recording_on():
            return fn(*a, **k)
        try:
            key = key_fn(*a, **k)
            st = begin_call(tool, key)
            before, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.monotonic()
            smp = ProcSampler(os.getpid(), children_only=True).start()
        except Exception:
            return fn(*a, **k)
        rc = 1
        try:
            out = fn(*a, **k)
            rc = 0
            return out
        finally:
            got = smp.stop()
            _finish_measured(st, tool, key, rc, time.monotonic() - t0, _tick_since(before), got, None)
    return wrapper


def hinted_run(tool: str, key: str, argv: list[str], *, slot_prefix: str | None = None, **kw: Any) -> subprocess.CompletedProcess:
    """``subprocess.run(argv, **kw)`` (``capture_output``, ``text``, ``cwd``, ``env``, ``input``, ``timeout`` and ``check`` as there) with a hint line
    before and an actuals line after, the process group sampled once a second. Recording off: plain ``subprocess.run``."""
    if not recording_on():
        return subprocess.run(argv, **kw)
    try:
        st = begin_call(tool, key)
    except Exception:
        return subprocess.run(argv, **kw)
    check, timeout, inp = kw.pop("check", False), kw.pop("timeout", None), kw.pop("input", None)
    if kw.pop("capture_output", False):
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    if inp is not None:
        kw["stdin"] = subprocess.PIPE
    before, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.monotonic()
    p = subprocess.Popen(argv, process_group=0, **kw)
    smp = ProcSampler(p.pid).start()
    rc = 1
    try:
        try:
            out, err = p.communicate(inp, timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise
        rc = p.returncode
    finally:
        got = smp.stop()
        _finish_measured(st, tool, key, rc, time.monotonic() - t0, _tick_since(before), got, slot_prefix)
    r = subprocess.CompletedProcess(argv, p.returncode, out, err)
    if check:
        r.check_returncode()
    return r


# ---- one call: begin, finish ------------------------------------------------------------------------------------------------------
def begin_call(tool: str, key: str, *, path: Path | None = None, declared_peak_mb: float | None = None,
               history: list[CallActuals] | None = None, quantile: float = 0.9) -> dict:
    """Write the ``hint`` line and return the call's state (keep it for :func:`finish_call`). Never raises on a journal problem."""
    path = path if path is not None else journal_path()
    state: dict[str, Any] = {"call_id": uuid.uuid4().hex[:12], "tool": tool, "key": key, "journal": str(path) if path else None,
                             "t0_epoch": time.time(), "t0_mono": time.monotonic(), "psi_before": _psi(), "busy_at_start": _busy_now()}
    try:
        hist = load_history(path) if history is None else history
        if declared_peak_mb is None and tool == "vivado":
            declared_peak_mb = _declared_vivado_peak(key)
        hint = hint_for(tool, key, hist, quantile=quantile, declared_peak_mb=declared_peak_mb)
        _append(path, {"event": "hint", "call_id": state["call_id"], "time": _now(), "tool": tool, "key": key, "hint": dataclasses.asdict(hint),
                       "wall_summary": wall_summary([h for h in hist if h.tool == tool], key, quantile), "psi_before": state["psi_before"],
                       "busy_at_start": state["busy_at_start"]})
        state["hint"] = dataclasses.asdict(hint)
    except Exception:
        pass
    return state


def finish_call(state: dict, *, exit_code: int, wall_s: float | None = None, peak_mem_mb: float | None = None,
                actuals: CallActuals | None = None, path: Path | None = None, log: Path | str | None = None) -> None:
    """Write the ``actuals`` line for a call begun by :func:`begin_call`, with the line's ``release`` stamp (:func:`release_info`; ``log`` is the
    tool's own log, whose header names a Vivado version). Never raises."""
    try:
        p = path if path is not None else (Path(state["journal"]) if state.get("journal") else journal_path())
        wall = wall_s if wall_s is not None else time.monotonic() - state["t0_mono"]
        a = actuals or actuals_from_scope(state["tool"], state["key"], wall_s=wall, peak_mem_mb=peak_mem_mb,
                                          psi_before=state.get("psi_before"), busy_at_start=state.get("busy_at_start"))
        _append(p, {"event": "actuals", "call_id": state["call_id"], "time": _now(), "tool": state["tool"], "key": state["key"],
                    "ok": exit_code == 0, "exit_code": int(exit_code), "release": release_info(state["tool"], log),
                    "actuals": dataclasses.asdict(a)})
    except Exception:
        pass


def _declared_vivado_peak(key: str) -> float | None:
    """The existing estimate (``_handoff/fpga_agent/resources/vivado_peak.py``: largest process RSS seen for the design, plus 20 %, in MiB)."""
    m = re.match(r"vivado:(?:designs/)?([^:]+):", key)
    if not m or not SAMPLES_CSV.is_file():
        return None
    best = 0
    try:
        with open(SAMPLES_CSV, newline="") as f:
            for r in csv.DictReader(f):
                if r["kind"] == "VIVADO" and m.group(1) in (r.get("hint") or ""):
                    best = max(best, int(r["rss_mb"] or 0))
    except (OSError, ValueError):
        return None
    return math.ceil(best * 1.2 / 1024 * 2) / 2 * 1024 if best else None


def classify_run(kind: str, argv: list[str], env: dict[str, str]) -> tuple[str, str] | None:
    """(tool, key) for an agent-runner call that should be recorded (the simulate tools), else None. Vivado builds record themselves in run_vivado.sh."""
    if kind not in ("simulate", "axi_simulate"):
        return None
    tool = env.get("SIM") or "icarus"
    design = next((m.group(1) for a in argv for m in [re.search(r"designs/([^/\s]+)", str(a))] if m), "unknown")
    step = kind + ("-cov" if env.get("FDA_COVERAGE") == "1" else "")
    return tool, f"{tool}:designs/{design}:{step}"


# ---- the offline backfill ----------------------------------------------------------------------------------------------------------
def _key_of_hint(kind: str, hint: str) -> str:
    t = kind.lower()
    m = re.search(r"designs/([^/]+)/build/([^/]+)/", hint)
    if m:
        return f"{t}:designs/{m.group(1)}:{m.group(2)}"
    p = Path(hint)
    return f"{t}:{p.parent.name or 'unknown'}:{p.name or 'other'}"


def history_from_samples(csv_path: Path = SAMPLES_CSV, kinds: tuple[str, ...] = ("VIVADO",)) -> list[CallActuals]:
    """One CallActuals per tool process in the monitor's samples (a pid and hint path, split where samples are more than 90 s apart), oldest first.
    Peak = the largest RSS sampled of that one process; wall = its last elapsed time. Both are lower bounds within one sample interval, and RSS is
    one process, not a scope's anonymous total. Vivado's worker processes (``task_worker``) are left out."""
    runs: dict[tuple, dict] = {}
    order: list[tuple] = []
    last: dict[tuple, float] = {}
    gen: dict[tuple, int] = {}
    with open(csv_path, newline="") as f:
        for r in csv.DictReader(f):
            if r["kind"] not in kinds or not r.get("pid") or "task_worker" in (r.get("hint") or ""):
                continue
            t = _epoch(r["time"])
            base = (r["kind"], r["pid"], r.get("hint") or "")
            if base in last and t - last[base] > 90:
                gen[base] = gen.get(base, 0) + 1
            last[base] = t
            k = (*base, gen.get(base, 0))
            rss = float(r["rss_mb"] or 0)
            el = float(r["elapsed_s"] or 0)
            if k not in runs:
                runs[k] = {"start": t - el, "peak": rss, "wall": el, "kind": r["kind"], "hint": base[2]}
                order.append(k)
            else:
                runs[k]["peak"] = max(runs[k]["peak"], rss)
                runs[k]["wall"] = max(runs[k]["wall"], el)
    out = []
    for k in sorted(order, key=lambda k: runs[k]["start"]):
        v = runs[k]
        if v["peak"] > 0 and v["wall"] > 0:
            out.append(CallActuals(tool=v["kind"].lower(), key=_key_of_hint(v["kind"], v["hint"]), peak_mem_mb=v["peak"], wall_s=v["wall"]))
    return out


def backfill_table(runs: list[CallActuals], quantile: float = 0.9) -> dict[str, dict]:
    """Offline: for each run in time order, the hint ``hint_for`` would have given from the runs before it, and how the run compared.
    Per source (own_history, few_runs, pooled, default) and for all: n, share over the hint, median ratio (actual / hint), and the typical
    overrun (median ratio among the runs that went over; None if none did), for peak memory and for wall time."""
    rows: dict[str, list[tuple[float, float]]] = {k: [] for k in ("all", "own_history", "few_runs", "pooled", "default")}
    for i, r in enumerate(runs):
        h = hint_for(r.tool, r.key, runs[:i], quantile=quantile)
        pair = (r.peak_mem_mb / h.peak_mem_mb, r.wall_s / h.wall_s)
        rows["all"].append(pair)
        rows[h.source].append(pair)

    def stats(ps: list[float]) -> tuple[float | None, float | None, float | None]:
        if not ps:
            return None, None, None
        over = [x for x in ps if x > 1]
        return len(over) / len(ps), _median(ps), (_median(over) if over else None)

    out: dict[str, dict] = {}
    for k, ps in rows.items():
        pm, wl = stats([p[0] for p in ps]), stats([p[1] for p in ps])
        out[k] = {"n": len(ps), "peak_over_share": pm[0], "peak_median_ratio": pm[1], "peak_typical_overrun": pm[2],
                  "wall_over_share": wl[0], "wall_median_ratio": wl[1], "wall_typical_overrun": wl[2]}
    return out


# ---- command line ------------------------------------------------------------------------------------------------------------------
def _cli(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="flow.call_hints", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("begin")
    b.add_argument("--tool", required=True)
    b.add_argument("--key", required=True)
    b.add_argument("--state", required=True)
    f = sub.add_parser("finish")
    f.add_argument("--state", required=True)
    f.add_argument("--exit-code", type=int, required=True)
    f.add_argument("--wall-s", type=float)
    f.add_argument("--peak-mib", type=float)
    f.add_argument("--time-file")
    f.add_argument("--cgroup")
    f.add_argument("--log", help="the tool's own log (a Vivado log header names the version for the release stamp)")
    f.add_argument("--slot-prefix", default="")
    r = sub.add_parser("run")
    r.add_argument("--tool", required=True)
    r.add_argument("--key", required=True)
    r.add_argument("--slot-prefix", default="")
    r.add_argument("cmd_argv", nargs=argparse.REMAINDER)
    k = sub.add_parser("backfill")
    k.add_argument("--samples", default=str(SAMPLES_CSV))
    a = ap.parse_args(argv)
    if a.cmd == "begin":
        try:
            st = begin_call(a.tool, a.key)
            Path(a.state).write_text(json.dumps(st))
            print(st["call_id"])
        except Exception:
            pass
        return 0
    if a.cmd == "finish":                       # always 0: a hint problem never fails the build that called it
        try:
            st = json.loads(Path(a.state).read_text())
            wall = a.wall_s if a.wall_s is not None else time.monotonic() - st["t0_mono"]
            tt = Path(a.time_file).read_text() if a.time_file and Path(a.time_file).is_file() else None
            sw = slot_wait_from_samples(SAMPLES_CSV, a.slot_prefix or os.environ.get("FDA_SLOT_PREFIX"), st["t0_epoch"])
            act = actuals_from_scope(st["tool"], st["key"], wall_s=wall, peak_mem_mb=a.peak_mib, cgroup=a.cgroup, time_text=tt,
                                     psi_before=st.get("psi_before"), busy_at_start=st.get("busy_at_start"), slot_wait_s=sw)
            finish_call(st, exit_code=a.exit_code, wall_s=wall, actuals=act, log=a.log)
        except Exception:
            pass
        return 0
    if a.cmd == "run":
        cmd = a.cmd_argv[1:] if a.cmd_argv[:1] == ["--"] else a.cmd_argv
        if not cmd:
            ap.error("no command after --")
        st = begin_call(a.tool, a.key)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        t0 = time.monotonic()
        p = subprocess.Popen(cmd, process_group=0)
        smp = ProcSampler(p.pid).start()
        rc = p.wait()
        wall, got = time.monotonic() - t0, smp.stop()
        try:
            ru = resource.getrusage(resource.RUSAGE_CHILDREN)
            tick = {"utime_s": ru.ru_utime - before.ru_utime, "stime_s": ru.ru_stime - before.ru_stime, "majflt": ru.ru_majflt - before.ru_majflt,
                    "read_bytes": (ru.ru_inblock - before.ru_inblock) * 512, "write_bytes": (ru.ru_oublock - before.ru_oublock) * 512,
                    "peak_rss_mb": max(got.get("peak_rss_mb") or 0, ru.ru_maxrss / 1024) or None}
            sw = slot_wait_from_samples(SAMPLES_CSV, a.slot_prefix or os.environ.get("FDA_SLOT_PREFIX"), st["t0_epoch"])
            act = actuals_from_scope(a.tool, a.key, wall_s=wall, sampler=tick, psi_before=st.get("psi_before"),
                                     busy_at_start=st.get("busy_at_start"), slot_wait_s=sw)
            finish_call(st, exit_code=rc, wall_s=wall, actuals=act)
        except Exception:
            pass
        return rc if rc >= 0 else 128 - rc
    runs = history_from_samples(Path(a.samples))
    json.dump({"n_runs": len(runs), "table": backfill_table(runs)}, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
