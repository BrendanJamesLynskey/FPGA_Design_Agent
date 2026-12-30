"""Brief 436: the home page states the aim and its limits in words; the figures stand on Results; the next measurement's place is ready and hidden."""
from __future__ import annotations

import html
import json
import re
import statistics
import sys
from pathlib import Path

import pytest
import yaml

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
sys.path.insert(0, str(SITE))
import aims  # noqa: E402
import home  # noqa: E402
import reader_check as rc  # noqa: E402
import short  # noqa: E402
import stand  # noqa: E402
import stand_page  # noqa: E402

PUB = SITE / "public"


def view(name: str) -> str:
    return " ".join(" ".join(html.unescape(t) for _, v, t in rc.read((PUB / name).read_text()).blocks if v).split())


def test_no_figure_is_in_view_on_the_home_page():
    assert not re.findall(r"\d+", view("index.html"))


def test_the_first_screen_says_that_it_does_not_work_reliably_yet():
    page = (PUB / "index.html").read_text()
    hero = page[page.index('<section class="hero">'):page.index('id="shown"')]                # from 30 December the statement stands below the know-how and the Navigator
    D, W = home.build()["adds"], home.build()["progress"]                          # brief 478, less the aim's own sentence (brief 491, for length; the headline and its first line state the aim): the idea, then the one statement "Work in progress"
    for t in (D["heading"], D["link"], W["who"], *(x["text"] for x in [*D["points"], *W["points"]])):
        assert html.escape(t) in hero, t
    assert "This is a work in progress." in page[page.index('<section class="hero">'):page.index("</section>")]   # the owner, 29 December: said at the top
    assert "poor requirements capture is the root cause" in hero
    assert "acts as a specialist FDE" in D["link"] and "FPGA Force is aimed at requirements capture and verification." in hero and "That it is reliable: a design can pass its own checks and still be wrong." in view("index.html")
    assert hero.count("results.html") == 1
    assert not re.search(r"frontier|open[- ]weights?|smaller model|\b(?:is|makes it) (?:more )?dependable", view("index.html"), re.I)


def test_each_aim_says_what_exists_and_what_is_not_shown():
    A = aims.build()
    assert A == json.loads((SITE / "data/aims.json").read_text())
    t, page = view("why.html"), html.unescape((PUB / "why.html").read_text())
    assert A["intro"] in t and 'href="why.html#aims"' in (PUB / "index.html").read_text()
    for a in A["aims"]:                                                        # brief 478: how far in view; what exists and what is missing in the drawer
        assert a["title"] in t and f"So far: {a['so_far']}" in t, a["id"]
        assert a["today"] in page and a["not_shown"] in page, a["id"]


def test_the_know_how_idea_is_marked_as_untested():
    """Brief 482: an idea in view, with its mark; smaller models have not been tried."""
    (a,) = [a for a in aims.build()["aims"] if a.get("idea")]
    assert a["id"] == "knowledge" and f'{a["idea_mark"]} {a["idea"]}' in view("why.html")
    assert a["idea_mark"].startswith("An idea, not tested") and "smaller models have not been tried" in a["idea_mark"]


def test_no_page_puts_a_second_engineer_in_between():
    """Brief 482 (the author's correction): an FPGA engineer uses FPGA Force directly."""
    for p in PUB.glob("*.html"):
        assert "engineer who works with the customer" not in html.unescape(p.read_text()), p.name


def test_the_public_files_behind_the_aims_still_say_so():
    read = lambda p: (ROOT / p).read_text()                                    # noqa: E731
    assert "One request has gone through it with a live model" in read("docs/hier_method.md") and "default off" in read("docs/hier_method.md")
    assert "ASYNC_RESET_QUESTION" in read("agent/graph/interview.py")
    assert re.search(r"latch", read("docs/design_standards.md"), re.I)
    assert (ROOT / "docs/requirements_readiness.md").exists() and (ROOT / "docs/reuse.md").exists()


def test_the_figures_in_short_are_the_records():
    S = short.build()
    assert S == json.loads((SITE / "data/short.json").read_text())
    v = S["values"]
    for n, folder in enumerate(short.RUNS, 1):
        recs = [json.loads(p.read_text()) for p in (ROOT / folder).glob("*/run_record.json")]
        assert len(recs) == v["runs"]
        assert v[f"usd{n}"] == f'{statistics.median(r["plan_cost_estimate_usd"] for r in recs):.2f}'
        t = stand.two_by_two(stand.dev_rows()[n])
        assert v[f"hid{n}"] == sum(r["all"] for r in t)
    seen = view("results.html")
    for f in S["figures"]:
        assert f'{f["n"]} {f["text"]}' in seen
    assert "not a bill" in seen and S["measure"] in seen and S["corrected"] in seen


def test_the_next_measurement_is_hidden_until_it_is_switched_on():
    y = yaml.safe_load((SITE / "stand/stand.yaml").read_text())["first_measurement"]
    if not y["show"]:
        assert stand.build()["content"]["first_measurement"] is None
        for name in ("results.html", "evaluation.html"):
            assert 'id="newest-measurement"' not in (PUB / name).read_text()
    vals = stand.build()["check"]["values"]
    with pytest.raises(stand.ContractError):
        stand.first_measurement({**y, "show": True, "outcome": "reached", "record": None}, vals)
    kept = "results/419_hidden_specs/kept_designs.json"                      # any public record serves to try the wording
    m = {**y, "show": True, "record": "results/361_rate_round2/README.md",
         "values": {k: {"source": kept, "expr": f"get:{f}"} for k, f in (("fm_ok", "fail_new_or_rewritten"), ("fm_made", "designs"), ("fm_date", "date"))}}
    for outcome in ("reached", "not_separable", "missed"):
        M = stand.first_measurement({**m, "outcome": outcome}, vals)
        out = html.unescape(stand_page.first_measurement({"first_measurement": M}))
        assert y["outcomes"][outcome] in out and f'{vals["a_all_was"]} and {vals["a_all_now"]} of {vals["dev_made"]}' in out and "{" not in out
    with pytest.raises(stand.ContractError):
        stand.first_measurement({**m, "outcome": "better"}, vals)


def test_no_page_gives_a_label_that_no_design_has_earned():
    for p in PUB.glob("*.html"):
        assert "verified by construction" not in p.read_text().lower(), p.name
