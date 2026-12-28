#!/usr/bin/env python3
"""Draws one run as one picture from `record.json` (made by record.py) and, if given, the score of the hidden tests: the steps a hardware team takes, what the run's own
files show for each, and whether the agent did it.

    python results/455_several_blocks/picture.py <record.json> <out.svg> [score.json] [notes.json]

`notes.json` is the only part written by hand: `plain` says in plain words what failed in a round, `end` how the run ended."""
import json
import sys
import textwrap
from html import escape
from pathlib import Path

INK, SOFT, LINE, OK, BAD, OFF, PAPER = "#1f2933", "#5b6673", "#c9d0d8", "#2f7d4f", "#b5472f", "#e7eaee", "#ffffff"
W, X0, X1 = 1240, 215, 1035
WHO = {"rtl": "Designer", "tests": "test author", "blocktests": "block test author", "model": "model author", "clarify": "interviewer"}


class Svg:
    def __init__(self):
        self.o, self.y = [], 0

    def text(self, x, y, s, size=13, fill=INK, bold=False, anchor="start"):
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{" font-weight=\"600\"" if bold else ""}>{escape(str(s))}</text>')

    def rect(self, x, y, w, h, fill=PAPER, stroke=LINE):
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{fill}" stroke="{stroke}"/>')

    def path(self, d, stroke=SOFT, arrow=True):
        self.o.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="1.4"{" marker-end=\"url(#a)\"" if arrow else ""}/>')

    def para(self, x, y, s, width, **k):
        for i, ln in enumerate(textwrap.wrap(s, width)):
            self.text(x, y + 17 * i, ln, **k)
        return y + 17 * max(1, len(textwrap.wrap(s, width)))


def step(g, name, does, mark, good, draw):
    top = g.y
    g.text(20, top + 26, name, 15, bold=True)
    y1 = g.para(20, top + 46, does, 27, size=12, fill=SOFT)
    y2 = draw(top + 16)
    g.text(X1 + 20, top + 26, mark[0], 13, OK if good else BAD if good is False else SOFT, bold=True)
    y3 = g.para(X1 + 20, top + 46, mark[1], 27, size=12, fill=SOFT)
    g.y = max(y1, y2, y3) + 8
    g.path(f"M20 {g.y}H{W - 20}", LINE, False)


def owner_text(v):
    return "; ".join(v["failures"][1:2] or v["failures"][:1])


def draw_blocks(g, r, y):
    names = [b["name"] for b in r["blocks"]]
    n = len(names)
    gap = 110
    w = (X1 - X0 - 20 - gap * (n - 1)) // n
    x = {b: X0 + i * (w + gap) for i, b in enumerate(names)}
    inner = [f for f in r["interfaces"] if f["from"] in x and f["to"] in x]
    outer = [f for f in r["interfaces"] if f not in inner]
    top = y + 40
    for b in r["blocks"]:
        g.rect(x[b["name"]], top, w, 74, "#f5f7f9", SOFT)
        g.text(x[b["name"]] + 10, top + 21, b["name"], 13, bold=True)
        for i, ln in enumerate([f"answers for {len(b['requirements'])}", "requirement" + "s" * (len(b["requirements"]) != 1)]):
            g.text(x[b["name"]] + 10, top + 39 + 15 * i, ln, 11, SOFT)
    for b in names:                                                              # interfaces of a block with the outside
        for i, f in enumerate([f for f in outer if b in (f["from"], f["to"])]):
            g.text(x[b] + 4, y + 8 + 14 * i, f"{'in: ' if f['to'] == b else 'out: '}{f['name']}", 11, SOFT)
    low, lane = top + 74, {}
    for f in inner:
        i, j = names.index(f["from"]), names.index(f["to"])
        if j == i + 1 and (i, j) not in lane:
            lane[(i, j)] = 1
            g.path(f"M{x[f['from']] + w} {top + 30}H{x[f['to']] - 7}")
            for k, ln in enumerate(textwrap.wrap(f["name"].replace("_", " "), 16)[:2]):
                g.text(x[f["from"]] + w + gap / 2, top + 48 + 13 * k, ln, 11, INK, anchor="middle")
            g.text(x[f["from"]] + w + gap / 2, top + 22, f["handshake"], 10, SOFT, anchor="middle")
        else:
            low += 26
            a, b = x[f["from"]] + w * (0.35 if j > i else 0.65), x[f["to"]] + w * (0.65 if j < i else 0.35)
            g.path(f"M{a} {top + 74}V{low}H{b}V{top + 81}")
            g.text((a + b) / 2, low - 5, f"{f['name'].replace('_', ' ')} ({f['handshake']})", 11, INK, anchor="middle")
    if r["whole_requirements"]:
        low += 24
        g.text(X0, low, f"{len(r['whole_requirements'])} more requirements can only be shown by the whole. The README lists which block answers for which.", 12, SOFT)
    return low + 14


def cell(g, x, y, w, kind, label):
    fill = {"ok": "#dcefe3", "bad": "#f6ddd6", "off": OFF, "kept": "#f1f7f3"}[kind]
    g.rect(x, y, w, 24, fill, LINE)
    g.text(x + w / 2, y + 16, label, 11, {"ok": OK, "bad": BAD, "off": SOFT, "kept": SOFT}[kind], anchor="middle")


def main(record: Path, out: Path, score: Path | None, notes: Path | None = None):
    r = json.loads(record.read_text()) | (json.loads(notes.read_text()) if notes else {})
    g = Svg()
    g.text(20, 34, f"One run of {r['design']}: the steps of a hardware team, and what the agent did", 19, bold=True)
    g.text(20, 56, "Drawn from the run's own files. A round is one pass through the flow's checks of the design.", 12.5, SOFT)
    g.y = 72
    s1, s2 = [v for v in r["visits"] if v["stage"] == 1], [v for v in r["visits"] if v["stage"] == 2]
    names = [b["name"] for b in r["blocks"]]
    cw = min(150, (X1 - X0 - 190) // max(1, len(s2)))
    col = lambda i: X0 + 170 + i * (cw + 4)                                        # noqa: E731

    def req(y):
        yy = y + 10
        yy = g.para(X0, yy, f"{len(r['requirements'])} numbered requirements written from the request and the customer's answers.", 115)
        return yy

    step(g, "Requirements", "Agree with the customer what is to be built.", ("Done by the agent", "The customer was a scripted stand-in with a fixed page of answers."), True, req)
    bad = sum(not v["passed"] for v in s1)
    step(g, "Interface agreement", "Fix every signal between blocks before design starts.",
         ("Done by the agent" if r["contract_accepted"] else "Not reached",
          f"Checked by a program: {'refused ' + str(bad) + ' time(s), then accepted' if bad else 'accepted the first time'}. No person signed it."), r["contract_accepted"], lambda y: draw_blocks(g, r, y))

    def blocks(y):
        for i, v in enumerate(s2):
            g.text(col(i) + cw / 2, y + 8, f"round {v['visit']}", 11, SOFT, anchor="middle")
        for k, b in enumerate(names):
            yy = y + 18 + 28 * k
            g.text(X0, yy + 16, b, 12.5)
            for i, v in enumerate(s2):
                t = (v["blocks"] or {}).get(b)
                kind, lab = ("off", "not run") if not t else ("bad", "fails") if not t["ok"] else ("ok", "passes") if t["run_again"] else ("kept", "unchanged")
                cell(g, col(i), yy, cw, kind, lab)
        return y + 18 + 28 * len(names) + 6

    last = (s2[-1]["blocks"] or {}) if s2 else {}
    allok = bool(last) and all(last.get(b, {}).get("ok") for b in names)
    step(g, "Block test", "Test each block alone against the agreement.", ("Done by the agent" if last else "Not reached",
         ("Every block passes alone at the end. " if allok else "Not every block passes alone at the end. ") + "All blocks were written in one step, then tested one after another."), allok, blocks)

    def whole(y):
        g.text(X0, y + 16, "all blocks together", 12.5)
        for i, v in enumerate(s2):
            kind, lab = ("off", "not run") if not v["whole_simulated"] else ("ok", "passes") if v["whole_ok"] else ("bad", "fails")
            cell(g, col(i), y, cw, kind, lab)
        g.text(X0, y + 46, "interface rules broken", 12.5)
        for i, v in enumerate(s2):
            k = len(v["broken_interface_rules"] or [])
            cell(g, col(i), y + 30, cw, "off" if not v["whole_simulated"] and not k else "bad" if k else "ok", str(k) if k or v["whole_simulated"] else "not run")
        return y + 64

    wok = bool(s2) and bool(s2[-1]["whole_simulated"] and s2[-1]["whole_ok"])
    step(g, "Integration test", "Put the blocks together and test the whole.", ("Done by the agent" if any(v["whole_simulated"] for v in s2) else "Not reached",
         "The whole passes the agent's own tests at the end." if wok else "The whole does not pass at the end."), wok, whole)

    def changes(y):
        yy = y + 10
        rows = [v for v in s2 if not v["passed"]]
        for v in rows:
            nxt = [c for c in r["calls"] if c["stage"] == "rtl-design-creation" and c["visit"] == v["visit"] + 1]
            who = "; ".join(f"{WHO.get(c['role'], c['role'])}{' (' + c['block'] + ')' if c.get('block') else ''} changed {', '.join(c['files_changed']) or 'nothing'}" for c in nxt) or "nobody: the run ended"
            what = r.get("plain", {}).get(str(v["visit"])) or "; ".join(v["failures"][1:2] or v["failures"][:1])[:230]
            yy = g.para(X0, yy, f"Round {v['visit']}: {what}", 118)
            yy = g.para(X0 + 16, yy, "Then: " + who, 114, fill=SOFT, size=12) + 5
        return yy if rows else g.para(X0, yy, "No round failed, so nothing was sent back.", 115)

    fails = [v for v in s2 if not v["passed"]]
    step(g, "Change request", "Send a fault to the person who owns it, and test again.", ("Done by the agent" if fails else "Not needed", "The flow, not a model, chose who got each failure." if fails else ""), True if fails else None, changes)
    if r.get("end"):
        step(g, "Release", "Every check is satisfied and the design is signed off.", ("Not reached", r["end"][0]), False, lambda y: g.para(X0, y + 10, r["end"][1], 115))
    if score:
        sc = json.loads(score.read_text())
        n, k = len(sc["tests"]), sum(sc["tests"].values())
        step(g, "Acceptance", "The customer tests what is delivered.", ("Not by the agent", "Written before the run from the request alone; the agent never saw them."), None,
             lambda y: g.para(X0, y + 10, f"{k} of {n} tests pass, run once after the end." + ("" if k == n else " Failed: " + ", ".join(t.replace("_", " ") for t, v in sc["tests"].items() if not v) + "."), 115))
    step(g, "Not part of this run", "", ("Not done", ""), None, lambda y: g.para(
        X0, y + 10, "A different engineer for each block; blocks designed at the same time; people reviewing the agreement or the code; timing, the chip's tools, and a board.", 115))
    out.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {g.y + 14}" width="{W}" height="{g.y + 14}" font-family="Helvetica, Arial, sans-serif">'
                   f'<defs><marker id="a" viewBox="0 0 8 8" refX="1" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="{SOFT}"/></marker></defs>'
                   f'<rect width="100%" height="100%" fill="{PAPER}"/>' + "".join(g.o) + "</svg>\n")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]), *([Path(a) for a in sys.argv[3:5]] or [None]))
