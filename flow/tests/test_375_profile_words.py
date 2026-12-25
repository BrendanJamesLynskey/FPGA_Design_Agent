"""Brief 375: everyday words must not raise the checking level, and a profile nobody confirmed does not raise the requirements level."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from agent.graph import assurance as A
from agent.graph import run as gr

#: from the requests (spec.md) of the development tasks and pilots, and from specifications the agent wrote from them
EVERYDAY = [
    "Echo the text (everything after the one space).",
    "The self-test line arrives within 10 ms of the release of reset.",
    "BTNU adds the step: exactly one step event on press, none on release or while held.",
    "cpu_resetn release is synchronised to CLK100MHZ.",
    "It holds chip select across several frames and releases it when I clear the bit.",
    "The gate length is set by a register (default one second, minimum 1,000 cycles).",
    "It counts the words that read back wrong, and remembers the address of the first one.",
    "Writes and reads back some patterns, runs the March test for 200 passes with no fault.",
    "Leave a space between the digits for safety.",
    "Use the XPM library for the FIFO.",
    "The console must recover from a framing error on the next character.",
    "The release notes are in the README.",
    "The address space of the peripheral is 4 KiB.",
    "The sketch above shows the digit order.",
]

TRIGGERS = [
    ("high_dependability", "The board flies in space: tolerate single-event upsets."),
    ("high_dependability", "This is a space-grade controller for a satellite."),
    ("high_dependability", "A safety-critical interlock."),
    ("high_dependability", "It must meet our functional safety process."),
    ("high_dependability", "Protect the block RAM with ECC."),
    ("high_dependability", "Use triple modular redundancy on the counter."),
    ("high_dependability", "The design has to be fault tolerant."),
    ("ip_release", "This will be a reusable IP block for other projects."),
    ("ip_release", "Package it as an IP core."),
    ("ip_release", "Add it to our library as verified IP."),
    ("ip_release", "A library component for reuse."),
    # brief 376: three phrases 375 left proposing nothing
    ("high_dependability", "The two output paths are redundant and are compared."),
    ("high_dependability", "This is part of a safety system."),
    ("high_dependability", "The controller is for use in space."),
    ("prototype", "Just a prototype, a quick look."),
    ("low_latency", "A low-latency path with a latency budget."),
]


def _spec(text: str) -> dict:
    return {"requirements": [{"id": "REQ-01", "text": text}]}


@pytest.mark.parametrize("text", EVERYDAY)
def test_everyday_words_propose_standard(text):
    assert A.propose_profile(_spec(text))[0] == "standard", A.propose_profile(_spec(text))


@pytest.mark.parametrize("profile,text", TRIGGERS)
def test_words_that_do_point_to_a_profile(profile, text):
    assert A.propose_profile(_spec(text))[0] == profile


# --- a profile the harness proposed and nobody confirmed ----------------------------------------------------------------------

def _rt(tmp_path, profile: str, pin: dict | None):
    d = tmp_path / "design"
    d.mkdir()
    if pin is not None:
        (tmp_path / "policy.json").write_text(json.dumps(pin))
    cfg = SimpleNamespace(requirements="loose", verif_profile=profile, verif_sets={}, hidden_spec=None, interview="oracle", spec_md=None)
    return SimpleNamespace(cfg=cfg, design=d, run_dir=tmp_path)


def test_an_unconfirmed_proposal_does_not_raise_the_level(tmp_path):
    rt = _rt(tmp_path, "high_dependability", {"profile": "high_dependability", "set_by": gr.PROPOSED_PIN})
    assert gr.requirements_level(rt, {}) == ("loose", "command line")


@pytest.mark.parametrize("set_by", ["command line", "the interview (the user's answer)"])
def test_a_confirmed_or_given_profile_still_raises_it(tmp_path, set_by):
    rt = _rt(tmp_path, "high_dependability", {"profile": "high_dependability", "set_by": set_by})
    assert gr.requirements_level(rt, {})[0] == "standard"


@pytest.mark.parametrize("status,named,raises", [("defaulted", False, False), ("answered", False, True), ("defaulted", True, True)])
def test_how_the_interview_pins_the_profile(status, named, raises):
    assert (gr.pin_source(status, named) != gr.PROPOSED_PIN) is raises
