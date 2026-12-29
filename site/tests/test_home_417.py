"""Brief 417: what the person who leads AI in an FPGA team meets on the home page, and the one complete run."""
import html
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
HEADLINE = "Models can write the RTL. The hard part is knowing what to build, and proving that it's right."
OWNERS = "You specify, verify and validate. The agent implements. The board closes the loop."


def test_the_words_are_the_yaml_and_the_records():
    for name, mod in (("home", home), ("fullrun", runfull)):
        assert json.loads((SITE / "data" / f"{name}.json").read_text()) == json.loads(json.dumps(mod.build())), name


def test_order_and_headline():
    assert re.search(r"<h1>(.*?)</h1>", HOME)[1] == HEADLINE and OWNERS in HOME
    ids = ['id="problem"', 'id="adds"', 'id="progress"', 'id="shown"', 'id="journey"', 'id="gains"', 'id="navigator"', 'id="practices"', 'id="checking"', 'id="going"', 'id="premise"',
           'id="next-step"']                                                   # brief 478: the problem, the idea, how far it is, in use, the habits, where it is going, read more
    at = [HOME.index(i) for i in ids]
    assert at == sorted(at), at


def test_the_limits_are_said_in_view():
    for must in ("Not shown yet", "That it is reliable: a design can pass its own checks and still be wrong.", "That it beats a general coding agent, or saves time or money.",
                 "In every measured run a model stood in for the engineer.", "The benchmark tasks are public, and there is no score on unseen tasks."):
        assert SEEN.count(must) == 1, must


def test_the_asking_result_keeps_its_halves_and_its_limits():
    """Brief 482: asking against not asking, a first test with a simulated customer; the other comparison (one way of asking against another) stays apart."""
    said = ("In a first test with a simulated customer, a short round of questions led to many more correct designs. "
            "That was partly because the customer corrected the agent's own choices.")
    pages = [" ".join(html.unescape(p).split()) for p in (HOME, (PUB / "questions.html").read_text())]
    assert said in SEEN and "The questions came from a plain model, not FPGA Force." in SEEN
    for page in pages:
        assert said + " That test compared asking with not asking. The questions were a plain model's, not FPGA Force's own." in page
        assert "scored slightly lower. That comparison built no designs." in page or "at the asking stage. That comparison built no designs." in page
        assert "No built designs were compared" not in page and "no built designs were compared" not in page


def test_no_sentence_in_view_is_long():
    for tag, view, t in rc.read(HOME).blocks:
        for s in re.split(r"(?<=[.!?:]) ", " ".join(t.split())) if view and tag != "div" else ():
            assert len(re.findall(rc.WORD, s)) <= 25, s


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
    """The run page shows a piece of each part in view."""
    view = " ".join(t for tag, v, t in rc.read((PUB / "run.html").read_text()).blocks if v)
    R = runfull.build()
    for piece in (R["opening"][0], R["exchanges"][0]["a"], R["exchanges"][1]["q"], "board checks passed", "Worst setup slack"):
        assert " ".join(piece.split()) in " ".join(view.split()), piece
    assert 'class="runmap"' in (PUB / "run.html").read_text() and 'id="job-play"' in HOME


def test_amendment_3():
    """One agreed line on the author's other project: word for word, last under "Read more or get in touch", once on the whole site, no link."""
    line = "auto-FDE, by the same author, is an early prototype of a service that interviews an expert and builds a small, tested agent for one job. It has tried one FPGA job, with invented teams, and is not yet good enough to use."
    assert sum(f.read_text().lower().count(line.split(",")[0].lower()) for f in PUB.rglob("*.html")) == 1
    assert re.search(r"<li>" + re.escape(line) + r"</li>\s*</ul>", HOME[HOME.index('id="next"'):])
