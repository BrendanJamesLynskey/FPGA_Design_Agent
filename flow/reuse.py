#!/usr/bin/env python3
"""Reuse of a verified library block (brief 386, ``--reuse on``; docs/reuse.md).

    python3 -m flow.reuse record pipe_reg       # run the entry's tests, faults and repeatability; write verif/reuse_runs.json
    python3 -m flow.verified ip_lib/pipe_reg    # then render the record (VERIFIED.md, verified.json: the "reuse" section)
    python3 -m flow.reuse bench ...             # one re-test of a design's copy of a block (the stage-2 gate calls it)

Three things live here: the record (what was verified, from tests really run), the route (check a declaration, copy the block in,
check the copy, run the re-test list) No model call and no Vivado. (What makes the copies frozen for the agent is agent/core/reuse_policy.py.)

What a user could guess wrong:

- A parameter set is **covered** only when it is exactly one of the points run while recording, with the entry's defaults filled
  in. Two widths that both passed do not cover the width between them.
- A record is **current** only while every file it hashed is unchanged (RTL, ip.yaml, tb, model, faults, verif/reuse.yaml).
- The re-test runs the entry's own bench on the design's copy. It shows the block still behaves at those parameters here. It does
  not show that the design drives it correctly: the design's own bench does that.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import ipvariants as iv

ROOT = iv.ROOT
IP = iv.IP
SCHEMA = "fpga-design-agent/reuse/v1"
INPUTS = "verif/reuse.yaml"
RUNS = "verif/reuse_runs.json"
RECORD = Path("build") / "reuse" / "reuse.json"          # in the design; build/ is never writable by a role
RETESTS = Path("build") / "reuse" / "retests.json"
NOT_RECORDED, NOT_APPLICABLE, NO_TEST = "not recorded", "not applicable", "no test shows this"
SEED = 1
BENCH_TIMEOUT_S = 600
DECL_KEYS = {"entry", "version", "parameters"}
_NAME = re.compile(r"^[a-z0-9_]{1,40}$")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "absent"


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def inputs(entry: str) -> dict:
    p = IP / entry / INPUTS
    return (yaml.safe_load(p.read_text()) or {}) if p.is_file() else {}


def recorded_entries() -> list[str]:
    return sorted(p.parent.parent.name for p in IP.glob(f"*/{INPUTS}"))


def rtl_files(entry: str) -> list[str]:
    return [str(f) for f in (iv._yaml(entry).get("rtl") or [])]


def covered_files(entry: str) -> list[str]:
    """Every file whose change makes the record out of date (repo-relative)."""
    d = IP / entry
    out = [d / "ip.yaml", d / "model.py", d / "faults.yaml", d / INPUTS, *(d / f for f in rtl_files(entry)), *sorted((d / "tb").glob("*"))]
    out += [ROOT / x for x in (inputs(entry).get("bench") or {}).get("extra_sources") or []]
    return sorted({p.relative_to(ROOT).as_posix() for p in out if p.is_file()})


def source_digest(files: dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{k}\0{v}\n" for k, v in sorted(files.items())).encode()).hexdigest()


def full_params(entry: str, params: dict | None) -> dict:
    """The declared parameters with the entry's defaults filled in. Raises ValueError for an unknown name or a wrong type."""
    y = iv._yaml(entry)
    spec = y.get("parameters") or {}
    out = iv.defaults(entry)
    out = {k: v for k, v in out.items() if k in spec}
    for k, v in (params or {}).items():
        if k not in spec:
            raise ValueError(f"{entry} has no parameter {k!r} (it has {', '.join(spec)})")
        if spec[k].get("type") == "int":
            if isinstance(v, bool) or not re.fullmatch(r"-?\d+", str(v)):
                raise ValueError(f"parameter {k} of {entry} must be a whole number, not {v!r}")
            v = int(v)
        elif not re.fullmatch(r"[A-Za-z0-9_]{1,40}", str(v)):
            raise ValueError(f"parameter {k} of {entry} must be a plain word, not {v!r}")
        out[k] = v
    return out


def _fmt(params: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in params.items())


# --- the bench: one point ------------------------------------------------------------------------------------------------
def run_bench(entry: str, sources: list[Path], params: dict, build: Path, seed: int = SEED) -> dict:
    """The entry's re-test runs (verif/reuse.yaml ``bench``) on ``sources`` at ``params``: {passed, tests: [{name, passed,
    sim_time_ns}], log}. A run that does not build or runs no test has failed."""
    from cocotb_tools.runner import get_runner
    b = inputs(entry)["bench"]
    tb = IP / entry / "tb"
    srcs = [str(s) for s in sources] + [str(ROOT / x) for x in b.get("extra_sources") or []]
    quoted = {k: f'"{v}"' if isinstance(v, str) else v for k, v in params.items()}
    tests: list[dict] = []
    log = ""
    build.mkdir(parents=True, exist_ok=True)
    try:
        r = get_runner("icarus")
        r.build(sources=srcs, hdl_toplevel=b["toplevel"], parameters=quoted, build_dir=build, timescale=("1ns", "1ps"),
                always=True, build_args=["-g2012"], log_file=build / "build.log")
        for i, run in enumerate(b["runs"]):
            env = {"PYTHONPATH": os.pathsep.join([str(ROOT), str(tb), os.environ.get("PYTHONPATH", "")]),
                   "COCOTB_RANDOM_SEED": str(seed), **{k: str(v) for k, v in (run.get("env") or {}).items()},
                   **{k: str(params[v]) for k, v in (b.get("param_env") or {}).items()}}
            xml = build / f"results_{i}.xml"
            xml.unlink(missing_ok=True)
            res = r.test(test_module=run["module"], hdl_toplevel=b["toplevel"], testcase=run["testcase"], build_dir=build,
                         test_dir=tb, parameters=quoted, extra_env=env, results_xml=str(xml), log_file=build / f"sim_{i}.log",
                         timescale=("1ns", "1ps"))
            ran = [c for c in ET.parse(res).getroot().iter("testcase") if c.find("skipped") is None]
            if not ran:
                log += f"{run['module']}::{run['testcase']} ran no test. "
                tests.append({"name": f"{run['module']}::{run['testcase']}#{i}", "passed": False, "sim_time_ns": NOT_RECORDED})
            for c in ran:
                tests.append({"name": f"{run['module']}::{c.get('name')}#{i}", "passed": c.find("failure") is None and c.find("error") is None,
                              "sim_time_ns": float(c.get("sim_time_ns") or 0)})
    except (Exception, SystemExit) as e:                     # noqa: BLE001 (cocotb's runner exits on a build failure)
        log += f"the bench did not run: {type(e).__name__}: {e}"
        tests.append({"name": "build", "passed": False, "sim_time_ns": NOT_RECORDED})
    bad = [t["name"] for t in tests if not t["passed"]]
    if bad:
        log += f"failed: {', '.join(bad)} (logs in {build})"
    return {"passed": bool(tests) and not bad, "tests": tests, "log": log[:600]}


# --- the record: written from tests really run ---------------------------------------------------------------------------
def _tool(argv: list[str]) -> str:
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return NOT_RECORDED
    return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr).strip() else NOT_RECORDED


def simulator() -> dict:
    try:
        import cocotb
        cv = cocotb.__version__
    except ImportError:
        cv = NOT_RECORDED
    return {"icarus": _tool(["iverilog", "-V"]), "cocotb": cv}


def run_suite(entry: str, tmp: Path) -> dict:
    """The entry's own simulation tests (verif/reuse.yaml ``suite``): {cmd, tests: {node name: passed}}."""
    files = inputs(entry)["suite"]
    xml = tmp / "suite.xml"
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *files]
    subprocess.run([*cmd, f"--junitxml={xml}"], cwd=ROOT, capture_output=True, text=True, timeout=3600,
                   env={**os.environ, "HIL_BUILD": str(tmp / "hil"), "NET_BUILD": str(tmp / "net"), "PYTHONPATH": str(ROOT)})
    tests: dict[str, str] = {}
    if xml.is_file():
        for c in ET.parse(xml).getroot().iter("testcase"):
            bad = c.find("failure") is not None or c.find("error") is not None
            tests[c.get("name")] = "failed" if bad else ("skipped" if c.find("skipped") is not None else "passed")
    return {"cmd": "python -m pytest -q " + " ".join(files), "tests": tests}


def run_faults(entry: str, tmp: Path) -> dict:
    y = yaml.safe_load((IP / entry / "faults.yaml").read_text())
    names = [f["name"] for f in y["faults"]]
    out = tmp / "faults.json"
    pick = ["--blocks", entry] if y["runner"] == "hil/ip_faults.py" else ["--only", ",".join(names)]
    subprocess.run([sys.executable, str(ROOT / y["runner"]), *pick, "--json", str(out)], cwd=ROOT, capture_output=True, text=True,
                   timeout=3600)
    rows = {r["name"]: r["status"] for r in _json(out).get("faults") or [] if r.get("block") == entry}
    return {"planted": len(names), "caught": sum(rows.get(n) == "caught" for n in names),
            "not_caught": [f"{n}: {rows.get(n, 'not run')}" for n in names if rows.get(n) != "caught"] or "none"}


def record(entry: str, work: Path | None = None) -> dict:
    """Run everything and return (and write) verif/reuse_runs.json."""
    cfg = inputs(entry)
    if not cfg:
        raise SystemExit(f"{entry}: no ip_lib/{entry}/{INPUTS}")
    with tempfile.TemporaryDirectory(prefix=f"reuse_{entry}_") as t:
        tmp = Path(work or t)
        srcs = [IP / entry / f for f in rtl_files(entry)]
        files = {f: sha(ROOT / f) for f in covered_files(entry)}
        points = []
        for i, p in enumerate(cfg["points"]):
            full = full_params(entry, p)
            r = run_bench(entry, srcs, full, tmp / f"p{i}")
            points.append({"parameters": full, "passed": r["passed"], "tests": r["tests"]})
            print(f"{entry} {_fmt(full)}: {'pass' if r['passed'] else 'FAIL ' + r['log']}", flush=True)
        again = run_bench(entry, srcs, points[0]["parameters"], tmp / "again")
        repeat = {"parameters": points[0]["parameters"], "seed": SEED, "identical": again["tests"] == points[0]["tests"],
                  "compared": "test names, pass or fail, and simulated end time of each test (not waveforms)"}
        rec = {"schema": SCHEMA, "entry": entry, "version": str(iv._yaml(entry).get("version")), "date": time.strftime("%Y-%m-%d"),
               "files": files, "simulator": simulator(), "suite": run_suite(entry, tmp), "points": points,
               "faults": run_faults(entry, tmp), "repeatability": repeat,
               "seeds": f"COCOTB_RANDOM_SEED={SEED} and the fixed seeds set in the re-test runs ({INPUTS}) and inside the benches"}
    (IP / entry / RUNS).write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def characterisation(entry: str) -> list[dict] | str:
    rows = []
    for f in sorted((IP / entry / "char").glob("*.json")):
        d = _json(f)
        part = str(d.get("part") or f.stem)
        m = re.search(r"-(\d[A-Za-z]*(?:-[a-z])?)$", part)
        tools = sorted({str(r.get("tool")) for r in d.get("points") or d.get("rows") or [] if isinstance(r, dict) and r.get("tool")})
        rows.append({"part": part, "speed_grade": m.group(1) if m else NOT_RECORDED,
                     "tool": str(d.get("tool") or (", ".join(tools) if tools else NOT_RECORDED)), "file": f.relative_to(ROOT).as_posix()})
    return rows or NOT_RECORDED


def _requirements(entry: str, cfg: dict) -> list[dict]:
    if cfg.get("requirements_from"):
        plan = yaml.safe_load((IP / entry / cfg["requirements_from"]).read_text())
        return [{"id": r["id"], "text": " ".join(str(r["requirement"]).split()),
                 "tests": [str(t).split("::")[-1] for t in r.get("tests") or []]} for r in plan["requirements"]]
    return [{"id": r["id"], "text": " ".join(str(r["text"]).split()), "tests": list(r.get("tests") or [])} for r in cfg["requirements"]]


def section(entry: str) -> dict | None:
    """The ``reuse`` section of the entry's verification record, from verif/reuse.yaml, verif/reuse_runs.json and the files now.
    None for an entry without one. No field is blank: a value that is missing says so."""
    cfg, runs = inputs(entry), _json(IP / entry / RUNS)
    if not cfg or not runs:
        return None
    now = {f: sha(ROOT / f) for f in covered_files(entry)}
    changed = sorted(f for f in set(now) | set(runs["files"]) if now.get(f) != runs["files"].get(f))
    tests = runs["suite"]["tests"]
    reqs = []
    for r in _requirements(entry, cfg):
        hit = {n: s for n, s in tests.items() if n.split("[")[0] in r["tests"]}
        shown = bool(hit) and set(hit.values()) == {"passed"} and {n.split("[")[0] for n in hit} == set(r["tests"])
        reqs.append({"id": r["id"], "text": r["text"], "shown_by": r["tests"] if shown else NO_TEST})
    failed = sorted(n for n, s in tests.items() if s != "passed")
    rtl = {f: h for f, h in runs["files"].items() if f.startswith(f"ip_lib/{entry}/rtl/")}
    good = bool(tests) and not failed and all(p["passed"] for p in runs["points"]) and runs["faults"]["not_caught"] == "none"
    return {
        "version": runs["version"], "date": runs["date"], "current": not changed,
        "changed_since": changed or "none", "all_passed": good,
        "source_digest": source_digest(rtl), "rtl": rtl, "files": runs["files"],
        "requirements": reqs,
        "tests_run": {"cmd": runs["suite"]["cmd"], "passed": len(tests) - len(failed), "not_passed": failed or "none"},
        "parameters_tested": [p["parameters"] for p in runs["points"] if p["passed"]],
        "simulator": runs["simulator"], "seeds": runs["seeds"],
        "faults": runs["faults"], "characterisation": characterisation(entry), "repeatability": runs["repeatability"],
        **({"timing_exceptions": _say(cfg["constraints"]["says"])} if cfg.get("constraints") else {}),
        "known_limits": [" ".join(str(x).split()) for x in cfg.get("known_limits") or []] or NOT_RECORDED,
        "retest_on_reuse": [f"{x['module']}::{x['testcase']}" for x in cfg["bench"]["runs"]],
        "out_of_date_when": ("any file under 'files' changes, or the version in ip.yaml changes. A different simulator version is not "
                             "tracked here: the re-test list runs on every reuse."),
    }


# --- the route: declarations -----------------------------------------------------------------------------------------------
def declarations(design: Path) -> list[dict]:
    try:
        d = yaml.safe_load((design / "architecture.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        return []
    blocks = d.get("blocks") if isinstance(d, dict) else None
    return [{"block": str(b.get("name")), "reuse": b["reuse"]} for b in blocks or [] if isinstance(b, dict) and b.get("reuse") is not None]


def library_record(entry: str) -> dict | None:
    """The ``reuse`` section of the committed record, or None."""
    return _json(IP / entry / "verified.json").get("reuse")


def stale_why(entry: str, rec: dict) -> str | None:
    """Why the committed record no longer describes the files, or None."""
    bad = sorted(f for f, h in rec.get("files", {}).items() if sha(ROOT / f) != h)
    bad += sorted(set(covered_files(entry)) - set(rec.get("files", {})))
    if bad:
        return f"the record is stale: {', '.join(bad[:4])} changed since it was made"
    if str(iv._yaml(entry).get("version")) != rec.get("version"):
        return f"the record is stale: it is of version {rec.get('version')}, ip.yaml says {iv._yaml(entry).get('version')}"
    return None


def resolve(decl: dict) -> tuple[dict | None, str]:
    """(the resolved block, "") or (None, why it is refused)."""
    r = decl["reuse"]
    if not isinstance(r, dict) or set(r) - DECL_KEYS or "entry" not in r or "version" not in r:
        return None, "'reuse' must be a mapping with 'entry', 'version' and 'parameters' and no other key"
    entry = str(r["entry"])
    if not _NAME.match(entry) or entry not in recorded_entries():
        return None, f"{entry!r} has no reuse record: the entries that have one are {', '.join(recorded_entries())}. Name one of them or write the block"
    rec = library_record(entry)
    if not rec or not rec.get("all_passed") or not rec.get("current"):
        return None, f"the record of {entry} is missing, not current or has a failing test: it cannot be reused"
    why = stale_why(entry, rec)
    if why:
        return None, f"{entry}: {why}"
    if str(r["version"]) != rec["version"]:
        return None, f"{entry} version {r['version']} is not the library's: the record is of version {rec['version']}"
    try:
        params = full_params(entry, r.get("parameters") if r.get("parameters") is not None else {})
    except (ValueError, AttributeError) as e:
        return None, str(e)
    if params not in rec["parameters_tested"]:
        near = [p for p in rec["parameters_tested"] if all(p.get(k) == params[k] for k in ("IMPL", "MODE") if k in params)]
        return None, (f"{entry} was not tested at {_fmt(params)}, so it is refused. Points run: "
                      + "; ".join(_fmt(p) for p in (near or rec["parameters_tested"])[:12]) + ". Take one of them or write the block")
    return {"block": decl["block"], "entry": entry, "version": rec["version"], "parameters": params, "top": iv._yaml(entry)["top"]}, ""


def check_declarations(design: Path, vendor: str = "vivado", hdl: str = "sv") -> list[str]:
    """The stage-1 gate: every problem with the ``reuse`` keys of architecture.yaml (empty: none, or nothing declared)."""
    decls = declarations(design)
    if not decls:
        return []
    if vendor == "quartus" or hdl != "sv":
        return ["reuse: the library's blocks are SystemVerilog for AMD parts; remove the 'reuse' keys and write the blocks"]
    out = []
    for d in decls:
        _, why = resolve(d)
        if why:
            out.append(f"reuse, block {d['block']}: {why}")
    return out


# --- the route: copying in ---------------------------------------------------------------------------------------------------
def load_record(design: Path) -> dict:
    return _json(design / RECORD)


def _build_cfg(design: Path) -> dict:
    try:
        d = yaml.safe_load((design / "build.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return d if isinstance(d, dict) else {}


def build_files(design: Path, root: Path = ROOT) -> list[Path]:
    out: list[Path] = []
    for g in _build_cfg(design).get("sources") or []:
        out += [p.resolve() for p in sorted(root.glob(str(g))) if p.resolve() not in out]
    return out


def apply(design: Path, root: Path = ROOT) -> dict:
    """After the architecture is approved: remove the copies of an earlier approval, copy each declared block's RTL to ``rtl/``,
    take the copies into build.yaml if its sources miss them, and write build/reuse/reuse.json. Raises ValueError when a
    declaration is refused now (the gate passed it, so the library changed in between)."""
    design = Path(design)
    for rel in (load_record(design).get("files") or {}):
        (design / rel).unlink(missing_ok=True)
    (design / RECORD).unlink(missing_ok=True)
    blocks = []
    for d in declarations(design):
        b, why = resolve(d)
        if b is None:
            raise ValueError(f"reuse, block {d['block']}: {why}")
        blocks.append(b)
    if not blocks:
        return {}
    files: dict[str, dict] = {}
    (design / "rtl").mkdir(exist_ok=True)
    for b in blocks:
        for src in rtl_files(b["entry"]):
            rel = f"rtl/{Path(src).name}"
            dst = design / rel
            if rel in files and files[rel]["entry"] != b["entry"]:
                raise ValueError(f"reuse: {b['entry']} and {files[rel]['entry']} both have a file {Path(src).name}")
            dst.unlink(missing_ok=True)                      # never write through a link the design may hold
            shutil.copyfile(IP / b["entry"] / src, dst)
            files[rel] = {"entry": b["entry"], "sha256": sha(dst)}
    added = []
    cfg = _build_cfg(design)
    if cfg.get("sources") is not None:
        have = set(build_files(design, root))
        added = [(design / rel).resolve().relative_to(root.resolve()).as_posix() for rel in files if (design / rel).resolve() not in have]
        if added:
            cfg["sources"] = added + list(cfg["sources"])
            (design / "build.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    rec = {"schema": SCHEMA, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "blocks": blocks, "files": files,
           "records": {b["entry"]: sha(IP / b["entry"] / "verified.json") for b in blocks}, "build_yaml_added": added}
    (design / RECORD).parent.mkdir(parents=True, exist_ok=True)
    (design / RECORD).write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def library_paths(rec: dict) -> list[Path]:
    """What of the library a check of this design's copies reads: each reused entry's folder and the extra sources of its bench (brief 465)."""
    out: list[Path] = []
    for e in dict.fromkeys(b["entry"] for b in rec.get("blocks") or []):
        out += [IP / e, *(ROOT / x for x in (inputs(e).get("bench") or {}).get("extra_sources") or [])]
    return [p for p in dict.fromkeys(out) if p.exists() and not any(q in p.parents for q in out)]


def genuine_copies(design: Path) -> set[str]:
    """The design's files that are listed as copied library blocks AND are byte for byte a file of that library entry now. Only these
    are treated as library code by the standards check: an edited copy, or a hand-written list naming the design's own file, is not."""
    out: set[str] = set()
    for rel, f in (load_record(Path(design)).get("files") or {}).items():
        entry = str(f.get("entry"))
        if not _NAME.match(entry) or not (IP / entry / "verified.json").is_file() or library_record(entry) is None:
            continue
        p = Path(design) / rel
        if not p.is_symlink() and sha(p) in {sha(IP / entry / r) for r in rtl_files(entry)} and p.is_file():
            out.add(str(p.resolve()))
    return out


def lint_waivers(design: Path) -> str:
    """A Verilator configuration file that leaves the warnings of the genuine copies out of the design's lint: they are frozen, so no
    role could act on one, and a build that takes these files from ip_lib is not stopped by them. "" when there are no copies.
    Warnings at the design's own instantiation of a block are reported in the design's file and stay."""
    copies = sorted(genuine_copies(design))
    # a lint_off with no rule covers the lint warnings only; SELRANGE (fir, IMPL=serial) is not one of them and is named
    return "`verilator_config\n" + "".join(f'lint_off -file "{p}"\nlint_off -rule SELRANGE -file "{p}"\n' for p in copies) if copies else ""


# --- the route: the stage-2 gate ------------------------------------------------------------------------------------------------
def _scopes(vvp: str) -> list[tuple[str, str, dict]]:
    """(instance, module, parameters) of every module instance in a compiled .vvp."""
    out: list[tuple[str, str, dict]] = []
    for line in vvp.splitlines():
        m = re.match(r'S_\w+ \.scope module, "([^"]*)" "([^"]*)"', line)
        if m:
            out.append((m.group(1), m.group(2), {}))
            continue
        if line.startswith("S_"):
            out.append(("", "", {}))                          # a generate block or task: its localparams are not a module's
            continue
        m = re.match(r'P_\w+ \.param/(\w+) "([^"]*)" [^,]*, (.*);$', line)
        if m and out:
            kind, name, val = m.groups()
            if kind == "str":
                out[-1][2][name] = val.strip().strip('"')
            else:
                c = re.search(r"C4<([01xz]+)>", val)
                if c and set(c.group(1)) <= {"0", "1"}:
                    n = int(c.group(1), 2)
                    if val.startswith("+") and len(c.group(1)) > 1 and c.group(1)[0] == "1":
                        n -= 1 << len(c.group(1))
                    out[-1][2][name] = n
                    if len(c.group(1)) % 8 == 0 and len(c.group(1)) >= 8:      # a string parameter is kept as a vector of bytes
                        s = n.to_bytes(len(c.group(1)) // 8, "big", signed=n < 0).lstrip(b"\0")
                        out[-1][2].setdefault("str:" + name, s.decode("ascii", "replace"))
    return [s for s in out if s[1]]


def instances(design: Path, root: Path = ROOT) -> tuple[list[tuple[str, str, dict]] | None, str]:
    """The module instances of the elaborated design (Icarus, missing primitives ignored), or (None, why)."""
    cfg = _build_cfg(design)
    srcs = [str(p) for p in build_files(design, root) if p.suffix in (".sv", ".v")]
    with tempfile.TemporaryDirectory(prefix="reuse_el_") as t:
        out = Path(t) / "d.vvp"
        r = subprocess.run(["iverilog", "-g2012", "-i", "-o", str(out), "-s", str(cfg.get("top")), *srcs], capture_output=True, text=True,
                           timeout=300, cwd=root)
        if r.returncode != 0 or not out.is_file():
            return None, (r.stderr or r.stdout)[:400]
        return _scopes(out.read_text(errors="replace")), ""


def _params_of(entry: str, seen: dict) -> dict:
    spec = iv._yaml(entry).get("parameters") or {}
    out = {}
    for k, v in spec.items():
        if v.get("type") == "int":
            out[k] = seen.get(k)
        else:
            out[k] = seen.get("str:" + k, seen.get(k))
    return out


def gate(design: Path, runner=None, root: Path = ROOT, python: str | None = None, copies_only: bool = False) -> dict:
    """Before the whole design is simulated: the copies still match; the declarations are those approved; the build takes the
    copies in; each block is instantiated, at tested parameters; the re-test list passes at every parameter set used.

    ``{ok, fatal, problems: [{check, block, why}], retests: [...], not_run: [...]}``. ``fatal``: no role can repair it (the
    block is frozen), so the run stops. ``copies_only``: just those checks (brief 465: for a design that does not lint, because a changed copy is itself
    a reason why no tool runs, and nobody could mend it)."""
    design = Path(design)
    rec = load_record(design)
    problems: list[dict] = []
    fatal: list[dict] = []

    def bad(check: str, block: str, why: str, stop: bool = False) -> None:
        (fatal if stop else problems).append({"check": check, "block": block, "why": why})

    declared = [resolve(d)[0] or {"block": d["block"], "refused": resolve(d)[1]} for d in declarations(design)]
    if not rec:
        if declared:
            bad("reuse-record", declared[0]["block"], "architecture.yaml names a reused block but nothing was copied in", True)
        return {"ok": not fatal, "fatal": bool(fatal), "problems": fatal, "retests": [], "not_run": []}
    for entry in dict.fromkeys(b["entry"] for b in rec["blocks"]):
        lib = library_record(entry)
        why = stale_why(entry, lib) if lib else "the library has no record for it any more"
        if why or rec["records"].get(entry) != sha(IP / entry / "verified.json"):
            bad("reuse-record-stale", entry, why or "the record changed after the block was copied in", True)
    stale = bool(fatal)
    for rel, f in rec["files"].items():
        if sha(design / rel) != f["sha256"] or (design / rel).is_symlink():
            bad("reuse-digest", f["entry"], f"{rel} is not the file that was copied in (edited, replaced or removed)", True)
    if not stale and declared != rec["blocks"]:        # (a stale record refuses every declaration: said once, above)
        bad("reuse-declaration", "architecture.yaml", "the reuse keys differ from those approved: " + json.dumps(declared)[:300], True)
    if fatal:
        return {"ok": False, "fatal": True, "problems": fatal, "retests": [], "not_run": [b["entry"] for b in rec["blocks"]]}
    if copies_only:
        return {"ok": True, "fatal": False, "problems": [], "retests": [], "not_run": [b["entry"] for b in rec["blocks"]]}
    have = set(build_files(design, root))
    for rel, f in rec["files"].items():
        if (design / rel).resolve() not in have:
            bad("reuse-build", f["entry"], f"build.yaml sources do not take in {rel}, the reused block's file")
    seen, why = instances(design, root) if not problems else (None, "")
    if not problems and seen is None:
        bad("reuse-elaborate", "the design", "the design does not elaborate, so the parameters used cannot be read: " + why)
    used: dict[str, list[dict]] = {}
    for b in rec["blocks"]:
        used.setdefault(b["entry"], [])
    for entry in list(used) if seen is not None else []:
        top = iv._yaml(entry)["top"]
        allowed = [b["parameters"] for b in rec["blocks"] if b["entry"] == entry]
        here = [_params_of(entry, p) for _, mod, p in seen if mod == top]
        if not here:
            bad("reuse-not-instantiated", entry, f"the design declares reuse of {entry} but no instance of module {top} is in it: instantiate the "
                f"copied block (rtl/{Path(rtl_files(entry)[0]).name})")
        for p in here:
            if p not in allowed:
                bad("reuse-parameters", entry, f"an instance of {top} has {_fmt(p)}; the approved declaration(s): " + "; ".join(_fmt(a) for a in allowed))
            elif p not in used[entry]:
                used[entry].append(p)
    retests: list[dict] = []
    if not problems:
        cache = _json(design / RETESTS)
        for entry, points in used.items():
            for p in points:
                srcs = [design / rel for rel, f in rec["files"].items() if f["entry"] == entry]
                key = hashlib.sha256(json.dumps([entry, p, rec["files"], rec["records"][entry]], sort_keys=True).encode()).hexdigest()
                res = cache.get(key) or _retest(entry, srcs, p, design / "build" / "reuse" / "sim" / key[:12], runner, root, python)
                cache[key] = res
                retests.append({"entry": entry, "parameters": p, "passed": res["passed"], "runs": [t["name"] for t in res["tests"]],
                                "log": res["log"]})
                if not res["passed"]:
                    bad("reuse-retest", entry, f"{entry} at {_fmt(p)} fails its re-test on this design's copy: {res['log']}", True)
        (design / RETESTS).parent.mkdir(parents=True, exist_ok=True)
        (design / RETESTS).write_text(json.dumps(cache, indent=1) + "\n")
    not_run = [f"{e}: no re-test (the checks before it failed)" for e in used] if problems else []
    return {"ok": not (problems or fatal), "fatal": bool(fatal), "problems": fatal + problems, "retests": retests, "not_run": not_run}


# --- the timing exceptions a block needs (brief 465) ---------------------------------------------------------------------------------
def exception_rows(text: str) -> list[dict[str, str]]:
    """The rows of a Vivado ``report_exceptions``: {From, Through, To, Setup, Hold}. A long cell is wrapped anywhere, also inside a word, so its
    pieces are joined with nothing between them."""
    lines = text.splitlines()
    at = next((i for i, x in enumerate(lines[:-1]) if x.startswith("Position") and re.fullmatch(r"-[- ]*", lines[i + 1].strip() or "x")), None)
    if at is None:
        return []
    cols = [m.span() for m in re.finditer(r"-+", lines[at + 1])]
    names = [lines[at][a:b].strip() for a, b in cols]
    rows: list[dict[str, str]] = []
    for x in lines[at + 2:]:
        if not x.strip():
            break
        cells = {n: x[a:b].ljust(b - a) for n, (a, b) in zip(names, cols)}      # full width: a cell can break at a space
        if cells["Position"].strip():
            rows.append(cells)
        elif rows:
            rows[-1] = {n: rows[-1][n] + cells[n] for n in names}
    rows = [{n: c.strip() for n, c in r.items()} for r in rows]
    return rows


_STAGE_REG = re.compile(r"([^\s{}]*?)gen_stage\[(\d+)\]\.\w+\.st_reg")


def _ce_sync_missing(rows: list[dict[str, str]], used: list[dict]) -> str:
    """ce_sync: a false path to the first stage of every instance and, for M > 1, a multicycle path of M (hold M - 1) between its stages."""
    first, setup, hold = set(), set(), set()
    for r in rows:
        to = {(p, int(i)) for p, i in _STAGE_REG.findall(r["To"])}
        if r["Setup"] == "false" and r["Hold"] == "false":
            first |= {p for p, i in to if i == 0}
        for cell, seen in ((r["Setup"], setup), (r["Hold"], hold)):
            n = re.match(r"cycles=(\d+)", cell)
            if n and _STAGE_REG.search(r["From"]):
                seen |= {(p, int(n.group(1))) for p, i in to if i > 0}
    out = []
    if len(first) < len(used):
        out.append(f"a false path to the D pins of the first stage: {len(first)} of {len(used)} instances have it")
    for m in sorted({p["M"] for p in used if p["M"] > 1}):
        want = sum(p["M"] == m for p in used)
        got = len({p for p, n in setup if n == m} & {p for p, n in hold if n == m - 1})
        if got < want:
            out.append(f"a multicycle path between the stages (setup {m}, hold {m - 1}): {got} of {want} instances with M={m} have it")
    return "; ".join(out)


#: verif/reuse.yaml ``constraints.check`` -> what looks for the exceptions in the build's own report
EXCEPTION_CHECKS = {"ce_sync": _ce_sync_missing}


#: Vivado's words for a false path whose every path another false path takes ("FP": its position in the report)
COVERED = re.compile(r"Totally overridden path by FP \d+(?:\s+-\s+FP \d+)*")


def constraints_gate(design: Path, build: Path, stage: str = "synth", root: Path = ROOT) -> list[dict]:
    """After synthesis: the timing exceptions that a reused block needs are in the build, read from the build's own exception report. A design without
    them passes simulation and most build gates, and its settling time is one clock instead of the M the block is there to give."""
    entries = [e for e in dict.fromkeys(b["entry"] for b in load_record(design).get("blocks") or []) if inputs(e).get("constraints")]
    if not entries:
        return []
    report = Path(build) / f"exceptions_{stage}.rpt"
    if not report.is_file():
        return [{"check": "reuse-exceptions", "block": e, "why": f"the build wrote no {report.name}, so the timing exceptions {e} needs cannot be seen"} for e in entries]
    rows = exception_rows(report.read_text(errors="replace"))
    ignored = Path(build) / f"exceptions_ignored_{stage}.rpt"         # a false path that another false path covers whole is listed only there: the path is false all the same
    rows += [r for r in exception_rows(ignored.read_text(errors="replace")) if r["Setup"] == r["Hold"] == "false" and COVERED.fullmatch(r["Status"])] if ignored.is_file() else []
    seen, why = instances(design, root)
    out = []
    for e in entries:
        c = inputs(e)["constraints"]
        used = [_params_of(e, p) for _, mod, p in seen or [] if mod == iv._yaml(e)["top"]]
        missing = f"the design does not elaborate, so its instances cannot be counted: {why}" if seen is None else EXCEPTION_CHECKS[c["check"]](rows, used)
        if missing:
            out.append({"check": "reuse-exceptions", "block": e, "why": f"{report.name} lacks what {e} needs: {missing}. {_say(c['says'])}"})
    return out


def _say(text: str) -> str:
    return " ".join(str(text).split())


def constraint_notes(entries: list[str]) -> list[str]:
    """What the Designer is told about the timing exceptions of the reused blocks, one line an entry that needs any."""
    return [f"{e}: {_say(inputs(e)['constraints']['says'])}" for e in dict.fromkeys(entries) if inputs(e).get("constraints")]


def _retest(entry: str, srcs: list[Path], params: dict, build: Path, runner, root: Path, python: str | None) -> dict:
    """One re-test, through the session's runner when there is one (so it is capped and sandboxed like any simulation)."""
    if runner is None:
        return run_bench(entry, srcs, params, build)
    build.mkdir(parents=True, exist_ok=True)
    out = build / "retest.json"
    out.unlink(missing_ok=True)
    argv = [python or sys.executable, "-m", "flow.reuse", "bench", entry, "--params", json.dumps(params), "--build", str(build),
            "--out", str(out), *[str(s) for s in srcs]]
    r = runner.run("simulate", argv, root, {"PYTHONPATH": str(root)}, timeout=BENCH_TIMEOUT_S)
    return _json(out) or {"passed": False, "tests": [], "log": f"the re-test gave no result (exit {r.returncode})"}


# --- the report ------------------------------------------------------------------------------------------------------------------
NOT_RERUN = ("the entry's full test suite, its planted faults and its formal proofs (run when the record was made), its repeatability check, "
             "and any timing, resource or constraint check of the block")


def summary(design: Path, result: dict | None = None) -> dict:
    """What the final report says about reuse: each block, its record, what was run again and what was not."""
    rec = load_record(design)
    if not rec:
        return {"blocks": "none reused"}
    ran = (result or _json(Path(design) / "build" / "reuse" / "gate.json")).get("retests") or []
    blocks = []
    for b in rec["blocks"]:
        lib = library_record(b["entry"]) or {}
        again = [x for x in ran if x["entry"] == b["entry"] and x["parameters"] == b["parameters"]]
        changed = [rel for rel, f in rec["files"].items() if f["entry"] == b["entry"] and sha(Path(design) / rel) != f["sha256"]]
        blocks.append({"copy": "CHANGED since it was copied in: " + ", ".join(changed) if changed else "unchanged", "block": b["block"], "entry": b["entry"], "version": b["version"], "parameters": b["parameters"],
                       "record": f"ip_lib/{b['entry']}/VERIFIED.md", "source_digest": lib.get("source_digest", NOT_RECORDED),
                       "run_again": (f"{', '.join(again[-1]['runs'])}: {'passed' if again[-1]['passed'] else 'FAILED'}" if again else "nothing"),
                       "not_run_again": NOT_RERUN, "known_limits": lib.get("known_limits", NOT_RECORDED)})
    return {"blocks": blocks}


def summary_text(s: dict) -> str:
    if not isinstance(s.get("blocks"), list):
        return "No library block was reused.\n"
    lines = []
    for b in s["blocks"]:
        lim = b["known_limits"]
        lines.append(f"- {b['block']}: library entry {b['entry']} {b['version']} at {_fmt(b['parameters'])}, copied in and frozen (copy {b['copy']}). Record: "
                     f"{b['record']} (sources {b['source_digest'][:12]}). Run again here: {b['run_again']}. Not run again: {b['not_run_again']}."
                     + (f" Known limits: {'; '.join(lim)}" if isinstance(lim, list) else ""))
    lines.append("The design standards rules are not applied to the copied files (they are library code); any finding in them is listed in "
                 "the standards result under 'library_copies_not_judged'.")
    return "\n".join(lines) + "\n"


def catalogue() -> str:
    """The reusable entries and the parameter points run, as data for the stage-1 note."""
    lines = []
    for entry in recorded_entries():
        rec, y = library_record(entry), iv._yaml(entry)
        if not rec or not rec.get("all_passed") or stale_why(entry, rec):
            continue
        defaults = full_params(entry, {})
        pts = "; ".join(_fmt({k: v for k, v in p.items() if v != defaults[k]}) or "defaults" for p in rec["parameters_tested"])
        lines.append(f"- entry {entry}, version {rec['version']}, module {y['top']}. {' '.join(str(y.get('summary', '')).split())[:200]}\n"
                     f"  defaults: {_fmt(defaults)}\n  parameter points that may be declared (only what differs from the defaults): {pts}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m flow.reuse", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("record", help="run an entry's tests and write verif/reuse_runs.json").add_argument("entry", nargs="+")
    b = sub.add_parser("bench", help="the re-test of one entry on the given sources")
    b.add_argument("entry"), b.add_argument("sources", nargs="+")
    b.add_argument("--params", required=True), b.add_argument("--build", required=True, type=Path), b.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "record":
        ok = True
        for e in a.entry:
            r = record(e)
            f = r["faults"]
            bad = [n for n, s in r["suite"]["tests"].items() if s != "passed"]
            ok &= not bad and f["not_caught"] == "none" and all(p["passed"] for p in r["points"])
            print(f"{e}: {len(r['points'])} points, {len(r['suite']['tests'])} suite tests ({len(bad)} not passed), "
                  f"faults {f['caught']}/{f['planted']}, repeatable {r['repeatability']['identical']}")
        return 0 if ok else 1
    res = run_bench(a.entry, [Path(s) for s in a.sources], full_params(a.entry, json.loads(a.params)), a.build.resolve())
    a.out.write_text(json.dumps(res, indent=1) + "\n")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
