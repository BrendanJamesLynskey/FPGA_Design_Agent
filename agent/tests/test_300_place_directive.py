"""Brief 300: build.yaml ``place_directive`` in agent sessions (one list, flow/prepare.py's), and placer directives as closure-search candidates.

No Vivado. The default (no directive candidates) is shown to give the candidate list the search always gave."""
from __future__ import annotations

import pytest
import yaml

from agent.core.artefacts import check_artefact
from agent.core.security import SecurityError
from agent.core.tools import BUILD_YAML_KEYS, load_build_cfg
from agent.graph import closure_recipes as R
from agent.graph import closure_search as S
from flow import placement_id as P
from flow import prepare

CTX7 = R.Context(family="7series")


def _with(session, **extra) -> None:
    f = session.design / "build.yaml"
    cfg = yaml.safe_load(f.read_text())
    cfg.update(extra)
    f.write_text(yaml.safe_dump(cfg))


# ---- agent access --------------------------------------------------------------------------------------------------------------------------
def test_the_key_is_an_allowed_build_yaml_key() -> None:
    assert "place_directive" in BUILD_YAML_KEYS


@pytest.mark.parametrize("name", ["Explore", "AltSpreadLogic_high", "Default"])
def test_an_accepted_value_passes_both_checks(session, name: str) -> None:
    _with(session, place_directive=name)
    assert load_build_cfg(session)["place_directive"] == name
    assert check_artefact("build.yaml", (session.design / "build.yaml").read_text()) is None


@pytest.mark.parametrize("bad", ["AggressiveExplore", "explore", "Explore; exec rm x", 3])
def test_a_refused_value_is_refused_in_the_session(session, bad: object) -> None:
    _with(session, place_directive=bad)
    with pytest.raises(SecurityError, match="place_directive must be one of"):
        load_build_cfg(session)
    assert "place_directive must be one of" in check_artefact("build.yaml", (session.design / "build.yaml").read_text())


def test_aggressive_explore_is_refused_on_this_part_by_the_flows_own_list() -> None:
    assert "AggressiveExplore" not in prepare.PLACE_DIRECTIVES          # measured on xc7a100t in brief 299


@pytest.mark.parametrize("value", [None, ""])
def test_an_absent_or_empty_key_is_fine(session, value: object) -> None:
    f = session.design / "build.yaml"
    assert "place_directive" not in yaml.safe_load(f.read_text())          # the fixture has no key: the build is as before
    assert "place_directive" not in load_build_cfg(session)
    _with(session, place_directive=value)
    assert load_build_cfg(session).get("place_directive") == value
    assert check_artefact("build.yaml", f.read_text()) is None


def test_the_session_uses_the_flows_list_not_a_copy(session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prepare, "PLACE_DIRECTIVES", ("OnlyThis",))
    _with(session, place_directive="Explore")
    with pytest.raises(SecurityError):
        load_build_cfg(session)
    _with(session, place_directive="OnlyThis")
    assert load_build_cfg(session)["place_directive"] == "OnlyThis"


# ---- closure search ------------------------------------------------------------------------------------------------------------------------
def keys(f: S.Features) -> list[str]:
    return [c.key for c in S.order(f, R.ImplPlan(), CTX7)]


def test_candidates_are_in_the_flows_list_and_the_recipe_menu() -> None:
    for n in S.PLACE_CANDIDATES:
        assert n in prepare.PLACE_DIRECTIVES and n in R.DIRECTIVES["place"]


@pytest.mark.parametrize("f", [S.Features(wns_ns=-0.3), S.Features(wns_ns=-0.2, route_pct=70.0, util_pct=85.0, logic_levels=5)])
def test_default_candidates_are_unchanged(f: S.Features) -> None:
    base = keys(f)
    assert not any(k.startswith("dir:") for k in base)
    assert keys(S.Features(**{**f.__dict__, "place_directives": ()})) == base


def test_asked_for_directives_are_added_after_the_defaults_and_nothing_else_moves() -> None:
    f = S.Features(wns_ns=-0.3)
    base = keys(f)
    more = keys(S.Features(wns_ns=-0.3, place_directives=tuple(S.PLACE_CANDIDATES)))
    assert [k for k in more if not k.startswith("dir:")] == base
    assert [k for k in more if k.startswith("dir:")] == [f"dir:place:{n}" for n in S.PLACE_CANDIDATES]


def test_an_unlisted_directive_is_refused() -> None:
    with pytest.raises(ValueError, match="not offered"):
        S.order(S.Features(wns_ns=-0.3, place_directives=("AggressiveExplore",)), R.ImplPlan(), CTX7)


def ok(wns: float, pid: tuple[str, str]) -> dict:
    return {"status": "ok", "wns_ns": wns, "whs_ns": 0.05, "lut": 100, "ff": 100, "clock_ns": 5.0,
            "placement_id": {"schema": P.SCHEMA, "place": None, "route": {"placement_sha256": pid[0], "routing_sha256": pid[1], "cells": 9, "wns_ns": wns}}}


def test_a_directive_that_gives_the_same_placement_is_dropped_as_a_duplicate() -> None:
    """The 284/287 check still applies: a directive candidate whose placement equals the root's is marked and not kept."""
    seen = []

    def runner(plan, nid):
        d = dict(plan.directives)
        seen.append(d)
        return ok(-0.1, ("p0", "r0")) if d.get("place") == "Explore" and len(d) == 1 else ok(-0.45, (f"p{len(seen)}", f"r{len(seen)}"))

    root = ok(-0.5, ("p0", "r0"))
    res = S.search(root, S.Features(wns_ns=-0.5, place_directives=("Explore",)), CTX7, runner, budget=40, beam=40)
    explore = [n for n in res.nodes if n.plan is not None and dict(n.plan.directives) == {"place": "Explore"}]
    assert explore and explore[0].duplicate_of == "n0" and not explore[0].kept
