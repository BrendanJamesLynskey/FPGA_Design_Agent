"""Who built it (brief 414): the credit beside every record of a design that FPGA Force's own agent did not build.

    python3 site/credits.py <built site folder>      # list each place that uses such a record without a credit

``note(paths)`` writes the line; ``problems(pages)`` is the check that ``site/build.py --check`` and site/tests/test_credits.py run. The kinds are
in site/builders.yaml. A place is a section, a card or a drawer of its own: text that a reader takes in together. The check finds a design by the
record it links and by the names in builders.yaml; a page that speaks of one in other words, with no link, is not found."""
from __future__ import annotations

import html
import re
import sys
from functools import cache
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
PATH = re.compile(r"(?:(?<=main/)|(?<![\w/.-]))((?:designs|results|ip_lib|arith|hil)/[A-Za-z0-9_]+)(?![\w.]*\.md\b)")
CREDIT = {"coding": re.compile(r"general coding[- ]agent", re.I), "hand": re.compile(r"hand-?(?: ?written|-?built)|by hand|by a person", re.I)}
START = re.compile(r'(?=<h2[ >])|(?=<h3[ >])|(?=<article[ >])|(?=<details class="(?:area|gate|stage)[ "])|(?=<tr id=)')


@cache
def table() -> dict:
    return yaml.safe_load((HERE / "builders.yaml").read_text())


def kind(path: str) -> str | None:
    """coding, hand, agent or tool for a repository path; None when the file does not place it."""
    top, _, rest = path.partition("/")
    name = rest.split("/")[0]
    if top not in ("designs", "results", "ip_lib", "arith", "hil"):
        return "tool"
    for k, names in table().get(top, {}).items():
        if name in [str(n) for n in names]:
            return k
    return table()["folders"].get(top)


def note(paths, tag: str = "p") -> str:
    """The line to print beside records, or nothing when none is of a design built outside FPGA Force's agent."""
    ks = {kind(p) for p in paths}
    said = [t for k, t in (("coding", "a general coding agent"), ("hand", "hand")) if k in ks]
    if not said:
        return ""
    who = " or ".join("by " + t for t in said)
    some = "Some of the designs behind these records were" if "agent" in ks else "The designs behind these records were"
    return f'<{tag} class="built"><b>Who built it:</b> {html.escape(some)} built {who}, not by FPGA Force\'s own agent.</{tag}>'


def places(page: str) -> list[str]:
    main = page[page.index("<main"):] if "<main" in page else page
    return START.split(re.sub(r"(?s)<(script|style)\b.*?</\1>", "", main))


def problems(pages: dict[str, str]) -> list[str]:
    out, T = [], table()
    names = [(k, re.compile("|".join(v), re.I)) for k, v in T["names"].items()]
    for page, text in sorted(pages.items()):
        ps = places(text)
        whole = any(page == w or (w.endswith("/") and page.startswith(w)) for w in T["whole_page"])
        opening = html.unescape(re.sub(r"<[^>]+>", " ", ps[0] + (ps[1] if whole and len(ps) > 1 and len(ps[0]) < 200 else "")))
        if whole and not any(c.search(opening) for c in CREDIT.values()):
            out.append(f"{page}: the opening does not say who built the designs")
        for p in ps:
            titles = [w for w in T["whole_page"]]
            p = re.sub(r'<a href="(?:\.\./)?(?:' + "|".join(map(re.escape, titles)) + r')[^"]*"[^>]*>.*?</a>', " ", p)       # the title of a page that has the credit
            words = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p)))
            used = {}
            for m in PATH.finditer(p):
                k = kind(m[1])
                if k is None:
                    out.append(f"{page}: {m[1]} is not placed in site/builders.yaml")
                elif k in CREDIT:
                    used.setdefault(k, m[1])
            for k, rx in names:
                if m := rx.search(words):
                    used.setdefault(k, m[0])
            for k, what in used.items():
                if not whole and not CREDIT[k].search(words):
                    out.append(f"{page}: \"{words.strip()[:60]}\" uses {what} and does not say it was built by {'a general coding agent' if k == 'coding' else 'hand'}")
    return sorted(set(out))


def load(folder: Path) -> dict[str, str]:
    return {str(f.relative_to(folder)): f.read_text() for f in sorted(folder.rglob("*.html"))}


if __name__ == "__main__":
    found = problems(load(Path(sys.argv[1])))
    print("\n".join(found) or "every such record has its credit")
    sys.exit(bool(found))
