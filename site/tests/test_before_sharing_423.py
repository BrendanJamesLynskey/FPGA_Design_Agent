"""Brief 423: what the site says of its size, of the benchmark's own faults and of the newest changes."""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
sys.path.insert(0, str(SITE))
import short  # noqa: E402
import stand  # noqa: E402


def text(name: str) -> str:
    page = (SITE / "public" / name).read_text()
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", page))).split())


def test_no_page_says_that_the_held_out_tasks_were_never_tried():
    stale = re.compile(r"none has been scored|none has been run|no held-out evaluation of FPGA Force has been run|before any result was looked at", re.I)
    for p in [*sorted((SITE / "public").glob("*.html")), ROOT / "README.md"]:
        assert not stale.search(" ".join(html.unescape(p.read_text()).split())), p.name


def test_the_strip_reads_its_figures_and_says_that_size_is_not_success():
    x = short.build()["built"]
    v = x["values"]
    assert v["runs"] == sum(len(list((ROOT / r).glob("*/run_record.json"))) for r in short.RUNS) and v["runs"] > 0
    assert v["merged"] == len(set(json.loads((SITE / "home/merged_changes.json").read_text())["merged"]))
    t = text("results.html")
    assert x["note"] in t and "not how well it does" in x["note"]
    for f in x["figures"]:
        assert f'{f["n"]} {f["text"]}' in t
    assert x["catch"] in t and "after those faults were known" in x["catch"]


def test_a_matrix_job_counts_once_for_each_value_and_a_filtered_one_is_refused(tmp_path):
    p = tmp_path / "ci.yml"
    y = {"on": {"pull_request": None}, "jobs": {"a": {}, "b": {"strategy": {"matrix": {"part": [1, 2, 3]}}}}}
    p.write_text(yaml.safe_dump(y))
    assert short.ci_checks(p) == 4
    y["jobs"]["b"]["strategy"]["matrix"]["exclude"] = [{"part": 1}]
    p.write_text(yaml.safe_dump(y))
    with pytest.raises(AssertionError):
        short.ci_checks(p)


def test_a_figure_without_the_strict_test_stands_beside_not_rescored():
    v = stand.build()["check"]["values"]
    pair = f'{v["a_was"]} and {v["a_now"]} of'
    for name in ("results.html", "index.html", "evaluation.html", "changes.html"):
        for s in re.split(r"(?<=[.!?]) ", text(name)):
            if pair in s:
                assert "not rescored" in s, (name, s)
    assert pair in text("results.html")


def test_the_gain_from_one_correction_never_stands_without_the_effect_of_all():
    """The elevator's correction alone raises both counts; all of them together lower both. Counted from the kept designs and the two rounds."""
    v, both = stand.build()["check"]["values"], stand.corrected_both()
    assert (both[1]["was"], both[2]["was"]) == (v["r2_both_was"], v["r2_both"])
    assert all(b["now"] == b["was"] + len(b["came"]) - len(b["went"]) for b in both.values())
    assert both[1]["came"] == both[2]["came"] == ["t1_elevator_fsm"]
    assert (v["a_was"], v["a_now"]) == (both[1]["was"] + 1, both[2]["was"] + 1)
    whole = f'{both[1]["now"]} and {both[2]["now"]}'
    alone = f'{v["a_was"]} and {v["a_now"]} of'
    said = [s for s in re.split(r"(?<=[.!?]) ", text("results.html")) if alone in s]
    assert said and all(f"it would be {whole}" in s and "not rescored" in s for s in said)
    assert f"it would be {whole}" in (ROOT / "benchmark/AMENDMENTS.md").read_text()
    assert f"{whole} of 16" in (ROOT / "results/419_hidden_specs/README.md").read_text()


def test_the_audit_and_the_causes_of_round_two_are_on_results():
    t, v = text("results.html"), stand.build()["check"]["values"]
    assert "Was the benchmark itself right?" in t and f'In {v["a_against"]} of {v["a_tasks"]} tasks' in t
    rows = yaml.safe_load((SITE / "stand/stand.yaml").read_text())["audit"]["rows"]
    assert len(rows) == v["a_against"]
    record = (ROOT / "results/419_hidden_specs/README.md").read_text()
    for r in rows:
        assert re.search(r"\((\w+)\)", r["task"]).group(1) in record
    assert v["f_flow"] + v["f_open"] == v["f_own"] and "What went wrong in the second round?" in t


def test_the_kept_designs_record_adds_up():
    k = json.loads((ROOT / "results/419_hidden_specs/kept_designs.json").read_text())
    assert k["designs"] == len(k["rows"])
    assert k["fail_new_or_rewritten"] == sum(bool(set(r["failed"]) & set(k["new_or_rewritten"])) for r in k["rows"])


def test_each_of_the_newest_changes_says_whether_a_live_run_has_used_it():
    c = json.loads((SITE / "data/changes.json").read_text())["content"]
    g = c["groups"][0]
    assert g["id"] == "newest" and all(re.match(r"(Yes|No|Partly)\b", i["live"]) for i in g["items"])
    covered = {r["pr"] for r in c["rows"]}
    assert set(range(504, 545)) <= covered
