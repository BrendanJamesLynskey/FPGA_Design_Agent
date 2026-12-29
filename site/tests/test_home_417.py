"""Brief 417: what the person who leads AI in an FPGA team meets on the home page, and the one complete run."""
import json
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import home  # noqa: E402
import reader_check as rc  # noqa: E402
import runfull  # noqa: E402

PUB = SITE / "public"
HOME = (PUB / "index.html").read_text()
SEEN = " ".join(t for tag, view, t in rc.read(HOME).blocks if view)
HEADLINE = "Agents write the FPGA design. Engineers keep the specification and the sign-off."
OWNERS = "You specify, verify and validate. The agent implements. The board closes the loop."


def test_the_words_are_the_yaml_and_the_records():
    for name, mod in (("home", home), ("fullrun", runfull)):
        assert json.loads((SITE / "data" / f"{name}.json").read_text()) == json.loads(json.dumps(mod.build())), name


def test_order_and_headline():
    assert re.search(r"<h1>(.*?)</h1>", HOME)[1] == HEADLINE and OWNERS in HOME
    ids = ['id="adds"', 'class="compare"', 'id="aims"', 'id="practices"', 'id="gains"', 'id="shown"', 'id="judgement"', 'id="journey"', 'id="checking"', 'id="going"', 'id="next-step"',
           'id="premise"']                                                     # briefs 436, 449 and 457: the aim, then what exists, then where it is going
    at = [HOME.index(i) for i in ids]
    assert at == sorted(at), at


def test_the_limits_are_said_in_view():
    for must in ("It has not been shown to beat a general coding agent on a strong model; on finished designs the two have not been compared.",
                 "In every measured run a model stood in for the engineer.", "No saving of time or money has been measured."):
        assert must in SEEN, must


def test_words_kept_out_of_view():
    assert not re.search(r"\b(gates?|harness|pilots?|legs?|stage-9)\b", SEEN, re.I)


def test_one_contact_route_and_no_trial_offer():
    """The profile link is the only contact: no email, telephone or other site of the author's, and no offer of a trial."""
    for f in PUB.rglob("*.html"):
        page = f.read_text()
        assert "mailto:" not in page and "tel:" not in page and "brendanlynskey.com" not in page, f.name
        assert not re.search(r"bring one small design|supervised trial", page, re.I), f.name
    assert set(re.findall(r'href="(https://www\.linkedin\.com[^"]*)"', HOME)) == {home.build()["author"]["url"]}


def test_the_run_page_shows_what_was_not_checked():
    page = (PUB / "run.html").read_text()
    for ident in ("request", "questions", "design", "checks", "reports", "board", "not-checked"):
        assert f'id="{ident}"' in page, ident
    R = runfull.build()
    assert page.count("formal proof planned, run as a simulation") == R["replaced"] + 1 and R["replaced"] > 0      # one row is also shown in view
    assert "made one clean pass" in page and 'href="run.html"' in HOME


def test_amendment_2():
    """The comparison not yet run is said once, on the first screen's side of the status; the run page shows a piece of each part in view."""
    said = "It has not been shown to beat a general coding agent on a strong model; on finished designs the two have not been compared."
    assert SEEN.count(said) == 1 and HOME.index(said) < HOME.index('id="judgement"')
    view = " ".join(t for tag, v, t in rc.read((PUB / "run.html").read_text()).blocks if v)
    R = runfull.build()
    for piece in (R["opening"][0], R["exchanges"][0]["a"], R["exchanges"][1]["q"], "board checks passed", "Worst setup slack"):
        assert " ".join(piece.split()) in " ".join(view.split()), piece
    assert 'class="runmap"' in (PUB / "run.html").read_text() and 'id="job-play"' in HOME


def test_amendment_3():
    """One agreed line on the author's other project: word for word, last under "Where to go next", once on the whole site, no link."""
    line = "auto-FDE, by the same author, is an early prototype of a service that interviews an expert and builds a small, tested agent for one job. It has tried one FPGA job, with invented teams, and is not yet good enough to use."
    assert sum(f.read_text().lower().count(line.split(",")[0].lower()) for f in PUB.rglob("*.html")) == 1
    assert re.search(r"<li>" + re.escape(line) + r"</li>\s*</ul>", HOME[HOME.index('id="next"'):])
