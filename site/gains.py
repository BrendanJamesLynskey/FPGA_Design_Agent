"""What a business could gain (briefs 414, 510): site/why/gains.yaml checked and turned into site/data/gains.json, and its HTML for why.html."""
from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
e = html.escape


def build() -> dict:
    y = yaml.safe_load((HERE / "why" / "gains.yaml").read_text())
    for g in y["gains"]:
        assert g["who"] and g["gain"], g["id"]
        assert not re.search(r"\d", " ".join([g["who"], *g["gain"]])), f"{g['id']}: a figure typed in the prose"
    return y


def section(G: dict) -> str:
    cards = "".join(f'<div class="gain" id="gain-{e(g["id"])}"><h3>{e(g["who"])}</h3><ul>' + "".join(f"<li>{e(t)}</li>" for t in g["gain"]) + "</ul></div>"
                    for g in G["gains"])
    return f'<h2 id="gains">{e(G["heading"])}</h2><div class="gains">{cards}</div>'
