"""Brief 414: what a first-time reader meets. The rules are in site/reader_check.py; site/build.py --check applies them too."""
import json
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import reader_check as rc  # noqa: E402

PUB = SITE / "public"
page = lambda body: f"<html><head><title>T</title></head><body><main>{body}</main></body></html>"        # noqa: E731


def test_every_built_page_keeps_the_rules():
    pages = {f.relative_to(PUB).as_posix(): f.read_text() for f in PUB.rglob("*.html") if f.name != "404.html"}
    assert not rc.problems(pages)


def test_an_open_drawer_fails():
    assert rc.problems({"a.html": page("<details open><summary>S</summary><p>x</p></details>")}, [])
    assert not rc.problems({"a.html": page("<details><summary>S</summary><p>x</p></details>")}, [])


def test_a_counting_phrase_fails_and_a_measurement_does_not():
    for bad in ("<h2>The flow: six steps</h2>", "<p>There are three things to know.</p>", "<details><summary>All 19 findings</summary></details>",
                "<figure><figcaption>Three lanes with walls</figcaption></figure>", "<details><summary>S</summary><p>Two gaps were closed.</p></details>"):
        assert any("counting phrase" in p for p in rc.problems({"a.html": page(bad)}, [])), bad
    for good in ("<p>It passed 24 of 34 runs.</p>", "<p>The check takes three clocks.</p>", "<table><tr><td>two checks</td></tr></table>", "<h2>What the checks catch</h2>"):
        assert not rc.problems({"a.html": page(good)}, []), good


def test_the_home_page_has_a_word_limit_that_closed_drawers_do_not_count_towards():
    long = "<p>" + "word " * 60 + "</p>"
    assert any("the limit is" in p for p in rc.problems({"index.html": page(long * 16)}, []))
    hidden = "<details><summary>More</summary>" + long * 20 + "<details><summary>a nested title</summary></details></details>"
    assert not rc.problems({"index.html": page(hidden)}, []) and rc.read(page(hidden)).words == 1


def test_an_allowed_phrase_gives_its_reason():
    assert rc.allowed()                         # raises on a line without one


def test_the_pictures_are_drawn_from_the_records():
    import journey
    J = json.loads((SITE / "data" / "journey.json").read_text())
    assert J == json.loads(json.dumps(journey.build()))
    home, res = (PUB / "index.html").read_text(), (PUB / "results.html").read_text()
    for r in J["runs"]:
        part = home.split(f'data-run="{r["id"]}"')[1].split("</ol>")[0]
        assert part.count('class="jdot"') >= 2 * len(r["steps"]) and part.count("<li>") == len(r["steps"])    # drawn wide and narrow; one line of words each
    runs = sum(len(x["pilots"]) + len(x["dev"]) for x in J["rounds"])
    fig = res.split('id="rounds-fig"')[1].split('class="rkey"')[0]             # on Results only: no result stands on the home page (brief 436)
    assert fig.count('class="sq3 ') == runs and 'id="rounds-fig"' not in home
    assert 'id="share-fig"' in res


def test_the_limits_are_in_view_on_the_home_page():
    home = (PUB / "index.html").read_text()
    seen = " ".join(t for tag, view, t in rc.read(home).blocks if view)
    for must in ("Plausible, but not shown yet", "The fixes have shown no gain", "There is no score on unseen tasks"):
        assert must in seen, must
