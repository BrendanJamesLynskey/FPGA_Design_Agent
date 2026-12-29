"""What FPGA Force aims at (brief 436): site/why/aims.yaml checked and turned into site/data/aims.json, and its HTML for the home page and why.html."""
from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
e = html.escape
FIELDS = ("title", "short", "text", "gain", "today", "not_shown", "longer")


def build() -> dict:
    y = yaml.safe_load((HERE / "why" / "aims.yaml").read_text())
    assert "not results" in y["intro"], "the section says that these are aims"
    for a in y["aims"]:
        assert all(a[k] for k in FIELDS) and a["records"], f"{a['id']}: an aim says what a team gains, what exists, what is not shown, and the files behind it"
        assert not re.search(r"\d", " ".join(a[k] for k in FIELDS).replace("MAX 10", "")), f"{a['id']}: a figure typed in the prose"
        a["records"] = [expertise.link(r) for r in a["records"]]
    return y


LEVELS = ["Whole design", "Modules", "Sub-modules"]


def picture(caption: str) -> str:
    """Down through the levels with the same question at each, and up again with the checks fixed on the way down."""
    import agent_page
    import home
    desc = ("On the left, going down: the whole design, its modules and their sub-modules, each with the question whether enough is known to build it; if not, the engineer is asked. "
            "At the bottom the sub-modules are designed. On the right, going up: the sub-modules, the modules and the whole design are tested, each with the checks fixed at its own level on the way down.")

    def draw(wide: bool) -> str:
        o = []
        w, bw, bh, step, inset, top = (760, 190, 42, 68, 62, 24) if wide else (360, 132, 42, 72, 13, 24)
        for i, name in enumerate(LEVELS):
            y, xl, xr = top + step * i, 2 + inset * i, w - 2 - bw - inset * i
            o.append(home._box(xl, y, bw, bh, [f"{name}:", "enough known?"]) + home._box(xr, y, bw, bh, [f"{name}:", "tested"]))
            o.append(f'<line class="same" x1="{xl + bw + 4}" y1="{y + bh // 2}" x2="{xr - 4}" y2="{y + bh // 2}"/>')
            if i:
                o.append(home._head(xl + 24, y - step + bh, xl + 24, y) + home._head(xr + bw - 24, y, xr + bw - 24, y - step + bh))
        o.append(f'<text x="{w // 2}" y="{top + bh // 2 - 7}" text-anchor="middle">{"the checks fixed here are used here" if wide else "same checks"}</text>')
        o.append(f'<text class="cap3" x="2" y="13">{"Requirements, going down" if wide else "Requirements"}</text>'
                 f'<text class="cap3" x="{w - 2}" y="13" text-anchor="end">{"Testing, going up" if wide else "Testing"}</text>')
        yb, xm, left = top + step * 3, w // 2 - 80, 2 + inset * 2 + 24
        right, foot = w - left, top + step * 2 + bh
        o.append(home._box(xm, yb, 160, 36, ["Sub-modules designed"]))
        o.append(f'<path class="run" d="M{left} {foot} L{left} {yb + 18} L{xm - 6} {yb + 18}"/>' + home._head(xm - 8, yb + 18, xm, yb + 18))
        o.append(f'<path class="run" d="M{xm + 160} {yb + 18} L{right} {yb + 18} L{right} {foot + 8}"/>' + home._head(right, foot + 8, right, foot))
        return home._svg("lv" + ("w" if wide else "n"), w, yb + 40, "Requirements down through the levels, testing back up", desc, "".join(o))
    return '<figure class="hmfig levels">' + agent_page.both(draw(True), draw(False)) + f"<figcaption>{e(caption)}</figcaption></figure>"


def section(A: dict, long: bool = False) -> str:
    def files(a: dict) -> str:
        return " ".join(f'<a class="evsrc" href="{e(r["url"])}">{e(r["path"])}</a>' for r in a["records"])
    if not long:                                                                       # brief 457: on the home page the picture under it says how far each has got
        cards = "".join(f'<div class="gain" id="aim-{e(a["id"])}"><h3>{e(a["title"])}</h3><p>{e(a["short"])}</p></div>' for a in A["aims"])
        return (f'<h2 id="aims">{e(A["heading"])}</h2><p>{e(A["intro"])}</p><div class="gains aims">{cards}</div>'
                f'<p><a href="why.html#aims">What exists today for each, and what has not been shown</a>.</p>')
    cards = "".join(
        f'<div class="gain" id="aim-{e(a["id"])}"><h3>{e(a["title"])}</h3><p>{e(a["text"])}</p>'
        + f'<p><b>A team would gain:</b> {e(a["gain"])}</p>'
        + f'<p><b>Today:</b> {e(a["today"])}</p><p><b>Not shown:</b> {e(a["not_shown"])}</p>'
        + (f'<p><b>Why requirements come first:</b> {e(a["why_first"])}</p>' if a.get("why_first") else "")
        + (f'<details class="more"><summary>What exists and what is missing, with the files</summary><p>{e(a["longer"])}</p><p class="evl">Files: {files(a)}</p></details>')
        + "</div>" for a in A["aims"])
    return (f'<h2 id="aims">{e(A["heading"])}</h2><p>{e(A["intro"])}</p>{picture(A["picture"])}<div class="gains aims">{cards}</div><p>{e(A["next"])}</p>')
