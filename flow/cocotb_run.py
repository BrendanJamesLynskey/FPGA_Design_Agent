"""Run a cocotb test module against RTL with Icarus, from pytest.

Every RTL test in the repo goes through :func:`run`, so CI and a local
``pytest`` run the same thing. Results land in ``build/sim/<name>/``.
"""

from __future__ import annotations

import copy
import functools
import inspect
import json
import os
import re
import shutil
import warnings
import xml.etree.ElementTree as ET
from pathlib import Path

from cocotb_tools.runner import get_results, get_runner

from flow import bench_pins, cdc_inject, contracts, fsm_coverage, srcorder, vhdl
from flow.quartus import held_data

ROOT = Path(__file__).resolve().parents[1]
SHELL_RTL = sorted((ROOT / "shell" / "rtl").glob("*.sv"))


_EXC_LINE = re.compile(r"^[\w.]*(Error|Exception|Exit|Interrupt)\b.*")


def root_cause(lines: list[str], before: int = 8) -> list[str]:
    """07a2 fix 3: the FIRST exception line of a simulator log (a non-indented ``SomeError: ...`` line that ends a
    traceback) with the ``before`` lines above it (the frames, the last of which is the user's own file). A
    collection-time or import error in the bench is followed by cocotb's own follow-on error
    (``AttributeError ... _running_test``); the root cause is the first one, and it used to fall outside the excerpt.
    Raw log lines, headed by a marker; [] when the log has no exception line."""
    for i, l in enumerate(lines):
        if _EXC_LINE.match(l) and any(x.startswith("Traceback") for x in lines[max(0, i - 40):i]):
            return ["[root cause: the first exception in the simulator log]",
                    *[x.rstrip() for x in lines[max(0, i - before):i + 1]], "[other failure lines]"]
    return []


def failure_excerpt(log: Path, limit: int = 3500) -> str:
    """The failing tests of a cocotb simulator log, raw: each line that reports a failure with the traceback lines
    that follow it (no interpretation); the log's tail if none is recognised."""
    try:
        lines = log.read_text(errors="replace").splitlines()
    except OSError as e:
        return f"(no simulator log: {e.strerror or e})"
    out: list[str] = root_cause(lines)
    for i, l in enumerate(lines):
        if re.search(r"\bFAIL\b|failed\b|Traceback|Error\b|error:", l) and "Failed 0" not in l:
            out += [x.rstrip() for x in lines[i:i + 14]]
            if len(out) > 60:
                break
    text = "\n".join(dict.fromkeys(out)) if out else "\n".join(lines[-40:])
    return text[:limit]


def collect_results(build_dir: Path, seed: int | None, dest_root: Path | None = None) -> Path | None:
    """Copy this run's ``results.xml`` to ``<dest>/seed<N>/results.xml``, the place flow/verif_gates.py reads (V2/V3).

    ``dest`` is ``$FDA_SIM_RESULTS_DIR`` (set by the agent's ``simulate`` tool to ``<design>/build/verif/sim``); with
    it unset nothing is copied, so CI and local pytest runs are unchanged. Several runs of one seed (a directed bench
    and a random one) are merged into one file: a test case with the same class and name is replaced. A run without a
    seed counts as seed 1. Returns the destination file, or None when there was nothing to copy."""
    if dest_root is None:
        env = os.environ.get("FDA_SIM_RESULTS_DIR")
        if not env:
            return None
        dest_root = Path(env) if Path(env).is_absolute() else ROOT / env
    src = build_dir / "results.xml"
    if not src.is_file():
        return None
    out = dest_root / f"seed{1 if seed is None else seed}" / "results.xml"
    out.parent.mkdir(parents=True, exist_ok=True)
    # 05j: the coverage evidence of this run goes next to the results (the gate reads seed*/coverage*.dat and
    # seed*/coverage*.yml); a second run of the same seed keeps its file under a numbered name instead of overwriting
    for name, stem, ext in (("coverage.dat", "coverage", ".dat"), ("coverage_func.yml", "coverage_func", ".yml")):
        if (build_dir / name).is_file():
            n, dst = 1, out.parent / name
            while dst.exists():
                n += 1
                dst = out.parent / f"{stem}_{n}{ext}"
            shutil.copy(build_dir / name, dst)
    new = ET.parse(src).getroot()
    if not out.is_file():
        ET.ElementTree(new).write(out, encoding="utf-8", xml_declaration=True)
        return out
    tree = ET.parse(out)
    root = tree.getroot()
    suite = next(root.iter("testsuite"), root)
    have = {(tc.get("classname"), tc.get("name")): tc for tc in root.iter("testcase")}
    for tc in new.iter("testcase"):
        old = have.get((tc.get("classname"), tc.get("name")))
        if old is not None:
            old[:] = list(tc)
            old.attrib.update(tc.attrib)
        else:
            suite.append(copy.deepcopy(tc))
    tree.write(out, encoding="utf-8", xml_declaration=True)
    return out


def swap_mutant_sources(sources: list[Path]) -> list[Path]:
    """05k: flow/mutate.py runs a design's own bench against a mutated copy of its RTL without the bench knowing. With
    ``$FDA_MUTANT_ORIG`` (the design's rtl directory) and ``$FDA_MUTANT_DIR`` (the mutated copy) set, every source that
    lives in the first is replaced by the same-named file of the second. Unset, nothing changes."""
    orig, new = os.environ.get("FDA_MUTANT_ORIG"), os.environ.get("FDA_MUTANT_DIR")
    if not (orig and new):
        return sources
    orig_d, new_d = Path(orig).resolve(), Path(new).resolve()
    return [new_d / Path(s).name if (new_d / Path(s).name).is_file() and Path(s).resolve().parent == orig_d else Path(s)
            for s in sources]


_BIND = re.compile(r"^\s*bind\s", re.M)


def with_checkers(sources: list[Path], design: Path) -> list[Path]:
    """07a2 fix 4: the design's bound checkers (``verif/checkers/*.sv``) in a Verilator build, whether or not the bench's
    own source list names them (run 4's bench did not, so every cover property read 0 %). Files already listed are not
    added twice; a file with a ``bind`` statement goes last, after the modules it binds into. Icarus has no bind and no
    concurrent assertions, so it never calls this."""
    have = {Path(s).resolve() for s in sources}
    found = sorted((Path(design) / "verif" / "checkers").glob("*.sv"))
    add = [c for c in found if c.resolve() not in have]
    out = [Path(s) for s in sources] + add
    binds = [c for c in out if c in found and _BIND.search(c.read_text(errors="replace"))]
    return [c for c in out if c not in binds] + binds


class LockstepDone(BaseException):
    """Raised by :func:`run` after a lock-step run (brief 213, ``$FDA_LOCKSTEP``): the design's own entry point is used only to learn the
    build (top level, sources, parameters); the harness bench ran instead of the design's tests and nothing else in the entry may run."""


def _journal(event: str, unit: dict, **kw: object) -> None:
    f = os.environ.get("FDA_SIM_JOURNAL")
    if f:
        p = Path(f) if Path(f).is_absolute() else ROOT / f
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as fh:
            fh.write(json.dumps({"event": event, "unit": unit, **kw}) + "\n")


def journalled(fn):
    """Brief 355: with ``$FDA_SIM_JOURNAL`` set (by the agent's ``simulate`` tool) each simulator run writes one row when it starts and one when it ends, with its seed
    and whether it passed, so a run that a time limit cuts still says what it had finished (agent/core/cross_check.py). Unset, nothing changes."""
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(*a, **k):
        b = sig.bind(*a, **k)
        b.apply_defaults()
        unit = {x: b.arguments[x] for x in ("name", "test_module", "testcase", "seed")}
        _journal("start", unit)
        ok = False
        try:
            res = fn(*a, **k)
            ok = True
            return res
        finally:
            _journal("end", unit, ok=ok)
    return wrapper


SIM_ROOT = Path(os.environ.get("FDA_SIM_BUILD_ROOT") or ROOT / "build" / "sim")   # concurrent runs of one test (brief 88) set their own


@journalled
def run(name: str, toplevel: str, sources: list[Path], test_module: str, test_dir: Path,
        parameters: dict[str, object] | None = None, testcase: str | list[str] | None = None,
        seed: int | None = None, build_root: Path | None = None, extra_env: dict[str, str] | None = None,
        coverage: bool | None = None) -> None:
    """Build ``sources`` with $SIM (icarus by default; verilator needs 5.036+ for cocotb 2) and run
    ``test_module`` (a name or a list of names); fail if any test failed.

    ``coverage=None`` follows ``$FDA_COVERAGE`` (set by the agent's ``simulate(coverage=True)``). The bench can export
    its functional-coverage bins to ``$FDA_COV_OUT`` (cocotb-coverage ``coverage_db.export_to_yaml``). With ``coverage`` (Verilator only) the build is instrumented for line and toggle coverage and the run
    writes ``<build_dir>/coverage.dat``. Under Verilator, warnings are not fatal (the repo's lint gate is
    flow/lint.sh) and concurrent assertions are on."""
    simname = os.environ.get("SIM", "icarus")
    if coverage is None:
        coverage = os.environ.get("FDA_COVERAGE") == "1"
    sources = swap_mutant_sources(sources)
    design = srcorder.design_of(test_dir)
    from flow.softcpu.agent import sim_sources           # brief 337B2: a soft-processor design is simulated with the behavioural model
    sources = list(sources) + [f for f in sim_sources(design) if f not in sources]
    if not os.environ.get("FDA_LOCKSTEP"):               # brief 503: before anything is built (a lock-step run does not use the design's bench)
        _judge_bench_pins(name, toplevel, sources, test_module, test_dir, design)
    if any(vhdl.is_vhdl(s) for s in sources):            # brief 55: VHDL sources (GHDL natively, or a GHDL netlist)
        return _run_vhdl(name, toplevel, sources, test_module, test_dir, parameters, testcase, seed, build_root,
                         extra_env, coverage, simname, design)
    # brief 16: stand-ins for the XPM macros a build instantiates (Icarus and Verilator have none) and, with
    # $FDA_CDC_INJECT_SEED, the synchroniser-delay injection (flow/cdc_inject.py)
    inj_env = os.environ.get("FDA_CDC_INJECT_SEED")
    sources, inj_plus, inj_info = cdc_inject.prepare(sources, (build_root or SIM_ROOT) / f"{name}_cdcinj",
                                                     int(inj_env) if inj_env not in (None, "") else None,
                                                     int(os.environ.get("FDA_CDC_INJECT_SKEW") or 0) or None)
    if inj_env not in (None, "") and os.environ.get("FDA_CDC_INJECT_INFO"):
        Path(os.environ["FDA_CDC_INJECT_INFO"]).write_text(__import__("json").dumps(inj_info, indent=1))
    if srcorder.no_shell(design):                         # 07a2-prep: a UART-subject design is built without the test shell
        sources = srcorder.drop_shell(sources)
    if simname == "verilator":                            # 07a2 fix 4: bound checkers belong to every Verilator build
        sources = with_checkers(sources, design)
    sources = srcorder.order_sv(sources)                  # 07a2-prep: packages and interfaces first, not name order
    sim = get_runner(simname)
    build_dir = (build_root or SIM_ROOT) / name
    if simname == "verilator":
        args = ["--assert", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-TIMESCALEMOD", "-j", "1"]
        if coverage:
            args += ["--coverage-line", "--coverage-toggle", "--coverage-user"]
    else:
        args = ["-g2012"]
        trace_dir = os.environ.get("FDA_FSM_TRACE")        # brief 24: the state register's value changes, for flow/fsm_coverage.py
        if trace_dir:
            Path(trace_dir).mkdir(parents=True, exist_ok=True)
            dump = fsm_coverage.trace_module(design, Path(trace_dir) / f"{name}{'' if seed is None else f'_seed{seed}'}.fsmtrace")
            if dump:
                dsrc = (build_root or SIM_ROOT) / f"{name}_fsm_trace" / "fsm_trace_dump.sv"
                dsrc.parent.mkdir(parents=True, exist_ok=True)
                dsrc.write_text(dump)
                sources = list(sources) + [dsrc]
                args += ["-s", "fsm_trace_dump"]
    mon, roots, expect = contracts.monitor_sources(design, toplevel, simname, (build_root or SIM_ROOT) / f"{name}_hier")    # brief 382
    sources = list(sources) + mon                                        # nothing for a design without --hier on
    hmon, hroots = held_data.monitor_sources(sources, toplevel, simname, (build_root or SIM_ROOT) / f"{name}_held")      # brief 460
    sources += hmon                                                      # nothing outside a run that flow/quartus/held_data.py started
    for r in [*roots, *hroots]:
        args += ["-s", r]
    args += [f"-I{d}" for d in sorted({str(Path(s).parent) for s in sources})]     # `include "x.svh" next to a source
    sim.build(sources=[str(s) for s in sources], hdl_toplevel=toplevel, parameters=parameters or {},
              build_dir=build_dir, timescale=("1ns", "1ps"), always=True, build_args=args)
    env = {"PYTHONPATH": os.pathsep.join([str(ROOT), str(test_dir), os.environ.get("PYTHONPATH", "")])}
    env["FDA_COV_OUT"] = str(build_dir / "coverage_func.yml")
    lockstep = os.environ.get("FDA_LOCKSTEP")             # brief 213: run the harness's lock-step bench (flow/lockstep.py) instead of the design's tests
    if lockstep:
        test_module, testcase = "flow.lockstep", None
        env.update({"FDA_LOCKSTEP_DESIGN": str(design), "FDA_LOCKSTEP_TOP": toplevel})
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT), str(design), env["PYTHONPATH"]])
    elif os.environ.get("FDA_MODEL_RECORD") or os.environ.get("FDA_DIAG_SNAPSHOT"):   # brief 213: record what the bench feeds the model, or snapshot the first failure (flow/model_record.py); the boot
        mods = [test_module] if isinstance(test_module, str) else list(test_module)   # module installs the import hook before the bench imports model
        test_module = ["flow.model_record"] + mods
        env.update({k: os.environ[k] for k in ("FDA_MODEL_RECORD", "FDA_DIAG_SNAPSHOT") if os.environ.get(k)})
    env.update(extra_env or {})
    plus = [f"+verilator+coverage+file+{build_dir / 'coverage.dat'}"] if (simname == "verilator" and coverage) else []
    plus += inj_plus
    try:
        # 07a2-prep: the simulator starts in test_dir; the task's data files are linked there for the run ($readmemh)
        with srcorder.linked_data(design / "data", test_dir):
            results = sim.test(test_module=test_module, hdl_toplevel=toplevel, testcase=testcase, seed=seed,
                               build_dir=build_dir, test_dir=test_dir, extra_env=env, parameters=parameters or {},
                               timescale=("1ns", "1ps"), results_xml=str(build_dir / "results.xml"),
                               log_file=build_dir / "sim.log", plusargs=plus)
    except SystemExit:
        if lockstep:
            raise LockstepDone() from None
        held_data.collect(build_dir / "sim.log")
        collect_results(build_dir, seed)         # a failing run is evidence too: the gate reads the failures
        broke = _contract_lines(design, toplevel, simname, expect, build_dir / "sim.log")
        # cocotb's runner exits with only "Failed n of m tests"; the failing assertions and tracebacks are in the
        # simulator log, which lives in a scratch directory the caller never sees. Say what they are.
        raise AssertionError(f"{name}: the cocotb run failed. From {build_dir / 'sim.log'}:\n"
                             + "".join(x + "\n" for x in broke) + failure_excerpt(build_dir / "sim.log")) from None
    if lockstep:
        raise LockstepDone()
    held_data.collect(build_dir / "sim.log")
    collect_results(build_dir, seed)
    broke = _contract_lines(design, toplevel, simname, expect, build_dir / "sim.log")
    n_tests, n_fail = get_results(results)
    assert n_tests > 0, f"{name}: no cocotb tests ran"
    assert n_fail == 0, f"{name}: {n_fail} of {n_tests} cocotb tests failed (see {build_dir / 'sim.log'})"
    assert not broke, f"{name}: every test passed but an interface contract was broken:\n" + "\n".join(broke)


def _judge_bench_pins(name: str, toplevel: str, sources: list[Path], test_module: str | list[str], test_dir: Path, design: Path) -> None:
    """Brief 503 (flow/bench_pins.py): a bench that writes to a two-way pin of the top fails here; what cannot be judged and a swallowed write are warnings,
    which pytest prints for a passing run too."""
    try:
        res = bench_pins.check(sources, toplevel, test_module, test_dir, design)
    except Exception as e:                               # noqa: BLE001 (a fault of the check itself is not the bench's failure)
        res = {"writes": [], "swallowed": [], "not_judged": [f"the check itself failed: {type(e).__name__}: {e}"]}
    for line in res["not_judged"][:5]:
        warnings.warn(f"{name}: bench writes to two-way pins: not judged: {line}", stacklevel=3)
    for line in res["swallowed"][:5]:
        warnings.warn(f"{name}: {line}", stacklevel=3)
    if res["writes"]:
        raise AssertionError(f"{name}: " + bench_pins.refusal(toplevel, res["writes"]))


def _contract_lines(design: Path, toplevel: str, simulator: str, expect: list[str], log: Path) -> list[str]:
    """Brief 382: the violation lines of the contract monitors in a finished run, recorded in ``<design>/build/hier/monitor_log.jsonl``
    with which monitors printed their ``on`` line (a monitor that did not attach watched nothing, which counts as broken)."""
    if not expect:
        return []
    try:
        text = log.read_text(errors="replace")
    except OSError:
        return []                                                   # the build failed: the run's own failure says so
    missing = [e for e in expect if e not in text]
    found = contracts.violations(text)
    with (Path(design) / contracts.MARKER.parent / "monitor_log.jsonl").open("a") as fh:
        fh.write(json.dumps({"toplevel": toplevel, "simulator": simulator, "monitors": len(expect), "missing": missing,
                             "violations": found}) + "\n")
    lines = list(dict.fromkeys(x[x.index("FDA_CONTRACT"):] for x in text.splitlines() if "FDA_CONTRACT error:" in x))
    return lines + [f"FDA_CONTRACT error: monitor did not attach: {e}" for e in missing]


def _run_vhdl(name: str, toplevel: str, sources: list[Path], test_module: str, test_dir: Path,
              parameters: dict | None, testcase, seed: int | None, build_root: Path | None, extra_env: dict | None,
              coverage: bool, simname: str, design: Path) -> None:
    """Brief 55: a run whose sources include VHDL (see flow/vhdl.py).

    - ``SIM=ghdl``: every source must be VHDL; GHDL simulates them natively (VHDL-2008), the parameters as generics.
    - otherwise (Icarus, Verilator): the VHDL files are synthesised by GHDL into one Verilog netlist with the
      parameters fixed (the test shell, SystemVerilog, stays a black-box instance in it), and the simulator builds
      that netlist with the other sources. No CDC injection and no FSM trace on this path (both read SystemVerilog)."""
    vh, other = vhdl.split(sources)
    build_dir = (build_root or SIM_ROOT) / name
    env = {"PYTHONPATH": os.pathsep.join([str(ROOT), str(test_dir), os.environ.get("PYTHONPATH", "")])}
    env["FDA_COV_OUT"] = str(build_dir / "coverage_func.yml")
    env.update(extra_env or {})
    if srcorder.no_shell(design):
        other = srcorder.drop_shell(other)
    if simname == "ghdl":
        if other:
            raise AssertionError(f"{name}: SIM=ghdl simulates VHDL only, but the sources include "
                                 f"{', '.join(Path(o).name for o in other)}; use SIM=icarus or SIM=verilator "
                                 "(the VHDL is then simulated as its GHDL netlist beside them)")
        sim = get_runner("ghdl")
        ordered = vhdl.order_vhdl(vh)
        sim.build(sources=[str(s) for s in ordered], hdl_toplevel=toplevel, build_dir=build_dir, always=True,
                  build_args=[f"--std={vhdl.STD}", "-fsynopsys", "-frelaxed"])
        targs = [f"--std={vhdl.STD}", "-fsynopsys", "-frelaxed", f"--workdir={build_dir}"]   # GHDL runs in test_dir: find the library
        plus: list[str] = []
    else:
        top_v = vhdl.top_entity(vh, toplevel)
        try:
            net = vhdl.to_verilog(vh, top_v, parameters if top_v.lower() == toplevel.lower() else {},
                                  build_dir.parent / f"{name}_ghdl")
        except RuntimeError as e:
            raise AssertionError(f"{name}: {e}") from None
        srcs = srcorder.order_sv(other) + [net]
        if simname == "verilator":
            srcs = with_checkers(srcs, design)
        sim = get_runner(simname)
        if simname == "verilator":
            args = ["--assert", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-TIMESCALEMOD", "-j", "1"]
            if coverage:
                args += ["--coverage-line", "--coverage-toggle", "--coverage-user"]
        else:
            args = ["-g2012"]
        args += [f"-I{d}" for d in sorted({str(Path(s).parent) for s in srcs})]
        sim.build(sources=[str(s) for s in srcs], hdl_toplevel=toplevel, parameters=parameters or {},
                  build_dir=build_dir, timescale=("1ns", "1ps"), always=True, build_args=args)
        targs = []
        plus = [f"+verilator+coverage+file+{build_dir / 'coverage.dat'}"] if (simname == "verilator" and coverage) else []
    try:
        with srcorder.linked_data(design / "data", test_dir):
            kw = dict(test_module=test_module, hdl_toplevel=toplevel, testcase=testcase, seed=seed, build_dir=build_dir,
                      test_dir=test_dir, extra_env=env, parameters=parameters or {}, results_xml=str(build_dir / "results.xml"),
                      log_file=build_dir / "sim.log", plusargs=plus)
            if simname == "ghdl":
                kw["test_args"] = targs
            else:
                kw["timescale"] = ("1ns", "1ps")
            results = sim.test(**kw)
    except SystemExit:
        collect_results(build_dir, seed)
        raise AssertionError(f"{name}: the cocotb run failed. From {build_dir / 'sim.log'}:\n"
                             + failure_excerpt(build_dir / "sim.log")) from None
    collect_results(build_dir, seed)
    n_tests, n_fail = get_results(results)
    assert n_tests > 0, f"{name}: no cocotb tests ran"
    assert n_fail == 0, f"{name}: {n_fail} of {n_tests} cocotb tests failed (see {build_dir / 'sim.log'})"
