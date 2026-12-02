"""Brief 265: the checkpoint table and figure on the agent page are generated from agent/graph/bus.py, and the measured table from the committed records."""
import json
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE))
sys.path.insert(0, str(SITE.parent))
import build  # noqa: E402
import separation  # noqa: E402
from agent.graph import bus as B  # noqa: E402


def _page():
    pages, bad = build.build(SITE / "public", build.load_data(None))
    assert not bad
    return pages["agent.html"]


def test_data_is_current():
    got = json.loads((SITE / "data" / "separation.json").read_text())["concurrency"]
    assert got == json.loads(json.dumps(separation.concurrency()))


def test_table_equals_the_bus_matrix_recomputed():
    page = _page()
    t = re.search(r'id="concurrency".*?<table class="sepmx">(.*?)</table>', page, re.S).group(1)
    heads = re.findall(r'<th scope="col">(.*?)</th>', t)
    assert heads[1:] == [separation.ACTOR_LABELS[a] for a in B.ACTORS]
    words = {"sees it": "full", "ids only": "meta", "no": "none"}
    mx = B.matrix()
    rows = re.findall(r"<tr><th scope=\"row\"><code>(.*?)</code>.*?</th>(.*?)</tr>", t, re.S)
    assert [k for k, _ in rows] == list(B.KINDS)
    for kind, cells in rows:
        got = [words[c] for c in re.findall(r"<td[^>]*>(.*?)</td>", cells)]
        assert got == [mx[kind][a] for a in B.ACTORS], kind


def test_figure_kinds_exist_and_each_row_is_posted_by_its_lane():
    lane_posters = {"flow_before": {"requirements", "flow"}, "verification": {"modeller", "verifier"}, "design": {"designer"}, "flow_after": {"designer", "flow"}}
    for rid, _label, kinds in separation.FIGURE_ROWS:
        for k in kinds:
            assert k in B.KINDS and set(B.KINDS[k].posters) & lane_posters[rid], (rid, k)
    page = _page()
    for _rid, _label, kinds in separation.FIGURE_ROWS:
        for k in kinds:
            assert k.replace("_", " ") in page


def test_measured_numbers_are_the_records():
    m = separation.measured()
    page = _page()
    if m is None:
        assert "<h3>Measured</h3>" not in page.split('id="concurrency"')[1]
        return
    for x in m["pairs"]:
        for v in (x["seq_wall_s"], x["conc_wall_s"], x["seq_cost"], x["conc_cost"]):
            assert f"<td>{v}</td>" in page
    assert f'role-wall breaches: {m["breaches"]}' in page
