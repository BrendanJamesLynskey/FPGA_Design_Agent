"""Brief 345: every relative link and anchor in the given Markdown files resolves. Usage: python3 results/345_readme/check_links.py README.md docs/...md"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)")
IMG = re.compile(r"!\[[^\]]*\]\(([^)\s]+)")


def slug(h):
    h = re.sub(r"`", "", h.strip().lower())
    h = re.sub(r"[^\w\- ]", "", h)
    return h.replace(" ", "-")


def anchors(p):
    out, fence = set(), False
    for ln in p.read_text(errors="replace").split("\n"):
        if ln.startswith("```"):
            fence = not fence
        elif not fence and ln.startswith("#"):
            out.add(slug(ln.lstrip("#")))
    return out


bad, n = [], 0
for f in sys.argv[1:]:
    p = ROOT / f
    fence = False
    for i, ln in enumerate(p.read_text().split("\n"), 1):
        if ln.startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        for tgt in LINK.findall(ln) + IMG.findall(ln):
            if tgt.startswith(("http://", "https://", "mailto:")):
                continue
            n += 1
            path, _, anc = tgt.partition("#")
            q = (p.parent / path).resolve() if path else p
            if not q.exists():
                bad.append(f"{f}:{i}: missing {tgt}")
            elif anc and q.suffix == ".md" and slug(anc) not in anchors(q):
                bad.append(f"{f}:{i}: no anchor {tgt}")
print(f"{n} relative links checked, {len(bad)} bad")
print("\n".join(bad))
sys.exit(1 if bad else 0)
