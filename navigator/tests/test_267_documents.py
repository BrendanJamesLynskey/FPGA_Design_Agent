"""Brief 267: the Navigator's view of the generated documents and the approve action. No model, no process; a fake run directory in tmp."""

from __future__ import annotations

import json
import shutil
from urllib.parse import parse_qs

import pytest

from agent.graph import gendocs as G
from agent.tests.test_267_documents import design  # noqa: F401  (a fixture: a small design folder with every record)
from navigator.tests.test_103_navigator import make_app
from navigator.tests.test_182_navigator_s3 import fake_run


@pytest.fixture()
def run(tmp_path, design):  # noqa: F811
    runs = tmp_path / "runs"
    rd = fake_run(runs, finished=True)
    shutil.copytree(design, rd / "t1", dirs_exist_ok=True)
    for k in G.KINDS:
        G.generate(rd / "t1", k)
    app, _ = make_app(tmp_path, runs=runs)
    return app, rd.name, rd / "t1"


def get(app, path, **q):
    st, _ct, body, _h = app.api(path, {k: [v] for k, v in q.items()})
    return st, json.loads(body)


def post(app, body):
    st, _ct, out, _h = app.post("/api/run/approve_doc", body)
    return st, json.loads(out)


def test_the_run_lists_its_three_documents_with_their_status(run):
    app, rid, _ = run
    st, d = get(app, "/api/live/docs", id=rid)
    assert st == 200 and [x["kind"] for x in d["documents"]] == list(G.KINDS)
    assert all(x["status"] == "generated, not approved" and x["problems"] == [] and x["version"] for x in d["documents"])
    assert d["summary"]["requirements_frozen_by_user"] is False
    assert "freeze" in d["documents"][0]["what_approval_means"] and "advisory" in d["documents"][1]["what_approval_means"]


def test_the_view_is_plain_string_blocks_with_the_tables_and_the_page_sets_no_html(run):
    app, rid, des = run
    st, v = get(app, "/api/live/doc", id=rid, doc="design_spec")
    assert st == 200 and v["version"] and {b["k"] for b in v["blocks"]} >= {"h", "table", "ul"} and "html" not in v
    assert get(app, "/api/live/doc", id=rid, doc="nonsense")[0] == 404 and get(app, "/api/live/docs", id="no-such-run")[0] == 404


def test_approving_records_the_name_and_the_version_and_freezes_the_requirements(run):
    app, rid, des = run
    ver = G.current_version(des, "requirements")
    body = {"id": rid, "doc": "requirements", "name": "Sam Lee", "version": ver, "confirm": "approve"}
    st, r = post(app, body)
    assert r["ok"] is True and r["frozen"] is True and r["approved"]["by"] == "Sam Lee" and r["approved"]["version"] == ver
    assert f"Status: approved by Sam Lee on " in (des / G.FILES["requirements"]).read_text()
    st, d = get(app, "/api/live/docs", id=rid)
    assert d["documents"][0]["approved"] is True and d["summary"]["requirements_frozen_by_user"] is True
    assert (des / "build" / "requirements" / "user_freeze.json").is_file()


def test_an_approval_of_a_version_the_page_did_not_show_or_without_a_name_or_confirmation_is_refused(run):
    app, rid, des = run
    ok = {"id": rid, "doc": "verification_plan", "name": "Sam", "version": G.current_version(des, "verification_plan"), "confirm": "approve"}
    for bad, why in (({"version": "000000000000"}, "changed since"), ({"name": " "}, "type your name"), ({"confirm": "yes"}, "confirmation"), ({"doc": "x"}, "pick one"),
                     ({"extra": 1}, "fields this action does not take")):
        st, r = post(app, {**ok, **bad})
        assert r["ok"] is False and why in r["refused"], (bad, r)
    assert not (des / G.APPROVALS).exists()
    st, r = post(app, {**ok, "id": "not-a-run"})
    assert r["ok"] is False and "pick a run" in r["refused"]


def test_a_document_that_fails_its_gate_cannot_be_approved(run):
    app, rid, des = run
    p = des / G.FILES["design_spec"]
    p.write_text(p.read_text().replace("| M1 | LUTs | 12 |", "| M1 | LUTs | 13 |"))
    st, d = get(app, "/api/live/docs", id=rid)
    assert d["documents"][2]["problems"]
    st, r = post(app, {"id": rid, "doc": "design_spec", "name": "Sam", "version": G.current_version(des, "design_spec"), "confirm": "approve"})
    assert r["ok"] is False and "gate" in r["refused"] and not (des / G.APPROVALS).exists()


def test_the_static_page_has_the_documents_panel_and_the_route_is_a_fixed_post_route():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "static" / "app.js").read_text()
    assert "/api/run/approve_doc" in js and "docsPanel" in js and "Approve this version" in js
