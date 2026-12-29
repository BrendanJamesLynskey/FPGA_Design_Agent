"""Brief 476: the Navigator page and the home page's picture of it, from site/navigator/navigator.yaml. Each use says what it is for and, in view, its limit."""
from __future__ import annotations

import html
import re
import struct
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
SHOTS = HERE / "src" / "navigator"
MOST_BYTES = 200_000
e = html.escape


def size(name: str) -> tuple[int, int]:
    """Width and height of a PNG, from its header, so that the page does not move while pictures load."""
    b = (SHOTS / f"{name}.png").read_bytes()
    assert b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) < MOST_BYTES, f"{name}: not a PNG under {MOST_BYTES} bytes"
    return struct.unpack(">II", b[16:24])


def build() -> dict:
    y = yaml.safe_load((HERE / "navigator" / "navigator.yaml").read_text())
    D = y["details"]
    prose = [y["lede"], y["benefit"], *(u[k] for u in y["uses"] for k in ("title", "text", "limit")), *(c for r in D["rows"] for c in r), D["note"], *y["home"].values()]
    assert not any(re.search(r"\d", t) for t in prose), "the Navigator page holds no figure: they are in the records"
    pics = {p["name"]: p for u in y["uses"] for p in u["pictures"]}
    assert all(u["limit"] and u["pictures"] for u in y["uses"]) and all(p["alt"] and p["caption"] for p in pics.values())
    assert {f.name for f in SHOTS.glob("*")} == {f"{n}_{k}.png" for n in pics for k in "wn"}, "each picture has a wide and a phone version, and none is unused"
    assert all(len(r) == len(D["head"]) for r in D["rows"])
    for p in pics.values():
        p["wide"], p["narrow"] = size(p["name"] + "_w"), size(p["name"] + "_n")
    y["home"]["alt"] = pics[y["home"]["picture"]]["alt"]
    D["records"] = [{**expertise.link(r["path"]), "label": r["label"]} for r in D["records"]]
    return y


def picture(p: dict, caption: str = "") -> str:
    """The wide picture, or on a phone the one taken at a phone's width. A click opens it at full size, about twice its size on the page."""
    (w, h), (nw, nh), n = p["wide"], p["narrow"], e(p["name"])
    return (f'<figure class="shot"><a href="navigator/{n}_w.png"><picture><source media="(max-width: 640px)" srcset="navigator/{n}_n.png" width="{nw}" height="{nh}">'
            f'<img src="navigator/{n}_w.png" width="{w}" height="{h}" alt="{e(p["alt"])}" loading="lazy"></picture></a>'
            f'<figcaption>{e(caption or p["caption"])}</figcaption></figure>')


def body(N: dict) -> str:
    D = N["details"]
    out = [f'<h1>{e(N["title"])}</h1><p class="lede">{e(N["lede"])}</p><p>{e(N["benefit"])}</p>']
    for u in N["uses"]:
        out.append(f'<section class="navuse"><h2 id="{e(u["id"])}">{e(u["title"])}</h2><p>{e(u["text"])}</p><p class="note"><strong>How far it has got:</strong> {e(u["limit"])}</p>'
                   + "".join(picture(p) for p in u["pictures"]) + "</section>")
    head = "".join(f"<th>{e(x)}</th>" for x in D["head"])
    rows = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in D["rows"])
    files = "".join(f'<li><a href="{e(r["url"])}">{e(r["label"])}</a></li>' for r in D["records"])
    out.append(f'<details class="area" id="details"><summary><span class="an">{e(D["title"])}</span></summary><div class="abody"><div class="tablewrap" tabindex="0"><table><thead><tr>{head}</tr></thead>'
               f'<tbody>{rows}</tbody></table></div><p>{e(D["note"])}</p><ul>{files}</ul></div></details>')
    return "".join(out)


def home(N: dict) -> str:
    """The home page: one picture, one sentence and the link."""
    H = N["home"]
    p = next(p for u in N["uses"] for p in u["pictures"] if p["name"] == H["picture"])
    return (f'<h2 id="navigator">{e(H["heading"])}</h2><p>{e(H["text"])}</p>' + picture(p, H["caption"])
            + f'<p>{e(H["limit"])} <a href="navigator.html">{e(H["label"])}</a>.</p>')
