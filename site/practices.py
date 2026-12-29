"""Brief 457: The habits of a good engineering team, site/why/practices.yaml checked against the code and the records, turned into
site/data/practices.json and drawn as one picture (home and why.html): each habit, what FPGA Force does about it, and how far that has got."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
e = html.escape
STATES = ("used", "once", "built", "doing", "idea")                    # the order they are drawn in
ROUNDS = ("333_rate_baseline", "361_rate_round2")


def check_records(state: dict[str, str]) -> None:
    """The states that a file can show, against the code, the public documents and both measured rounds."""
    read = lambda p: (ROOT / p).read_text()                                    # noqa: E731
    for name in ROUNDS:
        runs = [(json.loads(p.read_text()), json.loads((p.parent / "config.json").read_text())) for p in sorted((ROOT / "results" / name / "records").glob("*/summary.json"))]
        assert runs and all(s["questions"]["asked"] > 0 for s, _ in runs), f"{name}: a run asked nothing"
        assert any(ev["event"] == "arch_change_requested" for s, _ in runs for ev in s["routing_events"]), f"{name}: no change request"
        assert not any(c.get(k) not in (None, "off") for _, c in runs for k in ("hier", "reuse")), f"{name}: a run used blocks or reuse"
    roles = read("agent/graph/roles.py")
    tests, rtl = (re.search(rf'^    "{r}": \{{"read": \((.*?)\)\s*,\s*"write": \((.*?)\)', roles, re.S | re.M) for r in ("tests", "rtl"))
    assert "rtl/" not in tests[1] and '"*"' not in tests[1] and "tests/" not in rtl[2], "the wall between test writer and designer has moved"
    if "once" in (state["contracts"], state["blocktests"]):
        run = json.loads(read("results/455_several_blocks/run_2.json"))
        assert run["contract_accepted"] and run["visits"][-1]["whole_ok"] and "One request has gone through it" in read("docs/hier_method.md"), "the run behind the blocks' rows is gone"
    if state["reuse"] == "built":
        assert re.search(r"No live\s+model has used the switch", read("docs/reuse.md")), "reuse has had a live run: change the row"
    if state["reuse"] == "once":
        assert re.search(r"Live\s+runs with a model", read("docs/reuse.md")), "the public record of the live reuse runs is gone"
    if state["engineers"] == "idea":
        assert "Blocks are done one after another" in read("docs/hier_method.md"), "blocks may now have their own designers: change the row"


def build() -> dict:
    y = yaml.safe_load((HERE / "why" / "practices.yaml").read_text())
    assert tuple(y["states"]) == STATES
    order = [STATES.index(r["state"]) for r in y["rows"]]
    assert order == sorted(order), "the rows are grouped by state, the most advanced first"
    for r in y["rows"]:
        assert all(r[k] for k in ("practice", "does", "proof")) and (r["records"] or r["state"] == "idea"), f"{r['id']}: a state without a file behind it"
        assert not re.search(r"\d", " ".join(r[k] for k in ("practice", "does", "proof"))), f"{r['id']}: a figure typed in the prose"
        r["records"] = [expertise.link(x) for x in r["records"]]
    check_records({r["id"]: r["state"] for r in y["rows"]})
    return y


def wrap(text: str, n: int) -> list[str]:
    out = [""]
    for w in text.split():
        if out[-1] and len(out[-1]) + 1 + len(w) > n:
            out.append(w)
        else:
            out[-1] = f"{out[-1]} {w}".strip()
    return out


def _lines(x: float, y: float, lines: list[str], cls: str = "") -> str:
    c = f' class="{cls}"' if cls else ""
    return "".join(f'<text{c} x="{x:g}" y="{y + 16 * i:g}">{e(t)}</text>' for i, t in enumerate(lines))


def _bridge(state: str, x1: float, x2: float, y: float) -> str:
    """From the team's habit towards FPGA Force: how far the line goes, how it is drawn and the mark at its end all give the state."""
    at = x1 + (x2 - x1) * {"used": 1, "once": .86, "built": .7, "doing": .44, "idea": .16}[state]
    line = f'<line class="track" x1="{x1:g}" y1="{y:g}" x2="{x2:g}" y2="{y:g}"/><line class="b-{state}" x1="{x1:g}" y1="{y:g}" x2="{at - 6:g}" y2="{y:g}"/>'
    mark = {"used": f'<circle class="full" cx="{at - 6:g}" cy="{y:g}" r="7"/>',
            "once": f'<circle class="open" cx="{at - 6:g}" cy="{y:g}" r="7"/>',
            "built": f'<rect class="open" x="{at - 7:g}" y="{y - 7:g}" width="14" height="14"/>',
            "doing": f'<path class="open" d="M{at:g} {y - 9:g} L{at + 9:g} {y:g} L{at:g} {y + 9:g} L{at - 9:g} {y:g} Z"/>',
            "idea": f'<circle class="open dots" cx="{at:g}" cy="{y:g}" r="7"/>'}[state]
    return line + mark


def _draw(P: dict, wide: bool) -> str:
    import home
    o: list[str] = []
    w = 760 if wide else 360
    y = 14.0
    if wide:
        o.append(f'<text class="cap3" x="2" y="{y:g}">{e(P["left"])}</text><text class="cap3" x="430" y="{y:g}">{e(P["right"])}</text>')
        y += 14
    shown = [s for s in STATES if any(r["state"] == s for r in P["rows"])]                  # a state with no row is not drawn
    for state in shown:
        S = P["states"][state]
        key = [S["means"]] if wide else wrap(S["means"], 48)
        h = 26 if wide else 26 + 16 * len(key)
        o.append(f'<rect class="band" x="0" y="{y:g}" width="{w}" height="{h}"/><text class="bandt" x="10" y="{y + 18:g}">{e(S["label"])}</text>'
                 + (_lines(110, y + 18, key) if wide else _lines(10, y + 35, key)))
        y += h
        for r in (r for r in P["rows"] if r["state"] == state):
            if wide:
                a, b = wrap(r["practice"], 36), wrap(r["does"], 52)
                h = 16 * max(len(a), len(b)) + 18
                mid = y + h / 2
                o.append(_lines(2, mid - 8 * (len(a) - 1) + 4.5, a, "prac") + _bridge(state, 272, 416, mid) + _lines(430, mid - 8 * (len(b) - 1) + 4.5, b))
            else:
                a, b = wrap(r["practice"], 46), wrap(r["does"], 50)
                h = 16 * (len(a) + len(b)) + 42
                o.append(_lines(2, y + 20, a, "prac") + _bridge(state, 4, 356, y + 16 * len(a) + 18) + _lines(2, y + 16 * len(a) + 42, b))
            y += h
            o.append(f'<line class="hair" x1="0" y1="{y:g}" x2="{w}" y2="{y:g}"/>')
        y += 10
    desc = "".join(f'{s["label"]}: {s["means"]}. ' for s in (P["states"][k] for k in shown)) + " ".join(f'{P["states"][r["state"]]["label"]}: {r["practice"]}. {r["does"]}' for r in P["rows"])
    return home._svg("pr" + ("w" if wide else "n"), w, round(y), "What a good engineering team does, what FPGA Force does about it, and how far that has got", desc, "".join(o))


def section(P: dict, long: bool = False) -> str:
    import agent_page
    out = (f'<h2 id="practices">{e(P["heading"])}</h2>{f'<p>{e(P["intro"])}</p>' if long else ""}<figure class="hmfig practices">{agent_page.both(_draw(P, True), _draw(P, False))}'
           f'<figcaption>{e(P["caption"])}</figcaption></figure>')
    if not long:
        return out + '<p><a href="why.html#practices-files">The files behind each state</a>.</p>'
    rows = "".join(f'<li><b>{e(r["practice"])}.</b> {e(P["states"][r["state"]]["label"])}. {e(r["proof"])} '
                   + " ".join(f'<a class="evsrc" href="{e(x["url"])}">{e(x["path"])}</a>' for x in r["records"]) + "</li>" for r in P["rows"])
    return out + f'<details class="more" id="practices-files"><summary>{e(P["files"])}</summary><ul>{rows}</ul></details>'
