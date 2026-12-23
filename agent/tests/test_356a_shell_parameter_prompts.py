"""Brief 356 A: the roles are told whose the test shell's parameters are, and what to propose for a limit the request leaves out. The private text is kept as phrase ids."""
from __future__ import annotations

import pytest

from agent.core.prompts import load
from agent.tests.prompt_checks import has, needs_prompts

NAMES = ("CLKS_PER_BIT", "TIMEOUT_CYCLES", "DESIGN_ID", "BUILD_STAMP")
SHELL_OWNS = {"graph/run/conventions": "8923b18ed41b9d23d91dd0a88d5e6c8eed6b4fdf617029888028912d37bff087:30",
              "graph/run/quartus_conventions": "8923b18ed41b9d23d91dd0a88d5e6c8eed6b4fdf617029888028912d37bff087:30",
              "graph/run/prompt_clarify": "299c82a667fa7a9a83a6ac11e0a3148f3d6aa03e0287a073c1ba4243cbc5e95c:24",
              "graph/run/prompt_model": "299c82a667fa7a9a83a6ac11e0a3148f3d6aa03e0287a073c1ba4243cbc5e95c:24",
              "graph/run/prompt_tests": "299c82a667fa7a9a83a6ac11e0a3148f3d6aa03e0287a073c1ba4243cbc5e95c:24"}
NO_LIMIT = "904afc17c771b9f584a3f896d2a514337177ba999bc271337b81ad124c4ad120:39"
NOT_BORROWED = "d0b1b41b582acb292b3911d63baf771dfc541f0a18bd51dc87419aec7e782d3b:58"


@needs_prompts
@pytest.mark.parametrize("name", sorted(SHELL_OWNS))
def test_the_prompt_says_whose_the_shells_parameters_are(name: str) -> None:
    t = " ".join(load(name).split())
    assert has(t, SHELL_OWNS[name]) and all(n in t for n in NAMES)


@needs_prompts
def test_the_clarifier_proposes_no_limit_and_never_an_invented_or_borrowed_one() -> None:
    t = " ".join(load("graph/run/prompt_clarify").split())
    assert has(t, NO_LIMIT) and has(t, NOT_BORROWED)


@needs_prompts
def test_the_designers_request_carries_it_with_the_shell_and_not_without() -> None:
    from agent.graph import run as gr
    fmt = {"board": "nexys_a7_100t", "name": "d", "stage": 2, "stage_name": "rtl-design-creation", "allowed": "x", "fails": "none", "note": "none", "design_rel": "runs/r/d"}
    owns = SHELL_OWNS["graph/run/conventions"]
    assert has(" ".join(gr.conventions_text({**fmt, "no_shell": False}).split()), owns)
    assert not has(" ".join(gr.conventions_text({**fmt, "no_shell": True}).split()), owns)
