"""Brief 457: "Ideas not yet tested", site/ideas/ideas.yaml checked and turned into site/data/ideas.json, with the HTML of ideas.html and the home page's short
"Where it is going". None of it is a result."""
from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
e = html.escape
FIELDS = ("short", "title", "line", "why", "exists", "test", "keep", "end")
MOST = 8


def build() -> dict:
    y = yaml.safe_load((HERE / "ideas" / "ideas.yaml").read_text())
    assert "None of these has been tested" in y["lede"] and "no gain is claimed" in y["lede"], "the page says that these are ideas"
    assert len(y["narrow"]) == len(y["stages"])
    assert len(y["ideas"]) <= MOST and len({i["id"] for i in y["ideas"]}) == len(y["ideas"])
    for i in y["ideas"]:
        assert all(i[k] for k in FIELDS) and i["records"], f"{i['id']}: an idea says why, what exists, how it would be tested, and what would keep it or end it"
        assert not re.search(r"\d", " ".join(i[k] for k in FIELDS).replace("MAX 10", "")), f"{i['id']}: a figure typed in the prose"
        assert i["acts"] and set(i["acts"]) <= set(range(len(y["stages"]))), i["id"]
        assert not re.search(r"\d", i.get("home", "")) and ("home" not in i or "dropped if" in i["home"]), f"{i['id']}: home says what would end the idea"
        i["records"] = [expertise.link(r) for r in i["records"]]
    return y


def picture(I: dict) -> str:
    """One row for each idea, one column for each stage: a filled mark where the idea would act."""
    import agent_page
    import home
    desc = " ".join(f'{i["short"]}: {", ".join(I["stages"][a].lower() for a in i["acts"])}.' for i in I["ideas"])

    def draw(wide: bool) -> str:
        w, x0, step, top, rh = (760, 262, 86, 30, 34) if wide else (360, 24, 62, 26, 50)
        o = []
        for k, name in enumerate(I["stages"]):
            o.append(f'<text class="stg" x="{x0 + step * k}" y="14" text-anchor="middle">{e(name if wide else I["narrow"][k])}</text>')
        for n, i in enumerate(I["ideas"]):
            y = top + rh * n
            cy = y + (rh / 2 if wide else 34)
            o.append(f'<line class="hair" x1="0" y1="{y}" x2="{w}" y2="{y}"/><text class="prac" x="2" y="{y + (rh / 2 + 4.5 if wide else 17):g}">{e(i["short"])}</text>'
                     f'<line class="track" x1="{x0}" y1="{cy:g}" x2="{x0 + step * (len(I["stages"]) - 1)}" y2="{cy:g}"/>')
            o += [f'<circle class="{"full" if k in i["acts"] else "none"}" cx="{x0 + step * k}" cy="{cy:g}" r="{7 if k in i["acts"] else 3}"/>' for k in range(len(I["stages"]))]
        return home._svg("id" + ("w" if wide else "n"), w, top + rh * len(I["ideas"]) + 2, I["figure"], desc, "".join(o))
    return f'<figure class="hmfig practices">{agent_page.both(draw(True), draw(False))}<figcaption>{e(I["figure"])}: a filled mark is a stage it would change.</figcaption></figure>'


def body(I: dict) -> str:
    out = [f'<h1>{e(I["title"])}</h1><p class="lede">{e(I["lede"])}</p>{picture(I)}<p>{e(I["note"])}</p><div class="stand">']
    for i in I["ideas"]:
        files = " ".join(f'<a class="evsrc" href="{e(r["url"])}">{e(r["path"])}</a>' for r in i["records"])
        out.append(f'<details class="area standrow" id="{e(i["id"])}"><summary><span class="an">{e(i["title"])}</span><span class="as">{e(i["line"])}</span></summary><div class="abody">'
                   f'<dl class="stand3"><div><dt>Why an engineer would want it</dt><dd>{e(i["why"])}</dd></div><div><dt>What exists today</dt><dd>{e(i["exists"])}</dd></div>'
                   f'<div><dt>How it would be tested</dt><dd>{e(i["test"])}</dd></div><div><dt>Worth keeping if</dt><dd>{e(i["keep"])}</dd></div>'
                   f'<div><dt>Dropped if</dt><dd>{e(i["end"])}</dd></div></dl><p class="small muted">What exists today, in the files: {files}</p></div></details>')
    return "".join(out) + ('</div><p class="next">Next: <a href="why.html#practices">what is used, built or in progress</a>, and <a href="questions.html">which ideas about agents have been tried</a>.</p>')


def going(I: dict) -> str:
    """The home page's "Where it is going" (brief 478): the direction, some of the ideas, and the way to the aims. No trial is reported here."""
    top = "".join(f'<li><b><a href="ideas.html#{e(i["id"])}">{e(i["title"])}.</a></b> {e(i["home"])}</li>' for i in I["ideas"] if i.get("home"))
    return (f'<h2 id="going">Where it is going</h2><p>{e(I["direction"])}</p><ul class="limits3">{top}</ul>'
            f'<p><a href="ideas.html"><strong>{e(I["title"])}</strong></a>.</p>')
