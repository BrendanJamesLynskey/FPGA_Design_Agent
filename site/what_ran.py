"""Brief 454: "Which checks ran in the measured runs", site/stand/what_ran.yaml checked against the run records and turned into
site/data/what_ran.json, and its HTML (the same on /how and /results)."""
from __future__ import annotations

import html
import json
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
e = html.escape
ROUNDS = ("333_rate_baseline", "361_rate_round2")
PENDING = "formal did not pass (pending)"


def check_records() -> None:
    """Every statement of the measured-rounds column, against both rounds' records."""
    j = lambda p: json.loads(p.read_text())                                        # noqa: E731
    pending = []
    for name in ROUNDS:
        rd = ROOT / "results" / name
        assert "--verif-level V2" in (rd / "run_one.sh").read_text(), f"{name}: the runs were not set to V2"
        replaced = planned = 0
        for run in sorted((rd / "records").iterdir()):
            if PENDING in (run / "run_record.json").read_text():
                pending.append(f"{name}/{run.name}")
            plan = run / "design/verif/testplan.yaml"
            if plan.is_file():
                p = yaml.safe_load(plan.read_text())
                planned += 1
                replaced += bool(p.get("replan"))
                assert not any(r.get("formal") for r in p.get("requirements") or []), f"{run}: a formal job is planned"
            gates = run / "verif__verif_gates.json"
            if gates.is_file():
                v3 = j(gates)["stages"]["V3"]["checks"]
                assert {v3["mutation_score_pct"]["value"], v3["line_pct"]["value"]} == {"not measured"}, f"{run}: V3 was measured"
        assert planned and replaced == planned, f"{name}: a run with a test plan did not replace its proof"
    assert len(pending) == 1, f"the note under the table speaks of one run: {pending}"
    jobs = j(ROOT / "results/b63d/formal.json")["jobs"]
    assert jobs and all(x["status"] == "PASS" for x in (jobs.values() if isinstance(jobs, dict) else jobs)), "a library formal job does not pass"
    assert j(ROOT / "results/course/c14_int8_dot_requant/run_5.json")["gates"]["V3"].startswith("pass"), "no development run at V3"


def build() -> dict:
    y = yaml.safe_load((HERE / "stand" / "what_ran.yaml").read_text())
    check_records()
    y["records"] = [expertise.link(r) for r in y["records"]]
    return y


def section(W: dict, level: str = "h2") -> str:
    C = W["cols"]
    head = "".join(f"<th>{e(C[k])}</th>" for k in ("check", "measured", "elsewhere"))
    body = "".join(f'<tr><th scope="row">{e(r["check"])}</th><td>{e(r["measured"])}</td><td>{e(r["elsewhere"])}</td></tr>' for r in W["rows"])
    files = " ".join(f'<a class="evsrc" href="{e(x["url"])}" title="{e(x["path"])}">{e(x["path"].split("/")[-1])}</a>' for x in W["records"])
    return (f'<{level} id="what-ran">{e(W["heading"])}</{level}><p>{e(W["intro"])}</p>'
            f'<div class="tablewrap fit" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
            f'<p class="small muted">{e(W["note"])}</p><p class="small muted">{e(W["pending"])} Records: {files}</p>')
