"""What a business would gain (brief 414): site/why/gains.yaml checked and turned into site/data/gains.json, and its HTML for the home page and why.html."""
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
STATES = ("Shown", "Shown once", "Partly shown", "Argued")
PATH = ["Request", "Specification", "Design and tests", "Tool reports", "Bitstream", "Board"]
SPANS = {"team": [(1, 1), (3, 3)], "device": [(4, 5)], "tools": [(2, 4)]}         # where on the path each gain falls: an illustration, not a measurement


def build() -> dict:
    y = yaml.safe_load((HERE / "why" / "gains.yaml").read_text())
    for g in y["gains"]:
        assert g["state"] in STATES and g["catch"] and g["id"] in SPANS, g["id"]
        assert g["state"] == "Argued" or g["records"], f"{g['id']}: {g['state']} without a record"
        assert not re.search(r"\d", " ".join(g[k] for k in ("who", "gain", "how", "catch", "longer"))), f"{g['id']}: a figure typed in the prose"
        g["records"] = [expertise.link(r) for r in g["records"]]
    # the records still say what the words say
    j = lambda p: json.loads((ROOT / p).read_text())                                    # noqa: E731
    bring = j("site/data/board.json")["agent_bringups"]
    assert (bring["n"], bring["passed"]) == (1, 1), "the device maker's gain says that one design has passed on a board"
    stop = j("results/333_rate_baseline/records/p2_bram_rom_r3/run_record.json")
    assert "EXC-IGNORED" in stop["stop_detail"]["failing_line"] and not stop["bitstream_built"], "the tool vendor's gain rests on this stop"
    return y


def picture() -> str:
    def draw(wide: bool) -> str:
        n, out = len(PATH), []
        if wide:
            w, bw, gap, y0 = 760, 110, 19.6, 4
            X = lambda i: i * (bw + gap) - (2 if i == n - 1 else 0)                                                # noqa: E731
            for i, t in enumerate(PATH):
                out.append(f'<rect class="box" x="{X(i) + 1:.1f}" y="{y0}" width="{bw}" height="38"/><text x="{X(i) + bw / 2:.1f}" y="{y0 + 23}" text-anchor="middle">{e(t)}</text>')
                if i:
                    out.append(f'<line class="ink" x1="{X(i) - gap + 2:.1f}" y1="{y0 + 19}" x2="{X(i) - 2:.1f}" y2="{y0 + 19}"/>')
            for r, (k, name) in enumerate((("team", "product team"), ("device", "device or board maker"), ("tools", "tool company"))):
                y = y0 + 58 + 24 * r
                for a, b in SPANS[k]:
                    out.append(f'<line class="gline" x1="{X(a):.1f}" y1="{y}" x2="{X(b) + bw:.1f}" y2="{y}"/>')
                if k == "team":
                    out.append(f'<text x="{X(0):.1f}" y="{y + 4}">{name}</text>')
                elif k == "device":
                    out.append(f'<text x="{X(SPANS[k][0][0]) - 10:.1f}" y="{y + 4}" text-anchor="end">{name}</text>')
                else:
                    out.append(f'<text x="{X(SPANS[k][0][0]) - 10:.1f}" y="{y + 4}" text-anchor="end">{name}</text>')
            h = y0 + 58 + 24 * 2 + 10
        else:
            w, bw, bh, step = 360, 150, 28, 38
            for i, t in enumerate(PATH):
                y = 36 + i * step
                out.append(f'<rect class="box" x=".5" y="{y}" width="{bw}" height="{bh}"/><text x="{bw / 2}" y="{y + 18}" text-anchor="middle">{e(t)}</text>')
                if i:
                    out.append(f'<line class="ink" x1="{bw / 2}" y1="{y - step + bh + 1}" x2="{bw / 2}" y2="{y - 1}"/>')
            for r, (k, name) in enumerate((("team", ("product", "team")), ("device", ("device or", "board maker")), ("tools", ("tool", "company")))):
                x = 184 + 70 * r
                out += [f'<text x="{x}" y="{12 + 14 * i}" text-anchor="middle">{t}</text>' for i, t in enumerate(name)]
                for a, b in SPANS[k]:
                    out.append(f'<line class="gline" x1="{x}" y1="{36 + a * step}" x2="{x}" y2="{36 + b * step + bh}"/>')
            h = 36 + n * step
        uid = "gn" + ("w" if wide else "n")
        return (f'<svg class="jr" viewBox="0 0 {w} {h}" role="img" aria-labelledby="{uid}t {uid}d"><title id="{uid}t">Where on the path from request to board each business gains</title>'
                f'<desc id="{uid}d">The path runs {e(", ".join(PATH).lower())}. A product team gains at the specification and at the reports it judges; a device or board maker at the bitstream and the board; '
                f'a tool company from the design through the tool reports to the bitstream.</desc>{"".join(out)}</svg>')
    import agent_page
    return '<figure class="gainfig">' + agent_page.both(draw(True), draw(False)) + "<figcaption>A thick bar covers the steps where that business would gain.</figcaption></figure>"


def _card(g: dict, long: bool) -> str:
    rec = ""
    if long:
        rec = (f'<details class="more"><summary>How far this is shown, and the records</summary><p>{e(g["longer"])}</p><p class="evl">Records: '
               + " ".join(f'<a class="evsrc" href="{e(r["url"])}">{e(r["path"])}</a>' for r in g["records"]) + "</p></details>")
    return (f'<div class="gain" id="gain-{e(g["id"])}"><h3>{e(g["who"])}</h3><p>{e(g["gain"])}</p>'
            f'<p><b>{e(g["state"])}:</b> {e(g["how"])}</p><p><b>The catch:</b> {e(g["catch"])}</p>{rec}</div>')


def section(G: dict, long: bool = False) -> str:
    link = "" if long else ' <a href="why.html#gains">More on each, with the records</a>.'
    fig = f'<details class="more"><summary>Where on the path each would gain, as a picture</summary>{picture()}</details>' if long else picture()
    return (f'<h2 id="gains">{e(G["heading"])}</h2>{fig}<div class="gains">' + "".join(_card(g, long) for g in G["gains"])
            + f'</div><p>{e(G["settle"])}{link}</p>')
