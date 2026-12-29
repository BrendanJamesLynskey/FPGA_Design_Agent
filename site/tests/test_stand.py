"""Brief 347: the "Where we stand" block and the fixed-set section of /results are read from committed data, never typed."""
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE))
import build  # noqa: E402
import stand  # noqa: E402

FIX = SITE / "tests" / "fixtures" / "stand_records"       # made from the record schema (results/333_rate_baseline/record_run.py), not copied from real records
EMPTY = SITE / "tests" / "fixtures" / "stand_records_none"


def _y():
    return yaml.safe_load((stand.DIR / "stand.yaml").read_text())


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


def test_no_figure_is_typed_in_the_prose():
    y = _y()
    for where in ("text", "rows"):
        for s in _strings(y[where]):
            if re.fullmatch(r"\d{4}-\d\d-\d\d", s) or " " not in s:
                continue                                      # an as_of date, a path or an anchor: one word, not prose
            stand._fill(where, s, {k: 1 for k in re.findall(r"\{(\w+)\}", s)})     # raises ContractError on a typed number


def test_a_typed_figure_is_refused():
    with pytest.raises(stand.ContractError):
        stand._fill("t", "12 of 34 runs passed", {})
    with pytest.raises(stand.ContractError):
        stand._fill("t", "{r_ok} of 34 runs passed", {"r_ok": 1})
    assert stand._fill("t", "{r_ok} of {r_total} reached the stage-9 pause on p6", {"r_ok": 1, "r_total": 2}).startswith("1 of 2")


def test_every_figure_row_reads_a_value():
    for r in _y()["rows"]:
        for k, v in r.items():
            if k.startswith("now") and not k.endswith("_none"):
                assert re.search(r"\{\w+\}", v), (r["id"], k, "a row's answer must hold at least one value placeholder")


def test_every_value_source_exists_and_every_claim_holds():
    y = _y()
    for k, v in y["values"].items():
        assert list(SITE.parent.glob(v["source"])), (k, v["source"])
    for c in y["claims"]:
        assert c["contains"] in (SITE.parent / c["source"]).read_text(), c["id"]


def test_data_file_is_current():
    assert json.loads((SITE / "data" / "stand.json").read_text()) == json.loads(json.dumps(stand.build()))


def test_one_row_per_requirement_in_the_plan_order():
    ids = [r["id"] for r in stand.build()["content"]["rows"]]
    assert ids == ["rate", "customer", "heldout", "board", "hard", "software"]


def test_no_records_says_in_progress_with_the_count(tmp_path):
    d = stand.build(tmp_path)
    s = d["content"]["set333"]
    assert s["state"] == "none" and s["summary"]["r_made"] == 0 and s["runs"] == []
    rate = d["content"]["rows"][0]
    assert "Not measured yet" in rate["now"] and "0 are recorded" in rate["now"] and rate["as_of"] is None
    assert "No dated record" in build_page(d, "index.html") or "No dated record" in stand_html(d)


def stand_html(d):
    import stand_page
    return stand_page.home(d["content"]) + stand_page.results(d["content"])


def build_page(d, name):
    data = build.load_data(None)
    data["stand"] = d
    pages, bad = build.build(SITE / "public", data)
    assert not bad, bad
    return pages[name]


def test_fixture_records_render_as_a_partial_set():
    d = stand.build(FIX)
    s = d["content"]["set333"]
    assert s["state"] == "partial"
    assert s["summary"]["r_made"] == 5 and s["summary"]["r_ok"] == 3 and s["summary"]["r_fail"] == 2
    assert s["summary"]["pilots_made"] == 4 and s["summary"]["dev_made"] == 1
    by = {(r["task"], r["run"]): r for r in s["runs"]}
    assert by[("p6_fixture_mux", 2)]["outcome"] == "Failed" and "turn budget" in by[("p6_fixture_mux", 2)]["reason"]
    b = by[("t1_fixture_task", 1)]
    assert "stage 9 visited more than 4 times" in b["reason"] and "bitstream_ila" in b["reason"] and b["grader"] == "4 of 4"
    assert by[("p1_fixture_a", 1)]["reason"] == "none" and by[("p1_fixture_a", 1)]["pause"]
    rows = {r["id"]: r for r in d["content"]["rows"]}
    assert "Not a rate yet" in rows["rate"]["now"] and "3 reached" in rows["rate"]["now"] and rows["rate"]["as_of"] == "31 December 2026"
    assert "1 of 2 recorded runs" in rows["hard"]["now"] and "highest stage visited in the first round was 8" in rows["hard"]["more"]
    pages = [build_page(d, "index.html"), build_page(d, "results.html")]
    assert "Requirement by requirement" in pages[1] and "Success rate on the fixed set, December" in pages[1]      # the rows moved to Results (brief 417)
    assert "t1_fixture_task" in pages[1] and "Benchmark hidden tests" in pages[1]
    # the November section stays, under its own dated heading
    assert re.search(r"Development tasks, [^<]+ to [^<]+</h2>", pages[1]) and "A score on tasks the agent has never seen" in pages[1]


def test_complete_set_gives_a_rate_with_an_interval(monkeypatch):
    real = stand.set_shape
    monkeypatch.setattr(stand, "set_shape", lambda y: dict(real(y), total=5))
    d = stand.build(FIX)
    assert d["content"]["set333"]["state"] == "done"
    now = d["content"]["rows"][0]["now"]
    assert now.startswith("3 of 5 runs passed")


def test_home_and_results_on_main_state_what_is_recorded():
    home = (SITE / "public" / "index.html").read_text()
    res = (SITE / "public" / "results.html").read_text()
    assert home.index('id="adds"') < home.index('id="progress"') < home.index('id="premise"')      # the aim, then what is not shown (briefs 436 and 478)
    for t in ("A request becomes a verified bitstream, reliably", "Scored on tasks the agent has never seen", "Hard designs"):
        assert t in res and t not in home
    assert 'id="set333"' in res and 'id="dev-nov"' in res


def test_board_row_reads_the_bringup_record_and_refuses_the_old_wording():
    """Brief 349: the board row follows the committed bring-up record; the old 'not yet run' wording is refused."""
    b = json.loads((SITE / "data" / "board.json").read_text())["agent_bringups"]
    assert b["n"] >= 1 and b["passed"] >= 1 and b["last"]["checks_ok"] == b["last"]["checks"]
    row = [r for r in stand.build()["content"]["rows"] if r["id"] == "board"][0]
    assert b["last"]["design"] in row["now"] and "not been run" not in row["now"] and "not yet run" not in row["now"]
    assert "is **not yet run**" not in (SITE.parent / "results/341_board_bringup/README.md").read_text()
    assert not any(c["contains"] == "is **not yet run**" for c in _y()["claims"])
    assert any(c["id"] == "board_run" for c in _y()["claims"])


def test_the_stricter_measure_and_the_scoring_faults_are_shown_with_the_rate():
    """Brief 370: the own-checks count is never shown without the hidden-test count, its interval and the caveats."""
    c = stand.build()["content"]
    s = c["set333"]["summary"]
    now, more = c["rows"][0]["now"], c["rows"][0]["more"]
    v = stand.build()["check"]["values"]                                # the counts in use are those scored again (brief 417)
    for need in (f'{v["r2_was"]} of {s["r_total"]} runs', f'only {v["r2_both_was"]} of {s["dev_made"]}', "not held-out"):
        assert need in now                                    # brief 409: the first line is short; the interval and caveats open under it
    assert "scoring faults" in more
    assert len(now.split()) <= 45
    res = (SITE / "public" / "results.html").read_text()
    # the first-published counts are said once on the whole page, with their ranges (brief 417)
    assert res.count("first published as") == 1 and not re.search(r"\bas first published", res) and "Wilson intervals on those counts" in res
    assert 'id="set333-both"' in res and "t2_qspi_sfdp" in res and "Two scoring faults" in res
    assert "in progress" not in res.split('<h2 id="set333">')[0]


def test_the_judgement_is_dated_first_on_the_page_and_reads_its_figures():
    d = stand.build()
    J = d["content"]["judgement"]
    v = d["check"]["values"]
    assert J["reviewed"] == stand.long_date(_y()["judgement"]["reviewed"])
    assert f'{v["r2_was"]} of {v["r_total"]}' in J["for_it"][0] and f'only {v["r2_both_was"]} passed' in J["against_it"][0]
    h = stand_html(d)
    assert h.index('id="judgement"') < h.index('id="stand"') and "not a measurement" in h and J["reviewed"] in h


def test_the_judgement_stops_the_build_when_its_evidence_has_moved():
    y, v = _y(), stand.build()["check"]["values"]
    stand.judgement(y["judgement"], v)
    for k in y["judgement"]["basis"]:
        with pytest.raises(stand.ContractError, match="reread it"):
            stand.judgement(y["judgement"], {**v, k: v[k] + 1})


def test_the_judgement_holds_no_typed_figure():
    j = {k: v for k, v in _y()["judgement"].items() if k not in ("basis", "reviewed")}
    for s in _strings(j):
        stand._fill("judgement", s, {k: 1 for k in re.findall(r"\{(\w+)\}", s)})


def test_the_held_out_sentence_is_the_same_on_every_page():
    """Brief 409: one sentence about held-out scoring, wherever it is told."""
    import html as h
    held = stand.build()["content"]["set333"]["text"]["held"]
    plain = lambda t: " ".join(h.unescape(t).split())                          # noqa: E731
    for name in ("index.html", "results.html", "evaluation.html", "questions.html", "why.html"):
        assert held in plain((SITE / "public" / name).read_text()), name
    assert held in plain((SITE.parent / "README.md").read_text())


def test_the_second_round_and_the_two_by_two_table_are_on_results():
    res = (SITE / "public" / "results.html").read_text()
    assert 'id="round2"' in res and "No gain was shown" in res and 'id="own-checks"' in res
    two = stand.dev_rows()
    for rows in two.values():
        t = stand.two_by_two(rows)
        assert sum(r["runs"] for r in t) == len(rows) and all(r["runs"] == r["all"] + r["not_all"] + r["none"] for r in t)
