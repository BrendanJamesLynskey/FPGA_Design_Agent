"""Brief 463: the lists of roles written by hand, against the role tables (``roles.ROLES`` and ``roles.EXTRA_ROLES``). A role added to the tables and missing
from a list below fails here, unless the list says why it leaves the role out."""

from __future__ import annotations


import pytest
import yaml

from agent.graph import answers_kept, bus, pickup, repair, role_models, roles
from agent.graph import run as gr
from agent.models.config import ROLE_PURPOSE
from navigator.stagemap import ROLE_NAMES

#: list -> (what it holds, {role left out: why})
OF_ITS_MODEL = {r: f"it runs on the model of {m}" for r, m in roles.MODEL_OF.items()}
LISTS = {
    "navigator names": (ROLE_NAMES, {}),
    "tools of a role": ({**roles.ROLE_TOOLS, **roles.EXTRA_ROLE_TOOLS}, {}),
    "repair order": (repair.ROLE_ORDER, {"clarify": "stage 0's: a stage 2 failure goes back to it as a route, not as an owner",
                                         "blocktests": "hier.stage2_owners adds it"}),
    "model entries": (role_models.ROLE_NAMES, OF_ITS_MODEL),
    "purposes": (ROLE_PURPOSE, OF_ITS_MODEL),
    "bus": (bus.JAIL_ROLE, {"firmware": "it runs after both lanes have ended", "blocktests": "it runs before the lanes start"}),
    "answers in the request": (answers_kept.ROLES, {"firmware": "it reads the requirements", "blocktests": "it is given one block's requirements and nothing else"}),
}


@pytest.mark.parametrize("name", LISTS)
def test_every_role_is_in_the_list_or_left_out_for_a_reason(name):
    held, left_out = LISTS[name]
    assert set(held) - set(roles.ALL_ROLES) == set(), "a role that the tables do not have"
    assert set(roles.ALL_ROLES) - set(held) == set(left_out), "a role is missing from the list, or is in it and no longer needs its reason"


def test_every_role_has_a_model_entry():
    assert all(roles.model_role(r) in ROLE_PURPOSE and roles.model_role(r) in role_models.ROLE_NAMES for r in roles.ALL_ROLES)


@pytest.mark.parametrize("role", roles.ALL_ROLES)
def test_what_a_role_writes_is_seen_by_the_check_that_it_wrote(role, tmp_path):
    first = (roles.EXTRA_ROLES.get(role) or roles.ROLES[role])["write"][0]
    f = tmp_path / first.replace("*", "x.sv" if role == "rtl" else "x.py")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("x\n")
    seen = gr._written_snapshot(tmp_path, role)
    assert seen or role == "clarify", role                                # the Clarifier's spec.yaml is checked by stage 0's own gate


@pytest.mark.parametrize("kind,soc,has", [("spec", True, True), ("arch", True, True), ("rtl", True, False), ("spec", False, False)])
def test_a_changed_request_reaches_the_programs_writer(tmp_path, kind, soc, has):
    (tmp_path / "build.yaml").write_text(yaml.safe_dump({"top": "t", **({"soc": {}} if soc else {})}))
    got = pickup.owners_of_kind(kind, tmp_path)
    assert ("firmware" in got) is has and set(got) <= set(repair.ROLE_ORDER)
    assert got[:len(pickup.OWNERS_OF_KIND[kind])] == pickup.OWNERS_OF_KIND[kind]


def test_a_changed_program_is_a_reason_to_enter_at_stage_2():
    assert pickup._stage_of_file("d/fw/main.c", "d") == pickup._stage_of_file("d/rtl/top.sv", "d") == 2
