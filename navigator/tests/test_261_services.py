"""Brief 261: the Navigator's choice of services. The argv is built from fields looked up in lists the service builds (the inputs area), tested for all 8 combinations;
a bad folder, a service that is on with an artefact given, or a missing artefact is refused with its reason and starts nothing."""

from __future__ import annotations

import itertools

import pytest

from agent.graph import services as SV
from navigator import runctl as R
from navigator.tests.test_103s2_navigator import MODELS, FakeRunner, FakeSpawner, env  # noqa: F401  (env is a fixture)

BASE = {"kind": "given", "board": "nexys_a7_100t", "harness": "claude_code", "model": "claude-sonnet-5-5", "effort": "medium", "arms": ["H1"], "max_usd": 2, "confirm": "start"}


@pytest.fixture()
def rc(env):
    root = env["tmp"] / "repo"
    inp = root / "inputs" / "u"
    (inp / "rtl").mkdir(parents=True)
    (inp / "rtl" / "m.sv").write_text("module m(); endmodule\n")
    (inp / "tests").mkdir()
    (inp / "tests" / "bench.py").write_text("x = 1\n")
    (inp / "none").mkdir()
    (inp / "spec.md").write_text("# spec\n")
    (inp / "spec.yaml").write_text("name: m\n")
    (inp / "notrtl").mkdir()
    (inp / "notrtl" / "readme.txt").write_text("x")
    sp = FakeSpawner()
    r = R.RunControl(root, env["handoff"], env["runs"], FakeRunner(env["handoff"], 40), env["state"], lambda: MODELS, spawner=sp)
    r.sp = sp
    return r


def req(svc, **kw):
    body = {**BASE, "services": {s: s in svc for s in SV.SERVICES}}
    if "req" in svc:
        body["spec_file"] = "u/spec.md"
    if "req" not in svc:
        body["given_spec"] = "u/spec.md"
    if "design" not in svc:
        body["given_rtl"] = "u/rtl"
    if "verif" not in svc:
        body["given_tests"] = "u/tests"
    body.update(kw)
    return body


def combos():
    for r in itertools.product((True, False), repeat=3):
        yield tuple(s for s, on in zip(SV.SERVICES, r) if on)


def val(argv, flag):
    return argv[argv.index(flag) + 1] if flag in argv else None


@pytest.mark.parametrize("svc", list(combos()))
def test_argv_for_each_of_the_eight_combinations(rc, svc):
    argv, summary = rc.build(req(svc))
    assert argv[1:4] == ["-m", "agent", "run"]
    assert val(argv, "--services") == (",".join(svc) or "none")
    assert (argv[4] == "inputs/u/spec.md") == ("req" in svc)                      # the positional spec only when requirements capture is on
    assert (val(argv, "--given-spec") == "inputs/u/spec.md") == ("req" not in svc)
    assert (val(argv, "--given-rtl") == "inputs/u/rtl") == ("design" not in svc)
    assert (val(argv, "--given-tests") == "inputs/u/tests") == ("verif" not in svc)
    assert val(argv, "--stop-after") == ("2" if "design" not in svc else str(R.NAV_STOP_AFTER))
    assert val(argv, "--interview") == ("on" if "req" in svc else "off") and ("--no-shell" in argv) == ("design" not in svc or "verif" not in svc)
    assert summary["services"] == list(svc) and summary["what"] and "--allow-fable" not in argv
    assert not any(a.startswith("/") and "inputs" in a for a in argv)                     # no absolute browser path reaches the command


def test_the_verify_existing_rtl_workflow_is_the_req_verif_combination(rc):
    argv, s = rc.build(req(("req", "verif")))
    assert val(argv, "--services") == "req,verif" and "locked and never edited" in s["what"]


@pytest.mark.parametrize("field,value,word", [
    ("given_rtl", "u/notrtl", "choose given_rtl"), ("given_rtl", "../../etc", "choose given_rtl"), ("given_rtl", "/etc", "choose given_rtl"), ("given_rtl", "u/rtl/m.sv", "choose given_rtl"),
    ("given_rtl", "u/missing", "choose given_rtl"), ("given_rtl", "", "choose given_rtl"), ("given_rtl", None, "choose given_rtl"), ("given_rtl", ["u/rtl"], "choose given_rtl")])
def test_a_bad_rtl_folder_is_refused_and_nothing_starts(rc, field, value, word):
    r = rc.start(req(("req", "verif"), **{field: value}))
    assert r["started"] is False and word in r["refused"] and not rc.sp.calls


def test_a_service_that_is_on_with_an_artefact_given_is_refused(rc):
    r = rc.start(req(("req", "verif"), given_spec="u/spec.md"))
    assert r["started"] is False and "service is on" in r["refused"] or "turn req off" in r["refused"]
    r = rc.start(req(SV.SERVICES, given_rtl="u/rtl"))
    assert r["started"] is False and "turn design off" in r["refused"]
    r = rc.start(req(("design",), spec_file="u/spec.md"))
    assert r["started"] is False and "requirements service is off" in r["refused"]


def test_a_missing_artefact_names_what_the_user_must_supply(rc):
    body = req(("req", "verif"))
    del body["given_rtl"]
    r = rc.start(body)
    assert r["started"] is False and "design service is off" in r["refused"] and "--given-rtl" in r["refused"]
    body = req(("req", "design"))
    del body["given_tests"]
    assert "verif service is off" in rc.start(body)["refused"]


def test_the_services_object_and_other_fields_are_validated(rc):
    for bad in (None, "req", {"req": True}, {"req": 1, "design": True, "verif": True}, {"req": True, "design": True, "verif": True, "x": True}):
        assert "services must be" in rc.start({**BASE, "services": bad})["refused"]
    assert "board" in rc.start(req(("req", "verif"), board="nope"))["refused"]
    assert "arms" in rc.start(req(("req", "verif"), arms=["H5"]))["refused"]
    assert "verif_level" in rc.start(req(("req", "verif"), verif_level="V9"))["refused"]
    assert not rc.sp.calls


def test_an_empty_test_folder_is_accepted_and_means_unverified(rc):
    argv, _ = rc.build(req(("req", "design"), given_tests="u/none"))
    assert val(argv, "--given-tests") == "inputs/u/none"


def test_the_options_list_what_is_in_the_inputs_area_and_say_what_each_off_switch_needs(rc):
    o = rc.options()
    assert o["inputs"]["rtl"] == ["u/rtl"] and "u/spec.md" in o["inputs"]["specs"] and "u/none" in o["inputs"]["tests"] and o["inputs_dir"] == "inputs"
    assert set(o["services"]["supply"]) == set(SV.SERVICES) and "locked" in o["services"]["supply"]["design"]


def test_a_started_run_records_what_it_will_do(rc):
    r = rc.start(req(("req", "verif")))
    assert r["started"], r
    s = r["record"]["summary"]
    assert s["services"] == ["req", "verif"] and s["given"] == {"rtl": "u/rtl"} and "simulation only" in s["hardware"]
    assert rc.sp.calls[0]["argv"][-1] != "--allow-fable"


def test_the_stage_map_names_skipped_services_given_locked_and_the_verification_label(tmp_path):
    import json
    from navigator import stagemap as SM
    rd = tmp_path / "r1"
    d = rd / "m"
    (d / "build" / "services").mkdir(parents=True)
    (d / "build" / "findings").mkdir(parents=True)
    (d / "build" / "services" / "services.json").write_text(json.dumps({"services": ["req", "design"], "verification_label": "thinly verified: 2 of 16 requirements exercised"}))
    (d / "build" / "findings" / "findings.json").write_text(json.dumps({"counts": {"rtl_bug": 0, "test_fault": 3, "spec_gap": 0, "rtl_error": 0}}))
    b = SM._services_block(rd, {"name": "m"})
    assert b["off"] == ["verif"] and b["labels"] == {} and b["verification"].startswith("thinly verified: 2 of 16") and b["findings"] == "3 test_fault"
    (d / "build" / "services" / "services.json").write_text(json.dumps({"services": ["req", "verif"]}))
    b = SM._services_block(rd, {"name": "m"})
    assert b["off"] == ["design"] and set(b["labels"]) == {"1", "2"} and all("given (locked)" in v for v in b["labels"].values())
    assert SM._services_block(rd, {"name": "../x"}) is None and SM._services_block(tmp_path / "none", {"name": "m"}) is None
