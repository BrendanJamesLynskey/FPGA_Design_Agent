"""Brief 454: /how and /results show one table of the checks the measured runs ran, from one data file that agrees with the records."""
import json
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import what_ran  # noqa: E402

PUB = SITE / "public"


def test_the_data_is_the_yaml_checked_against_the_records():
    assert json.loads((SITE / "data" / "what_ran.json").read_text()) == json.loads(json.dumps(what_ran.build()))


def test_one_table_on_both_pages():
    table = what_ran.section(json.loads((SITE / "data" / "what_ran.json").read_text()))
    body = table[table.index('<div class="tablewrap'):]          # the heading is moved into a drawer's summary on how.html
    for page in ("how.html", "results.html"):
        assert (PUB / page).read_text().count(body) == 1, page


def test_no_check_is_named_for_the_measured_runs_that_they_did_not_run():
    rows = json.loads((SITE / "data" / "what_ran.json").read_text())["rows"]
    for r in rows:
        unrun = any(w in r["check"] for w in ("Formal", "Coverage", "Mutation"))
        assert r["measured"].startswith("No." if unrun else "Yes"), r["check"]
    assert "tools, sims, formal" not in (PUB / "why.html").read_text()
