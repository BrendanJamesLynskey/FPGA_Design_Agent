#!/usr/bin/env python3
"""Brief 343 step 2: run the customer gate on a design copy, as the agent runs it at the stage-9 pause.

``prepare``  copies a kept run's design (no build/) to a scratch folder and takes only the small build records the gate reads (the customer ledger, the base gates.json
             the analysis proofs read) from the run folder; nothing is written to the run folder.
``evaluate`` runs the design's own simulation (3 seeds, Icarus via flow/cocotb_run.py, as the agent's simulate tool does), then ``agent.graph.run.trace_record`` at stage 9 and
             ``flow.customer_ledger.gate_for_design`` at stage 9. Returns the gate record and the trace summary.
Usage: gate_lab.py prepare <run folder> <scratch dir> | evaluate <scratch dir> [--no-sim]
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENV_PY = os.environ.get("FDA_PY", sys.executable)


def prepare(run: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(run, dest, ignore=shutil.ignore_patterns("build", "__pycache__", ".git", "*.pyc"))
    (dest / "build" / "trace").mkdir(parents=True)
    shutil.copy(run / "build" / "trace" / "customer_ledger.json", dest / "build" / "trace" / "customer_ledger.json")
    if (run / "build" / "trace" / "baseline.json").is_file():          # the stage-9 trace compares with its baseline, as in the run
        shutil.copy(run / "build" / "trace" / "baseline.json", dest / "build" / "trace" / "baseline.json")
    (dest / "build" / "base").mkdir(parents=True)
    shutil.copy(run / "build" / "base" / "gates.json", dest / "build" / "base" / "gates.json")
    # the run's yaml files name its own files by a path relative to the agent's checkout (runs/<run>/<design>/...): point them at the copy, which lives at <scratch>/runs/<name> (the agent runs with its checkout as the working directory)
    for f in (dest / "verif" / "testplan.yaml", dest / "build.yaml"):
        if f.is_file():
            f.write_text(re.sub(r"runs/[0-9]{8}-[0-9]{6}-[0-9a-f]+/" + re.escape(run.name), f"runs/{dest.name}", f.read_text()))


def simulate(design: Path) -> int:
    sim = design / "build" / "verif" / "sim"
    shutil.rmtree(sim, ignore_errors=True)
    env = {**os.environ, "PYTHONPATH": str(ROOT), "FDA_SIM_RESULTS_DIR": str(sim)}
    tf = next((design / "tests").glob("test_*_rtl.py"))
    r = subprocess.run([VENV_PY, "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider", str(tf)], cwd=design, env=env, capture_output=True, text=True)
    (design / "build" / "verif").mkdir(parents=True, exist_ok=True)
    (design / "build" / "verif" / "sim_pytest.log").write_text(r.stdout[-4000:])
    return r.returncode


def evaluate(design: Path, sim: bool = True) -> dict:
    sys.path.insert(0, str(ROOT))
    design = design.resolve()
    os.chdir(design.parent.parent)                   # <scratch>, so that runs/<name>/... resolves as in the agent's checkout
    rc = simulate(design) if sim else None
    from agent.graph.run import trace_record
    from flow import customer_ledger as cl
    tr = trace_record(design, ROOT, stage=9)
    g = cl.gate_for_design(design, 9)
    return {"sim_rc": rc, "trace": tr, "gate_ok": g["ok"], "applies": g["applies"], "problems": g["problems"], "hardware": g["hardware"]}


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        print(json.dumps(evaluate(Path(sys.argv[2]), "--no-sim" not in sys.argv), indent=1))
