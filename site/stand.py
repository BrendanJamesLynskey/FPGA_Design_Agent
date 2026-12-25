"""Data for the "Where we stand" block of site/src/index.html and the 333 section of site/src/results.html (brief 347).

    site/stand/stand.yaml                        the authored rows: one per requirement of the plan, with {name} placeholders only
    results/333_rate_baseline/records/*/run_record.json   the fixed set's run records (on main when the set is merged; read-only here)
    site/data/stand.json                         what the pages read (written by site/export.py)

Same contract as site/changes.py: the prose holds no typed number (a figure is a {name} whose value one of site/expertise.py's
expressions reads from a committed file, or this module computes from the run records), every linked path must exist, a "not yet"
claim is checked against the file that says so, and the page's number check sees the resolved values, never the YAML's own text.
Until the records are on main the 333 section says "in progress" with the number of runs recorded (possibly none).
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import yaml

import expertise
import story

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIR = HERE / "stand"
RECORDS = ROOT / "results" / "333_rate_baseline" / "records"
LEVEL = 95

#: names that contain digits but are not measurements (added to story.PROSE_OK)
EXTRA_OK = re.compile(r"\bstage-\d\b|\bp[1-6]\b|\b333\b", re.I)
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


class ContractError(story.ContractError):
    pass


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def _fill(where, text, vals):
    t = str(text)
    bad = story.NUM.findall(EXTRA_OK.sub(" ", story.PROSE_OK.sub(" ", re.sub(r"\{[\w|]+\}", " ", t))))
    bad = [b for b in bad if any(c.isdigit() for c in b)]
    if bad:
        raise ContractError(f"{where}: typed number(s) {bad}; use a {{name}} placeholder with a value expression")
    return _sub(where, t, vals)


def _sub(where, t, vals):
    def one(m):
        k = m.group(1)
        if k not in vals:
            raise ContractError(f"{where}: no value named {k}")
        v = vals[k]
        return v if isinstance(v, str) else expertise.fmt(v)
    out = re.sub(r"\{(\w+)\}", one, t)
    if re.search(r"[{}]", out):
        raise ContractError(f"{where}: malformed placeholder in {t!r}")
    return out


# ------------------------------------------------------------------------------------------------------------ the run records

def read_records(records_dir: Path) -> list[dict]:
    """The fields of each run_record.json this page uses (schema of results/333_rate_baseline/record_run.py), in a fixed order:
    pilots by design and repeat, then the development tasks by name."""
    out = []
    for p in sorted(Path(records_dir).glob("*/run_record.json")) if Path(records_dir).is_dir() else []:
        r = json.loads(p.read_text())
        pause = bool(r.get("reached_stage9_pause"))
        gates = bool(r.get("all_stage_gates_pass"))
        sd = r.get("stop_detail") or {}
        visited = r.get("stages_visited") or []
        out.append({
            "kind": r["kind"], "design": r["design"], "run": int(r["run"]), "success": pause and gates,
            "stage": max(visited) if visited else None, "pause": pause,
            "reason": "" if pause and gates else _reason(r, sd),
            "grader": (r.get("grader") or None) if r["kind"] == "bench" else None,
            "both": r["kind"] == "bench" and bool(r.get("bench_success")),       # own gates, hidden tests, timing and a bitstream
            "run_date": _run_date(r.get("run_id")),
        })
    out.sort(key=lambda x: (x["kind"] != "pilot", x["design"], x["run"]))
    return out


def _grade(g) -> str:
    if not g or "tests" not in g:
        return ""
    return f'{g["tests_passed"]} of {g["tests"]}' if g["tests"] else "not graded: the grader's build stopped"


def _run_date(run_id):
    m = re.match(r"(\d{4})(\d\d)(\d\d)-", str(run_id or ""))
    return "-".join(m.groups()) if m else None


def _links(paths):
    """Evidence links. The 333 folder is not on main until the set is merged: its links appear then and not before."""
    return [expertise.link(p) for p in paths if (ROOT / p).exists() or not p.startswith("results/333_rate_baseline")]


def _reason(r, sd) -> str:
    if r.get("reached_stage9_pause") and not r.get("all_stage_gates_pass"):
        return "reached the stage-9 pause, but a stage gate was recorded as failed on the last visit"
    if sd.get("kind") == "visit_limit":
        gate = (sd.get("gates") or ["?"])[0]
        line = sd.get("failing_line")
        return f"stage {sd.get('stage')} visited more than {sd.get('limit')} times; last failing gate {gate}" + (f" ({line})" if line else "")
    return str(r.get("stop") or "stopped, no reason recorded")


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def set_shape(y) -> dict:
    pilots = sorted(p.name for p in (ROOT / "pilots" / "209").glob("p[0-9]*") if p.is_dir())
    split = yaml.safe_load((ROOT / "benchmark" / "split.yaml").read_text())
    dev = [t for tier in split["tiers"].values() for t in tier["dev"]]
    held = [t for tier in split["tiers"].values() for t in tier["held_out"]]
    rep = y["fixed_set"]["repeats"]
    q = ROOT / "results" / "333_rate_baseline" / "queue.txt"
    if q.is_file():
        pil_runs = sum(1 for l in q.read_text().splitlines() if l.split()[:1] == ["pilot"])
        if pil_runs != len(pilots) * rep:
            raise ContractError(f"fixed_set.repeats {rep} x {len(pilots)} pilots does not match queue.txt ({pil_runs} pilot runs)")
    return {"pilots": pilots, "dev": dev, "held": held, "repeats": rep, "total": len(pilots) * rep + len(dev)}


def computed(y, recs, shape) -> dict:
    v = {"r_repeats": shape["repeats"], "r_total": shape["total"], "n_pilots": len(shape["pilots"]), "n_dev": len(shape["dev"]),
         "r_made": len(recs), "r_ok": sum(r["success"] for r in recs), "r_level": LEVEL, "held_n": len(shape["held"])}
    v["r_fail"] = v["r_made"] - v["r_ok"]
    v["pilots_made"] = sum(r["kind"] == "pilot" for r in recs)
    v["pilots_ok"] = sum(r["success"] for r in recs if r["kind"] == "pilot")
    v["dev_made"] = sum(r["kind"] == "bench" for r in recs)
    v["dev_both"] = sum(r["both"] for r in recs)
    v["dev_ok"] = sum(r["success"] for r in recs if r["kind"] == "bench")
    if recs and v["r_made"] == v["r_total"]:
        v["r_lo"], v["r_hi"] = wilson(v["r_ok"], v["r_made"])
    if v["dev_made"]:
        v["both_lo"], v["both_hi"] = wilson(v["dev_both"], v["dev_made"])
    else:
        v["both_lo"], v["both_hi"] = 0, 0
    p6 = [r for r in recs if r["design"].startswith("p6_")]
    v["p6_made"], v["p6_ok"] = len(p6), sum(r["success"] for r in p6)
    v["p6_stage"] = max((r["stage"] for r in p6 if r["stage"] is not None), default=0)
    v["t45_records"] = len([p for p in (ROOT / "results").iterdir()
                            if p.is_dir() and re.search(r"firmware|driver|microblaze|(?:^|[_\d])t[45](?:_|$)", p.name, re.I)])
    v["sw_attempts"] = len([p for p in (ROOT / "results" / "337b3_first_attempt").glob("run*") if p.is_dir()])
    v["rate_sets"] = len({p.parents[2] for p in (ROOT / "results").glob("*rate*/records/*/run_record.json")})
    return v


def judgement(j, vals) -> dict:
    """The dated judgement at the top of the home page. ``basis`` holds the figures it was written from: when one of them has changed, the
    build stops until a person has reread the text, set ``reviewed`` and copied the new figures."""
    moved = [f"{k}: {old} -> {vals[k]}" for k, old in j["basis"].items() if vals[k] != old]
    if moved:
        raise ContractError("the judgement in site/stand/stand.yaml was written from other figures (" + "; ".join(moved) + "): reread it, change it "
                            "where the evidence now says something else, then set `reviewed` and `basis`")
    f = lambda k: _fill("judgement " + k, j[k], vals)                      # noqa: E731
    lst = lambda k: [_fill("judgement " + k, x, vals) for x in j[k]]       # noqa: E731
    return {"question": f("question"), "answer": f("answer"), "nature": f("nature"), "for_it": lst("for_it"), "against_it": lst("against_it"),
            "would_change_it": f("would_change_it"), "reviewed": long_date(j["reviewed"])}


def build(records_dir: Path | None = None) -> dict:
    y = yaml.safe_load((DIR / "stand.yaml").read_text())
    recs = read_records(records_dir or RECORDS)
    shape = set_shape(y)
    vals = story._values(y["values"])
    vals.update(computed(y, recs, shape))
    vals["bu_date"] = long_date(vals["bu_date_iso"])                      # brief 349: the board row's date is the newest bring-up record's own date
    for c in y["claims"]:
        f = ROOT / c["source"]
        if not f.is_file() or c["contains"] not in f.read_text():
            raise ContractError(f"claim {c['id']}: {c['source']} no longer contains {c['contains']!r}; the row that relies on it needs a new look")
    if (HERE / "data" / "eval1.json").exists():
        raise ContractError("site/data/eval1.json exists: a held-out result is published, so the 'heldout' row must be rewritten from it")
    # the date of the rate row is the newest run's own date
    dates_rec = sorted(r["run_date"] for r in recs if r["run_date"])
    state = "none" if not recs else "done" if vals["r_made"] == vals["r_total"] else "partial"
    rows, dates = [], set(dates_rec[-1:])
    for r in y["rows"]:
        w = "row " + r["id"]
        if r["id"] == "rate":
            tmpl = r[f"now_{state}"]
            as_of = dates_rec[-1] if dates_rec else None
        elif r["id"] == "hard":
            tmpl = r["now"] if vals["p6_made"] else r["now_none"]
            as_of = max((x["run_date"] for x in recs if x["design"].startswith("p6_") and x["run_date"]), default=None)
        elif r["id"] == "board":
            tmpl = r["now"]
            as_of = vals["bu_date_iso"]
        else:
            tmpl = r["now"]
            as_of = r.get("as_of")
        if as_of:
            date.fromisoformat(as_of)
            dates.add(as_of)
        rows.append({"id": r["id"], "requirement": r["requirement"], "now": _fill(w + " now", tmpl, vals),
                     "counts": _fill(w + " counts", r["counts"], vals), "as_of": as_of and long_date(as_of),
                     "evidence": _links(r["evidence"]), "link": r.get("link")})
    text = {k: _fill("text " + k, v, vals) for k, v in y["text"].items()}
    set333 = {"state": state, "text": text, "shape": {k: shape[k] for k in ("repeats", "total")}, "n_pilots": len(shape["pilots"]), "n_dev": len(shape["dev"]),
              "summary": {k: vals[k] for k in ("r_made", "r_ok", "r_fail", "r_total", "pilots_made", "pilots_ok", "dev_made", "dev_ok", "dev_both", "both_lo", "both_hi",
                                             "n_pilots", "n_dev", "r_repeats")},
              "runs": [{"task": r["design"], "kind": "Pilot" if r["kind"] == "pilot" else "Benchmark development task", "run": r["run"],
                        "outcome": "Reached the stage-9 pause, every gate passing" if r["success"] else "Failed", "stage": r["stage"],
                        "pause": r["pause"], "reason": r["reason"] or "none",
                        "grader": _grade(r["grader"])}
                       for r in recs],
              "as_of": dates_rec[-1] and long_date(dates_rec[-1]) if dates_rec else None,
              "evidence": _links(["results/333_rate_baseline/README.md"])}
    if state == "done":
        set333["summary"].update(r_lo=vals["r_lo"], r_hi=vals["r_hi"], r_level=LEVEL)
    # a judgement is about the real records: a build from another folder (the tests' fixtures) leaves it out
    judged = judgement(y["judgement"], vals) if records_dir is None else None
    if judged:
        dates.add(y["judgement"]["reviewed"])
    content = {"text": text, "rows": rows, "set333": set333, "judgement": judged}
    return {"content": content, "check": {"values": vals, "dates": sorted(dates), "runs": set333["runs"], "summary": set333["summary"]}}


if __name__ == "__main__":
    print(json.dumps(build(), indent=1)[:4000])
