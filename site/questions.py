"""Data for site/src/questions.html (brief 402): the ideas an expert in agents would raise, and where each stands.

    site/questions/questions.yaml   the authored page
    site/data/questions.json        what the page reads (written by site/export.py)

A figure is a {name} read here from a committed record; the prose may hold only names of models and techniques. The build stops on a typed number, an unknown
state or a missing record."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATES = {"running": "Being tested", "not_tried": "Not tried yet", "part": "Partly answered", "built": "Built, not measured", "undecided": "Tried, undecided"}
NAMES = re.compile(r"\b(?:Sonnet|Opus|Fable) \d(?:\.\d)?\b")


class ContractError(ValueError):
    pass


def values() -> dict:
    read = lambda p: json.loads((ROOT / p).read_text())       # noqa: E731
    both = read("results/361_rate_round2/comparison.json")["key secondary: both, development tasks"]
    bench = read("results/361_rate_round2/totals.json")["benchmark"]
    v = {"r1_both": both["before"], "r2_both": both["after"], "dev_n": both["pairs"], "either": both["before"] + len(both["improved"]),
         "r2_own": bench["k_primary"], "r2_wrong": bench["k_primary"] - bench["k_both"]}
    import stand                                             # one sentence each for held-out scoring and the scored-again round, shared by every page
    text = stand.build()["content"]["set333"]["text"]
    v.update(held=text["held"], rescored=text["rescored"])
    for k, r in read("results/402_questions/other_project.json")["results"].items():
        v.update({f"{k}_points": r["points"], f"{k}_lo": r["lo"], f"{k}_hi": r["hi"]})
    return v


def fill(where: str, text: str, vals: dict) -> str:
    bare = NAMES.sub(" ", re.sub(r"\{\w+\}", " ", text))
    if re.search(r"\d", bare):
        raise ContractError(f"{where}: typed number in {text!r}")
    try:
        return re.sub(r"\{(\w+)\}", lambda m: str(vals[m.group(1)]), text)
    except KeyError as k:
        raise ContractError(f"{where}: no value named {k}") from None


def build() -> dict:
    y = yaml.safe_load((HERE / "questions/questions.yaml").read_text())
    other = json.loads((ROOT / "results/402_questions/other_project.json").read_text())["results"]
    vals, seen, groups = values(), set(), []
    for g in y["groups"]:
        rows = []
        for r in g["rows"]:
            if r["id"] in seen or r["state"] not in STATES:
                raise ContractError(f"{r['id']}: repeated id or unknown state {r['state']!r}")
            seen.add(r["id"])
            ev = [{**expertise.link(p), "label": t} for p, t in r.get("ev", {}).items()]
            if r.get("other"):
                ev.append({"path": other[r["other"]]["report"], "url": other[r["other"]]["report"], "label": "the other project's report"})
            rows.append({"id": r["id"], "q": fill(r["id"], r["q"], vals), "state": r["state"], "label": STATES[r["state"]], "a": fill(r["id"], r["a"], vals), "ev": ev})
        groups.append({"title": g["title"], "rows": rows})
    C = {"reviewed": y["reviewed"], "title": y["title"], "lede": fill("lede", y["lede"], vals), "note": fill("note", y["note"], vals), "groups": groups}
    return {"content": C, "check": {"values": vals, "reviewed": y["reviewed"], "names": sorted(set(NAMES.findall(json.dumps(groups))))}}
