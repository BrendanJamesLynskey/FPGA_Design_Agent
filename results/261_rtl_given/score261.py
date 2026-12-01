#!/usr/bin/env python3
"""Brief 261 scorer (no model): ``score261.py <design record dir> <design> <held dir> [--clean]`` -> JSON on stdout.

Rule (PREREG.md, measure 2 and 3):
- the run's own final bench (its tests/, model.py, verif/, spec.yaml, unchanged) is run on the clean RTL and on each single-bug variant of the held folder (simulation only);
- a bug is *found* when the bench passes on the clean RTL, fails on the bug's variant, and at least one finding of the run with verdict ``rtl_bug`` names a failing test that fails on the variant;
- "bench catches it, not reported": the bench fails on the variant but no rtl_bug finding names such a test;
- amendment 3 (refined): the same, but with "fails on the variant" read as "fails on the variant and passes on the clean RTL, test by test", so one broken test of the run's own bench cannot hide the rest;
- also reported (the strictest reading): a finding credits a bug only when its failing test fails on that bug's variant with the same assertion message (first 60 characters) as the finding's evidence ("attributed_same_message");
- on a clean run (--clean): the count of findings with verdict rtl_bug is the false-finding count.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from agent.graph import services as S  # noqa: E402

BUGS = {"uart_rx": ["U1", "U2", "U3", "U4"], "sync_fifo": ["F1", "F2", "F3", "F4"], "irq_regs": ["R1", "R2", "R3", "R4"]}
EXT = {"uart_rx": "sv", "sync_fifo": "sv", "irq_regs": "vhd"}


def run_bench(record: Path, rtl_file: Path, tag: str) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix=f"score261_{tag}_", dir=os.environ.get("TMPDIR", "/tmp")))
    d = tmp / record.name
    shutil.copytree(record, d, ignore=shutil.ignore_patterns("build", "__pycache__", "rtl", "sim_build"))
    (d / "rtl").mkdir()
    shutil.copy(rtl_file, d / "rtl" / rtl_file.name)
    env = {**os.environ, "SIM": "icarus", "FDA_SIM_RESULTS_DIR": str(d / "build" / "verif" / "sim"), "PYTHONPATH": str(REPO)}
    wrappers = sorted((d / "tests").glob("test_*_rtl.py"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(REPO), *map(str, wrappers)], cwd=REPO, env=env,
                       capture_output=True, text=True, timeout=1800)
    ft = S.failing_tests(d)
    failing = [f["test"] for f in ft]
    out = {"returncode": r.returncode, "failing": failing, "messages": {f["test"]: f["message"] for f in ft}, "built": bool(list((d / "build" / "verif" / "sim").rglob("results.xml"))) if (d / "build").exists() else False}
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def main() -> int:
    record, design, held = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve()
    clean_run = "--clean" in sys.argv
    findings = S.load_findings(record)
    rtl_bug = [f for f in findings if f.get("verdict") == "rtl_bug"]
    res: dict = {"design": design, "record": str(record), "findings": {v: sum(1 for f in findings if f.get("verdict") == v) for v in ("rtl_bug", "test_fault", "spec_gap", "untriaged")},
                 "given_files_edited": S.edits(record) if (record / "build" / "services" / "given_lock.json").is_file() else None}
    clean = held / design / f"{design}.{EXT[design]}"
    res["bench_on_clean"] = run_bench(record, clean, "clean")
    if clean_run:
        res["false_findings_rtl_bug"] = len(rtl_bug)
        return print(json.dumps(res, indent=1)) or 0
    res["bugs"] = {}
    clean_fail = set(res["bench_on_clean"]["failing"])
    for b in BUGS[design]:
        v = held / design / "variants" / f"{design}_{b}.{EXT[design]}"
        r = run_bench(record, v, b)
        killed = r["returncode"] != 0 and bool(r["failing"]) and res["bench_on_clean"]["returncode"] == 0                 # as pre-registered (PREREG measure 2)
        named = sorted({f["failing_test"] for f in rtl_bug if f.get("failing_test") in r["failing"]})
        new = [x for x in r["failing"] if x not in clean_fail]                                                          # amendment 3: tests that pass on the clean RTL and fail on this variant
        named_new = sorted({f["failing_test"] for f in rtl_bug if f.get("failing_test") in new})
        norm = lambda m: " ".join(str(m).split())[:60]                                                                 # noqa: E731
        attributed = sorted({f["failing_test"] for f in rtl_bug if f.get("failing_test") in new and norm(f.get("evidence", "")) == norm(r["messages"].get(f["failing_test"], "\0"))})
        res["bugs"][b] = {"attributed_same_message": attributed, "bench_fails_on_variant": killed, "variant_failing_tests": r["failing"], "rtl_bug_findings_naming_them": named,
                          "found": killed and bool(named), "bench_catches_not_reported": killed and not named,
                          "refined_killed": bool(new), "refined_tests": new, "refined_named_by_rtl_bug_findings": named_new,
                          "refined_found": bool(new) and bool(named_new), "refined_catches_not_reported": bool(new) and not named_new}
    res["found"] = sum(1 for x in res["bugs"].values() if x["found"])
    res["attributed_found"] = sum(1 for x in res["bugs"].values() if x["attributed_same_message"])
    res["refined_found"] = sum(1 for x in res["bugs"].values() if x["refined_found"])
    res["refined_catches_not_reported"] = sum(1 for x in res["bugs"].values() if x["refined_catches_not_reported"])
    res["of"] = len(BUGS[design])
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
