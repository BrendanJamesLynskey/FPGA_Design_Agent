"""HTML for "Have you tried ...?" (brief 402), from site/data/questions.json: each question in full, its state in words, then the answer."""
from __future__ import annotations

import html

e = html.escape


def body(C: dict) -> str:
    out = [f'<h1>{e(C["title"])}</h1><p class="lede">{e(C["lede"])}</p><p class="small muted">Open a question for the answer and its records. {e(C["note"])} Last reviewed {e(C["reviewed"])}.</p>']
    for g in C["groups"]:
        out.append(f'<h2>{e(g["title"])}</h2><div class="stand">')
        for r in g["rows"]:
            ev = ", ".join(f'<a href="{e(x["url"])}">{e(x["label"])}</a>' for x in r["ev"])
            out.append(f'<details class="area standrow" id="{e(r["id"])}"><summary><span class="an">{e(r["q"])}</span><span class="as">{e(r["label"])}</span></summary><div class="abody"><p><strong>{e(r["label"])}.</strong> {e(r["a"])}</p>'
                       + (f'<p class="small muted">Records: {ev}</p>' if ev else "") + "</div></details>")
        out.append("</div>")
    out.append('<p class="next">Next: <a href="traceability.html">Traceability</a> shows, design by design, which checks cover each requirement.</p>')
    return "".join(out)
