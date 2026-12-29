"""Brief 457: the habits of a good engineering team with their states, drawn from one file that agrees with the records; and the ideas not yet tested."""
import html
import json
import re
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import ideas  # noqa: E402
import practices  # noqa: E402
import reader_check as rc  # noqa: E402

PUB = SITE / "public"


def view(name: str) -> str:
    return " ".join(" ".join(html.unescape(t) for _, v, t in rc.read((PUB / name).read_text()).blocks if v).split())


def test_the_data_is_the_yaml_checked_against_the_records():
    for name, mod in (("practices", practices), ("ideas", ideas)):
        assert json.loads((SITE / "data" / f"{name}.json").read_text()) == json.loads(json.dumps(mod.build())), name


def test_one_picture_on_why_gives_every_state_in_words_and_by_shape():
    P = practices.build()
    fig = re.search(r'<figure class="hmfig practices">.*?</figure>', practices.section(P), re.S)[0]
    assert (PUB / "why.html").read_text().count(fig) == 1
    home = (PUB / "index.html").read_text()                                    # brief 491: readers skimmed it on home, which now links to it
    assert 'id="practices"' not in home and 'href="why.html#practices"' in home
    for r in P["rows"]:
        assert fig.count(html.escape(f'{P["states"][r["state"]]["label"]}: {r["practice"]}. {r["does"]}')) == 2, r["id"]          # the wide and the narrow drawing
    for state in practices.STATES:
        n = sum(r["state"] == state for r in P["rows"])
        assert fig.count(f'class="b-{state}"') == 2 * n and fig.count(f'>{P["states"][state]["label"]}</text>') == (2 if n else 0)      # the key, once in each drawing; no empty band


def test_a_state_the_records_do_not_hold_stops_the_build(monkeypatch):
    state = {r["id"]: r["state"] for r in practices.build()["rows"]}
    practices.check_records(state)
    monkeypatch.setattr(practices, "ROUNDS", ("310_failed_pilots_rerun",))
    with pytest.raises(AssertionError):
        practices.check_records(state)


def test_each_idea_says_what_would_keep_it_and_what_would_end_it_and_home_leads_to_it():
    I = ideas.build()
    page = html.unescape((PUB / "ideas.html").read_text())
    assert I["lede"] in view("ideas.html") and len(I["ideas"]) <= 8
    for i in I["ideas"]:
        assert f'id="{i["id"]}"' in page and all(i[k] in page for k in ideas.FIELDS), i["id"]
        assert i["line"] in view("ideas.html")
    home = (PUB / "index.html").read_text()
    for i in (i for i in I["ideas"] if i.get("home")):
        assert i["home"] in view("index.html") and "dropped if" in i["home"], i["id"]
    assert 'href="ideas.html"><strong>Ideas not yet tested' in home and home.index('id="going"') < home.index('id="next-step"')


def test_the_second_vendor_is_an_aim_without_a_result():
    for name in ("why.html", "ideas.html"):
        page = html.unescape((PUB / name).read_text())
        assert "MAX 10 family" in page and "No result of FPGA Force's agents is claimed for it." in page and "Quartus" not in view(name)
