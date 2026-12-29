"""What a first-time reader meets (brief 414): checked by ``site/build.py --check`` and by site/tests/test_reader_rules.py.

    python3 site/reader_check.py <built site folder>

1. No drawer is open on load, on any page.
2. No counting phrase ("three things", "Two gaps:", "the four roles"): a heading, summary, caption, title, description or label that counts what it
   introduces, or a sentence that does. The thing itself is named instead. Measurements, sample sizes and ordered steps are not counting phrases;
   where the pattern cannot tell, the phrase is in site/reader_allow.txt with its reason.
3. The home page shows at most HOME_WORDS words with every drawer closed, not counting words drawn inside a picture.
4. On the main pages, no paragraph or list item in view is longer than PARA_WORDS words (a task page quotes its request as given).
"""
from __future__ import annotations

import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME_WORDS = 700       # brief 478: one line of thought from top to bottom; it was 930, then 650. Brief 488: whole sentences come before the count
PARA_WORDS = 66        # about sixty, with ten per cent to spare
VOID = {"br", "img", "input", "meta", "link", "hr", "source", "path", "rect", "circle", "line", "use", "polyline", "polygon", "ellipse", "col", "wbr", "stop"}
QUIET = {"script", "style", "pre", "code", "template", "td", "option"}          # table cells and code hold data, not framing
HEADS = {"h1", "h2", "h3", "h4", "summary", "figcaption", "title", "desc"}
WORD = r"[A-Za-z0-9][\w'’.,%-]*"
SPELT = r"(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen)"
FRAMING = (r"(?:things|ways|steps|parts|lanes|reasons|questions|layers|roles|agents|gaps|checks|rules|kinds|levels|drawers|sections|jobs|tools|stages|stories|"
           r"lessons|answers|additions|fixes|boxes|areas|ideas|problems|pieces|choices|points|facts|principles|items|aspects|changes|constraints|scores)")
MORE = r"(?:claims|cards|cases|findings|experiments|figures|techniques|arms|legs|examples|topics|phases|products|pages)"
ADJ = r"(?:[a-z][\w'’-]* ){0,3}?"
IN_HEADING = re.compile(rf"(?<![\w.,/-])(?<!stage )(?:{SPELT}|\d{{1,2}}) {ADJ}(?:{FRAMING}|{MORE})\b(?! of\b)", re.I)       # any count of what follows
IN_SENTENCE = re.compile(rf"(?<![\w.,/-]){SPELT} {ADJ}{FRAMING}\b(?! of\b)", re.I)                               # a digit in a sentence is a measurement


class Reader(HTMLParser):
    """Collects what is in view with every drawer closed, and every run of text with the element that owns it."""

    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, dict]] = []
        self.open_drawers: list[str] = []
        self.words = 0
        self.blocks: list[tuple[str, bool, str]] = []          # (owner tag, in view, text)
        self.cur: list = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "details" and "open" in a:
            self.open_drawers.append(a.get("id") or a.get("class") or "details")
        for k in ("aria-label", "alt"):
            if a.get(k) and tag not in ("select", "button", "input"):
                self.blocks.append(("label", False, a[k]))
        if tag == "meta" and a.get("name") == "description":
            self.blocks.append(("description", False, a.get("content") or ""))
        if tag in VOID:
            return
        self.stack.append((tag, a))
        if tag in ("p", "li", "div", "dt", "dd") or tag in HEADS:
            self.cur.append([tag, self.in_view(), ""])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag not in [t for t, _ in self.stack]:
            return
        while self.stack:
            t, _ = self.stack.pop()
            if (t in ("p", "li", "div", "dt", "dd") or t in HEADS) and self.cur:
                self.blocks.append(tuple(self.cur.pop()))
            if t == tag:
                break

    def in_view(self) -> bool:
        T = [t for t, _ in self.stack]
        if "main" not in T or any("hidden" in a for _, a in self.stack):
            return False
        # a closed drawer shows its own summary (its direct child) and nothing else, whatever is nested inside it
        return all(i + 1 < len(T) and T[i + 1] == "summary" for i, t in enumerate(T) if t == "details")

    def handle_data(self, data):
        T = [t for t, _ in self.stack]
        if any(t in ("script", "style", "template") for t in T):
            return
        if "svg" not in T and self.in_view():
            self.words += len(re.findall(WORD, data))
        if self.cur and not any(t in QUIET for t in T):
            self.cur[-1][2] += data


def read(page: str) -> Reader:
    r = Reader()
    r.feed(page)
    r.close()
    return r


def allowed() -> list[tuple[str, str]]:
    out = []
    for line in (HERE / "reader_allow.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            page, phrase, why = (x.strip() for x in line.split("|"))
            assert why, f"no reason given for {phrase!r}"
            out.append((page, phrase))
    return out


def problems(pages: dict[str, str], allow=None) -> list[str]:
    allow = allowed() if allow is None else allow
    used, out = set(), []
    for name, page in sorted(pages.items()):
        r = read(page)
        out += [f"{name}: a drawer is open on load: {d}" for d in r.open_drawers]
        if name == "index.html" and r.words > HOME_WORDS:
            out.append(f"{name}: {r.words} words in view, the limit is {HOME_WORDS}")
        for tag, view, text in r.blocks:
            t = re.sub(r"\s+", " ", html.unescape(text)).strip()
            n = len(re.findall(WORD, t))
            if view and "/" not in name and tag in ("p", "li") and n > PARA_WORDS:
                out.append(f"{name}: {n} words in one paragraph: {t[:70]}...")
            quoted = name.startswith("problems/")           # a task page quotes its request and its tests as given; only its headings are the site's words
            head = tag in HEADS or tag in ("label", "description")
            for m in (IN_HEADING if head else IN_SENTENCE).finditer("" if quoted and (not head or tag == "label") else t):
                hit = [a for a in allow if (a[0] == "*" or name.startswith(a[0])) and a[1].lower() in t[max(0, m.start() - 60):m.end() + 60].lower()]
                used.update(hit)
                if not hit:
                    out.append(f"{name}: counting phrase in <{tag}>: ...{t[max(0, m.start() - 40):m.end() + 40]}...")
    out += [f"site/reader_allow.txt: {p} | {w} is not needed any more" for p, w in allow if (p, w) not in used and len(pages) > 30]
    return out


def main():
    pub = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "public"
    pages = {f.relative_to(pub).as_posix(): f.read_text() for f in pub.rglob("*.html") if f.name != "404.html"}
    bad = problems(pages)
    print("\n".join(bad))
    for name in sorted(p for p in pages if "/" not in p):
        print(f"{read(pages[name]).words:6d} words in view  {name}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
