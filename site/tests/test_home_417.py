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
    ids = ['id="problem"', 'id="adds"', 'id="passes"', 'id="journey"', 'id="navigator"', 'id="checking"', 'id="progress"', 'id="shown"', 'id="going"', 'id="premise"',
           'id="next-step"', 'id="benefit"', 'id="gains"']                                                   # brief 478: the problem, the idea, how far it is, what a pass does not tell (brief 491; the habits are on why.html), in use, where it is going, the author; from 30 December the know-how comes before how far it is, and the page ends on what a team would get
    at = [HOME.index(i) for i in ids]
    assert at == sorted(at), at


def test_work_in_progress_is_said_in_view_and_the_limits_in_a_drawer():
    """Brief 510, the owner: a casual reader needs to know that it is work in progress; the detail is one click away."""
    assert SEEN.count("This is a work in progress.") == 1 and "Not shown yet" not in SEEN
    for must in ("In every measured run a model stood in for the engineer.", "The benchmark tasks are public, and there is no score on unseen tasks.", "That it is reliable", "That it beats a general agent", "No saving of time or money has been measured."):
        assert must in HOME, must                                                # in the drawer "Shown, and not shown"


def test_the_asking_result_keeps_its_halves_and_its_limits():
    """Brief 482: asking against not asking, a first test with a simulated customer; the other comparison (one way of asking against another) stays apart."""
    said = ("In a first test with a simulated customer, a short round of questions led to many more correct designs. "
            "That was partly because the customer corrected the agent's own choices.")
    pages = [" ".join(html.unescape(p).split()) for p in (HOME, (PUB / "questions.html").read_text())]
    assert said not in SEEN and said in pages[0]                                 # 30 December: results of runs are not in view on the first page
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
    """One agreed line on the author's other project (its words changed by the planner in brief 491, to set the two projects apart): once on the whole site, no link, and
    the page does not end on it, but on what a team would get."""
    line = ("auto-FDE, by the same author, is an early prototype: where FPGA Force takes a written request towards a bitstream, "
            "it would build a small specialist agent for one routine job of a team.")
    assert sum(f.read_text().lower().count(line.split(",")[0].lower()) for f in PUB.rglob("*.html")) == 1
    end = HOME[HOME.index('id="next-step"'):]
    assert f"<p>{line}</p>" in end and end.index("Brendan Lynskey has worked") < end.index("linkedin.com") < end.index(line) < end.index('id="benefit"')


def test_mistakes_that_the_usual_checks_miss():
    """Briefs 491, 512: each case is drawn, links to its record on the site, says what FPGA Force does about it, names no figure, and does not say that the agent found it in a run."""
    P = home.build()["passes"]
    part = HOME[HOME.index('id="passes"'):HOME.index('id="journey"')]
    for c in P["cases"]:
        page, anchor = c["href"].split("#")
        assert f'id="{anchor}"' in (PUB / page).read_text() and f'href="{c["href"]}"' in part and html.escape(c["alt"]) in part, c["id"]
    said = " ".join([P["lead"], *(c[k] for c in P["cases"] for k in ("title", "fine", "wrong"))])
    assert "Vivado" in said and all("FPGA Force" in c["wrong"] for c in P["cases"]) and not re.search(r"\d|the agent found|the author", said)
    assert "vendor tool's report" not in SEEN


def test_the_pin_check_flags_the_moved_pin_and_passes_the_right_one():
    """Brief 512: the home page says that the pins are compared with the board's own file."""
    sys.path.insert(0, str(SITE.parent))
    from agent.core.constraints import check_xdc
    found = {d: [(x["rule"], x["message"].split()[0]) for x in check_xdc((SITE.parent / "designs" / d / "design.xdc").read_text(), SITE.parent / "boards" / "nexys_a7_100t")]
             for d in ("b30_hil_audio", "b30_hil_audio_pinfault")}
    assert not found["b30_hil_audio"] and ("FDA-CON-3", "AUD_PWM") in found["b30_hil_audio_pinfault"], found


def test_the_record_behind_each_case_stops_the_build(monkeypatch):
    import copy
    cdc = json.loads((SITE.parent / "results/16_cdc_gate_2026_1/mutant_table.json").read_text())["rows"]
    real = lambda p: json.loads((SITE.parent / p).read_text())                         # noqa: E731
    home.check_passes(cdc, real)
    bad = copy.deepcopy(cdc)
    next(r for r in bad if r["kind"] == "correct")["gate_flags"] = True

    def changed(path, edit):
        def j(p):
            d = real(p)
            if p == path:
                edit(d)
            return d
        return j
    for rows, j in ((bad, real),
                    (cdc, changed("results/208/measured.json", lambda d: d["vivado"]["a7_u_srclog"]["route"]["timing"].update(wns=-1))),
                    (cdc, changed("results/b30/hil_runs/b30_hil_audio_pinfault.hil.json", lambda d: d["checks"]["identity"].update({"pass": False})))):
        try:
            home.check_passes(rows, j)
        except AssertionError:
            continue
        raise RuntimeError("a changed record went unnoticed")


def test_the_picture_opens_on_the_request_not_on_a_failed_check():
    steps = json.loads(html.unescape(re.search(r'id="job-play".*?data-steps="(.*?)"', HOME, re.S)[1]))
    run = next(r for r in json.loads((SITE / "data" / "journey.json").read_text())["runs"] if r["id"] == "reached")["steps"]
    assert steps[0] == [run[0]["row"], True, home.OPENING] and steps[1:] == [[s["row"], s["ok"], s["cap"]] for s in run]
