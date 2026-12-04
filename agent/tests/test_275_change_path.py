"""Brief 275: a change request's attachments are readable by every role (and only inside the design), the handover checker accepts a number from the
run's own resource record and still refuses an invented one, and `resume --no-shell`. No model, no Vivado."""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest

from agent import __main__ as M
from agent.core.security import PathJail, SecurityError
from agent.graph import pickup as P
from agent.graph import roles as R
from agent.tests.test_273_resume_path import C14, REC, _partial, stage2_run  # noqa: F401  (fixture)
from flow import handover as H

ROOT = H.ROOT
ALL_ROLES = ("clarify", "model", "tests", "rtl")


def _jail(design: Path) -> PathJail:
    return PathJail(design)


def _design(tmp_path: Path) -> Path:
    d = tmp_path / "d"
    (d / "docs" / "notes").mkdir(parents=True)
    (d / "rtl").mkdir()
    (d / "spec.md").write_text("# s\n")
    (d / "rtl" / "top.sv").write_text("module top; endmodule\n")
    (d / "docs" / "notes" / "suggestion.diff").write_text("--- a\n+++ b\n")
    return d


# --- item 1: attachments ----------------------------------------------------------------------------------------------

def test_the_cause_before_the_fix(tmp_path) -> None:
    """The role read lists name only the role's own inputs: a file under docs/notes/ was refused to three roles, and read by the Designer (read '*')."""
    d = _design(tmp_path)
    for role in ("clarify", "model", "tests"):
        with pytest.raises(SecurityError):
            R.RoleJail(_jail(d), role).resolve("docs/notes/suggestion.diff")
    R.RoleJail(_jail(d), "rtl").resolve("docs/notes/suggestion.diff")


def test_attach_copies_into_change_inputs_and_every_role_can_read_it(tmp_path) -> None:
    d = _design(tmp_path)
    src = tmp_path / "outside" / "why.diff"
    src.parent.mkdir()
    src.write_text("the diff\n")
    got = P.attach_inputs(d, [src], "make it smaller")
    assert got == ["docs/change_inputs/why.diff"]
    for role in ALL_ROLES:
        j = R.RoleJail(_jail(d), role)
        assert j.resolve(got[0]).read_text() == "the diff\n"
        with pytest.raises(SecurityError):                       # read-only for every role
            j.resolve(got[0], write=True)


def test_nothing_outside_the_design_becomes_readable(tmp_path) -> None:
    d = _design(tmp_path)
    secret = tmp_path / "outside.txt"
    secret.write_text("secret")
    P.attach_inputs(d, [secret], None)
    (d / "docs" / "change_inputs" / "link").symlink_to(secret)       # a link planted in the folder still resolves outside: refused
    for role in ALL_ROLES:
        j = R.RoleJail(_jail(d), role)
        for bad in ("../outside.txt", str(secret), "docs/change_inputs/link", "docs/change_inputs/../../../outside.txt", "~/x"):
            with pytest.raises(SecurityError):
                j.resolve(bad)
    with pytest.raises(P.PickupError):
        P.attach_inputs(d, [tmp_path / "missing.txt"], None)
    with pytest.raises(P.PickupError):
        P.attach_inputs(d, [tmp_path], None)                          # a directory is not a file
    # the attachment is a copy of the bytes: a symlink given to --attach leaves no link behind
    ln = tmp_path / "ln.txt"
    ln.symlink_to(secret)
    P.attach_inputs(d, [ln], None)
    assert not (d / "docs" / "change_inputs" / "ln.txt").is_symlink()


def test_a_design_file_named_in_the_request_is_attached_only_from_docs_notes(tmp_path) -> None:
    d = _design(tmp_path)
    got = P.attach_inputs(d, None, "Adopt docs/notes/suggestion.diff, and see rtl/top.sv and spec.md")
    assert got == ["docs/change_inputs/suggestion.diff"]                # RTL and spec are not auto-attached (blind roles)
    assert P.attach_inputs(d, None, "nothing named here") == []
    assert not (d / "docs" / "change_inputs").exists()                  # an earlier resume's attachments are cleared


def test_same_name_twice_is_kept_apart(tmp_path) -> None:
    d = _design(tmp_path)
    a, b = tmp_path / "a" / "n.txt", tmp_path / "b" / "n.txt"
    for p, t in ((a, "A"), (b, "B")):
        p.parent.mkdir()
        p.write_text(t)
    assert P.attach_inputs(d, [a, b], None) == ["docs/change_inputs/n.txt", "docs/change_inputs/n_2.txt"]


def test_resume_attach_reaches_every_role_with_the_request_naming_it(stage2_run, tmp_path, monkeypatch, capsys) -> None:
    from agent.graph import run as gr
    d = _partial(stage2_run)
    att = tmp_path / "planner_note.diff"
    att.write_text("--- x\n+++ y\n")
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    monkeypatch.setattr("agent.access.require_or_exit", lambda *a, **k: None)
    seen = {}

    def fake_drive(graph, rt, config, state, replies):
        seen["state"] = state
        seen["design"] = Path(rt.design)
        seen["jails"] = {r: R.RoleJail(PathJail(Path(rt.design)), r) for r in ALL_ROLES}
        return {"status": "stopped"}
    monkeypatch.setattr(M, "_drive", fake_drive)
    monkeypatch.setattr(M, "drive_exit", lambda s: 0)
    try:
        rc = M.main(["resume", str(d), "Rename the internal accumulator signal", "--attach", str(att)])
        assert rc == 0, capsys.readouterr().err[-800:]
        want = "docs/change_inputs/planner_note.diff"
        assert want in seen["state"]["note"]
        for role, lines in (seen["state"].get("owners") or {}).items():
            assert all(want in x for x in lines), role
        for role, j in seen["jails"].items():
            assert j.resolve(want).is_file(), role
        rd = next(p for p in runs.iterdir() if p.is_dir())
        assert json.loads((rd / "resume.json").read_text())["change_inputs"] == [want]
    finally:
        shutil.rmtree(runs, ignore_errors=True)


# --- item 2: the handover checker -------------------------------------------------------------------------------------

def _with_resource_record(run: Path, d: Path, value: int, where: str = "build") -> None:
    p = (d / "build" / "b1" / "run.json") if where == "build" else (run / "extra" / "run.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"design": "x", "scope_anon_peak_mib": value, "vivado_version": "2026.1", "wall_s": 61.5}))


def _phrase_errors(d: Path, phrase: str) -> list[str]:
    h = H.load(d)
    h["summary"] = phrase
    errs, _ = H.problems(d, h)
    return [e for e in errs if "number" in e and "not in a cited record" in e]


def test_a_number_from_the_runs_own_resource_record_is_accepted(stage2_run) -> None:
    d = _partial(stage2_run)
    assert _phrase_errors(d, "Implementation used a peak memory 2079 MiB and ran 61.5 s.")      # before: both refused (no record yet)
    _with_resource_record(stage2_run, d, 2079)
    assert _phrase_errors(d, "Implementation used a peak memory 2079 MiB and ran 61.5 s.") == []


def test_a_number_in_no_record_is_still_refused(stage2_run) -> None:
    d = _partial(stage2_run)
    _with_resource_record(stage2_run, d, 2079)
    errs = _phrase_errors(d, "Implementation used a peak memory 2080 MiB.")
    assert errs and "2080" in errs[0]


def test_a_record_a_role_could_write_does_not_vouch(stage2_run) -> None:
    d = _partial(stage2_run)
    p = d / "rtl" / "run.json"                                     # inside the design, outside build/: written by a role, never a record
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"scope_anon_peak_mib": 2079}))
    assert _phrase_errors(d, "peak memory 2079 MiB")


def test_a_human_handover_gets_no_such_vouching(stage2_run) -> None:
    d = _partial(stage2_run)
    _with_resource_record(stage2_run, d, 2079)
    h = H.load(d)
    h["produced_by"] = "human"
    assert H._run_resource_numbers(h, d) == set()


# --- item 3: resume --no-shell ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("flag, want", [([], False), (["--no-shell"], True)])
def test_resume_no_shell(flag, want, stage2_run, monkeypatch, capsys) -> None:
    from agent.graph import run as gr
    d = _partial(stage2_run)
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    monkeypatch.setattr("agent.access.require_or_exit", lambda *a, **k: None)
    seen = {}

    def fake_drive(graph, rt, config, state, replies):
        seen["cfg"] = rt.cfg.no_shell
        seen["marker"] = (Path(rt.design) / ".no_shell").exists() or any(Path(rt.design).glob(".no_shell*"))
        return {"status": "stopped"}
    monkeypatch.setattr(M, "_drive", fake_drive)
    monkeypatch.setattr(M, "drive_exit", lambda s: 0)
    try:
        rc = M.main(["resume", str(d), "Rename the internal accumulator signal", *flag])
        assert rc == 0, capsys.readouterr().err[-800:]
        rd = next(p for p in runs.iterdir() if p.is_dir())
        assert seen["cfg"] is want
        s = json.loads((rd / "resume.json").read_text())["settings"]
        assert s["no_shell"] is want and s["no_shell_in_effect"] is want
        assert json.loads((rd / "config.json").read_text())["no_shell"] in (want, str(want))
    finally:
        shutil.rmtree(runs, ignore_errors=True)
