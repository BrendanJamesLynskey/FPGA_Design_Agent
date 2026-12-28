"""Run the fixed commands the tools build. Three runners share one interface:

- :class:`LocalRunner` runs the command in a subprocess with a scrubbed environment (no key or token is
  passed down; agent-written tests run as host code, so this matters) and a timeout.
- :class:`RecordingRunner` wraps another runner and records every run (argv, result, files the run wrote that
  later tools read) into an episode fixture.
- :class:`RecordedRunner` replays those records with no tools installed: CI runs a whole agent episode this way.
  It checks that the argv the core builds is the argv recorded.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

ENV_KEEP = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SIM", "VIVADO", "HW_SERVER", "MEM_MAX", "MIN_AVAIL_GB",
            "HW_MIN_AVAIL_GB", "FDA_BOARDS_FILE", "FDA_QUARTUS_ROOT", "BOARD_LOCK", "HIL_LOCK_HELD", "VERILATOR_ROOT", "PYTHONPATH", "XDG_RUNTIME_DIR",
            "DBUS_SESSION_BUS_ADDRESS", "PORT_VERILATORS", "FDA_HEAVY_LOCK", "FDA_HEAVY_SLOT", "FDA_VIVADO_MAX", "USER", "LOGNAME", "LD_LIBRARY_PATH", "YOSYS_DATDIR", "FDA_OSS_CAD", "FDA_CALL_HINTS", "FDA_SLOT_PREFIX")


#: brief 376: set in every sandbox, so a script that would start a sandbox of its own knows it is in one already (flow/standards_check.py)
IN_SANDBOX = "FDA_IN_SANDBOX"


@dataclass
class RunResult:
    returncode: int
    stdout: str
    stderr: str
    seconds: float
    files: dict[str, str] = field(default_factory=dict)      # small files the run produced (recorded runs)


class Runner(Protocol):
    def run(self, kind: str, argv: list[str], cwd: Path, env: dict[str, str] | None = None,
            timeout: float = 600) -> RunResult: ...


TOOLS_FILE = Path(os.environ.get("FDA_TOOLS_FILE", Path.home() / ".config" / "fpga_design_agent" / "tools.yaml"))

# How to get each external tool the core runs by bare name (shown in the error when it is missing).
INSTALL_HINTS = {
    "verilator": "Verilator 5.x: no root needed; extract a release into ~/.local/opt and add to "
                 "~/.config/fpga_design_agent/tools.yaml:  path: [<VERILATOR_ROOT>/bin]  env: {VERILATOR_ROOT: ...}",
    "iverilog": "Icarus Verilog: install it, or add its bin directory to tools.yaml 'path'",
    "yosys": "Yosys/SymbiYosys (OSS CAD Suite): unpack into ~/.local/opt and add its bin directory to tools.yaml 'path'",
}


class ToolMissing(FileNotFoundError):
    """An external tool the core needs is not on the configured PATH."""

    def __init__(self, name: str, path: str):
        self.name = name
        super().__init__(f"tool {name!r} not found (searched PATH plus {TOOLS_FILE} 'path'). "
                         f"Install: {INSTALL_HINTS.get(name, 'install it and add its bin directory to tools.yaml')}")


def load_tools_config(f: Path | None = None) -> dict[str, Any]:
    """The local tools file (outside the repo): ``path`` (dirs put first on PATH) and ``env`` (variables set
    for every run, e.g. ``VERILATOR_ROOT``). ``~`` and ``$HOME`` are expanded. Missing file: empty config."""
    import yaml
    f = f or TOOLS_FILE
    if not f.is_file():
        return {"path": [], "env": {}}
    data = yaml.safe_load(f.read_text()) or {}
    ex = lambda v: os.path.expandvars(os.path.expanduser(str(v)))  # noqa: E731
    return {"path": [ex(d) for d in data.get("path", []) or []],
            "env": {str(k): ex(v) for k, v in (data.get("env") or {}).items()}}


def scrubbed_env(extra: dict[str, str] | None = None, tools: dict[str, Any] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k in ENV_KEEP}
    tools = load_tools_config() if tools is None else tools
    uid_dir = Path(f"/run/user/{os.getuid()}")             # the build runs under systemd-run --user: it needs the user bus
    if "XDG_RUNTIME_DIR" not in env and uid_dir.is_dir():  # (a launcher that lost these made every Vivado build fail
        env["XDG_RUNTIME_DIR"] = str(uid_dir)              #  with "Failed to connect to bus" in 05c2's Opus run)
    if "DBUS_SESSION_BUS_ADDRESS" not in env and (uid_dir / "bus").exists():
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={uid_dir / 'bus'}"
    env.update(tools.get("env", {}))
    if tools.get("path"):
        env["PATH"] = os.pathsep.join([*tools["path"], env.get("PATH", os.defpath)])
    env.update(extra or {})
    return env


def tool_available(name: str) -> bool:
    """Whether ``name`` is on the PATH the agent's tools run with (the local tools file included)."""
    return shutil.which(name, path=scrubbed_env().get("PATH", os.defpath)) is not None


def resolve_tool(argv0: str, env: dict[str, str]) -> str:
    """A bare tool name resolved on the run's PATH; a path is returned unchanged. Raises ToolMissing."""
    if os.sep in argv0:
        return argv0
    found = shutil.which(argv0, path=env.get("PATH", os.defpath))
    if not found:
        raise ToolMissing(argv0, env.get("PATH", ""))
    return found


def _hint_begin(kind, argv, env):
    """Brief 328: (tool, key, state) for a call worth a hint line, else None. Any problem here is swallowed: the call runs regardless."""
    try:
        from flow import call_hints
        c = call_hints.classify_run(kind, argv, env)
        if c is None or call_hints.journal_path() is None:
            return None
        return c[0], c[1], call_hints.begin_call(*c)
    except Exception:
        return None


def _hint_sampler(rec, pid):
    try:
        if rec is None:
            return None
        from flow import call_hints
        return call_hints.ProcSampler(pid).start()
    except Exception:
        return None


def _hint_end(rec, smp, rc, wall, env):
    try:
        if rec is None:
            return
        from flow import call_hints
        tool, key, state = rec
        got = smp.stop() if smp is not None else None
        sw = call_hints.slot_wait_from_samples(call_hints.SAMPLES_CSV, env.get("FDA_SLOT_PREFIX"), state["t0_epoch"])
        act = call_hints.actuals_from_scope(tool, key, wall_s=wall, sampler=got, psi_before=state.get("psi_before"),
                                            busy_at_start=state.get("busy_at_start"), slot_wait_s=sw)
        call_hints.finish_call(state, exit_code=rc, wall_s=wall, actuals=act)
    except Exception:
        pass


class LocalRunner:
    #: brief 395: ``(design, root)`` of the run this runner serves (set by ``flow.seal.attach``, which ``Session`` calls): what it starts is
    #: sealed. None: a runner used by hand, outside any session.
    seal_for: tuple[Path, Path] | None = None

    #: brief 265: the console's tee file is per thread (two lanes run tools through one runner at once; a shared attribute made one tool write into the other's file)
    _tee_local = threading.local()

    @property
    def _tee_to(self):
        return getattr(self._tee_local, "path", None)

    @_tee_to.setter
    def _tee_to(self, v):
        self._tee_local.path = v

    def run(self, kind, argv, cwd, env=None, timeout=600):
        full_env = scrubbed_env(env)
        argv = [resolve_tool(argv[0], full_env), *argv[1:]]
        from flow import seal
        # brief 395: the seal. The container's own client is not sealed (the container is the boundary there)
        if self.seal_for is None or kind in seal.EXEMPT_KINDS or os.path.basename(argv[0]) == "docker" \
                or (os.sep in argv[0] and not os.path.exists(os.path.join(cwd, argv[0]))):
            return self._run(kind, argv, cwd, full_env, timeout)
        design, root = self.seal_for
        from hil.instruments.board_lock import BoardBusy
        try:
            with seal.board_lock(argv, full_env) as locked:
                return self._run(kind, argv, cwd, locked, timeout, (design, root))
        except BoardBusy as e:
            return RunResult(1, "", str(e), 0.0)

    def _run(self, kind, argv, cwd, full_env, timeout, sealed=None):
        from flow import seal
        t0 = time.monotonic()
        rec = _hint_begin(kind, argv, full_env)               # brief 328: a resource hint before a simulation call, the actuals after it
        # own session/process group: on a timeout the whole group is killed. subprocess.run(timeout=) kills only the
        # direct child, so a timed-out flow/run_vivado.sh left its Vivado (in the systemd scope) running (QR1, verified)
        tee = getattr(self, "_tee_to", None)                  # brief 182: the live console follows this file while the tool runs
        tee_f = open(tee, "w") if tee else None
        with seal.wrapped(argv, full_env, [sealed[0]], sealed[1]) if sealed else contextlib.nullcontext((argv, full_env)) as (argv, run_env):
            proc = subprocess.Popen(argv, cwd=cwd, env=run_env, stdout=tee_f or subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                    errors="replace", start_new_session=True, stdin=subprocess.DEVNULL)
            if tee_f is not None:
                tee_f.close()                                    # the child holds its own copy of the descriptor
            smp = _hint_sampler(rec, proc.pid)
            try:
                out, err = proc.communicate(timeout=timeout)
                rc = proc.returncode
                if tee:
                    out = Path(tee).read_text(errors="replace")
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                try:
                    out, _ = proc.communicate(timeout=15)       # partial output; a grandchild that left the group may hold the pipes
                except subprocess.TimeoutExpired:
                    out = ""
                if tee:
                    out = Path(tee).read_text(errors="replace")
                rc, err = 124, f"timed out after {timeout} s"
            _hint_end(rec, smp, rc, time.monotonic() - t0, full_env)
            return RunResult(rc, out, err, round(time.monotonic() - t0, 2))


class RecordingRunner:
    """Wrap ``inner``; remember each run. ``capture`` lists relative paths (under cwd) to store with the run."""

    def __init__(self, inner: Runner, capture: dict[str, list[str]] | None = None):
        self.inner = inner
        self.capture = capture or {}
        self.records: list[dict[str, Any]] = []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        res = self.inner.run(kind, argv, cwd, env, timeout)
        files = {}
        for rel in self.capture.get(kind, []):
            p = cwd / rel
            if p.is_file() and p.stat().st_size < 200_000:
                files[rel] = p.read_text(errors="replace")
        res.files = files
        self.records.append({"kind": kind, "argv": [os.path.basename(argv[0]) if i == 0 else a for i, a in enumerate(argv)],
                             "returncode": res.returncode, "stdout": res.stdout[-6000:], "stderr": res.stderr[-2000:],
                             "seconds": res.seconds, "files": files})
        return res


class RecordedRunner:
    """Replay recorded runs in order; refuse a run whose kind or argv differs from the recording."""

    def __init__(self, records: list[dict[str, Any]]):
        self.records = list(records)
        self.i = 0

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind in ("import_check", "lint-icarus"):       # derived pre-checks (07a2 fix 3, fix 5 D), not recorded steps; recordings predate them
            return RunResult(0, "", "", 0.0)
        if self.i >= len(self.records):
            raise AssertionError(f"replay: unexpected extra run {kind} {argv}")
        r = self.records[self.i]
        self.i += 1
        if len(argv) > 2 and str(argv[1]).endswith("sim_watchdog.py") and "--" in argv:     # brief 340: the wall-clock cap wraps every simulate call; recordings predate it
            argv = argv[argv.index("--") + 1:]
        shown = [os.path.basename(argv[0]) if i == 0 else a for i, a in enumerate(argv)]
        assert r["kind"] == kind, f"replay: run {self.i} was {r['kind']} when recorded, now {kind}"
        assert [_norm(a) for a in r["argv"]] == [_norm(a) for a in shown], \
            f"replay: argv changed: recorded {r['argv']}, now {shown}"
        for rel, text in r.get("files", {}).items():
            p = cwd / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        return RunResult(r["returncode"], r["stdout"], r["stderr"], r["seconds"], r.get("files", {}))


def _norm(a: str) -> str:
    """Paths in recorded argv are repo-relative placeholders: compare the last two path parts only."""
    return "/".join(a.split("/")[-2:]) if a.startswith("/") else a


# --- isolation for agent-written test code (owner decision 2026-11-01) ---------------------------------------

#: Default image: Ubuntu 24.04, Python 3.12, cocotb 2.0.1, Icarus 12.0, Verilator 5.048 (agent/container/Dockerfile).
SIM_IMAGE = "fda-sim:2"          # built from agent/container/Dockerfile (docker build -t fda-sim:2 agent/container)
#: Brief 55: fda-sim:2 plus GHDL 4.1.0 (agent/container/Dockerfile.vhdl), for VHDL designs only; SystemVerilog runs keep fda-sim:2.
SIM_IMAGE_VHDL = "fda-sim:2-ghdl"
#: Unchanged from fda-sim:1: the T1 Verilator coverage run peaked at 0.8 GiB and 13 MB of build tmpfs (05m): see docs/agent_core.md.
DEFAULT_MEMORY, DEFAULT_BUILD_TMPFS = "3g", "1g"


#: Brief 374: every kind that starts a tool on files a model wrote. Vivado, Quartus and the board cannot run in the image; ``mutate`` is a host
#: script that starts its own containers; ``gates``, ``verif_gates``, ``architecture`` and ``bringup_ready`` only parse files.
SANDBOX_KINDS = ("simulate", "contract", "import_check", "lint", "lint-icarus", "formal", "standards", "spectest", "cdc_inject", "held_data")
HOST_OPT_OUT = "FDA_ALLOW_HOST_SANDBOX"


class SandboxMissing(RuntimeError):
    """The sandbox image a run needs is not there, and the person starting the run did not choose the host."""


def oss_cad_dir() -> Path | None:
    """The OSS CAD Suite (the pinned one the formal jobs use), mounted read-only for a ``formal`` run."""
    for c in (os.environ.get("FDA_OSS_CAD"), str(Path.home() / ".local" / "opt" / "oss-cad-suite")):
        if c and (Path(c) / "bin" / "sby").exists():
            return Path(os.path.realpath(c))
    return None


def sandbox_runner(design: Path, root: Path, hdl: str | None = None, host_reason: bool = True) -> tuple[Runner, str]:
    """``(runner, what to record)`` for a run's design: the container, with the VHDL image for a VHDL design. Without the image it raises
    :class:`SandboxMissing`; only ``FDA_ALLOW_HOST_SANDBOX=1`` gives the host, and the record says so."""
    image = SIM_IMAGE_VHDL if hdl == "vhdl" else SIM_IMAGE
    if container_available(image=image):
        return ContainerRunner(design, root, image=image), f"ContainerRunner ({image})"
    if host_reason and os.environ.get(HOST_OPT_OUT) == "1":
        return LocalRunner(), f"LocalRunner: HOST, chosen by {HOST_OPT_OUT}=1 (the sandbox image {image} was not available)"
    how = "docker build -t fda-sim:2 agent/container" + \
          ("; docker build -t fda-sim:2-ghdl -f agent/container/Dockerfile.vhdl agent/container" if hdl == "vhdl" else "")
    raise SandboxMissing(f"the sandbox image (docker image {image}) is not available: tools on model-written files do not run on the "
                         f"host. Build it ({how})" + (f", or set {HOST_OPT_OUT}=1 to choose the host" if host_reason else ""))


class ContainerRunner:
    """Run the kinds that execute agent-written code (:data:`SANDBOX_KINDS`) in a container: no network, all
    capabilities dropped, no new privileges, the host user's uid/gid (never root inside), a read-only root
    filesystem, and only these mounts: the design directory read-write, the repo's trusted ``flow/``,
    ``shell/``, ``boards/`` and ``designs/__init__.py`` read-only, and a tmpfs over the repo's ``build/`` (sim scratch) and
    ``/tmp``. No home directory, no keys, no other design. A ``formal`` run also mounts the OSS CAD Suite read-only and keeps its output
    (copied to the repo's ``build/verif/formal`` afterwards). Other kinds go to ``inner`` unchanged.

    The engine is Docker 29 via the docker group (the daemon itself runs as root; podman is not installed).
    The argv is the same one the core builds, so replay fixtures do not change."""

    def __init__(self, design: Path, root: Path, inner: Runner | None = None, kinds: tuple[str, ...] = SANDBOX_KINDS,
                 image: str = SIM_IMAGE, engine: str = "docker", memory: str = DEFAULT_MEMORY,
                 build_tmpfs: str = DEFAULT_BUILD_TMPFS):
        self.design, self.root = Path(os.path.realpath(design)), Path(os.path.realpath(root))
        self.inner = inner or LocalRunner()
        self.kinds, self.image, self.engine, self.memory = kinds, image, engine, memory
        self.build_tmpfs = build_tmpfs
        #: brief 102F: a managed project's protected files (frozen and excluded components, waiver files, the manifest): mounted read-only over
        #: the read-write design mount, so code in the container cannot change, replace or chmod them. Set by Session; None for an ordinary design.
        self.ro_paths: Callable[[], list[Path]] | None = None

    def container_argv(self, argv: list[str], env: dict[str, str] | None, name: str | None = None,
                       extra: list[str] | None = None) -> list[str]:
        import sys
        r = str(self.root)
        cmd = [self.engine, "run", "--rm", *(["--name", name] if name else []), "--network", "none", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--read-only", "--user", f"{os.getuid()}:{os.getgid()}",
               "--memory", self.memory, "--pids-limit", "512",
               "--tmpfs", "/tmp:rw,exec,size=512m", "--tmpfs", f"{r}/build:rw,exec,size={self.build_tmpfs}",
               "-v", f"{self.design}:{self.design}:rw",
               *[x for p in (self.ro_paths() if self.ro_paths else []) for x in ("-v", f"{p}:{p}:ro")],
               "-v", f"{r}/flow:{r}/flow:ro", "-v", f"{r}/shell:{r}/shell:ro",
               *(["-v", f"{r}/boards:{r}/boards:ro"] if (self.root / "boards").is_dir() else []),
               "-v", f"{r}/designs/__init__.py:{r}/designs/__init__.py:ro",
               "-w", r, "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", f"PYTHONPATH={r}", "-e", f"{IN_SANDBOX}=1"]
        for k, v in (env or {}).items():
            cmd += ["-e", f"{k}={v}"]
        prog = "python3" if argv[0] == sys.executable or os.path.basename(argv[0]).startswith("python") else argv[0]
        if os.path.isabs(prog) and not any(Path(prog).is_relative_to(p) for p in (self.root, self.design)):
            prog = os.path.basename(prog)        # a tool found on the host (~/.local/bin/ghdl): the image has its own on PATH
        return [*cmd, *(extra or []), self.image, prog, *argv[1:]]

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind not in self.kinds:
            return self.inner.run(kind, argv, cwd, env, timeout)
        name = f"fda-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        extra, scratch = self._formal_mounts() if kind == "formal" else ([], None)
        res = self.inner.run(kind, self.container_argv(argv, env, name, extra), cwd, None, timeout)
        if res.returncode == 124:           # timed out: killing the docker client leaves the container running, so remove it by name
            subprocess.run([self.engine, "rm", "-f", name], capture_output=True, timeout=60)
        if scratch is not None:
            _copy_formal(scratch / "formal", self.root / "build" / "verif" / "formal")
        return res

    def _formal_mounts(self) -> tuple[list[str], Path]:
        """flow/formal.sh writes under the repo's build/verif/formal: a scratch folder of the design takes its place."""
        scratch = self.design / "build" / "formal_scratch"
        if scratch.is_symlink():
            scratch.unlink()
        shutil.rmtree(scratch, ignore_errors=True)
        scratch.mkdir(parents=True)
        extra = ["-v", f"{scratch}:{self.root}/build/verif:rw"]
        oss = oss_cad_dir()
        if oss:                                             # without it formal.sh reports that sby is not found, as on a host without it
            extra += ["-v", f"{oss}:{oss}:ro", "-e", f"FDA_OSS_CAD={oss}",
                      "-e", f"PATH={oss}/bin:/opt/verilator/bin:/opt/venv/bin:/usr/bin:/bin"]
        return extra, scratch


def _copy_formal(src: Path, dst: Path) -> None:
    """The formal results, to where the gates read them. Regular files and folders only: the source was written by code in the container."""
    shutil.rmtree(dst, ignore_errors=True)
    if src.is_symlink() or not src.is_dir():
        return
    for base, dirs, files in os.walk(src, followlinks=False):
        rel = Path(base).relative_to(src)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        dirs[:] = [d for d in dirs if not (Path(base) / d).is_symlink()]
        for f in files:
            p = Path(base) / f
            if p.is_file() and not p.is_symlink():
                shutil.copyfile(p, dst / rel / f)


def container_available(engine: str = "docker", image: str = SIM_IMAGE) -> bool:
    """True if the engine runs and the image is present locally (no pull: pulling needs the network)."""
    try:
        p = subprocess.run([engine, "image", "inspect", image], capture_output=True, timeout=30)
        return p.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


_IMAGE_VERILATOR: dict[tuple[str, str], tuple[int, int] | None] = {}


def image_verilator_version(engine: str = "docker", image: str = SIM_IMAGE) -> tuple[int, int] | None:
    """Verilator's (major, minor) inside the sandbox image, or None (no Verilator in it, or no engine). The image is
    probed once per process and the answer cached: an image does not change under a running graph."""
    import re
    key = (engine, image)
    if key not in _IMAGE_VERILATOR:
        v = None
        try:
            p = subprocess.run([engine, "run", "--rm", "--network", "none", "--entrypoint", "verilator", image, "--version"],
                               capture_output=True, text=True, timeout=120)
            m = re.search(r"Verilator\s+(\d+)\.(\d+)", p.stdout) if p.returncode == 0 else None
            v = (int(m.group(1)), int(m.group(2))) if m else None
        except (OSError, subprocess.SubprocessError):
            pass
        _IMAGE_VERILATOR[key] = v
    return _IMAGE_VERILATOR[key]
