"""Brief 476: the Navigator page says how far each use has got, in plain view, and its pictures are small, described and made for a phone too."""
import html
import json
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import navigator_page as NP  # noqa: E402
import reader_check as rc  # noqa: E402

PUB = SITE / "public"
PAGE, HOME = (PUB / "navigator.html").read_text(), (PUB / "index.html").read_text()
view = lambda page: " ".join(" ".join(t for tag, v, t in rc.read(page).blocks if v).split())        # noqa: E731


def test_the_words_are_the_yaml():
    assert json.loads((SITE / "data" / "navigator.json").read_text()) == json.loads(json.dumps(NP.build()))


def test_every_use_and_its_limit_is_in_view():
    N, seen = NP.build(), view(PAGE)
    for u in N["uses"]:
        for k in ("title", "text", "limit"):
            assert u[k] in seen, (u["id"], k)


def test_what_does_not_work_from_the_page_is_said():
    seen = view(PAGE)
    for must in ("The Navigator never loads a board.", "No new design started from this page has got there unaided.", "Shown once, on one small public design.",
                 "It also added constraints nobody had asked for, and the page did not point them out. It now marks them, not yet tried live."):
        assert must in seen, must
    assert not re.search(r"saves? (?:time|money)|faster|in minutes", seen, re.I)


def test_each_picture_is_described_small_and_has_a_phone_version():
    for tag in re.findall(r"<picture>.*?</picture>", PAGE + HOME, re.S):
        assert re.search(r'alt="[^"]{40,}"', tag) and 'media="(max-width: 640px)"' in tag
        for f in re.findall(r'(?:src|srcset)="([^"]+)"', tag):
            assert (PUB / f).stat().st_size < NP.MOST_BYTES, f


def test_the_home_page_shows_one_picture_and_leads_to_the_page():
    assert HOME.count('class="shot"') == 1 and 'href="navigator.html">' + html.escape(NP.build()["home"]["label"]) in HOME
    assert HOME.index('id="navigator"') < HOME.index('id="progress"') < HOME.index('id="going"')               # brief 491: the habits left home


def test_home_and_the_navigator_page_agree_on_how_far_runs_have_got():
    """Briefs 478 and 482: a new design has reached a bitstream only from a terminal. Brief 491: home pictures the question form and says that no design has reached a bitstream from
    it; the change to a finished design, with its limit, is on the Navigator page alone."""
    for page in (HOME, PAGE):
        assert "The current form" in view(page)
    assert "No design has yet reached a bitstream from it." in view(PAGE) and "No design has yet reached" not in view(HOME)      # brief 510: the detail is on the Navigator page
    assert "wrote a bitstream, without help" in view(PAGE)
    assert "Runs started from a terminal have reached the bitstream, the file a board loads, without help. No new design started from this page has got there unaided." in view(PAGE)
