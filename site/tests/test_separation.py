"""Brief 263: the role-separation matrix and figure are generated from the role jails, and the pages cannot differ from the code."""
import json
import re
import sys
import tempfile
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE))
sys.path.insert(0, str(SITE.parent))
import build  # noqa: E402
import separation  # noqa: E402
from agent.core.security import PathJail, SecurityError  # noqa: E402
from agent.graph import roles  # noqa: E402


def _pages():
    pages, bad = build.build(SITE / "public", build.load_data(None))
    assert not bad
    return pages


def test_data_is_current():
    assert json.loads((SITE / "data" / "separation.json").read_text()) == json.loads(json.dumps(separation.build()))


def test_matrix_equals_the_jails_probed_afresh():
    """Recompute every cell with our own jail and probe loop, not separation.py's helpers."""
    D = json.loads((SITE / "data" / "separation.json").read_text())
    with tempfile.TemporaryDirectory() as td:
        base = PathJail(Path(td))
        for row in D["rows"]:
            jail = roles.RoleJail(base, row["id"])
            for col in D["columns"]:
                got = []
                for write in (False, True):
                    try:
                        jail.resolve(col["probe"], write=write)
                        got.append(True)
                    except SecurityError:
                        got.append(False)
                want = {(True, True): "rw", (True, False): "r", (False, True): "w", (False, False): "none"}[tuple(got)]
                assert row["cells"][col["id"]] == want, (row["id"], col["id"])


def test_every_wall_holds_and_the_headline_walls_are_in_the_matrix():
    D = json.loads((SITE / "data" / "separation.json").read_text())
    assert all(w["holds"] for w in D["walls"]), [w["id"] for w in D["walls"] if not w["holds"]]
    cells = {r["id"]: r["cells"] for r in D["rows"]}
    for r in ("clarify", "model", "tests"):
        assert cells[r]["rtl"] == "none"                       # nobody but the Designer sees the RTL
    assert cells["rtl"]["spec"] == "r" and cells["rtl"]["tests"] == "r" and cells["rtl"]["model"] == "r"
    assert all(c["hidden"] == "none" for c in cells.values())  # no role reaches the hidden tests
    assert all(c["reports"] in ("none", "r") for c in cells.values())


def _table(page):
    t = re.search(r'<table class="sepmx">(.*?)</table>', page, re.S).group(1)
    head = re.findall(r"<th scope=\"col\"[^>]*>(.*?)</th>", t)
    rows = {}
    for tr in re.findall(r"<tr><th scope=\"row\">(.*?)</th>(.*?)</tr>", t, re.S):
        rows[tr[0]] = re.findall(r"<td[^>]*>(.*?)</td>", tr[1])
    return head, rows


def test_page_matrix_equals_the_data():
    D = json.loads((SITE / "data" / "separation.json").read_text())
    head, rows = _table(_pages()["agent.html"])
    assert head[1:] == [c["label"] for c in D["columns"]]
    for r in D["rows"]:
        assert rows[r["label"]] == [D["cell_words"][r["cells"][c["id"]]] for c in D["columns"]], r["id"]


def _flows_in(page):
    return {m[0]: m[1] for m in re.findall(r'data-flow="(\w+)" data-status="(\w+)"', page)}


def test_figure_crossings_follow_the_matrix():
    D = json.loads((SITE / "data" / "separation.json").read_text())
    c = {r["id"]: r["cells"] for r in D["rows"]}
    rd = lambda role, col: c[role][col] in ("r", "rw")      # noqa: E731
    wr = lambda role, col: c[role][col] in ("w", "rw")      # noqa: E731
    want = {"spec_to_design": rd("rtl", "spec"), "spec_to_verif": rd("model", "spec") and rd("tests", "spec"),
            "design_writes_spec": not wr("rtl", "spec"), "checks_to_design": rd("rtl", "model") and rd("rtl", "tests"),
            "design_writes_checks": not (wr("rtl", "model") or wr("rtl", "tests")),
            "verif_reads_rtl": not (rd("model", "rtl") or rd("tests", "rtl"))}
    got = {f["id"]: f for f in D["flows"]}
    # an "allowed" crossing is one the matrix permits; a "blocked" one is a refused attempt (a write, or a read of the RTL)
    for fid, ok in want.items():
        assert (got[fid]["status"] == "allowed") == (ok if not fid.startswith(("design_writes", "verif_reads")) else not ok), fid
    for f in D["flows"]:
        assert f["status"] == "allowed" or f["reason"], f["id"]
    for page in (_pages()["agent.html"], _pages()["why.html"]):
        assert _flows_in(page) == {f["id"]: f["status"] for f in D["flows"]}
        assert len(re.findall(r'<li value="\d+"><b>(?:Allowed|Blocked):', page)) == len(D["flows"])


def test_lanes_inputs_and_outputs_are_on_the_page_and_in_the_figure():
    D = json.loads((SITE / "data" / "separation.json").read_text())
    p = _pages()["agent.html"]
    for l in D["lanes"]:
        assert l["name"] in p and l["human"] in p
        assert ", ".join(l["inputs"]) in p and ", ".join(l["outputs"]) in p
    c = {r["id"]: r["cells"] for r in D["rows"]}
    spec = next(l for l in D["lanes"] if l["id"] == "verif")
    assert "RTL" not in spec["inputs"] and c["model"]["rtl"] == "none"


def test_summary_is_near_the_top_of_why_and_agent_pages():
    w = _pages()["why.html"]
    assert w.index("separate-agents") < w.index('<figure class="whyfig"') and 'href="agent.html#separation"' in w
    a = _pages()["agent.html"]
    assert 'id="separation"' in a and a.index('id="separation"') < a.index('id="architecture"')
    for page in (w, a):
        assert "verify-only" not in page.lower() and "given RTL" not in page


def test_outside_files_exist():
    D = json.loads((SITE / "data" / "separation.json").read_text())
    for o in D["outside"]:
        assert (SITE.parent / o["path"]).is_file()
