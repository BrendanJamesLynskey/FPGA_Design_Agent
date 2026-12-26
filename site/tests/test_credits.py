"""Brief 414: a page that uses the record of a design FPGA Force's own agent did not build says who built it, in the same place (site/credits.py)."""
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import credits as who  # noqa: E402

page = lambda body: f"<html><body><main><h1>T</h1>{body}</main></body></html>"        # noqa: E731
LINK = '<a href="https://github.com/BrendanJamesLynskey/FPGA_Design_Agent/blob/main/{}">record</a>'


def test_every_built_page_credits_the_builder():
    assert not who.problems(who.load(SITE / "public"))


def test_a_record_without_its_credit_fails():
    for rec in ("results/b96d/hw/README.md", "designs/b96_kr260_10g/README.md", "ip_lib/fir/ip.yaml", "results/04f/mutation_t1.json", "designs/t1_dimmer_counter/README.md"):
        assert who.problems({"a.html": page("<h2>S</h2><p>" + LINK.format(rec) + "</p>")}), rec
    assert who.problems({"a.html": page("<h2>S</h2><p>The eye scan shows an open eye.</p>")}), "a name with no link"


def test_the_credit_must_be_in_the_same_section_and_of_the_right_kind():
    rec = "<p>" + LINK.format("results/b96d/hw/README.md") + "</p>"
    assert not who.problems({"a.html": page("<h2>S</h2><p>Built by a general coding agent.</p>" + rec)})
    assert who.problems({"a.html": page("<h2>S</h2><p>Built by a general coding agent.</p><h2>T</h2>" + rec)})
    assert who.problems({"a.html": page("<h2>S</h2><p>Hand-written.</p>" + rec)})


def test_the_agents_own_record_needs_no_credit_and_an_unplaced_one_fails():
    assert not who.problems({"a.html": page("<h2>S</h2><p>" + LINK.format("results/341_board_bringup/README.md") + "</p>")})
    assert any("not placed" in p for p in who.problems({"a.html": page("<h2>S</h2><p>" + LINK.format("results/999_new/README.md") + "</p>")}))


def test_the_table_places_each_folder_once_and_names_real_ones():
    root = SITE.parent
    for top in ("designs", "results"):
        names = [str(n) for ns in who.table()[top].values() for n in ns]
        assert len(names) == len(set(names))
        assert not [n for n in names if not (root / top / n).is_dir()]
    for d in (root / "designs").glob("*/README.md"):                       # the README's own line decides
        t = d.read_text()
        k = who.kind(f"designs/{d.parent.name}/README.md")
        assert k == "coding" or "written by a Claude Code session" not in t, d.parent.name
        assert k == "hand" or not re.search(r"^Kind: [^;]*; written by hand", t, re.M), d.parent.name
