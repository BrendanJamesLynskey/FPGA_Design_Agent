"""The figures in short (brief 436), first on the Results page: site/stand/short.yaml filled from the run records.

    site/data/short.json    what the page reads (written by site/export.py)

Time is the run's own clock from start to stop (agent/graph/llm.py, `wall_s_agent`): it holds the vendor tools, the simulations and the questions. Dollars are
Claude Code's own estimate, summed over the agents' calls; the model that plays the customer is not in it."""
from __future__ import annotations

import html
import json
import math
import re
import statistics
from pathlib import Path

import yaml

import expertise
import stand

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
e = html.escape
RUNS = ("results/333_rate_baseline/records", "results/361_rate_round2/records")        # the two rounds of the fixed set, one record for each run
MODEL = "Claude Sonnet 5.5"     # claude-sonnet-5-5 in both rounds: results/361_rate_round2/PREREG.md


def ci_checks(workflow: Path) -> int:
    """The jobs that a proposed change starts, with each matrix job counted once for each of its values."""
    y = yaml.safe_load(workflow.read_text())
    assert "pull_request" in (y.get(True) or y.get("on")), "the checks no longer run on a proposed change"
    n = 0
    for job in y["jobs"].values():
        matrix = (job.get("strategy") or {}).get("matrix") or {}
        assert not {"include", "exclude"} & set(matrix) and "if" not in job, "this job is not counted by the size of its lists"
        n += math.prod(len(v) for v in matrix.values())
    return n


def built(X: dict) -> dict:
    """How much was built (brief 423), each figure from a committed file."""
    v = {k: expertise.evaluate(x["expr"], {"source": x["source"]}) for k, x in X["values"].items()}
    merged = json.loads((HERE / "home/merged_changes.json").read_text())
    v["runs"] = sum(1 for r in RUNS for _ in (ROOT / r).glob("*/run_record.json"))
    v["merged"], v["asof"] = len(merged["merged"]), stand.long_date(merged["as_of"])
    v["checks"] = ci_checks(ROOT / ".github/workflows/ci.yml")
    assert v["c_gate"] > v["c_tool"], "the example says that the check flagged more than the tool's own report"
    return {**X, "values": v, "catch": X["catch"].format(**v),
            "figures": [{"n": v[f["n"]], "text": f["text"].format(**v), "href": f["href"]} for f in X["figures"]]}


def _strings(x):
    if isinstance(x, dict):
        return [s for k, v in x.items() if k not in ("values", "href", "catch_href") for s in _strings(v)]
    return [s for v in x for s in _strings(v)] if isinstance(x, list) else [str(x)]


def build() -> dict:
    y = yaml.safe_load((HERE / "stand" / "short.yaml").read_text())
    for t in _strings(y):
        assert not re.search(r"\d", re.sub(r"\{\w+\}", "", t)), f"a figure typed in the prose: {t}"
    v, totals = {}, []
    for n, folder in enumerate(RUNS, 1):
        recs = [json.loads(p.read_text()) for p in sorted((ROOT / folder).glob("*/run_record.json"))]
        totals.append(len(recs))
        v[f"h{n}"] = f'{statistics.median(r["wall_s_agent"] for r in recs) / 3600:.1f}'
        v[f"usd{n}"] = f'{statistics.median(r["plan_cost_estimate_usd"] for r in recs):.2f}'
    kept = {(r["round"], r["task"]): not r["failed"] for r in json.loads(stand.KEPT.read_text())["rows"]}
    dev = stand.dev_runs()
    for n, rows in dev.items():
        right = {t for t, _, ok, tests in rows if tests and ok == tests}
        v[f"hid{n}"], v[f"cor{n}"] = len(right), sum(kept.get((n, t), t in right) for t, *_ in rows)
        assert v[f"cor{n}"] < v[f"hid{n}"]
    s = stand.build()["check"]["values"]
    assert totals[0] == totals[1] == s["r_total"] and len(dev[1]) == len(dev[2])
    v |= {"runs": totals[0], "own1": s["r2_was"], "own2": s["r2_own"], "both1": s["r2_both_was"], "both2": s["r2_both"], "cboth1": s["a_all_was"], "cboth2": s["a_all_now"], "dev": len(dev[1]), "model": MODEL}
    b = y.pop("built")
    fill = lambda x: {k: fill(z) for k, z in x.items()} if isinstance(x, dict) else [fill(z) for z in x] if isinstance(x, list) else x.format(**v)   # noqa: E731
    return {**fill(y), "values": v, "built": built(b)}


def _tiles(figures: list, cls: str) -> str:
    return f'<ul class="exists {cls}">' + "".join(f'<li><a href="{e(f["href"])}"><b>{e(str(f["n"]))}</b> {e(f["text"])}</a></li>' for f in figures) + "</ul>"


def section(S: dict) -> str:
    B = S["built"]
    return (f'<h2 id="figures">{e(S["heading"])}</h2><p>{e(S["intro"])}</p>{_tiles(S["figures"], "results4")}<p>{e(S["corrected"])}</p><p>{e(S["measure"])}</p>'
            f'<details class="more"><summary>What the time and the dollars include</summary><p>{e(S["basis"])}</p></details>'
            f'<details class="more" id="exists"><summary>{e(B["heading"])}</summary><p>{e(B["note"])}</p>{_tiles(B["figures"], "")}'
            f'<p>{e(B["catch"])} <a href="{e(B["catch_href"])}">How</a>.</p></details>')
