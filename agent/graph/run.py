"""The agent graph (brief 05b): LangGraph over the stage machine, Deep Agents sub-agents per stage.

Nodes, in a loop over ``agent.graph.stages.MACHINE``:

``work``   the stage's sub-agent(s) act, each through its role view (``agent.graph.roles``); stage 2 runs three
           separate sub-agents in order: Modeller (sees only spec.yaml), Verifier (spec.yaml + model), RTL
           writer (never the hidden spec). Restricted roles run on an in-memory file backend seeded with only
           their inputs; the graph copies their outputs into the design through the role jail.
``gate``   the flow's own checks for the stage, run by the graph (never by the model): lint, simulate (in the
           container), build, gates; then ``exit_check``. Stage 0 runs the interview here.
``review`` writes the review page, takes the snapshot (git commit + .dcp + manifest), and pauses with an
           interrupt when ``--review on`` (approve / edit with a note / rewind to stage N). Before stage 9 touches
           the board it always pauses (owner decision: hw_checks.py is not containerised).

Exit from a stage only on its gates; a failure goes to the stage ``route_failure`` names. Turn, time and cost
limits per stage visit and per run come from ``stages.MACHINE`` / ``RUN_LIMITS`` and are enforced by the Meter.
"""

from __future__ import annotations

from agent.core.prompts import load as _p
from agent.core import cut
from agent.core import prompts as _prompts

import contextlib
import dataclasses
import hashlib
import shutil
import json
import os
import re
import subprocess
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, TypedDict

import yaml

from agent.core.boards import left_to_right_note, widths_note
from agent.graph import required_facts, skill_compiler
from agent.core import Session, dispatch
from agent.core.runner import ContainerRunner, LocalRunner, container_available
from agent.core.session import ROOT
from agent.graph import history as hist_mod, links, waiting
from agent.graph import review as rv
from agent.graph.contract import contract_argv, parse_result
from agent.graph import specreturn as SR
from agent.graph.interview import (apply_target_answer, ensure_target_question, apply_async_reset_answer, ensure_async_reset_question, ensure_mtbf_question, apply_mtbf_answer, ensure_pulse_spacing_question, apply_pulse_spacing_answer, Interview, Question, SpecOracle, apply_register_answer, ensure_clock_relation_question, ensure_dma_questions, ensure_protocol_questions, ensure_register_question, ensure_reset_model_question, merge_summaries,
                                   register_map_errors, register_map_notes)
from agent.graph.llm import BudgetExceeded, Meter, chat_model
from agent.graph.roles import ROLES, RoleJail, model_role, role_inputs, role_session
from agent.core.artefacts import check_artefact
from agent.graph.repair import stage2_owners, stop_diagnosis
from flow.verif_gates import MACROS_REL
from agent.graph import answers_kept, ask_form, bench_change, claims, customer, customer_pages, hier, independent, judge, judge_settle, ownership, requirement_record, stage0_wait, switches
from agent.graph import visit_cost
from flow import failure_kind
from agent.graph import reuse as reuse_route
from agent.graph import pickup, prompt_cap, role_start, told
from agent.graph.snapshot import Snapshots
from agent.graph.spec_schema import (PROOF_METHODS, requirement_quality_errors, SpecError, clock_hz, load_spec, propose_proof, rate_params,
                                     validate)
from agent.graph.stages import FINAL_STAGE, FINAL_STAGE_TURN_RESERVE, MACHINE, RUN_LIMITS, classify, exit_check, failed_gates, route_failure, route_lines, run_turn_cap, visit_limit, entry_limit, visits_after_arch_change, visits_after_route, visits_after_spec_return
from flow import architecture as arch_mod
from flow import srcorder
from flow.softcpu.agent import is_soc

RUNS = ROOT / "runs"
HW_AWAITING = "hardware: awaiting approval before programming"       # the only failing line of a stage-9 visit whose own gates passed and which waits for the owner
FLOW_TOOLS = ("read_file", "list_files", "lint", "simulate", "formal", "mutate", "build", "gates", "report", "check_constraints", "search_docs",
              "load_skill", "board_constraints", "spec_items", "skill_index", "skill_excerpt", "report_digest",
              "check", "gt_plan", "ip_lookup", "bus", "compile_firmware")           # brief 265: bus (offered only with --concurrency on, stage 2); brief 71; brief 150: the IP-library query (stage 1): the check suite; the 56A link planner


class ArmBlocked(Exception):
    """The Claude Code arm cannot run at all (no token, CLI missing, login failed)."""


class HarnessFault(ArmBlocked):
    """Brief 280: a fault of the harness, not of the design: the Claude Code arm's tool server did not start (``kind``, ``detail`` say which
    server and what status). The run stops at once; the visit that met it is not counted."""

    def __init__(self, message: str, detail: dict | None = None):
        super().__init__(message)
        self.detail = detail or {}


class VivadoBusy(HarnessFault):
    """Brief 314: the gate's build was refused for the machine-wide Vivado limit and the bounded wait ran out (``detail`` is the ``gave_up`` record)."""


class State(TypedDict, total=False):
    detail: str
    run_id: str
    stage: int
    visits: dict
    evidence: dict
    fails: list
    note: str
    history: list
    verdict: dict       # brief 395: the gate's own stamp of the visit it judged (agent.graph.links)
    routes: list        # brief 395: what was learnt about a history entry after it was written (agent.graph.history); history itself is append-only
    stop: str
    stop_detail: dict   # brief 82P6 (P3): the facts behind a visit-limit stop (gates, roles, last failing assertion)
    interview: dict
    readiness: dict     # brief 227: the stage-0 readiness result (frozen, rounds, stop)
    hw_approved: bool
    owners: dict        # stage 2: role -> the failure text that role owns (05c2: repair, do not regenerate)
    sig: str            # stage 2: signature of the last failure
    fail_stage: int     # brief 317: the stage whose gate evaluation ``fails`` and ``fail_gates`` come from (``sig`` and ``owners`` are stage 2's only)
    fail_gates: list    # brief 317: declared (an undeclared key a node returns is dropped by LangGraph, so this never reached the state before)
    repeat: int         # stage 2: consecutive visits with an unchanged signature
    reasons: list       # briefs 394-396: the typed reasons of the gate's failure (flow/failure_kind.py), put on the history entry
    ledger: list        # brief 213 (R2): stage 2, one entry per failed visit (gates, finding, first failing check, files the repair before it changed)
    fp: dict            # brief 213 (R2): fingerprint of the repair roles' files at the last stage-2 gate evaluation
    rm: dict            # brief 217 (R4): the evidence keys of the last failed stage-2 evaluation (repair memory); never file contents
    note_role: str      # the owner's edit prompt goes to this role (default: the stage's writer)
    arch_source: str    # who wrote the approved architecture: agent | owner
    hand_edit_only: bool  # the owner edited by hand and gave no prompt: re-run the gates on their files, no agent turn
    skill_shortlist: dict  # brief 36 (skill routing on): this stage's ranked skill names + descriptions, never bodies
    skill_notes: list     # brief 36: {stage, skill, heading} citations of what earlier stages loaded
    doc: dict             # brief 68 C: the DOC step's result (agent.graph.document), set by the document node
    resumed_from: str     # brief 68 D: the handover a resumed run started from (agent.graph.pickup)
    change_request: dict  # brief 477 C: {stage, role, text}: what a resume asked for, told at every visit of its entry stage until that passes (pickup.carried_request)
    carried: list         # brief 68 D: stages before the entry that passed in the handover (inputs unchanged): not re-run
    spec_return: dict     # brief 229: the last spec return (action, gap id, rewind target); the full record is build/requirements/spec_returns.json
    svc_rounds: int       # brief 261: stage-2 visits whose failures were sent back to the Verifier as test faults (given RTL; a cap keeps it from looping)
    free0: int           # brief 396: clarify visits in a row that were not charged (agent.graph.stage0_wait)
    free0_total: int     # brief 396: and all of them since stage 0 last started from zero
    loopback: dict        # closure-loop hook: the joint closure plan needs the spec or architecture changed (closure_plan.reentry)


@dataclass
class Config:
    spec_md: Path
    name: str
    board: str = "nexys_a7_100t"
    interview: str = "off"          # on (human) | oracle | off
    requirements: str = ""          # brief 210: loose | standard | strict, from --requirements; "" = not given (the request, the design package or the default decides)
    review: str = "off"             # on | off
    model: str = "openai/gpt-6-luna"
    hidden_spec: Path | None = None
    run_limits: dict = field(default_factory=lambda: dict(RUN_LIMITS))
    stop_after: int | None = None   # smokes: stop after this stage passes
    harness: str = "deepagents"     # deepagents | claude_code (05c: headless `claude -p` on the Max plan)
    cc_model: str = "claude-haiku-5-5"
    cc_effort: str = "medium"
    verif_level: str = "V3"         # verification stage stage 2 must reach (V3 = the methodology)
    profile: str = "single"         # per-role model routing (05f): single | cvdp (agent.graph.role_models.PROFILES)
    roles: dict | None = None       # explicit per-role overrides on top of the profile: role -> {harness, model, effort}
    no_shell: bool = False          # 07a2-prep: the subject is the USB-UART itself: built, linted and simulated without the test shell
    block_shell: str = ""           # brief 235: goal kind "block for a shell": the shell-interface file (boards/<board>/shell/<name>); "" = a board top as before
    data_dir: Path | None = None    # 07a2-prep: the task's data/ files (weights, images ...), copied to <design>/data (read-only)
    oracle: str = "openrouter"      # 07a2-prep: where the interview oracle runs: openrouter (--model) | claude_code (the Max plan)
    oracle_cc_model: str = "claude-haiku-5-5"
    soc: str = "off"                 # brief 337B2: "on" tells the Designer about the supplied soft processor (build.yaml soc:/firmware:); off changes no request
    spec_tests: bool = False        # 08f (eval-2): the independent spec-only bench gate after V2/V3 (agent.graph.spectest); off = eval-1 behaviour
    spectest_model: str = "claude-sonnet-5-5"       # the spec-test role and its triage step (own Claude Code calls, not a role of the map)
    spectest_effort: str = "medium"
    spectest_max_loops: int = 2     # design_wrong round trips per run before the result is recorded as unresolved
    skill_compiler: str = "on"      # brief 393: skills chosen by code from the approved files (agent/graph/skill_compiler.py); off: loading as before
    required_facts: str = "on"      # brief 393: the board and shell facts a role must be given are checked before each call
    skill_routing: str = "off"      # brief 36: off (eval-1 path) | router (shortlist node + skill_index/skill_excerpt + ranked load_skill)
    router_model: str | None = None  # brief 36: the cheap classifier's OpenRouter model (None: rules only)
    router_k: int = 8               # brief 36: skills in the shortlist
    harness_arms: str = ""          # brief 42: comma-separated harness arms (H1 context management, H2 hang protection); "" or "A0" = baseline; the CLI default is H1 (2026-11-12)
    hdl: str = "sv"                 # brief 55: the design language, sv (SystemVerilog) | vhdl (VHDL-2008; the test shell stays SystemVerilog)
    design_plan: bool = False       # closure loop: stage 1 declares datapaths; flow/timing_plan.py maps and pipelines them before any build
    closure: str = "off"            # closure loop: on = stage 6 runs the closure controller (agent/graph/closure.py)
    coverage_loop: str = "off"      # brief 218: on = at V3, rounds of coverage-directed stimulus inside the gate (agent/graph/covsva.py); off = today's V3
    req_sva: str = "off"            # brief 218: on = an assertion written from each checkable requirement, back-translated, proved (flow/sva_req.py)
    readiness: str = "off"          # brief 227: on = stage 0 iterates until the requirements are ready (agent/graph/readiness.py), then freezes them
    readiness_limits: dict = field(default_factory=dict)   # brief 227: max_rounds, max_calls, max_questions of the stage-0 stop rule
    graded_paths: tuple = ()        # brief 374: folders that grade this task; the run does not start if one is inside its tree (flow/design_guard.py)
    spec_return: str = "off"        # brief 229: on = a role may raise a gap report at any stage; a confirmed gap returns to the specification with one question (agent/graph/specreturn.py)
    spec_return_cap: int = 3        # brief 229: spec returns per run; at the cap the run stops with its own reason (exit status 3), never as a stage failure
    spec_return_calls: int = 12     # brief 229: the model calls (checker, amender) spec returns may use per run: their own share
    docs: str = "off"               # brief 68 C: on = the document node writes handover.yaml, README.md, AGENT.md at the end (the CLI default is on)
    models_file: Path | None = None  # brief 108: the project's models.yaml (the project layer of the model table)
    model_config: dict | None = None  # brief 108: --model-config, the command-line layer in the models.yaml format
    explicit: tuple = ()            # brief 108: the model flags given on the command line (they override the user and project files)
    allow_fable: bool = False       # brief 108: the owner's --allow-fable flag (command line only; no file can set it)
    replay_run: bool = False        # brief 108: the chat calls are served from a recorded fixture (--replay): nothing live on an endpoint host
    verif_profile: str = "standard"  # brief 194: the verification profile (agent.graph.profiles); the switches below it are overridable
    verif_sets: dict | None = None  # brief 194: the overrides on top of the profile, switch -> value (--set), incl. --verif-level and --spec-tests when given
    settings_flags: dict | None = None  # brief 194: the explicit --board and --verif-profile, which become the proposed values
    settings_file: Path | None = None  # brief 194: proposed_settings.yaml, the interview's input; each setting becomes a question (agent.graph.settings)
    verif_ask: bool = False         # brief 194: the interview proposes a profile (only when none was given on the command line)
    level1_seed: int | None = None  # brief 107: --deterministic at level 1: temperature 0 (and this seed) on every purpose that can take it
    permissions: dict | None = None  # brief 222: the permission policy spec (mode, overrides, source, ask_above_usd; agent.core.permissions); None: the default mode
    routing: str = "off"            # brief 214: on = the routing table of agent.models.routing picks a tier per call and a repeated failure escalates to strong; off = today's models
    soak: str = "off"               # brief 259: on = stage 9 also writes the soak pieces (flow/soak_gen.py: wrapper, soak top, host script, SOAK.md); no model call; JTAG-bus boards only
    hier: str = "off"                      # brief 382: on: interface contracts, block benches, block gate and contract monitors (docs/hier_method.md)
    checks_off: tuple = ()           # brief 396: --switch-off NAME, a behaviour of the independent check taken out (agent.graph.switches)
    ask_form: str = "proposed"       # brief 487: choices = the interview's questions as short questions with choices, eight at most, then a short second round (agent.graph.ask_form)
    answers_note: str = "off"        # brief 444: on = the request and the customer's answers are added to the request of four roles (agent.graph.answers_kept.note)
    customer: tuple = ()             # brief 407: --customer NAME, a mend of the simulated customer switched on (agent.graph.customer)
    judge: str = "off"               # brief 390: on = a fresh read of the request against the RTL and one against the agent's bench, in stage 2 (docs/judge.md)
    customer_pages: str = "off"      # brief 461: on = page 1 before the build, and after stage 2 each line broken on purpose and page 2 (docs/customer_pages.md)
    customer_pages_limits: tuple = ()   # brief 461: --customer-pages-limit NAME=N over the fault step's limits
    claims: str = "off"              # brief 492: split = a customer's sentence with several claims is cut into linked statements; choices = the agent's own choices against the customer's words; on = both (agent.graph.claims)
    sim_only: bool = False           # brief 455: --sim-only: all services on, stage 2 judged by lint, block tests and simulation alone; no Vivado (needs stop_after 0 to 2)
    library_trial: bool = False            # brief 465: with --reuse on and a stand-in customer: this run measures the use of the library, so the library is offered (never in a benchmark run)
    reuse: str = "off"                     # brief 386: on: a verified library block may be named in architecture.yaml, copied in frozen and re-tested (docs/reuse.md)
    services: tuple = ("req", "design", "verif")   # brief 261: the services that are ON (requirements capture, design, verification); a service that is off takes its given artefact below, locked for the whole run
    given_spec: Path | None = None  # brief 261: --given-spec (req off): frozen, no interview
    given_rtl: Path | None = None   # brief 261: --given-rtl (design off): copied into rtl/ and locked; a failure is a finding, never a repair
    given_tests: Path | None = None  # brief 261: --given-tests (verif off): copied into tests/ and locked; run as the verification gate
    target: str = ""                # brief 268: rtl.target given on the command line (fpga | portable); "" = not given (the interview, the spec or the default decides)
    concurrency: str = "off"        # brief 265: on = stage 2's Modeller/Verifier lane runs beside the Designer, verification overlaps synthesis, roles post checkpoints (agent.graph.bus); off = roles in turn
    allow_mcp_pending: bool = False  # brief 282: Claude Code arm: a tool server reported `pending` in the init record is not a harness fault (the CLI sends no later status)
    kway: int = 0                   # brief 214: k > 1 = after two failed visits of stage 2, k independent attempts, the best kept (agent.models.routing); 0 = off

    @property
    def arms(self) -> tuple[str, ...]:
        return tuple(a for a in (x.strip().upper() for x in self.harness_arms.split(",")) if a and a != "A0")

    def role_models(self, stage: str | None = None) -> dict:
        """role -> {harness, model, effort}, with the ``role@stage`` overrides of ``stage`` applied. The interview
        oracle is not a role: it always runs on ``model``."""
        from agent.graph.role_models import resolve
        return resolve(self, stage)

    def model_table(self):
        """The brief 108 table of this config: built-in, user file, project file, then the model flags (as aliases) and ``model_config``."""
        from agent.models.config import build_table, legacy_layer, parse_cli_json
        from agent.graph.role_models import known_profiles
        fp = (self.harness, self.cc_model, self.cc_effort, self.model, self.oracle, self.oracle_cc_model, self.spectest_model, self.spectest_effort,
              self.router_model, self.profile, json.dumps(self.roles or {}, sort_keys=True), str(self.models_file),
              json.dumps(self.model_config or {}, sort_keys=True), tuple(self.explicit), self.allow_fable, self.replay_run, self.level1_seed)
        hit = _TABLES.get(id(self))
        if hit and hit[0] is self and hit[1] == fp:
            return hit[2]
        if self.profile not in known_profiles():
            raise ValueError(f"unknown profile {self.profile!r}; profiles are {', '.join(known_profiles())}")
        d = {f.name: f.default for f in dataclasses.fields(self) if f.default is not dataclasses.MISSING}

        def given(name: str):
            v = getattr(self, name)
            return v if (name in self.explicit or v != d[name]) else None
        alias = legacy_layer(harness=given("harness"), cc_model=given("cc_model"), cc_effort=given("cc_effort"), model=given("model"),
                             oracle=given("oracle"), oracle_cc_model=given("oracle_cc_model"), spectest_model=given("spectest_model"),
                             spectest_effort=given("spectest_effort"), router_model=given("router_model"),
                             profile=self.profile, roles=self.roles)
        cli = parse_cli_json(self.model_config)           # the JSON layer sits above the aliases, merged per purpose by the table
        layers = [alias, cli] if cli else [alias]
        kw = dict(project_file=Path(self.models_file) if self.models_file else None, allow_fable=self.allow_fable, replay=self.replay_run)
        t = build_table(cli=layers if cli else alias, **kw)
        if self.level1_seed is not None:                  # brief 107: level 1 is one more command-line layer (it shows in the table hash)
            from agent.models.determinism import level1_patch
            t = build_table(cli=[*layers, level1_patch(t, self.level1_seed)], **kw)
        _TABLES[id(self)] = (self, fp, t)
        return t


_TABLES: dict[int, tuple[Any, tuple, Any]] = {}      # id(Config) -> (config, fingerprint, table): built once per config value


@dataclass
class Runtime:
    cfg: Config
    run_id: str
    run_dir: Path
    design: Path
    session: Session
    client: Callable
    meter: Meter
    snaps: Snapshots
    oracle_llm: Callable | None = None
    hidden_text: str | None = None                          # brief 337B3: a --soc on run reads the hidden spec once
    llm_log: list = field(default_factory=list)
    last_build_output: str = ""
    client_for: Callable[[str], Callable] | None = None     # OpenRouter client for a deepagents role on another model
    offload_seq: int = 0                                    # brief 42 H1: numbers the offloaded tool results
    visit: int = 0                                          # the current stage's visit number (for the turn trace)
    last_role_message: dict = field(default_factory=dict)   # brief 82P6 (P3): role -> {stage, visit, text} of its last final message
    budget_notes: list = field(default_factory=list)        # roles whose turn budget ended this visit (05g)
    to_run: set | None = None                               # brief 416: the roles this visit has not finished (turn_reserve)
    spectest_llm: Callable[[str, str], str] | None = None   # 08f: the spec-test role's model call (None: a Claude Code call per cfg)
    spectest_triage_llm: Callable[[str, str], str] | None = None
    judge_llm: Callable[[str, str], str] | None = None      # brief 390: the judge's model call (None: the "judge" purpose of the model table)
    pages_llm: Callable[[str, str, str], str] | None = None  # brief 461: the pages' and the fault step's model call (None: the "judge" purpose, medium effort)
    skill_shortlist: dict | None = None                     # brief 36: set by node_route_skills, read by run_role
    skill_notes: list = field(default_factory=list)
    compiler: Any = None                                    # brief 393: skill_compiler.Compiler, or None (off, or no registry in the bank)
    doc_llm: Callable[[str, str], str] | None = None        # brief 68 C: the DOC step's model call (None: the Designer's model)
    resolver: Any = None                                    # brief 108: every model call of this run goes through it (agent.models.Resolver)
    policy: Any = None                                      # brief 222: the run's permission policy (agent.core.permissions.Policy); every stage start and tool call consults it
    cut_streak: dict = field(default_factory=dict)          # brief 224: role -> consecutive replies cut off at the output limit with no file written
    streak: Any = None                                      # brief 214: agent.models.routing.FailureStreak (consecutive same failures per stage)
    hw_revoked: str | None = None                           # brief 329 (E): why the hardware approval on record cannot be used now (used, or another bitstream); None when it can
    route_reasons: Any = None                               # brief 214: the failure texts the current stage-2 role call repairs (decides the visit kind)
    attempt: int = 0                                        # brief 214: k-way attempt number while one runs (0 = a normal visit)
    kway_rounds: dict = field(default_factory=dict)         # brief 214: stage -> k-way rounds run so far
    bus: Any = None                                         # brief 265: the checkpoint bus (agent.graph.bus.Bus) when --concurrency on
    lanes_running: int = 0                                  # brief 265: how many lanes are running now (per-role turn and token deltas are shared between them while it is above 1)


_RT: dict[str, Runtime] = {}


# --- sub-agents ---------------------------------------------------------------------------------------------------

PROMPTS = _prompts.LazyDict("graph/run/prompt", ('clarify', 'model', 'tests', 'hwtests', 'rtl'))          # brief 99: the text is in the private knowledge repository


#: the bring-up file formats of stage 9, as a short schema (never the reference design's content): what
#: flow/bringup.py and flow/hw_dry_check.py need. Same text for both harnesses.



def repair_note(role: str, reasons: list[str], rt: Runtime | None = None) -> str:
    """The extra prompt text of a repair visit: only this role's own failures, and the instruction to edit. Whole failures up to the message's limit,
    then a line for the rest (brief 411); ``rt``: what the note holds is recorded when the role is given it."""
    shown, left = told.choose(rt, role, reasons)
    if rt is not None:
        told.part(rt, role, "repair note", [r.removeprefix(judge.STATED_NOWHERE) for r in shown] + [cut.more(left)], left)
    return (_p("graph/run/repair_note_1").format(role) + "\n".join(f"- {r}" for r in [*judge.with_note(shown), *([cut.more(left)] if left else [])])
            + _p("graph/run/repair_note_2"))


#: brief 224: how the Designer writes a long design. Code, not a private prompt (like JTAG_NOTE): appended to the stage-2 Designer's request only.
FILE_BY_FILE_NOTE = """
HOW TO WRITE THE FILES: one file per write_file call, smallest first (package or header files, then leaf modules, then the core, then the top).
A reply has an output limit, and a reply that reaches it is cut off and its tool call is lost: a long design written in one reply is never written.
After each file, go on to the next without summarising. Files that are already on disk stay; do not write them again unless they are wrong.
"""

def portable_note(rt: Runtime) -> str:
    """Brief 268: the guidance for ``rtl.target: portable`` (private prompt ``graph/run/portable_note``, formatted with the reset style), appended to the Designer's conventions.
    Empty for an FPGA run, so a default request is unchanged. A pin that lacks the prompt refuses the run (agent.core.prompts.PromptUnavailable); nothing else is substituted."""
    from flow import portable_setting as PS
    st = PS.resolve(getattr(rt, 'design', None), root=getattr(getattr(rt, 'session', None), 'root', ROOT))
    if st["target"] != "portable":
        return ""
    return "\n" + _p("graph/run/portable_note").format(reset_style=st["reset_style"], target_source=st["target_source"])


def stage2_rules_note(vendor: str = "vivado") -> str:
    """Brief 239: the rules the stage-2 gates apply, with their ids and one-line fixes, shown to the Designer BEFORE it writes RTL.
    Code, not a private prompt (like FILE_BY_FILE_NOTE): the Verilator-backed rules come from ``flow/hdl_rules.yaml`` (id, the
    warning codes, the rule's own one-line fix), so the list cannot drift from the checker. In the 36 stage-2 runs of briefs 213 and
    227 the Designer learnt these only from a failure, and in 7 runs it never found that ``lint/waivers.yaml`` exists."""
    from flow.lint_ruleset import SUPPLIED_STYLE_RULES, load_rules
    rows = []
    for r in load_rules()["rules"]:
        codes = (r.get("checks") or {}).get("verilator")
        if codes and not r["id"].endswith("-00"):
            rows.append(f"  {r['id']} (Verilator {', '.join(codes)}): {' '.join(str(r.get('fix', '')).split())}")
    if vendor == "quartus":                            # brief 352: two fixes name an AMD macro and a LUT
        rows = [r.replace("xpm_cdc_async_rst, ", "").replace("a LUT", "logic") for r in rows]
    return (
        "\nWHAT THE STAGE-2 GATES CHECK (read before you write RTL; each failing rule comes back to you with its id):\n"
        "- `lint` = Verilator --lint-only -Wall on the build.yaml sources (PROCASSINIT is off), then Icarus elaboration "
        "(iverilog -g2012 -s <top>), then FDA-CON-8 (every spec.yaml port that is an input or output must exist on the top, used or "
        "not; a port declared `direction: internal` is a signal between blocks, not a pin of the top) and FDA-CON-9 (the USB-UART pair).\n"
        f"- Files under data/ are supplied and stay byte-identical; {', '.join(SUPPLIED_STYLE_RULES)} are not raised for them, nor for "
        "files whose name holds `sim_stubs`. Every other finding in them, and an error, still fails; do not edit them.\n"
        "- A waiver counts only when a person wrote it (lint/waivers.yaml is theirs: you may not write it, and you may not add a "
        "`std-waive`, `verilator lint_off` or `cdc-waive` comment to a source file). Fix the finding. If you believe a warning of your own code "
        "is deliberate, write the proposal to waiver_proposals.yaml (a list of {rule: <HDL id>, match: 'verilator:<CODE> <file>:<line>' "
        "as a glob, reason}); no gate reads that file, so the finding still fails until a person decides.\n"
        "- Verilator-backed rules (id, warning codes, fix):\n" + "\n".join(rows) + "\n"
        "- Then model contract, simulate, the design standards listed above (STD-*), the derived constants (CONST-*) and verification "
        "level V2 or V3; call `check` with [\"all\"] before you reply DONE to see them all at once.\n")


#: consecutive replies cut off at the output limit, with no file written in between, that end the run (the stop reason names it)
MAX_REPLY_CUTS = 2
#: extra calls of the Designer inside one stage-2 visit after a reply was cut off (the files already written stay on disk)
RTL_CONTINUATIONS = 3

_MODULE_RE = re.compile(r"^\s*(?:module|entity)\s+([A-Za-z_]\w*)", re.M | re.I)


class ReplyTooLong(Exception):
    """Two replies in a row of one role were cut off at the output limit and no file was written in between (brief 224)."""


def _arch_blocks(design: Path) -> list[str]:
    """The block names of architecture.yaml (what the Designer committed to write); empty when there is none or it cannot be read."""
    try:
        doc = yaml.safe_load((design / "architecture.yaml").read_text()) or {}
        return [str(b["name"]) for b in doc.get("blocks") or [] if isinstance(b, dict) and b.get("name")]
    except (OSError, yaml.YAMLError, TypeError):
        return []


def _declared_modules(design: Path) -> set[str]:
    """Every module or entity declared in the design's rtl/ and data/ (a supplied block kept in data/ counts as written)."""
    names: set[str] = set()
    for d in ("rtl", "data"):
        for f in sorted((design / d).glob("*")) if (design / d).is_dir() else []:
            if f.is_file() and f.suffix.lower() in (".sv", ".v", ".vhd", ".vhdl", ".svh"):
                try:
                    names |= set(_MODULE_RE.findall(f.read_text(errors="replace")))
                except OSError:
                    pass
    return names


def files_status(design: Path) -> tuple[list[str], list[str]]:
    """(rtl files on disk, architecture blocks with no module declared yet), both sorted by name."""
    rtl = sorted(p.name for p in (design / "rtl").iterdir() if p.is_file()) if (design / "rtl").is_dir() else []
    have = _declared_modules(design)
    return rtl, [b for b in _arch_blocks(design) if b not in have]


def files_status_note(design: Path, cut: bool) -> str:
    """The text a cut-off or continued Designer visit is handed: which files exist and which blocks are still missing, and to continue, not restart."""
    rtl, missing = files_status(design)
    return ("\n\nWHERE THE WRITING STANDS" + (" (your last reply was cut off at the output limit and its tool call was lost)" if cut else "") + ":\n"
            + ("Files in rtl/ now: " + (", ".join(rtl) if rtl else "none") + ".\n")
            + ("Blocks of architecture.yaml with no module written yet: " + ", ".join(missing) + ".\n" if missing else
               ("All blocks of architecture.yaml have a module on disk.\n" if _arch_blocks(design) else ""))
            + "Continue with the next missing file, one file per write_file call, smallest first. Do not start again and do not rewrite files that are on disk.\n")


def _written_snapshot(design: Path, role: str) -> dict[str, tuple[int, int]]:
    """{path: (size, mtime_ns)} of what a role writes, to tell whether a call wrote any file."""
    dirs = {"rtl": ("rtl",), "tests": ("tests", "verif"), "model": (), "firmware": ("fw",), "blocktests": ("blocktests",)}.get(role, ())
    files = [p for d in dirs for p in sorted((design / d).rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    if role == "model" and (design / "model.py").is_file():
        files.append(design / "model.py")
    out = {}
    for p in files:
        try:
            st = p.stat()
            out[str(p.relative_to(design))] = (st.st_size, st.st_mtime_ns)
        except OSError:
            pass
    return out


def run_writing_role(rt: "Runtime", role: str, prompt: str, allowed: tuple[str, ...], repair: bool) -> None:
    """``run_role`` for a role that writes files (brief 224). A reply cut off at the output limit loses its tool call; the Designer is then
    called again inside the visit (up to ``RTL_CONTINUATIONS`` times) with a note of the files on disk and the blocks still missing. Two
    cut-off replies in a row of one role with no file written in between raise :class:`ReplyTooLong`."""
    n_calls = (RTL_CONTINUATIONS + 1) if role == "rtl" else 1
    cut_any = False
    for k in range(n_calls):
        t0, before = rt.meter.truncated, _written_snapshot(rt.design, role)
        extra = files_status_note(rt.design, True) if k else (files_status_note(rt.design, False) if role == "rtl" and rt.meter.truncated else "")
        run_role(rt, role, prompt + extra, allowed, repair or k > 0)
        cut = rt.meter.truncated - t0
        wrote = _written_snapshot(rt.design, role) != before
        cut_any = cut_any or bool(cut)
        if wrote:
            rt.cut_streak[role] = 0
        if cut and not wrote:
            rt.cut_streak[role] = rt.cut_streak.get(role, 0) + cut
        elif not cut:
            rt.cut_streak[role] = 0
        if rt.cut_streak.get(role, 0) >= MAX_REPLY_CUTS:
            raise ReplyTooLong(role)
        if not cut or rt.budget_notes or (role == "rtl" and wrote and not files_status(rt.design)[1] and _arch_blocks(rt.design)):
            break


SELF_CHECK_PASSES = 2          # 07a2 fix 7: repair passes the tests role gets inside one turn before it hands over


def _customer_ledger_refresh(rt: Runtime, summary: dict) -> None:
    """Brief 332: the ledger again at the end of the interview, now with the customer's answers (the request's ids do not move). Never raises."""
    try:
        from flow import customer_ledger as _cl
        _cl.extend_ledger(rt.design, list(summary.get("questions") or []))
    except Exception as e:                                       # noqa: BLE001 (a record must never stop the run)
        log_routing_event(rt, "customer_ledger_error", error=f"{type(e).__name__}: {e}"[:300])


def _customer_checks_apply(rt: Runtime) -> bool:
    """Brief 332/339: the customer ledger's checks apply when the Clarifier writes the spec and the tests are the agent's own (not given)."""
    svc = tuple(rt.cfg.services)
    return "verif" in svc and "design" in svc


def _clarify_customer_links(rt: Runtime, summary: dict) -> list[str]:
    """Brief 339: the interview's answers join the customer ledger as soon as the interview ends (stage 0), so the Clarifier's next visit is shown them with their CUST
    ids, and the stage-0 exit names what the spec still does not account for. 333's p1, p2 and p4 had the answers in the spec's ``resolved_questions`` after the first
    visit, but in the ledger only at the stage-2 exit; the Clarifier's visits had gone on its own spec checks by then. Returns the link problems (empty with the tests
    given, no ledger, or nothing owed). Never raises."""
    if not _customer_checks_apply(rt):
        return []
    try:
        from flow import customer_ledger as _cl
        _customer_ledger_refresh(rt, summary)
        return _cl.link_problems_for_design(rt.design)
    except Exception as e:                                       # noqa: BLE001 (a record must never stop the run)
        log_routing_event(rt, "customer_ledger_error", error=f"{type(e).__name__}: {e}"[:300])
        return []


def _claims_at_gate(rt: Runtime, state: State, spec: dict, settled: bool) -> tuple[dict, list[str]]:
    """Brief 492, ``--claims`` (default off: nothing is called or written). ``(the specification as it now stands on disk, failing lines)``. The customer's sentences are cut as soon
    as the interview has ended; the agent's own choices and the links are looked at once the specification would pass. A failing line comes only while two further visits are left."""
    if getattr(rt.cfg, "claims", "off") == "off":
        return spec, []
    from agent.graph import own_choices
    st = customer_pages.load_state(rt)
    ask = customer_pages._asker(rt, st)
    own: list[str] = []
    if settled and claims.on(rt.cfg, "choices"):
        used = stage0_wait.charged(0, int((state.get("visits") or {}).get("0", 0)), int(state.get("free0_total") or 0))
        spec, own = own_choices.at_gate(rt, spec, used + 1 < entry_limit(0, rt.cfg.run_limits, False), ask)
    if claims.on(rt.cfg, "split"):
        spec = claims.at_gate(rt, spec, settled and not own, ask)
    customer_pages.save_state(rt, st)
    return spec, own


def _judged_before_interview(rt: Runtime, spec: dict, ev: dict) -> list[str]:
    """Brief 379: what else the stage-0 exit can judge when the register map stops the visit before the interview: the requirements' wording,
    the constants and the customer links already in the ledger. The interview's own findings (unconfirmed variables, proof methods) need it."""
    errs = requirement_quality_errors(spec)
    cf = spec_constants_findings(rt)
    errs += ["constants " + f"{f['code']} {f['where']}: {f['message']}" for f in cf]
    ev["spec_constants"] = {"findings": cf}
    if _customer_checks_apply(rt):
        try:
            from flow import customer_ledger as _cl
            errs += _cl.link_problems_for_design(rt.design)
        except Exception as e:                                       # noqa: BLE001 (a record must never stop the run)
            log_routing_event(rt, "customer_ledger_error", error=f"{type(e).__name__}: {e}"[:300])
    return errs


def _customer_owed_note(rt: Runtime) -> str:
    """Brief 339: what the customer said that spec.yaml does not yet account for, one line per entry with its CUST id, where it came from and its text, for the
    Clarifier's visit (at the stage-0 exit, and when stage 2 sends the run back): whole entries up to the limit of a list (agent/core/cut.py), then a line that names the rest."""
    if not _customer_checks_apply(rt):
        return ""
    try:
        from flow import customer_ledger as _cl
        gaps = _cl.link_gaps_for_design(rt.design)
    except Exception:                                            # noqa: BLE001
        return ""
    if not gaps:
        return ""
    lines = [f"{g['id']} ({g['source']}, {g['kind']}): {cut.clip(g['text'], cut.FIELD_CHARS)}" for g in gaps]
    shown, left = told.choose(rt, "clarify", lines)
    body = "\n".join([*shown, *([cut.more(left)] if left else [])])
    told.part(rt, "clarify", "customer statements owed", [body], left, shown)
    return ("\nCustomer statements spec.yaml does not account for yet (each needs a requirement with from: [its id], or a declined_customer_requirements entry with a reason; "
            "a naming or language statement is accounted for when the spec carries the name or language):\n" + body + "\n")


def trace_record(design: Path, root: Path, stage: int | None = None) -> dict:
    """Brief 53: build the traceability matrix (flow/traceability.py) from the evidence that exists now and write
    build/trace/trace.json and trace.md (the review index shows it). Recorded, not a stage-exit gate; evidence a later
    stage makes (analysis, hardware, coverage) is deferred while its file is absent. Brief 340: with ``stage`` before 9 the evidence of a gate a later stage
    makes (a ``post_route:`` gate at stage 2: value absent, stage not run) is deferred too; at stage 9, and with no stage, nothing new is deferred. Never raises."""
    from flow import traceability as tr
    b = design / "build"
    gates, hw = b / "base" / "gates.json", b / "bringup" / f"{design.name}_bringup.json"
    runs = b / "verif" / "sim"
    defer = tuple(m for m, f in (("analysis", gates), ("hardware", hw)) if not f.is_file())
    if not list(runs.glob("seed*/coverage*")):
        defer += ("coverage",)
    if stage is not None and stage < 9:
        defer += ("awaiting",)                                   # brief 340: evidence a later stage makes
    # the baseline is fixed: the last record with no stale requirement (the first record, the first time). It moves on only
    # when nothing is stale, so a requirement whose text changed stays stale on every later record (gate and review alike)
    # until its evidence changes or a person re-confirms it; comparing with the previous record would clear it by itself
    base = b / "trace" / "baseline.json"
    try:
        json.loads(base.read_text())
    except (OSError, ValueError):                                # absent or unreadable: no baseline this time
        base = None
    if links.enabled():                                          # brief 395: an older record is never read as this visit's
        (b / "trace" / "trace.json").unlink(missing_ok=True)
    try:
        t = tr.build(design, runs, coverage=runs, formal=root / "build" / "verif" / "formal", gates=gates if gates.is_file() else None,
                     hw=hw if hw.is_file() else None, baseline=base, defer=defer)
    except Exception as e:                                       # noqa: BLE001 (a record must never stop the run)
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:400]}
    (b / "trace").mkdir(parents=True, exist_ok=True)
    text = json.dumps(t, indent=1, default=str) + "\n"
    (b / "trace" / "trace.json").write_text(text)
    (b / "trace" / "trace.md").write_text(tr.to_markdown(t))
    if t["gates"]["changed_requirements_reverified"]["pass"]:
        (b / "trace" / "baseline.json").write_text(text)
    try:                                                         # brief 210: the readable form, REQUIREMENTS_REPORT.md at the design root
        from flow import requirements_report as rr
        rr.write(design, t)
    except Exception as e:                                       # noqa: BLE001 (a record must never stop the run)
        (b / "trace" / "requirements_report_error.txt").write_text(f"{type(e).__name__}: {e}\n")
    return {"ok": t["pass"], "gates": {k: v["pass"] for k, v in t["gates"].items()}, "defer": list(defer),
            "changed": {k: t["change"][k] for k in ("text_changed", "evidence_changed", "stale")}}


def _customer_gate(rt: Runtime, stage: int | None = None) -> dict:
    """Brief 332: ``flow.customer_ledger.gate_for_design``, recorded in ``build/trace/customer_gate.json``. A design run without the interview's ledger, or with
    given tests, does not apply. Never raises."""
    from flow import customer_ledger as _cl
    g = {"ok": True, "applies": False, "problems": [], "hardware": [], "note": "not applicable"}
    if "verif" in tuple(rt.cfg.services) and "design" in tuple(rt.cfg.services):
        g = _cl.gate_for_design(rt.design, stage)
        # the matrix is built from the test plan: with a plan there and no record, the connection is broken (without one there is nothing to build from, and
        # the gate keeps its own rule: a note before stage 9, a failure at 9)
        if (links.enabled() and g.get("applies") and stage is not None and (rt.design / "verif" / "testplan.yaml").is_file()
                and not (rt.design / "build" / "trace" / "trace.json").is_file()):
            g = {**g, "ok": False, "problems": [*g["problems"], "harness fault: the traceability record this gate reads was not written (trace to gate), "
                                                             "so the test and pass checks did not run"]}
    try:
        (rt.design / "build" / "trace").mkdir(parents=True, exist_ok=True)
        (rt.design / "build" / "trace" / "customer_gate.json").write_text(json.dumps(g, indent=1) + "\n")
    except OSError:
        pass
    return g


def selfcheck_tests_role(rt: Runtime, repair_fn: Callable[[list[str]], Any], passes: int = SELF_CHECK_PASSES) -> list[str]:
    """07a2 fix 7 (2): run the V0/V1 (and V2/V3 convention) checks of the gate code, no simulation, on the tests role's output
    and let the role repair what they find before the visit goes on, so convention misses (proof methods, the "random" test
    name, planned cover properties and bins) no longer use stage-2 visits. Every pass is recorded in
    ``build/verif/selfcheck.jsonl``. Returns the problems left (empty: clean)."""
    from flow.verif_gates import static_check
    log = rt.design / "build" / "verif" / "selfcheck.jsonl"
    left: list[str] = []
    for i in range(passes + 1):
        try:
            left = static_check(rt.design, rt.cfg.verif_level)
            if not left and rt.cfg.verif_level in ("V2", "V3"):   # brief 53: every test and property cites a requirement
                from flow.traceability import static_problems
                left = static_problems(rt.design)
        except Exception as e:                                   # a self-check must never stop the run
            left = []
            problems_note = f"self-check not run: {type(e).__name__}: {e}"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a") as f:
                f.write(json.dumps({"visit": rt.visit, "pass": i, "error": problems_note}) + "\n")
            return left
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as f:
            f.write(json.dumps({"visit": rt.visit, "pass": i, "problems": left}) + "\n")
        if not left or i == passes:
            return left
        repair_fn(left)
    return left


def surviving_mutants_note(design: Path, limit: int = 30) -> str:
    """07a2 fix 7 (3): the surviving (and timed-out) mutants of the last mutation run, as file, line and change, for the tests
    role's first repair visit, whatever else failed (the gate text shows five and only when V3 is the first failure). Empty
    when there is no run or no survivor."""
    try:
        mut = json.loads((design / "build" / "verif" / "mutation.json").read_text())
    except (OSError, ValueError):
        return ""
    text = [*(mut.get("survivor_text") or []), *(("timed out, counts as not killed: " + t) for t in mut.get("timed_out_text") or [])]
    if not text:
        return ""
    return (_p("graph/run/surviving_mutants_note_1").format(mut.get('score_pct'), mut.get('killed'), mut.get('evaluated'))
            + "\n".join(f"- {t}" for t in text[:limit]) + (f"\n(+{len(text) - limit} more in build/verif/mutation.json)" if len(text) > limit else ""))







#: brief 209a: what a board with no UART changes in the Designer's and Verifier's instructions (the board file's ``host_access``
#: decides: flow/host_transport.py). Code, not a private prompt: added only for such boards, so every UART board's request is unchanged.
JTAG_NOTE = """
HOST ACCESS ON THIS BOARD (board.yaml host_access): there is NO PL UART. The test shell (fpga_shell, shell/) is not used: the design is built
without it, for that reason (ignore any sentence that says the design's subject is the UART). The host reads and writes the design's
registers through the JTAG register bus, the BSCANE2 USER4 module `jtag_bus` (designs/b58a_trigger/rtl/jtag_bus.sv). If the request supplies it as
data/jtag_bus.sv, leave it there (read-only, byte-identical) and add `{design_rel}/data/jtag_bus.sv` to the build.yaml sources; do NOT copy it into rtl/: the
mutation and CDC-injection checks work on rtl/ and the supplied bus is not yours to mutate. Structure the design as a register core (a module with the
register port below, which you simulate and test directly) and a thin top that only instantiates `jtag_bus`, the reset generator and the core. Put the LEDs, the blink and every register
behaviour in the core (its ports carry them), so the core is the one simulated toplevel and one bench covers the request. Verilator lint and Icarus elaboration of the top still
need BSCANE2, USR_ACCESSE2 and the xpm_cdc_* macros: write simulation-only stand-ins in rtl/xilinx_sim_stubs.sv between `ifndef SYNTHESIS` and `endif` (Vivado supplies the real
ones in synthesis), and never name a stand-in in the build's synthesis sources. Its register port, in the clock domain of the clk
you give it: `h_we`, `h_re` pulses, `h_addr[11:0]` (byte addresses), `h_wdata[31:0]`, `h_rdata[31:0]`; a write takes effect the clock after `h_we`;
after `h_re`, `h_rdata` shows the addressed register within 2 clocks and holds it; unmapped addresses read 0 and ignore writes.
Every design has the common map: 0x000 ID (RO, the design ID), 0x004 BUILD (RO, the bitstream's USR_ACCESS word, the build stamp, read with the
USR_ACCESSE2 primitive), 0x008 SCRATCH (RW, reads back what was written, resets to 0). Your own registers start at 0x010. jtag_bus contains Xilinx
primitives (BSCANE2, xpm_cdc), so simulate and test the register port directly (drive h_we/h_re/h_addr/h_wdata), never jtag_bus itself.
Resource cost to put in the architecture's ranges: `jtag_bus` alone is about 90 LUTs and 413 flip-flops (measured, xck26, Vivado 2026.1, results/209a_pilot_ready), so a design with it
has at least that many; do not predict a range for the whole design that leaves it out.
"""

JTAG_HW_FORMAT = """
Bring-up files for THIS board (no UART, no ILA build; this format replaces any UART or ILA format described above; flow/bringup.py runs them
over the JTAG register bus once the owner approves programming):
- hw_checks.py: `DESIGN_ID = 0x...` (what register 0x000 reads); `make_mock()` returning an instance of a subclass of
  `flow.host_transport.MockBus` (set ID, override `read(addr)` and `write(addr, value)` for YOUR registers from 0x010, written from spec.yaml and
  model.py: it is the register behaviour a correct design shows; the common map 0x000-0x008 is done by MockBus); and
  `run(bus) -> list[(name, ok, detail)]` which checks the design through `bus.rd(addr)` / `bus.wr(addr, value)` against expected values
  computed in Python (from model.py or plain Python), leaves the design at its reset values and keeps LED duty and any soak short.
  The same run(bus) runs in CI on make_mock() and on the board on the real bus (flow.host_transport.run_checks adds the ID, build-stamp and
  scratch checks). hw_checks.py may import only the standard library, `flow.host_transport` and `model`. No tests/test_*_hw.py and no probes.yaml.
- BRINGUP.md written for someone who has not seen the design: sections Setup, Testing (numbered steps, each with its pass or fail rule), Debug aids, If it fails.
Call gates(kind="bringup_ready") to check these files and to run every check against the mock; the stage cannot ask the owner to approve
programming until that passes.
"""


def transport_of(rt_or_cfg: Any) -> str:
    """``uart`` or ``jtag_bus``: from the run's board file (flow/host_transport.py)."""
    from flow import host_transport
    cfg = getattr(rt_or_cfg, "cfg", rt_or_cfg)
    return host_transport.board_transport(cfg.board, ROOT)


def no_ila_build(rt_or_cfg: Any) -> bool:
    """The board has no debug build: the JTAG register bus boards, and a board Quartus builds (brief 352)."""
    return transport_of(rt_or_cfg) != "uart"


def no_shell_conventions(t: str, bullet: str | None = None) -> str:
    """CONVENTIONS for a design without the test shell: no shell source in build.yaml, no fpga_shell bullet, no shell in the test sources."""
    t = t.replace(_p("graph/run/no_shell_conventions_1"), "sources: [{design_rel}/rtl/*.sv]")
    t = t.replace(_p("graph/run/no_shell_conventions_2"),
                  _p("graph/run/no_shell_conventions_3"))
    head, *bullets = t.split("\n- ")
    bullets = [(bullet or _p("graph/run/no_shell_bullet"))[2:] if b.startswith(_p("graph/run/no_shell_conventions_4")) else b for b in bullets]
    return "\n- ".join([head, *bullets])


def vhdl_conventions(t: str) -> str:
    """Brief 55: CONVENTIONS for a VHDL design (``--hdl vhdl``): VHDL file names in rtl/, the VHDL form of the shell
    instance and BUILD_STAMP, the language-boundary bullet (flow/vhdl.py BOUNDARY_NOTES), VHDL sources in the tests."""
    from flow.vhdl import BOUNDARY_NOTES
    t = t.replace(_p("graph/run/vhdl_conventions_1"),
                  _p("graph/run/vhdl_conventions_2"))
    t = t.replace("{design_rel}/rtl/*.sv]", "{design_rel}/rtl/*.vhd]")
    t = t.replace(_p("graph/run/vhdl_conventions_3"), _p("graph/run/vhdl_conventions_4"))
    t = t.replace(_p("graph/run/vhdl_conventions_5"),
                  _p("graph/run/vhdl_conventions_6"))
    t = t.replace(_p("graph/run/vhdl_conventions_7"),
                  _p("graph/run/vhdl_conventions_8"))
    notes = BOUNDARY_NOTES.replace("{", "{{").replace("}", "}}")
    head, *bullets = t.split("\n- ")
    vhdl_bullet = "THIS DESIGN IS WRITTEN IN VHDL-2008. " + notes.split("\n", 1)[1].lstrip("- ").replace("\n- ", "\n  * ")
    return "\n- ".join([head, vhdl_bullet, *bullets])


def board_vendor(board: str | None) -> str:
    from flow.vendor import vendor_for_board
    return vendor_for_board(board)


def _vprompt(name: str, board: str | None) -> str:
    """The private prompt ``graph/run/<name>``, or its ``quartus_`` variant on a board Quartus builds (brief 352: no AMD-only advice there). A pin that
    lacks the variant refuses the run; the Vivado text is never substituted."""
    return _p("graph/run/" + ("quartus_" if board_vendor(board) == "quartus" else "") + name)


#: brief 352: the Verifier's prompt shows how an `analysis` proof is written with a gate only a Vivado build has; on a Quartus board the example is one that exists there
TESTS_GATE_EXAMPLE = ("post_synth:post_synth_resources_in_range", "post_synth:post_synth_analysis_ok")


def role_prompt(role: str, board: str | None) -> str:
    if role in ("rtl", "hwtests"):
        return _vprompt(f"prompt_{role}", board)
    t = PROMPTS[role]
    return t.replace(*TESTS_GATE_EXAMPLE) if role == "tests" and board_vendor(board) == "quartus" else t


def conventions_text(fmt: dict, template: str | None = None) -> str:
    """CONVENTIONS with this run's values; the one place that fills it (the Claude Code arm's tests use it too)."""
    from flow import architecture as am
    vendor = board_vendor(fmt.get("board"))
    t = template or _vprompt("conventions", fmt.get("board"))
    if fmt.get("no_shell"):
        t = no_shell_conventions(t, _vprompt("no_shell_bullet", fmt.get("board")))
    if fmt.get("hdl") == "vhdl":
        t = vhdl_conventions(t)
    return t.format(**{"cdc_prims": ", ".join(am.cdc_primitives(vendor)), "standards": _standards_summary(vendor), **fmt})


def tests_conventions_text(fmt: dict) -> str:
    """05l: the part of ``CONVENTIONS`` that concerns the tests role: where file paths are rooted, the test entry, and the
    verification stages. The rest (constraints, probes, architecture files, standards) is addressed to the Designer and
    names tools (board_constraints, gates) the tests role does not have, so it is not shown to the tests role."""
    head, *bullets = _vprompt("conventions", fmt.get("board")).split("\n- ")
    keep = [b for b in bullets if b.startswith(("File tool paths", "Tests (Verifier)", "Stage 2 ends only"))]
    return conventions_text(fmt, "\n- ".join([head, *keep]))


def _standards_summary(vendor: str = "vivado") -> str:
    from flow.standards_check import QUARTUS_TITLES, RULES
    if vendor == "quartus":          # brief 352: only the rules that vendor's build is judged on, without another vendor's names
        return "\n".join(f"    {k}: {QUARTUS_TITLES.get(k, v[1])}" for k, v in RULES.items() if v[0] == "rtl" and QUARTUS_TITLES.get(k, v[1]))
    return "\n".join(f"    {k}: {v[1]}" for k, v in RULES.items() if v[0] != "review")


def tool_description(name: str, board: str | None) -> str:
    from agent.core.registry import TOOLS
    from agent.core.tools import QUARTUS_DESCRIPTIONS
    return (QUARTUS_DESCRIPTIONS.get(name) if board_vendor(board) == "quartus" else None) or TOOLS[name].describe()


def _core_tools(rt: Runtime, sess: Session, allowed: tuple[str, ...]):
    from langchain_core.tools import StructuredTool

    from agent.core.registry import TOOLS
    out = []
    for name in allowed:
        if name not in FLOW_TOOLS or name not in TOOLS:
            continue
        t = TOOLS[name]

        def fn(_n=name, **kw):
            res = dispatch(sess, _n, kw)
            if "H9" in rt.cfg.arms and _n in H9_COMPACT:
                from agent.core.report_digest import compact_result     # brief 42 H9: the typed summary digest plus the path
                rt.offload_seq += 1
                return cut.head(compact_result(res, _n, rt.design, rt.offload_seq, getattr(sess.jail, "role", None) == "rtl",
                                      "report_digest" in allowed), cut.RESULT_CHARS)
            if "H1" in rt.cfg.arms and getattr(sess.jail, "role", None) == "rtl" and _n not in KNOWLEDGE_TOOLS:
                from agent.graph.context import offload_result       # brief 42 H1
                rt.offload_seq += 1
                return cut.head(offload_result(res, rt.design, _n, rt.offload_seq), cut.RESULT_CHARS)
            return cut.head(json.dumps(res), cut.RESULT_CHARS)
        out.append(StructuredTool.from_function(func=fn, name=f"fda_{name}", description=tool_description(name, sess.board),
                                                args_schema={"type": "object", "properties": t.schema().get(
                                                    "properties", {}), "additionalProperties": False}))
    return out


def _h1_middleware(rt: Runtime, model) -> list:
    """Brief 42 H1: the earlier-summarisation middleware, replacing deepagents' default of the same name; none otherwise."""
    if "H1" not in rt.cfg.arms:
        return []
    from deepagents.backends import StateBackend

    from agent.graph.context import summarisation_middleware
    return [summarisation_middleware(model, StateBackend())]


def _jail_backend(rt: Runtime, role: str):
    """The real design directory, every path checked by the role jail (rtl role)."""
    from deepagents.backends import FilesystemBackend

    from agent.core.security import SecurityError
    jail = RoleJail(rt.session.jail, role)

    def gate(rel: str) -> str | None:
        """Brief 395: the harness's own file tools do not pass ``dispatch``: they meet the same never-rules and run permissions here."""
        from agent.core import permissions as _perm
        try:
            _perm.tool_gate(rt.session, "write_file", {"path": rel})
        except SecurityError as e:
            return str(e)
        return None

    class JailBackend(FilesystemBackend):
        def _resolve_path(self, key):
            p = super()._resolve_path(key)
            rel = str(p.relative_to(rt.design)) if p != rt.design else "."
            try:
                jail.resolve(rel)
            except SecurityError as e:
                raise ValueError(str(e)) from None
            return p

        def write(self, file_path, content):
            try:
                jail.resolve(file_path.lstrip("/"), write=True)
            except SecurityError as e:
                from deepagents.backends.protocol import WriteResult
                return WriteResult(error=str(e))
            if denied := gate(file_path.lstrip("/")):
                from deepagents.backends.protocol import WriteResult
                return WriteResult(error=denied)
            why = jail.content_refusal(_canon(rt, file_path), content)         # brief 316: no new waiver comment through this backend either
            if why:
                from deepagents.backends.protocol import WriteResult
                return WriteResult(error=why)
            bad = check_artefact(_canon(rt, file_path), content, rt.cfg.board)
            if bad:
                from deepagents.backends.protocol import WriteResult
                return WriteResult(error=f"not written: {bad}")
            return super().write(file_path, content)

        def edit(self, file_path, old_string, new_string, replace_all=False):
            try:
                jail.resolve(file_path.lstrip("/"), write=True)
            except SecurityError as e:
                from deepagents.backends.protocol import EditResult
                return EditResult(error=str(e))
            if denied := gate(file_path.lstrip("/")):
                from deepagents.backends.protocol import EditResult
                return EditResult(error=denied)
            f = rt.design / file_path.lstrip("/")
            if f.is_file():
                from deepagents.backends.protocol import EditResult
                from deepagents.backends.utils import perform_string_replacement
                r = perform_string_replacement(f.read_text(errors="replace"), old_string, new_string, replace_all)
                why = None if isinstance(r, str) else jail.content_refusal(_canon(rt, file_path), r[0])
                if why:
                    return EditResult(error=why)
                bad = None if isinstance(r, str) else check_artefact(_canon(rt, file_path), r[0], rt.cfg.board)
                if bad:
                    return EditResult(error=f"not written: {bad}")
            return super().edit(file_path, old_string, new_string, replace_all)

        def delete(self, file_path):
            """Brief 377: the harness offers ``delete`` too. A role deletes single files it may write, never a folder or another role's file."""
            from deepagents.backends.protocol import DeleteResult
            rel = file_path.lstrip("/")
            try:
                jail.resolve(rel, write=True)
            except SecurityError as e:
                return DeleteResult(error=str(e))
            if denied := gate(file_path.lstrip("/")):
                return DeleteResult(error=denied)
            if (rt.design / rel).is_dir() and not (rt.design / rel).is_symlink():
                return DeleteResult(error=f"not deleted: '{file_path}' is a folder; delete its files one by one")
            return super().delete(file_path)

    return JailBackend(root_dir=rt.design, virtual_mode=True)


def drop_superseded(design: Path, jail, before: list[Path], written: dict[str, str]) -> list[str]:
    """Delete files a role wrote in an earlier attempt and did not write again (05c fix 4), through its jail."""
    gone = []
    for p in before:
        rel = str(p.relative_to(design))
        if rel not in written and p.is_file() and rel != MACROS_REL:          # the flow's own file stays (05i)
            jail.resolve(rel, write=True)
            p.unlink()
            gone.append(rel)
    return gone


H9_COMPACT = ("build", "gates", "simulate", "lint")      # brief 42 H9: results of these tools become a summary digest when large
KNOWLEDGE_TOOLS = ("load_skill", "search_docs", "board_constraints", "skill_index", "skill_excerpt")  # never removed or reduced for any role (05f)
SKILL_TOOLS = ("skill_index", "skill_excerpt")      # brief 36: given beside load_skill only when skill routing is on
FILE_TOOLS = ("read_file", "write_file", "list_files")


def ip_lookup_allowed(cfg) -> bool:
    """Brief 150, planner decision (delegated, 2026-11-22): a scored run measures the agent, not the library, so ``ip_lookup`` is
    offered only when the run is known not to be scored. Fail closed: any sign of a scored or benchmark run, or anything
    that cannot be read, withholds it. Scored means: a hidden spec (the oracle interview), the spec-only bench gate
    (``spec_tests``), a spec under ``benchmark/``, a data dir of a task, or ``FDA_SCORED_RUN`` set in the environment.
    Brief 465: ``--library-trial`` with ``--reuse on`` says that the use of the library is what the run measures; then a stand-in customer alone does not
    withhold it. Every other sign still does."""
    try:
        trial = getattr(cfg, "library_trial", False) is True and reuse_route.on(cfg)
        if cfg.spec_tests or ((cfg.hidden_spec is not None or getattr(cfg, "interview", "off") == "oracle") and not trial):
            return False
        if os.environ.get("FDA_SCORED_RUN"):
            return False
        for q in (cfg.spec_md, getattr(cfg, "data_dir", None)):
            if q is not None and "benchmark" in Path(q).resolve().parts:
                return False
        return True
    except Exception:                                  # noqa: BLE001 (cannot tell: not offered)
        return False


def subagent_plan(rt: Runtime, role: str, prompt: str, allowed: tuple[str, ...] = (), repair: bool = False) -> dict:
    """What one sub-agent turn is given, harness-neutral: the system prompt, the first user message, the core
    tools and the limits. Both the Deep Agents run and the Claude Code arm (05c) are built from this, and the
    equivalence test compares them."""
    from agent.core.registry import TOOLS
    from agent.graph.roles import tools_of
    inputs = role_inputs(rt.session, role, previous=repair)
    if role != "rtl":
        prompt += (_p("graph/run/subagent_plan_1"))
    msg = prompt + "\n\nFiles you have:\n" + "\n".join(f"--- {k} ---\n{v}" for k, v in inputs.items())
    msg += skill_compiler.block(rt, role)          # brief 393: reference data, in the user message and never in the system prompt
    core = tuple(n for n in allowed if n in FLOW_TOOLS and n in TOOLS and (n != "ip_lookup" or ip_lookup_allowed(rt.cfg)))
    role_files = tools_of(role)
    files = tuple(n for n in FILE_TOOLS if role_files is None or n in role_files)
    return {"role": role, "system_prompt": prompt, "user_message": msg, "inputs": inputs, "core_tools": core,
            "file_tools": files, "limits": dict(rt.meter.stage_limits), "stage": rt.session.stage, "repair": repair,
            "turns_left": rt.meter.turns_left()}


def _canon(rt: Runtime, path: str) -> str:
    rel = path.lstrip("/")
    return rel.removeprefix(str(rt.design.relative_to(ROOT)) + "/")


def _validating_state_backend(rt: Runtime):
    """The in-memory file backend of the restricted roles, validating known artefacts when the model writes or
    edits them (05c2 fix 4): a malformed file is refused with the line and column, in the model's own turn."""
    from deepagents.backends import StateBackend
    from deepagents.backends.protocol import EditResult, WriteResult
    from deepagents.backends.utils import file_data_to_string, perform_string_replacement

    class ValidatingStateBackend(StateBackend):
        def write(self, file_path, content):
            bad = check_artefact(_canon(rt, file_path), content, rt.cfg.board)
            if bad:
                return WriteResult(error=f"not written: {bad}")
            return super().write(file_path, content)

        def edit(self, file_path, old_string, new_string, replace_all=False):
            fd = self._read_files().get(file_path)
            if fd is not None and fd.get("encoding") != "base64":
                r = perform_string_replacement(file_data_to_string(fd), old_string, new_string, replace_all)
                if not isinstance(r, str):
                    bad = check_artefact(_canon(rt, file_path), r[0], rt.cfg.board)
                    if bad:
                        return EditResult(error=f"not written: {bad}")
            return super().edit(file_path, old_string, new_string, replace_all)

    return ValidatingStateBackend()


def _design_mtimes(design: Path) -> dict[str, float]:
    return {str(p.relative_to(design)): p.stat().st_mtime_ns for p in design.rglob("*")
            if p.is_file() and "build" not in p.relative_to(design).parts and "__pycache__" not in p.parts}


ROLE_MESSAGE_KEEP = 2000


def record_role_message(rt: Runtime, role: str, text: str) -> None:
    """Brief 82P6 (P3): keep the role's last final message (model output, never a prompt) for ``summary.json``: whole when it
    is at most ROLE_MESSAGE_KEEP characters, else its first 300 and last (KEEP - 300) with a marker for what was cut."""
    text = str(text or "").strip()
    if not text:
        return
    if customer_pages.on(getattr(rt, "cfg", None)):             # brief 485: what it asks the customer to confirm, before the text is cut
        customer_pages.note_asks(rt, role, str(rt.session.stage), text)
    if len(text) > ROLE_MESSAGE_KEEP:
        text = text[:300] + f"\n[... {len(text) - ROLE_MESSAGE_KEEP} characters cut ...]\n" + text[-(ROLE_MESSAGE_KEEP - 300):]
    rt.last_role_message[role] = {"stage": rt.session.stage, "visit": rt.visit, "text": text}


def _last_ai_text(out: Any) -> str:
    """The last message's text of a Deep Agents result (best effort: any shape that does not fit gives '')."""
    try:
        m = (out.get("messages") or [])[-1]
        c = getattr(m, "content", None) if not isinstance(m, dict) else m.get("content")
        if isinstance(c, list):
            c = " ".join(str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in c)
        return str(c or "")
    except Exception:                                              # noqa: BLE001
        return ""


def run_subagent(rt: Runtime, role: str, prompt: str, allowed: tuple[str, ...] = (), repair: bool = False) -> dict[str, str]:
    """Run one sub-agent through the harness and model its role is routed to (05f), and account for it per role
    and stage (``role_usage.jsonl``): turns, tokens, wall time, reported cost / plan estimate. Brief 05g adds the turn
    trace to each record: the visit, the turns the role was allowed, how it ended (done / stage_budget / run_budget /
    blocked / error), the tools it called, the refusals it met and the files it wrote."""
    spec = rt.cfg.role_models(rt.session.stage)[model_role(role)]
    base_spec, rinfo = spec, None
    if rt.cfg.routing == "on":                              # brief 214: the routing table and escalation (agent.models.routing)
        spec, rinfo = _routed_spec(rt, role, spec, repair)
    m0, n_cc, t0 = dict(rt.meter.run), len(_cc_calls(rt)), time.monotonic()
    a0, allowed_turns, ended, written = len(rt.session.audit.records), rt.meter.turns_left(), "done", {}
    l0 = len(rt.llm_log)
    before = _design_mtimes(rt.design)
    try:
        written = _run_subagent(rt, role, prompt, allowed, repair, spec)
        return written
    except BudgetExceeded as e:
        ended = "run_budget" if str(e).startswith("run ") else "stage_budget"
        raise
    except ArmBlocked:
        ended = "blocked"
        raise
    except Exception as e:
        ended = f"error:{type(e).__name__}"
        raise
    finally:
        new_cc = [c for c in _cc_calls(rt)[n_cc:] if c.get("role") in (role, None)]       # brief 265: with two lanes the file also holds the other lane's calls
        rows = [r for r in rt.session.audit.records[a0:] if r.get("role") in (role, None)]
        tools: dict[str, int] = {}
        refused: dict[str, int] = {}
        for r in rows:
            if "tool" not in r:                    # an event row (the access gate's entry), not a tool call
                continue
            tools[r["tool"]] = tools.get(r["tool"], 0) + 1
            if r.get("refused"):
                refused[str(r.get("rule"))] = refused.get(str(r.get("rule")), 0) + 1
        called = dict(sorted(Counter(n for e in rt.llm_log[l0:] for n in e.get("tools", [])).items()))
        if spec["harness"] == "claude_code":       # brief 374: the tool server is another process, so this one's audit is empty: the calls' streams hold them
            tools, refused = _summed(new_cc, "tools"), _summed(new_cc, "refused")
            called = dict(tools)
        from agent.models.config import ROLE_PURPOSE
        ent = rt.resolver.entry(ROLE_PURPOSE[model_role(role)], rt.session.stage)
        rec = {"stage": rt.session.stage, "visit": rt.visit, "role": role, "stage_override": base_spec != rt.cfg.role_models()[model_role(role)],
               "harness": spec["harness"], "model": spec["model"],
               "purpose": ent.purpose, "endpoint": ent.endpoint, "entry_hash": ent.hash, "table_hash": rt.resolver.table.hash,   # brief 108
               "effort": spec["effort"], "repair": repair,
               **({"routing": {k: v for k, v in rinfo.items() if k != "spec"}} if rinfo else {}),
               **({"kway_attempt": rt.attempt} if rt.attempt else {}),
               **({"lane_shared": True} if rt.lanes_running > 1 else {}),      # brief 265: turns, tokens and USD below include the other lane's calls made in the same interval
               "turns": int(rt.meter.run["turns"] - m0["turns"]), "turns_allowed": allowed_turns, "ended": ended,
               "tokens": int(rt.meter.run["tokens"] - m0["tokens"]),
               "wall_s": round(time.monotonic() - t0, 1),
               "tools": tools, "refused": refused,
               # every tool the model asked for, built-ins of the Deep Agents harness included (the audit sees only ours)
               "model_tool_calls": called, "context_management": context_management(rt.cfg, [spec["harness"]]), "files_written": sorted(written) if isinstance(written, dict) else [],
               # what changed in the design (the Deep Agents Designer writes through its backend and returns nothing)
               "files_changed": sorted(k for k, v in _design_mtimes(rt.design).items() if before.get(k) != v),
               "cost_usd": None if spec["harness"] == "claude_code" else round(rt.meter.run["usd"] - m0["usd"], 6),
               "plan_cost_estimate_usd": round(sum(c.get("plan_cost_estimate_usd") or 0 for c in new_cc), 4)
               if spec["harness"] == "claude_code" else None}
        with (rt.run_dir / "role_usage.jsonl").open("a") as f:
            f.write(json.dumps(rec) + "\n")


def _summed(rows: list[dict], key: str) -> dict[str, int]:
    out: Counter = Counter()
    for r in rows:
        out.update(r.get(key) or {})
    return dict(sorted(out.items()))


def context_management(cfg: Config, harnesses: list[str]) -> str:
    """Brief 374: what managed the roles' context. H1 acts on the Deep Agents arm only; Claude Code manages its own."""
    if harnesses and all(h == "claude_code" for h in harnesses):
        return "not applicable"
    name = "H1" if "H1" in cfg.arms else "none"
    return f"{name} (Deep Agents roles only)" if "claude_code" in harnesses else name


def token_split(rt: Runtime) -> dict[str, int]:
    """The run's tokens by kind: the meter's (model calls made in this process) plus each charged Claude Code call's (from its record)."""
    out = dict(getattr(rt.meter, "split", {}))
    for c in _cc_calls(rt):
        if not c.get("aborted"):
            for k, v in (c.get("token_split") or {}).items():
                out[k] = out.get(k, 0) + v
    return out


def _routed_spec(rt: Runtime, role: str, spec: dict, repair: bool) -> tuple[dict, dict]:
    """Brief 214: the call's spec after the routing table and escalation, and the record of the decision (a ``route`` event when it differs from today's)."""
    from agent.graph.stages import MACHINE as _M
    from agent.models import routing
    from agent.models.config import ROLE_PURPOSE
    n = next((st.n for st in _M if st.name == rt.session.stage), -1)
    kind = routing.visit_kind(role, rt.route_reasons if role == "rtl" else None, repair)
    streak = rt.streak.streak(n) if rt.streak is not None else 0
    r = routing.route(spec, role, rt.session.stage, kind, streak, rt.resolver.entry(ROLE_PURPOSE[model_role(role)], rt.session.stage).kind)
    if r["changed"] or r["escalated"] or r["skipped"]:
        log_routing_event(rt, "route", role=role, tier=r["tier"], kind=kind, escalated=r["escalated"], streak=streak, model=r["spec"]["model"],
                          effort=r["spec"]["effort"], changed=r["changed"], skipped=r["skipped"], reason=r["reason"])
    return r["spec"], {**r, "model": r["spec"]["model"]}


#: Turns held back while a role runs, for the roles that follow it in the same stage visit (brief 05g). Before this,
#: the stage-9 Designer used the whole stage budget and the tests role never got a turn (luna run f7ba, visits 1-2).
#: Brief 416: per follower, so that turns are held only for a role that still has to run in this visit. A call made after the Designer (the judge's test, a
#: coverage round) gets what is left of the stage's budget.
ROLE_TURN_SHARES = {2: {"model": {"tests": 10, "rtl": 25}, "tests": {"rtl": 25}}, 9: {"rtl": {"tests": 15}}}
ROLE_TURN_RESERVE = {n: {role: sum(by.values()) for role, by in stage.items()} for n, stage in ROLE_TURN_SHARES.items()}


def turn_reserve(rt: Any, n: int, role: str) -> int:
    """The turns held back from ``role`` now. ``rt.to_run`` is the roles the visit has not finished (empty once the gate has it); ``None``, when no
    visit has said, holds the whole reserve."""
    to_run = getattr(rt, "to_run", None)
    if to_run is None:
        return ROLE_TURN_RESERVE.get(n, {}).get(role, 0)
    return sum(v for r, v in ROLE_TURN_SHARES.get(n, {}).get(role, {}).items() if r in to_run)


def turn_mark(rt: Any) -> tuple[int, int, int]:
    """Where the run stands before a role call, for :func:`cut_short`."""
    return len(rt.budget_notes), told.turns(rt), len(_cc_calls(rt))


def cut_short(rt: Any, role: str, mark: tuple[int, int, int]) -> str:
    """Brief 416: why the role calls since ``mark`` did not have their say: given no turn, or ran out of turns or time. "" when they ended by
    themselves. A file that is missing after a cut-short call is not the role's choice."""
    notes, turns0, calls = mark
    if any(x.startswith(f"{role}:") for x in rt.budget_notes[notes:]):
        return "was given no turn (the turn budget was used up)" if told.turns(rt) == turns0 else "ran out of turns before it finished"
    mine = [c for c in _cc_calls(rt)[calls:] if c.get("role") == role]
    if mine and mine[-1].get("subtype") == "error_max_turns":
        return "ran out of turns before it finished"
    if mine and mine[-1].get("timed_out"):
        return "ran out of time before it finished"
    return ""



def role_allowed(role: str, stage_n: int) -> tuple[str, ...]:
    """The core tools ``node_work`` hands each role at each stage, before ``role_tools`` (05l: one place, so the guard
    test builds the same tuple the graph uses)."""
    st = MACHINE[stage_n]
    if stage_n == 0:
        return ("search_docs", "load_skill")
    if role in ("model", "blocktests"):
        return ()
    if role == "tests":
        return ("search_docs", "load_skill", "spec_items", "formal") if stage_n == 2 else ("search_docs", "load_skill", "gates")
    return tuple(t for t in st.tools if t not in ("program", "bringup")) if stage_n != 2 else st.tools


def role_tools(role: str, stage_n: int, verif_level: str, allowed: tuple[str, ...]) -> tuple[str, ...]:
    """The tools a role really gets. 05l: ``mutate`` is offered to nobody. The V3 evidence (the Verilator coverage run and
    the mutation run) is produced by the harness itself (``v3_evidence``), because a gate must not be graded on
    something the model decided to run, and the tests role must not see RTL; the tool stays registered for the owner
    and the MCP server."""
    return tuple(t for t in allowed if t != "mutate")


def effective_tools(role: str, stage_n: int, verif_level: str) -> tuple[str, ...]:
    """Every registered tool a role can call at a stage: what ``subagent_plan`` hands the harness (core tools that are
    flow tools in the registry, plus the role's file tools)."""
    from agent.core.registry import TOOLS
    from agent.graph.roles import tools_of
    allowed = role_tools(role, stage_n, verif_level, role_allowed(role, stage_n))
    files = tuple(n for n in FILE_TOOLS if tools_of(role) is None or n in tools_of(role))
    return tuple(dict.fromkeys([*files, *(n for n in allowed if n in FLOW_TOOLS and n in TOOLS)]))


def with_skill_routing(rt: Runtime, allowed: tuple[str, ...], prompt: str) -> tuple[tuple[str, ...], str]:
    """Brief 36: with skill routing on, a role that may load skills also gets ``skill_index`` and ``skill_excerpt`` and
    the stage's shortlist (names and descriptions) at the end of its prompt. Off: both come back unchanged."""
    if rt.cfg.skill_routing == "off" or "load_skill" not in allowed:
        return allowed, prompt
    from agent.graph.router import shortlist_text
    return tuple(dict.fromkeys([*allowed, *SKILL_TOOLS])), prompt + shortlist_text(rt.skill_shortlist or {}, rt.skill_notes)


def gap_note(cfg: Any, n: int) -> str:
    """Brief 255: the gap-report note (brief 229) for a model call of stage ``n``: every role call after the Clarifier carries it when ``--spec-return on``
    (stage 1's Designer, the Verifier's self-check repair, the coverage-loop round and the stage-9 bring-up tests included; brief 254 found the note on the
    stage-2 first calls only). Stage 0 is the Clarifier's: it is not told, and may not write the file."""
    return SR.GAP_NOTE if getattr(cfg, "spec_return", "off") == "on" and n >= 1 else ""


@role_start.guard                                                            # brief 400
def run_role(rt: Runtime, role: str, prompt: str, allowed: tuple[str, ...] = (), repair: bool = False) -> dict[str, str]:
    """``run_subagent`` with the stage's turn reserve for the roles after this one. A role that ends on the stage turn
    budget does not stop the visit: the roles after it still run (the gate decides). The run-wide limit still stops the
    run, but only once the real limit (without the reserve) is reached."""
    n = next((st.n for st in MACHINE if st.name == rt.session.stage), -1)
    allowed = role_tools(role, n, rt.cfg.verif_level, allowed)
    allowed, prompt = with_skill_routing(rt, allowed, prompt)
    prompt += left_to_right_note(getattr(rt.cfg, "board", None))             # brief 356: here, not at each call, so no role, repair or later stage can miss it
    prompt += widths_note(getattr(rt.cfg, "board", None))                    # brief 358: the board's port widths, the same way
    prompt += ask_form.note(rt, role)                                        # brief 487: the points the customer does not care about ("" without one)
    prompt += claims.note(rt, role)                                          # brief 492: link to the statements of a sentence that was cut ("" without one)
    prompt += answers_kept.note(rt, role)                                    # brief 440/444, --answers-note on (default off): the customer's request and answers, word for word
    required_facts.check(rt.cfg, getattr(rt, "design", None), role, n, prompt)     # brief 393: they are there, or the run stops before the call
    skill_compiler.prepare(rt, role, n, allowed)                              # brief 393: the skills this call is sent, chosen by code
    if getattr(rt.cfg, "concurrency", "off") == "on" and n == 2 and role in ("model", "tests", "rtl"):
        allowed = tuple(dict.fromkeys([*allowed, "bus"]))       # brief 265: read the others' checkpoints, post a note, wait for one
    if "H9" in rt.cfg.arms and "report" in allowed:          # brief 42 H9: typed digests beside the raw report tool
        allowed = tuple(dict.fromkeys([*allowed, "report_digest"]))
    rt.meter.reserved = turn_reserve(rt, n, role)
    turns0 = told.turns(rt)
    try:
        with rt.meter.draw_kept() if n == 9 and role == "tests" else contextlib.nullcontext():      # brief 420
            out = run_subagent(rt, role, prompt, allowed, repair)
        told.sent(rt, role, prompt)                      # brief 411: what the message held, now that the role has had it
        return out
    except BudgetExceeded as e:
        if told.turns(rt) > turns0:               # it had the message and ran out of turns; with no turn it was given nothing
            told.sent(rt, role, prompt, ended="budget")
        rt.meter.reserved = 0
        try:
            rt.meter.check()
        except BudgetExceeded:
            if str(e).startswith("run "):
                raise                                   # the real run limit
        rt.budget_notes.append(f"{role}: {e}")
        return {}
    finally:
        rt.meter.reserved = 0


def _run_subagent(rt: Runtime, role: str, prompt: str, allowed: tuple[str, ...], repair: bool, spec: dict) -> dict[str, str]:
    """Run one sub-agent. Deep Agents: restricted roles see only their seeded inputs (in-memory backend) and
    their outputs are copied into the design through the role jail. Returns {path: content} written."""
    if spec["harness"] == "claude_code":
        rt.resolver.unreplayable(f"the {role} role")        # brief 107: counted when recording, refused on replay and at level 1
        from agent.claude_code_arm.arm import run_subagent_cc
        return run_subagent_cc(rt, {**subagent_plan(rt, role, prompt, allowed, repair),
                                    "model": spec["model"], "effort": spec["effort"]})
    from deepagents import HarnessProfile, create_deep_agent, register_harness_profile
    from deepagents.backends.utils import create_file_data, file_data_to_string
    from deepagents.profiles.harness.harness_profiles import GeneralPurposeSubagentProfile

    register_harness_profile("fda", HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)))
    sess = role_session(rt.session, role)
    from agent.models.config import ROLE_PURPOSE
    model = chat_model(rt.resolver.chat(ROLE_PURPOSE[model_role(role)], rt.session.stage), rt.meter, rt.llm_log)
    plan = subagent_plan(rt, role, prompt, allowed, repair)
    prompt, msg, inputs = plan["system_prompt"], plan["user_message"], plan["inputs"]
    mw = _h1_middleware(rt, model)
    if role in ("rtl", "firmware"):            # these two edit the files on disk, so their tools (compile_firmware) see the edit
        agent = create_deep_agent(model=model, tools=_core_tools(rt, sess, allowed), system_prompt=prompt,
                                  backend=_jail_backend(rt, role), **({"middleware": mw} if mw else {}))
        role_start.launched()
        out = agent.invoke({"messages": [{"role": "user", "content": msg}]}, {"recursion_limit": 200})
        record_role_message(rt, role, _last_ai_text(out))
        return {}
    agent = create_deep_agent(model=model, tools=_core_tools(rt, sess, allowed), system_prompt=prompt,
                              backend=_validating_state_backend(rt), **({"middleware": mw} if mw else {}))
    role_start.launched()
    out = agent.invoke({"messages": [{"role": "user", "content": msg}],
                        "files": {f"/{k}": create_file_data(v) for k, v in inputs.items()}},
                       {"recursion_limit": 120})
    written = {}
    superseded: list[Path] = []
    if role == "tests" and not repair:        # a fresh write replaces the role's earlier output; a repair edits it
        superseded = [p for d in ("tests", "verif") for p in sorted((rt.design / d).rglob("*"))
                      if p.is_file() and "__pycache__" not in p.parts and p.name != "__init__.py"]
    for path, data in (out.get("files") or {}).items():
        rel = _canon(rt, path)                                            # the repo-relative design path
        content = file_data_to_string(data)
        if inputs.get(rel) == content:
            continue                                                      # seeded and not changed
        r = dispatch(sess, "write_file", {"path": rel, "content": content})
        if not r.get("refused"):
            written[rel] = r["output"]
    if superseded and written:                    # 05c fix 4: a rewrite replaces the role's earlier output
        drop_superseded(rt.design, sess.jail, superseded, written)
    return written


# --- nodes --------------------------------------------------------------------------------------------------------

def floors_text() -> str:
    """The V3 floors the gate applies (flow/verif_floors.yaml), as one sentence for the tests role."""
    from flow.verif_gates import load_floors
    f = load_floors()
    return (f"functional bins {f['functional_bins_pct']}%, cover properties {f['cover_properties_pct']}%, line {f['line_pct']}%, "
            f"toggle {f['toggle_pct']}%, mutation score {f['mutation_score_pct']}%, at least {f['seeds_min']} seeds")


def tests_checklist(rt: Runtime, stage: int, repair: bool) -> str:
    """The stage-entry checklist of the tests role (brief 05g): the exact files each gate reads, so the role does not
    have to find them out from a failed gate. Plain text built from the design's own names; no reference content."""
    from agent.core.runner import tool_available
    name = rt.cfg.name
    formal = tool_available("sby")
    quartus = board_vendor(getattr(rt.cfg, "board", None)) == "quartus"          # brief 352: no debug build there, so no capture checks and no probe names; the test reads the result
    lines = ["", "", _p("graph/run/tests_checklist_1")]
    if stage == 2:
        lines += [
            _p("graph/run/tests_checklist_2").format(name),
            _p("graph/run/tests_checklist_3"),
            _p("graph/run/tests_checklist_4"),
            "4. `formal` methods: " + (
                _p("graph/run/tests_checklist_5") if formal else
                _p("graph/run/tests_checklist_6")),
            _p("graph/run/tests_checklist_7"),
            *([_p("graph/run/tests_checklist_8")]
              if rt.cfg.verif_level == "V3" else []),
            *([_p("graph/run/tests_checklist_9").format(floors_text())]
              if rt.cfg.verif_level == "V3" else []),
            ("8" if rt.cfg.verif_level == "V3" else "6") + _p("graph/run/tests_checklist_10") + name + (_p("graph/run/tests_checklist_11").replace(", hw_checks.py", "").replace(", ila_captures", "")
                                                                                                          if quartus else _p("graph/run/tests_checklist_11")),
        ]
    else:
        lines += [
            _p("graph/run/tests_checklist_12").format(name),
            *([] if quartus else [_p("graph/run/tests_checklist_13")]),
            (_p("graph/run/tests_checklist_14").replace(", and probes.yaml for the probe names", "") if quartus else _p("graph/run/tests_checklist_14")),
            _p("graph/run/tests_checklist_15").format(name),
        ]
    lines.append(_p("graph/run/tests_checklist_16") + (
        _p("graph/run/tests_checklist_17") if repair else
        "A file you leave out is a failed gate."))
    return "\n".join(lines) + "\n"


def _rt(state: State) -> Runtime:
    return _RT[state["run_id"]]


def retrieve_memory(rt: Runtime, state: State) -> list[dict]:
    """Brief 217 (R4): the records whose trigger equals the evidence keys of the failure this repair visit answers: at most three, exact on gate, finding id
    and signature class, from the knowledge bank's ``repairs/`` and this run's own staging. Recorded in the run whether or not anything matched."""
    from agent.graph import repair_memory as _rm
    keys = (state.get("rm") or {}).get("keys") or []
    bank = getattr(getattr(rt.session, "bank", None), "root", None)
    extra = Path(os.environ["FDA_REPAIR_RECORDS"]) if os.environ.get("FDA_REPAIR_RECORDS") else None     # an unmerged batch of records (a folder), for measurements
    pool = _rm.bank_records(bank) + _rm.load_records(*([extra] if extra else []), _rm.staging(rt.run_dir) / "records")
    held = tuple(x for x in os.environ.get("FDA_REPAIR_MEMORY_EXCLUDE_RUNS", "").split(",") if x)      # an evaluation holds out the runs a record came from
    got = _rm.retrieve(pool, keys, family=_rm.family_of(rt.design), exclude_runs=held)
    ev = _rm.log_retrieval(rt.run_dir, rt.visit, keys, got, len(pool))
    log_routing_event(rt, "repair_memory_retrieval", visit=ev["visit"], keys=ev["keys"], pool=ev["pool"], offered=ev["offered"])
    return got


def stage2_plan(rt: Runtime, state: State) -> dict[str, list[str] | None]:
    """Which stage-2 roles run this visit, in order. ``None``: a fresh write (the artefact does not exist yet); a list:
    a repair of that role's own output, with the failures that role owns. Roles not listed are frozen."""
    from flow import sources
    from flow.quartus.held_data import BENCH
    d = rt.design
    have = {"model": (d / "model.py").is_file(),
            "tests": bool(list((d / "tests").glob("test_*_rtl.py"))) if (d / "tests").is_dir() else False,
            # every language: a VHDL design's RTL exists too (brief 153); a copied library block is not the design's RTL (brief 386)
            "rtl": bool([p for p in sources.design_rtl(d) if p.relative_to(d).as_posix() not in reuse_route.copied(d)])}
    owners = dict(state.get("owners") or {})
    if "R2" in getattr(getattr(rt, "cfg", None), "arms", ()) and owners:                 # brief 213: the repair visit is shown what earlier visits tried and why each failed
        from agent.graph.feedback import with_ledger
        owners = with_ledger(owners, state.get("ledger"))
    if "R4" in getattr(getattr(rt, "cfg", None), "arms", ()) and owners and (state.get("rm") or {}).get("keys"):    # brief 217: records of the same evidence
        from agent.graph import repair_memory as _rm
        owners = _rm.with_memory(owners, retrieve_memory(rt, state))
    plan: dict[str, list[str] | None] = {}
    svc = tuple(getattr(getattr(rt, "cfg", None), "services", ("req", "design", "verif")))
    for role in ("model", "tests", "rtl"):
        if (role == "rtl" and "design" not in svc) or (role in ("model", "tests") and "verif" not in svc):
            continue                                     # brief 261: a service that is off: its artefact is given and locked, its role never runs
        if not have[role]:
            plan[role] = None                            # nothing to repair: write it
        elif role in owners:
            plan[role] = list(owners[role])
        elif not owners and role in ("rtl", "tests"):    # arrived from a later stage's failure: the RTL is the suspect, unless the line says the bench is (brief 460)
            detail = str(state.get("detail") or "").strip()
            reasons = [str(f) for f in state.get("fails") or []] + ([detail] if detail else [])      # brief 411: one line, one reason
            reasons = [r for r in reasons if (BENCH in r if role == "tests" else f"({BENCH}" not in r or "verif" not in svc)]
            if reasons:                                  # 05h: no reason, no repair visit (it only invites churn)
                plan[role] = reasons
    return plan


def soc_sheet(design: Path) -> str:
    """The interface sheet and the header, from build.yaml as it is now; the reason when they cannot be made, else ""."""
    from flow.softcpu import agent as soc_agent, config as soc_config
    try:
        cfg = soc_agent.build_cfg(design) or {}
        soc_agent.write_sheet(design, soc_config.soc_params(cfg, cfg.get("part")))
    except soc_config.ConfigError as e:
        return str(e)[:300]
    return ""


def firmware_turn(rt: Runtime, state: State, one: Any) -> None:
    """Brief 337B2: on a design with ``soc:`` in build.yaml, the firmware writer runs after the other stage-2 roles: fresh when there is no program yet,
    as a repair when the failure is the program's (``owners["firmware"]``), else not at all. The interface sheet and the header are generated first, from
    build.yaml alone; a build.yaml they cannot be generated from leaves the role out (the gate refuses it and the Designer repairs it)."""
    if not is_soc(rt.design):
        return
    from flow.softcpu import agent as soc_agent
    own = (state.get("owners") or {}).get("firmware")
    have = any(p.is_file() for p in (rt.design / soc_agent.FW_DIR).rglob("*"))
    if have and not own:
        return
    if why := soc_sheet(rt.design):
        log_routing_event(rt, "firmware_role_skipped", why=why)
        return
    rt.route_reasons = list(own) if own and have else None
    one("firmware", rt.route_reasons)


def _policy(rt: Any) -> Any:
    """The run's permission policy (brief 222); a runtime without one (a test double) has none, and nothing is gated."""
    return getattr(rt, "policy", None)


def _perm_stop(rt: Runtime, n: int, why: list[str], needs: list[str]) -> dict:
    from agent.core import permissions as P
    msg = "permission denied: " + "; ".join(why)
    _run_event(rt, "permission_stop", MACHINE[n].name, n=n, needs=needs, why=msg[:300])
    return {"stop": msg, "stop_detail": {"permission": {"mode": _policy(rt).mode, "needs": needs, "why": why,
                                                        "change": "python -m agent resume " + rt.run_id + " --permissions ask|auto|full, or --allow <action>"}}}


def permission_entry(rt: Runtime, state: State, n: int) -> dict | None:
    """Brief 222: what stage ``n`` needs is looked up in the run's policy. A ``deny`` returns the update that stops the run; an ``ask`` pauses on a
    ``permission`` interrupt (the Navigator's question panel, or a headless stop that lists what is needed); an ``allow`` is logged and the stage goes on.
    The board actions are asked at the stage-9 hardware approval, not here, so the owner is asked about the board once, with the bitstream in front of them."""
    pol = _policy(rt)
    if pol is None:
        return None
    from agent.core import permissions as P
    from langgraph.types import interrupt
    st = MACHINE[n]
    actions = list(P.stage_actions(n, st.tools))
    if float(rt.meter.run.get("usd") or 0) >= pol.ask_above_usd:
        actions.append("spend_model_money")
    ask, deny = [], []
    for a in actions:
        d = pol.decide(a, n, f"stage {n} {st.name}", log=False)
        if a in P.HW_APPROVAL_ACTIONS and d.result == P.ASK:
            continue                                         # asked at the hardware approval
        if d.result == P.DENY:
            pol.record(d, n, f"stage {n} {st.name}")
            deny.append((a, d.by))
        elif d.result == P.ASK:
            pol.record(d, n, f"stage {n} {st.name}")
            ask.append(a)
        else:
            pol.record(d, n, f"stage {n} {st.name}")
    if deny:
        return _perm_stop(rt, n, [f"{P.BY_NAME[a].label} ({a}) is {P.DENY}ed by {by}" for a, by in deny], [a for a, _ in deny])
    if not ask:
        return None
    reply = interrupt({"kind": "permission", "stage": n, "stage_name": st.name, "mode": pol.mode, "needs": ask,
                       "actions": [{"action": a, "label": P.BY_NAME[a].label, "plain": P.BY_NAME[a].plain} for a in ask],
                       "resume": f"python -m agent resume {rt.run_id} --reply '{{\"decision\": \"allow\"}}'"})
    if not isinstance(reply, dict):
        reply = {"decision": "deny"}
    by = str(reply.get("by") or "you")[:40]
    yes = set(reply.get("allow") or []) if isinstance(reply.get("allow"), list) else set()
    if reply.get("decision") == "allow":
        yes |= set(ask)
    yes &= set(ask)
    no = [a for a in ask if a not in yes]
    if yes:
        pol.grant(sorted(yes), by, n, f"asked at stage {n} {st.name}")
    if no:
        pol.refuse(no, by, n, f"asked at stage {n} {st.name}")
        return _perm_stop(rt, n, [f"{P.BY_NAME[a].label} ({a}) was declined by {by}" for a in no], no)
    _run_event(rt, "permission_granted", st.name, n=n, actions=sorted(yes), by=by)
    return None


def turn_budget_stop(meter: Any, n: int) -> tuple[str, dict] | None:
    """Brief 334: ``(stop line, detail)`` when the run has no turn left for stage ``n``, else None. Stages before the last one are held to the run's turn cap, the last
    stage to the cap plus the turns kept for it (``stages.FINAL_STAGE_TURN_RESERVE``); the line says which budget ran out and how much of it each part had."""
    lim = meter.run_turn_limit()
    if lim is None or meter.run["turns"] < lim:
        return None
    used, cap, res = int(meter.run["turns"]), int(meter.run_limits["turns"]), int(meter.final_reserve)
    if res and n >= meter.final_stage:
        why = (f"budget: the run's turn budget is used up: {used} of {lim} turns ({cap} for stages 0 to {meter.final_stage - 1}, {res} kept for stage {meter.final_stage}); "
               f"stage {n} was given no turn")
    elif res:
        why = (f"budget: the run's turn budget is used up before stage {n}: {used} of {lim} turns; stages 0 to {meter.final_stage - 1} may use {cap}, "
               f"and the {res} kept for stage {meter.final_stage} are not spent on earlier stages")
    else:
        why = f"budget: the run's turn budget is used up before stage {n}: {used} of {lim} turns"
    return why, {"kind": "turn_budget", "stage": n, "turns_used": used, "turn_cap": cap, "reserve": res, "limit_for_stage": int(lim)}


def scale_turn_cap(rt: Runtime, n: int) -> None:
    """Brief 234: from stage 2 on, a run whose turn cap is still the default takes ``run_turn_cap(blocks of architecture.yaml)``. An
    explicit cap (any other number) stays as given; the cap is never lowered below what it was."""
    if n < 2:
        return
    lim = rt.meter.run_limits
    cur = int(lim.get("turns", 0))
    if cur not in (int(RUN_LIMITS["turns"]), rt.meter.turns_auto):
        return
    cap = run_turn_cap(len(_arch_blocks(rt.design)))
    if cap > cur:
        lim["turns"] = rt.meter.turns_auto = cap
        log_routing_event(rt, "run_turn_cap_scaled", blocks=len(_arch_blocks(rt.design)), turns_cap=cap)


# --- brief 265: concurrent roles ----------------------------------------------------------------------------------

def bus_ports(rt: Runtime) -> list[str]:
    try:
        return [str(p.get("name")) for p in (_spec(rt).get("ports") or []) if isinstance(p, dict) and p.get("name")][:200]
    except Exception:                                              # noqa: BLE001 (a checkpoint must never stop the run)
        return []


def bus_requirement_ids(rt: Runtime) -> list[str]:
    try:
        return [str(r.get("id")) for r in (_spec(rt).get("requirements") or []) if isinstance(r, dict) and r.get("id")][:200]
    except Exception:                                              # noqa: BLE001
        return []


def bus_post(rt: Runtime, actor: str, kind: str, fields: dict | None = None, snapshot: str | None = None, **kw: Any) -> dict | None:
    """Post one checkpoint; a refusal is already logged by the bus (``refused.jsonl``) and never stops the run."""
    from agent.graph import bus as _bus
    b = _bus.for_runtime(rt)
    if b is None:
        return None
    try:
        return b.post(actor, kind, fields, snapshot=snapshot, **kw)
    except _bus.BusRefused:
        return None


def bus_snapshot(rt: Runtime, actor: str, state: str) -> str | None:
    """``Bus.post_snapshot`` that never stops a run: a refused post (already logged) leaves the snapshot id from the files and no checkpoint."""
    from agent.graph import bus as _bus
    from flow import sources
    b = _bus.for_runtime(rt)
    if b is None or not sources.design_rtl(rt.design):
        return None
    try:
        return b.post_snapshot(actor, state, bus_ports(rt), len(sources.design_rtl(rt.design)))
    except _bus.BusRefused:
        return _bus.snapshot_hash(rt.design)


def bus_open_stage2(rt: Runtime, bus: Any) -> None:
    """The specification and its port list are frozen when stage 2 starts (once per spec hash)."""
    from agent.graph import bus as _bus
    h = _bus.file_hash(rt.design, ("spec.yaml",))
    if any(r["kind"] == "spec_frozen" and r["fields"].get("spec_hash") == h for r in bus.read_all()):
        return
    bus_post(rt, "flow", "spec_frozen", {"spec_hash": h, "requirement_ids": bus_requirement_ids(rt)})
    bus_post(rt, "flow", "port_list_frozen", {"ports": bus_ports(rt)})


def bus_after_role(rt: Runtime, bus: Any, role: str) -> None:
    from agent.graph import bus as _bus
    from flow import sources
    if role == "model" and (rt.design / "model.py").is_file():
        bus_post(rt, "modeller", "model_ready", {"model_hash": _bus.file_hash(rt.design, ("model.py",))})
    elif role == "tests":
        n = len(list((rt.design / "tests").glob("test_*_rtl.py"))) if (rt.design / "tests").is_dir() else 0
        bus_post(rt, "verifier", "tests_ready", {"tests_hash": _bus.file_hash(rt.design, ("tests/**/*", "verif/**/*")), "count": n})
    elif role == "rtl":
        files = sources.design_rtl(rt.design)
        if files:
            bus_snapshot(rt, "designer", "written")


def run_stage2_lanes(rt: Runtime, bus: Any, plan: dict[str, list[str] | None], one: Callable[[str, list[str] | None], None]) -> None:
    """Brief 265: stage 2's roles in two lanes at once. The verification lane runs the Modeller then the Verifier, the design lane runs the Designer; each posts
    its checkpoints as it goes and they are joined before the gate. A lane's exception is held until the other lane's current call ends, then raised
    (a run-level stop first). One lane alone (a repair visit that only the Designer owns) runs in the calling thread, with the same checkpoints."""
    from agent.graph import lanes as _lanes
    bus_open_stage2(rt, bus)

    def lane(roles: list[str]):
        def go(abort):
            for role in roles:
                if abort.is_set():
                    return
                if role == "tests":
                    bus_post(rt, "verifier", "test_plan_ready", {"requirement_ids": bus_requirement_ids(rt)})
                one(role, plan[role])
                bus_after_role(rt, bus, role)
        return go

    jobs = {name: lane(roles) for name, roles in (("verification", [r for r in ("model", "tests") if r in plan]), ("design", ["rtl"] if "rtl" in plan else [])) if roles}
    rt.lanes_running = len(jobs)
    try:
        res = _lanes.run_concurrently(jobs)
    finally:
        rt.lanes_running = 0
    row = _lanes.record(rt.design, f"stage2_visit{rt.visit}", res, {"roles": {k: [r for r in v] for k, v in (("verification", [r for r in ("model", "tests") if r in plan]), ("design", ["rtl"] if "rtl" in plan else [])) if v}})
    _run_event(rt, "lanes", "rtl-design-creation", overlap_s=row["overlap_s"], wall_s=row["wall_s"], sum_of_lanes_s=row["sum_of_lanes_s"])
    err = _lanes.first_error(res)
    if err is not None:
        raise err


class OverlapJob:
    """Brief 265: a build that runs while the rest of the verification gate runs, on the snapshot that was sim-ready when it started."""

    def __init__(self, rt: Runtime, fn: Callable[[], dict], snapshot: str):
        import threading
        self.rt, self.snapshot, self.res, self.err, self.t0, self.t1 = rt, snapshot, None, None, time.time(), None
        self.th = threading.Thread(target=self._run, args=(fn,), name="overlap-synth")
        self.th.start()

    def _run(self, fn: Callable[[], dict]) -> None:
        try:
            self.res = fn()
        except BaseException as e:                                  # noqa: BLE001 (re-raised in the gate thread by result())
            self.err = e
        finally:
            self.t1 = time.time()

    def result(self) -> dict:
        self.th.join()
        if self.err is not None:
            raise self.err
        return self.res

    def discard(self, why: str) -> None:
        """The verification did not pass while the build was running: the build is not used, and the bus records that nothing of it is credited."""
        self.th.join()
        _run_event(self.rt, "overlap_discarded", "rtl-design-creation", snapshot=self.snapshot, why=why, build_s=round((self.t1 or time.time()) - self.t0, 1))


def bus_gate_nums(gates: dict | None) -> dict:
    """lut, ff and wns_ns of the post-synthesis stage record, when the record has them (best effort; a missing figure is left out)."""
    st = (((gates or {}).get("stages") or {}).get("post_synth") or {})
    util = st.get("utilization") or {}
    out: dict = {}
    for k in ("lut", "ff"):
        v = util.get(k)
        v = v.get("used") if isinstance(v, dict) else v
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = int(v)
    w = (st.get("timing") or {}).get("wns_ns") if isinstance(st.get("timing"), dict) else st.get("wns_ns")
    if isinstance(w, (int, float)) and not isinstance(w, bool):
        out["wns_ns"] = float(w)
    return out


def bus_gate_snapshot(rt: Runtime, state: str) -> str | None:
    """Stage-2 gate (concurrency on): the RTL on disk is a snapshot; a changed RTL supersedes the last one on the bus."""
    return bus_snapshot(rt, "flow", state)


def bus_gate_sim_start(rt: Runtime) -> str | None:
    snap = bus_gate_snapshot(rt, "sim_ready")
    if snap:
        bus_post(rt, "flow", "verification_started", {}, snapshot=snap)
    return snap


def bus_gate_overlap(rt: Runtime, snap: str | None, ev: dict, no_build: bool) -> "OverlapJob | None":
    """The simulation passed: start the synthesis of this snapshot now, while the rest of the verification gate (coverage, mutation, standards, constants, spec test)
    runs. Its result is used only if that gate then passes; otherwise it is discarded and nothing of it is credited."""
    if not snap or no_build or not (ev.get("lint") or {}).get("ok") or not (ev.get("simulate") or {}).get("ok"):
        return None
    bus_post(rt, "flow", "implementation_started", {"stage": "synthesis"}, snapshot=snap)
    return OverlapJob(rt, lambda: _build(rt, "synth"), snap)


def bus_gate_results(rt: Runtime, snap: str | None, ev: dict, ok: bool) -> None:
    """The verification of ``snap`` is over: pass or fail per requirement id (a failure is attributed to a requirement id when the failing test names one),
    and the replay is the failing check's name and message, the stimulus the Designer is shown today, clipped."""
    if not snap:
        return
    ids = bus_requirement_ids(rt)
    ff = (ev.get("simulate") or {}).get("first_failure") or {}
    text = " ".join([str(ff.get("test") or ""), *[str(x) for x in (ff.get("message") or [])]]) if isinstance(ff, dict) else str(ff)
    named = [i for i in ids if re.search(rf"\b{re.escape(i)}\b", text)]
    fails = [] if ok else (named or ["unattributed"])
    fields = {"passes": [i for i in ids if i not in fails] if ok else [], "fails": fails, "all_pass": bool(ok)}     # a failing run credits no requirement as passed: the bench is one run
    if bus_post(rt, "flow", "results", {**fields, "replay": text[:280]} if text.strip() and not ok else fields, snapshot=snap) is None and text.strip():
        bus_post(rt, "flow", "results", fields, snapshot=snap)       # the replay quoted a file a reader may not see: post the ids alone
    if (ev.get("gates_base") or None) and ok:
        bus_post(rt, "flow", "synthesis_done", bus_gate_nums(ev.get("gates_base")), snapshot=snap)


class ReverifyJob:
    """Brief 265: stages 3 to 9, concurrency on: the RTL on disk is a snapshot nobody has verified (a closure step changed it), so the simulation of it runs
    in a thread while the stage's own build runs."""

    def __init__(self, rt: Runtime, snap: str, n: int):
        import threading
        self.rt, self.snap, self.res, self.t0 = rt, snap, None, time.time()
        bus_post(rt, "flow", "verification_started", {}, snapshot=snap)
        bus_post(rt, "flow", "implementation_started", {"stage": MACHINE[n].name[:40]}, snapshot=snap)
        self.th = threading.Thread(target=self._run, name="reverify")
        self.th.start()

    def _run(self) -> None:
        try:
            self.res = simulate_gate(self.rt.session)
        except BaseException as e:                                  # noqa: BLE001 (reported as a failed verification)
            self.res = {"ok": False, "first_failure": None, "text": f"{type(e).__name__}: {e}"}


def bus_reverify_start(rt: Runtime, n: int) -> "ReverifyJob | None":
    from agent.graph import bus as _bus
    b = _bus.for_runtime(rt)
    if b is None or n < 3:
        return None
    snap = _bus.snapshot_hash(rt.design)
    from flow import sources
    if not sources.design_rtl(rt.design) or b.verification(snap) in ("passed", "failed"):
        return None
    if snap not in {r.get("snapshot") for r in b.snapshots()}:
        bus_snapshot(rt, "flow", "sim_ready")      # the RTL changed after stage 2: a new snapshot supersedes the old
    return ReverifyJob(rt, snap, n)


def bus_reverify_finish(rt: Runtime, job: "ReverifyJob | None", ok: bool, fails: list[str], detail: list[str]) -> tuple[bool, list[str]]:
    """Join the verification thread, post its results, and fail the stage when the snapshot it was building does not pass."""
    if job is None:
        return ok, fails
    job.th.join()
    res = job.res or {"ok": False, "text": "no result"}
    note_cross_check(rt, {"simulate": res}, detail)
    bus_gate_results(rt, job.snap, {"simulate": res}, bool(res.get("ok")))
    _run_event(rt, "reverify", getattr(rt.session, "stage", None), snapshot=job.snap, ok=bool(res.get("ok")), seconds=round(time.time() - job.t0, 1))
    if res.get("ok"):
        return ok, fails
    msg = "snapshot verification: the simulation of the RTL snapshot " + job.snap + " fails while this stage was building it; the build of it is not credited"
    detail.append("[" + msg + "] " + str(res.get("log") or cut.log(str(res.get("text") or ""))))
    return False, [*fails, msg]


def reverify_built(rt: Runtime, state: State, n: int) -> dict | None:
    """Brief 316 (review 315 F1): the sources stage 2's gates read changed after the last passing stage 2 gate (the Designer may write ``rtl/*`` at every
    stage; 4 of the 5 paused runs of 307 and 1 of the 4 of 310 had RTL written after their last stage 2 visit). Before this stage's own build or gate, run
    stage 2's checks (lint, model contract, simulation, the verification gates, the design standards, the derived constants, the independent spec test) on the
    current files in code. Re-run, not re-route: a route costs a stage 2 visit (six, and a route to a stage with none left is a certain stop, review F4) and a
    Designer session even when the change was harmless, while the checks cost minutes of local CPU and no tokens, and only when a file changed.
    Returns None when nothing changed, else ``{"ok", "changed", "fails", "ev"}``; a pass moves the record to the new files, a failure goes back to stage 2
    as ``snapshot verification:`` (classify) and no build runs on a design that no longer passes. Every re-check is a row of ``reverify_built.jsonl``."""
    from agent.graph import built_check as bc
    if len(tuple(rt.cfg.services)) < 3 or n < 3:               # a run with a service off is simulation only and has no later stage
        return None
    rec = bc.load_record(rt.design)
    if rec is None and not (state.get("visits") or {}).get("2"):       # no stage 2 gate ever passed in this run: nothing was verified, nothing to compare
        return None
    changed = bc.changed_since(rt.design, rec)
    if not changed:
        return None
    t0 = time.time()
    st2, here = MACHINE[2], rt.session.stage
    rt.session.stage = st2.name
    detail: list[str] = []

    def d(name, r):
        if not r.get("ok"):
            detail.append(f"[{name}] " + cut.log(str(r.get("output", r.get("text", "")))))
        return r
    ev2: dict[str, Any] = {}
    try:
        lr = d("lint", dispatch(rt.session, "lint", {}))
        ev2["lint"] = {"ok": lr.get("ok"), "text": str(lr.get("output", ""))[-1500:], "log": cut.log(str(lr.get("output", "")))}
        ev2["contract"] = _contract(rt, detail) if "verif" in rt.cfg.services else {"ok": True}
        ev2["simulate"] = simulate_gate(rt.session, d) if ev2["contract"]["ok"] else no_simulation(rt.design, "the model contract fails")
        note_cross_check(rt, ev2, detail)
        ev2["verif"] = d("verif_gates", dispatch(rt.session, "gates", {"kind": "verif"})).get("gates") or {}
        ev2["verif_level"] = rt.cfg.verif_level
        if rt.cfg.verif_level == "V3" and ev2["lint"]["ok"] and ev2["simulate"]["ok"] and (ev2["verif"].get("reached") or "") >= "V2":
            ev2["v3_evidence"] = v3_evidence(rt, True)
            ev2["verif"] = d("verif_gates", dispatch(rt.session, "gates", {"kind": "verif"})).get("gates") or {}
        std = dispatch(rt.session, "gates", {"kind": "standards"})
        ev2["standards"] = std.get("gates")
        from agent.graph.stages import standards_stage
        ev2["standards_fails"] = standards_stage(ev2["standards"], "rtl")[1]
        if ev2["standards_fails"]:
            detail.append("[standards] " + cut.listed(ev2["standards_fails"]))
        ev2["constants"] = constants_gate(rt)
        if constants_blocks(ev2):
            detail.append("[constants] " + cut.listed([f["message"] for f in ev2["constants"]["findings"] if f.get("blocking")]))
        if (rt.cfg.spec_tests and ev2["lint"]["ok"] and ev2["simulate"]["ok"] and not ev2["standards_fails"] and not constants_blocks(ev2)
                and (ev2["verif"].get("reached") or "") >= rt.cfg.verif_level):
            ev2["spec_test"] = spec_test_gate(rt)
            if ev2["spec_test"]["blocks"]:
                detail.append("[spec test] " + cut.clip(ev2["spec_test"]["evidence"]))
    finally:
        rt.session.stage = here
    gates = ("lint", "model_contract", "simulate", "standards_rtl", "constants", "verif_v3")
    ok, fails = exit_check(dataclasses.replace(st2, gates=gates), ev2)
    if ok and (ev2.get("spec_test") or {}).get("blocks"):
        ok, fails = False, ["spec test: an independent bench written from the request alone fails against the design"]
    shown = ", ".join(changed[:6]) + (f" (+{len(changed) - 6} more)" if len(changed) > 6 else "")
    detail.insert(0, "[verified files changed since stage 2] " + ", ".join(changed[:20]))
    bc.log_recheck(rt.run_dir, stage=n, visit=(state.get("visits") or {}).get(str(n)), ok=ok, changed=changed, recorded=bool(rec),
                   fails=fails[:8], seconds=round(time.time() - t0, 1), gates=list(gates))
    _run_event(rt, "reverify_built", MACHINE[n].name, ok=ok, changed=changed[:20], seconds=round(time.time() - t0, 1))
    if ok:
        bc.record_pass(rt.design, visit=(state.get("visits") or {}).get(str(n)), stage=n)
        return {"ok": True, "changed": changed, "fails": [], "ev": ev2, "detail": []}
    head = f"snapshot verification: the files stage 2 verified changed since its last passing gate ({shown}); stage 2's checks on the current files fail"
    return {"ok": False, "changed": changed, "ev": ev2, "detail": detail,
            "fails": [head + ": " + f for f in fails]}


def bus_accept_bitstream(rt: Runtime, ok: bool, fails: list[str]) -> tuple[bool, list[str]]:
    """Stage 9, concurrency on: the bitstream is accepted only with a passing verification of its own snapshot."""
    from agent.graph import bus as _bus
    b = _bus.for_runtime(rt)
    if b is None or not ok:
        return ok, fails
    try:
        b.accept_bitstream(_bus.snapshot_hash(rt.design))
    except _bus.BusRefused as e:
        return False, [*fails, "snapshot verification: " + str(e)]
    return ok, fails


def vivado_busy_stop(rt: Runtime, n: int, visits: dict, n0: int) -> dict | None:
    """Brief 314: a build or check in this visit was refused for the machine-wide Vivado limit and the bounded wait ran out (``agent.core.vivado_busy``).
    That is a fault of the machine, not of the design: the run stops as a harness fault with its own cause, and the visit is given back (it is not
    counted, and it is not a failed gate). ``n0`` is the number of waits that had run out before the visit began."""
    from agent.core import vivado_busy as _vb
    if _vb.gave_up_count(rt.run_dir) <= n0:
        return None
    return vivado_busy_fault_stop(n, visits, _vb.last_gave_up(rt.run_dir) or {})


def vivado_busy_fault_stop(n: int, visits: dict, g: dict) -> dict:
    """The state update for a wait that ran out in stage ``n``: stop as a harness fault (cause vivado_busy) and give the stage's visit back."""
    visits = dict(visits)
    visits[str(n)] = visits.get(str(n), 1) - 1
    if visits[str(n)] <= 0:
        visits.pop(str(n), None)
    mem = g.get("kind") == "low_memory"
    if mem:
        have = f"only {g['available_mib']} MiB" if g.get("available_mib") is not None else "too little memory"
        msg = (f"low memory: the {g.get('what', 'build')} was refused {g.get('refusals', '?')} times because {have} was free (the flow needs {g.get('need_gib', '?')} GiB) "
               f"and the bounded wait of {g.get('waited_s', '?')} s ran out; nothing was built")
    else:
        msg = (f"Vivado busy: the {g.get('what', 'build')} was refused {g.get('refusals', '?')} times for the machine-wide Vivado limit "
               f"(PIDs {g.get('pids') or 'unknown'}, limit {g.get('limit', '?')}) and the bounded wait of {g.get('waited_s', '?')} s ran out; nothing was built")
    return {"visits": visits, "stop": f"harness fault: {msg}",
            "stop_detail": {"kind": "harness_fault", "cause": "low_memory" if mem else "vivado_busy", "stage": n, "message": msg, "refusals": g.get("refusals"),
                            "waited_s": g.get("waited_s"), "pids": g.get("pids"), "limit": g.get("limit"),
                            **({"available_mib": g.get("available_mib"), "need_gib": g.get("need_gib")} if mem else {}), "visits_charged": 0}}


def entered_by_route(state: State, n: int) -> bool:
    """Brief 329 (C): is this entry to stage ``n`` the router sending a failure of ANOTHER stage back to it? The last history row is the visit that just failed; a failure of
    stage ``n`` itself is its own loop, and a pass is a normal advance. Only a routed-in entry may use the stage's reserved visit (``stages.STAGE_RESERVED_VISITS``)."""
    hist = state.get("history") or []
    last = hist[-1] if hist else None
    return bool(last and last.get("gated", True) and not last.get("passed", True) and last.get("n") != n)


def clarify_gate_message(rt: Runtime, state: State, owed: str) -> str:
    """The gate's words for the Clarifier: the gate output, and every failing line that neither it nor the note on the customer's statements holds
    (brief 411: a ``from:`` that names no statement, an open question left in spec.yaml, a line of a later stage)."""
    own = state.get("fail_stage") in (None, 0)                # a later stage's logs are not the Clarifier's: the lines routed to it are
    detail = cut.clip(str(state.get("detail") or ""), cut.LIST_CHARS + cut.ITEM_CHARS if own else cut.SUPPORT_CHARS)
    missing = [f for f in told.lines_for(state, 0) if not told.holds(owed + "\n" + detail, f)]
    shown, left = told.choose(rt, "clarify", missing)
    text = "\n".join([*([detail] if detail else []), *shown, *([cut.more(left)] if left else [])])
    if not text:
        return ""
    told.part(rt, "clarify", "gate message", [text], left, shown)
    return "\nGate message: " + text


def node_work(state: State) -> dict:
    rt, n = _rt(state), state["stage"]
    if state.get("hand_edit_only"):                    # the owner edited by hand: gate their files, do not rewrite them
        if n == 2 and "verif" in rt.cfg.services and switches.on(rt.cfg, "bench_change"):
            bench_change.compare(rt, _spec_or_empty(rt))      # brief 467: said in the report, asked of nobody
        return {"hand_edit_only": False, "note": ""}
    st = MACHINE[n]
    stop = permission_entry(rt, state, n)             # brief 222: a denied or declined permission ends the run here, before anything is spent; an ask pauses it
    if stop is not None:
        return stop
    visits = dict(state.get("visits") or {})
    visits[str(n)] = visits.get(str(n), 0) + 1
    limit = entry_limit(n, rt.cfg.run_limits, entered_by_route(state, n))      # brief 329 (C): stage 2's last visit is for a cause another stage sends back
    if stage0_wait.charged(n, visits[str(n)], int(state.get("free0_total") or 0)) > limit:
        why, detail = stop_diagnosis(n, limit, state)         # brief 82P6 (P3): say which gate, which role, which assertion
        return {"visits": visits, "stop": why, "stop_detail": detail}
    rt.route_reasons = None
    if rt.streak is None:                              # brief 214: consecutive visits that began from the same failure, per stage (routing escalation, k-way trigger)
        from agent.models.routing import FailureStreak
        rt.streak = FailureStreak()
    if not rt.attempt:
        from agent.models import routing as _routing
        rt.streak.see(n, _routing.failure_signature(state.get("fails"), state.get("sig") if n == 2 else None, state.get("fail_gates")) if state.get("fails") else "")
        if (rt.cfg.kway > 1 and n in _routing.KWAY_STAGES and rt.streak.failed_visits(n) >= _routing.KWAY_AT_VISIT - 1
                and rt.kway_rounds.get(n, 0) < _routing.KWAY_ROUNDS):
            return _kway_work(rt, state, n)
    scale_turn_cap(rt, n)
    limits = st.limits
    if hier.on(rt.cfg):                              # brief 382
        hier.mark(rt.design)
        if n == 2:
            limits = hier.stage2_limits(rt.design, limits)
    rt.meter.start_stage(limits, n)
    spent = turn_budget_stop(rt.meter, n)                 # brief 334: no turn is left for this stage: stop on the turn budget now, not after four visits that are given none
    if spent is not None:
        visits[str(n)] = visits.get(str(n), 1) - 1
        if visits[str(n)] <= 0:
            visits.pop(str(n), None)
        return {"visits": visits, "stop": spent[0], "stop_detail": spent[1]}
    rt.session.stage = st.name
    rt.visit, rt.budget_notes = visits[str(n)], []
    rt.to_run = {"rtl", "tests"} if n == 9 else set()
    if n == 9:                                            # brief 420: the board test's writer has its turns, whatever the Designer's call is charged
        rt.meter.keep_back(ROLE_TURN_RESERVE[9]["rtl"])
    from agent.core import vivado_busy as _vb
    busy0 = _vb.gave_up_count(rt.run_dir)               # brief 314: waits that ran out before this visit
    _run_event(rt, "stage_start", st.name, n=n, visit=visits[str(n)])
    follow_spec_language(rt)                 # brief 55: `language: vhdl` in spec.yaml works like --hdl vhdl
    fmt = {"board": rt.cfg.board, "name": rt.cfg.name, "stage": n, "stage_name": st.name,
           "allowed": ", ".join(st.tools), "fails": "none",
           "note": (state.get("note") or "" if n in (0, 2) else pickup.carried_request(state, n, "rtl", state.get("note") or "")) or "none",    # 0, 2: prompt_note
           "design_rel": str(rt.design.relative_to(ROOT)), "no_shell": rt.cfg.no_shell, "hdl": rt.cfg.hdl}
    conv0 = conventions_text(fmt)
    jtag = transport_of(rt) == "jtag_bus"
    if jtag:
        conv0 += JTAG_NOTE.replace("{design_rel}", fmt["design_rel"])
    pn = portable_note(rt)                   # brief 268: the portable target's guidance (a private prompt), only for rtl.target: portable
    if pn:
        conv0 += pn
    if getattr(rt.cfg, "soc", "off") == "on":        # brief 337B2: the supplied soft processor (a private prompt); off: nothing is added
        conv0 += _p("graph/run/soc_note")
    if rt.cfg.design_plan:                   # closure-loop hook: the datapaths bullet (stage 1) and the computed plan (later stages)
        from flow import timing_plan as _tp
        conv0 += _tp.DATAPATHS_CONVENTION + (("\n" + (rt.design / _tp.PLAN_MD).read_text()) if (rt.design / _tp.PLAN_MD).is_file() else "")
    if n == 1 and "ip_lookup" in st.tools and ip_lookup_allowed(rt.cfg) and board_vendor(rt.cfg.board) != "quartus":   # brief 150: the library is consulted before a block is invented, and the choice is recorded
        from flow import iplookup as _ipl
        conv0 += _ipl.IP_LOOKUP_CONVENTION
    conv_tests = tests_conventions_text(fmt) + (JTAG_NOTE.replace("{design_rel}", fmt["design_rel"]) if jtag else "")
    told.begin(rt)
    conv = conv0
    if n not in (0, 2):                      # brief 411: every failing line whole (stages 0 and 2 write their own messages below)
        lines, left = told.choose(rt, "rtl", state.get("fails") or [])
        fmt["fails"] = "; ".join([*lines, *([cut.more(left)] if left else [])]) or "none"
        told.part(rt, "rtl", "failing lines", [fmt["fails"]] if lines else [], left, lines)
        if state.get("detail"):
            shown = cut.clip(state["detail"], cut.SUPPORT_CHARS)
            told.part(rt, "rtl", "gate output", [shown])
            conv += "\nLast gate output:\n" + shown
    # the owner's edit prompt (brief 05d, addition 6) goes to the role it names, default the stage's writer
    note_for = state.get("note_role") or ("clarify" if n == 0 else "rtl")
    def prompt_note(role: str) -> str:
        said = pickup.carried_request(state, n, role, (state.get("note") or "") if role == note_for else "")      # brief 477 C
        return ((_p("graph/run/prompt_note_1").format(said) if said else "")
                + gap_note(rt.cfg, n))      # brief 229: any role may raise a gap report
    if n == 6 and rt.cfg.closure == "on":    # closure-loop hook: the closure controller owns stage 6
        from agent.graph import closure as _cl
        return {"visits": visits, **_cl.graph_stage(rt, state)}
    try:
        from agent.graph import services as _svc
        svc = tuple(rt.cfg.services)
        if n == 0 and "req" not in svc and (_svc.read_record(rt.design).get("given") or {}).get("spec", {}).get("structured"):
            return {"visits": visits, "note": ""}                        # brief 261: a given spec.yaml is frozen: nothing for the Clarifier to do
        if n == 1 and "design" not in svc:
            _svc.write_given_architecture(rt.design)                     # brief 261: the architecture note lists the given RTL's modules; nothing is designed
            _svc.write_given_build(rt.design, ROOT, rt.cfg.board, str(_spec(rt).get("top") or rt.cfg.name), rt.cfg.hdl)       # and the build file the lint and simulate tools read
            ownership.record(rt.design, "agent", st.name, "given RTL: architecture note written from the declarations", "ARCHITECTURE.md", n=n)
            return {"visits": visits, "note": ""}
        if n == 1:
            (rt.design / arch_mod.APPROVAL).unlink(missing_ok=True)     # the architecture is open again: approve it anew
        if n == 2 and not arch_mod.approval_status(rt.design)[0]:       # no RTL before the architecture is approved
            return {"visits": visits, "note": "", "detail": "stage 2 did not start: " + arch_mod.approval_status(rt.design)[1]}
        if n == 0:
            owed = _customer_owed_note(rt)                       # brief 339: the customer's statements still owed, with their ids
            run_role(rt, "clarify", PROMPTS["clarify"].format(**fmt) + prompt_note("clarify") + owed + clarify_gate_message(rt, state, owed),
                         role_allowed("clarify", 0))
            tell_clarifier_pin_widths(rt, PROMPTS["clarify"].format(**fmt) + prompt_note("clarify"))       # brief 358
        elif n == 2:
            def stage2_one(role: str, reasons: list[str] | None) -> None:
                repair = reasons is not None
                note = repair_note(role, reasons, rt) if repair else ""
                if role == "model":
                    run_writing_role(rt, "model", PROMPTS["model"].format(**fmt) + note + prompt_note("model"), role_allowed("model", 2), repair)
                elif role == "firmware":                     # brief 337B2: the program of the supplied soft processor
                    run_writing_role(rt, "firmware", _p("graph/run/prompt_firmware").format(**fmt) + note + prompt_note("firmware"),
                                     ("compile_firmware",), repair)
                elif role == "tests":
                    mut = surviving_mutants_note(rt.design) if repair else ""        # 07a2 fix 7 (3)
                    run_writing_role(rt, "tests", role_prompt("tests", rt.cfg.board).format(**fmt) + (note if repair else _p("graph/run/fresh_tests")) + mut
                                 + tests_checklist(rt, 2, repair) + prompt_note("tests") + conv_tests + (hier.integration_note(rt.design) if hier.on(rt.cfg) else ""), role_allowed("tests", 2), repair)
                    selfcheck_tests_role(rt, lambda extra: run_role(            # 07a2 fix 7 (2): convention misses end here
                        rt, "tests", role_prompt("tests", rt.cfg.board).format(**fmt) + repair_note("tests", extra, rt) + mut
                        + tests_checklist(rt, 2, True) + gap_note(rt.cfg, n) + conv_tests + (hier.integration_note(rt.design) if hier.on(rt.cfg) else ""),
                        role_allowed("tests", 2), True))      # brief 255: the repair call carries the note too
                else:
                    shown, left = told.choose(rt, "rtl", reasons if repair else state.get("fails") or [])
                    own = ("the ones listed below, with this repair visit" if repair and shown else       # brief 412: once in a message
                           "; ".join([*shown, *([cut.more(left)] if left else [])]) or "none")
                    if not repair and shown:
                        told.part(rt, "rtl", "failing lines", [own], left, shown)
                    run_writing_role(rt, "rtl", role_prompt("rtl", rt.cfg.board).format(**{**fmt, "fails": own})
                                     + (note if repair else "") + prompt_note("rtl") + conv0 + stage2_rules_note(board_vendor(rt.cfg.board)) + FILE_BY_FILE_NOTE
                                     + (hier.rtl_note(rt.design) if hier.on(rt.cfg) else "")
                                     + (reuse_route.rtl_note(rt.design) if reuse_route.on(rt.cfg) else ""), role_allowed("rtl", 2), repair)
            if is_soc(rt.design):
                soc_sheet(rt.design)                         # brief 463: the bench's writer reads it too, and writes first; firmware_turn says why there is none
            plan2 = stage2_plan(rt, state)
            rt.to_run = set(plan2)                           # brief 416: who the turn reserve is held for

            def stage2_role(role: str, reasons: list[str] | None) -> None:
                try:
                    stage2_one(role, reasons)
                finally:
                    rt.to_run.discard(role)
            if hier.on(rt.cfg):                              # brief 382: each block's bench, after the model and before the Designer
                if "model" in plan2:
                    rt.route_reasons = plan2["model"]
                    stage2_role("model", plan2.pop("model"))
                hier.bench_turn(rt, state, gap_note(rt.cfg, n))
            from agent.graph import bus as _bus
            bus = _bus.for_runtime(rt)
            if bus is None:
                for role, reasons in plan2.items():
                    rt.route_reasons = reasons
                    stage2_role(role, reasons)
            else:
                run_stage2_lanes(rt, bus, plan2, stage2_role)         # brief 265: the verification lane and the design lane at the same time
            firmware_turn(rt, state, stage2_one)                     # brief 337B2: after the Designer, whose build.yaml says there is a processor
            if "verif" in svc and switches.on(rt.cfg, "bench_change"):        # brief 467: does the changed bench check less than the one that ran?
                bench_change.compare(rt, _spec_or_empty(rt), (lambda lines: run_role(
                    rt, "tests", role_prompt("tests", rt.cfg.board).format(**fmt) + repair_note("tests", lines, rt) + tests_checklist(rt, 2, True) + gap_note(rt.cfg, n)
                    + conv_tests, role_allowed("tests", 2), True)) if "tests" in plan2 else None)
        else:           # stage 9 too: the model writes probes.yaml and BRINGUP.md BEFORE the builds and the hardware pause
            run_role(rt, "rtl", role_prompt("rtl", rt.cfg.board).format(**fmt) + gap_note(rt.cfg, n) + conv + (hier.architect_note(rt.design) if n == 1 and hier.on(rt.cfg) else "") + (reuse_route.stage_note(rt.design, n) if reuse_route.on(rt.cfg) else "") + ((JTAG_HW_FORMAT if jtag else _vprompt("hw_format", rt.cfg.board).format(**fmt)) if n == 9 else ""),
                         role_allowed("rtl", n))
            if n == 9:                                  # then the bring-up tests, which need the probe names (planner item, 05d)
                from agent.core.tools import board_test_import_errors
                from flow import hw_dry_check
                dry = hw_dry_check.check_design(rt.design, transport_of(rt))
                own = [q for q in dry["problems"] if not q.startswith(("BRINGUP.md", "probes.yaml"))]
                own = own or board_test_import_errors(rt.session)          # brief 420
                if jtag and not own:                              # brief 209a: every check against the mock bus, in the sandbox
                    mk = hw_mock_gate(rt)
                    own = [] if mk["ok"] else ["the checks fail against the mock bus: " + mk["error"]]
                if own:
                    fails = prompt_cap.fails_text(own, rt.run_dir / f"hwtests_fails_visit{visits[str(n)]}.txt")     # brief 400
                    told.part(rt, "tests", "bring-up checks to mend", [fails])
                    run_role(rt, "tests", role_prompt("hwtests", rt.cfg.board).format(**{**fmt, "fails": fails})
                                 + tests_checklist(rt, 9, True) + gap_note(rt.cfg, n) + (JTAG_HW_FORMAT if jtag else _vprompt("hw_format", rt.cfg.board).format(**fmt)) + _p("graph/contract/model_contract"), role_allowed("tests", 9),
                                 repair=True)        # never "fresh": a fresh tests write deletes the stage-2 benches
        if n == 9 and getattr(rt.cfg, "soak", "off") == "on":      # brief 259: the optional soak mode (deterministic, no model call)
            write_soak(rt, jtag, st.name)
        if n == 9:                                       # brief 221: instrument steps for the requirements an instrument can check (no lab file: nothing written)
            from hil import lab_bringup
            lab_bringup.apply_to_design(rt.design, _spec(rt))
            from flow import safety_points
            safety_points.put_in_bringup(rt.design, _spec(rt))        # brief 493: first in the guide
        if len(svc) == 3:                                # brief 411 (with a service off, a line about a given artefact is a finding, not a role's to mend)
            told.check(rt, state, n)
        files = [p for p in rt.design.rglob("*") if p.is_file() and "build" not in p.relative_to(rt.design).parts
                 and "__pycache__" not in p.parts]
        ownership.record(rt.design, "agent", st.name, f"stage {n} work, visit {visits[str(n)]}",
                         f"{len(files)} files in the design", n=n)
        stopped = vivado_busy_stop(rt, n, visits, busy0)
        if stopped:
            return stopped
    except ReplyTooLong as e:                              # brief 224: say what stalled, not "stage 2 visited more than 6 times"
        role = str(e)
        rtl, missing = files_status(rt.design)
        return {"visits": visits, "stop": f"reply too long: no file written; the {role} role's last {MAX_REPLY_CUTS} replies were cut off at the output limit "
                                          "(max_tokens), and no file was written in between",
                "stop_detail": {"kind": "reply_too_long", "stage": n, "role": role, "consecutive_cut_replies": rt.cut_streak.get(role),
                                "truncated_calls": rt.meter.truncated, "rtl_files": rtl, "blocks_missing": missing}}
    except HarnessFault as e:                              # brief 280: the tool server did not start: stop at once, the visit is not counted
        visits[str(n)] = visits.get(str(n), 1) - 1
        if visits[str(n)] <= 0:
            visits.pop(str(n), None)
        return {"visits": visits, "stop": f"harness fault: {e}",
                "stop_detail": {"kind": "harness_fault", "stage": n, **e.detail, "visits_charged": 0}}
    except ArmBlocked as e:                                # the Claude Code arm cannot run (auth, CLI): stop, say why
        return {"visits": visits, "stop": f"claude_code blocked: {e}"}
    except BudgetExceeded as e:
        if str(e).startswith("run "):                      # run limit: stop the run
            return {"visits": visits, "stop": f"budget: {e}"}
        return vivado_busy_stop(rt, n, visits, busy0) or {"visits": visits, "note": "", "detail": f"stage visit ended: {e}"}   # stage limit: gate decides
    if rt.budget_notes:
        stopped = vivado_busy_stop(rt, n, visits, busy0)
        if stopped:
            return stopped           # a role ended on its turn budget: the gate decides, and the next visit hears about it
        return {"visits": visits, "note": "", "detail": "stage visit ended on the turn budget: " + "; ".join(rt.budget_notes)}
    return {"visits": visits, "note": ""}


def _kway_work(rt: Runtime, state: State, n: int) -> dict:
    """Brief 214: k independent attempts at this stage visit's work. Each starts from the same snapshot of the design (restored before every
    attempt, so one attempt never sees another's edits), is evaluated by the stage's own gates, and is kept as a candidate; the best by
    :func:`agent.models.routing.select_candidate` (a check the Designer did not write first) is put back and the normal gate then runs on it."""
    from agent.models import routing
    st, k = MACHINE[n], int(rt.cfg.kway)
    visit = int((state.get("visits") or {}).get(str(n), 0)) + 1
    root = rt.run_dir / "kway" / f"s{n}v{visit}p{len(state.get('history') or [])}"      # brief 395: numbers repeat, places do not
    routing.snapshot_design(rt.design, root / "base")
    rt.kway_rounds[n] = rt.kway_rounds.get(n, 0) + 1
    rows: list[dict] = []
    outs: dict[int, dict] = {}
    stopped: dict | None = None
    rt.visit = visit
    log_routing_event(rt, "kway_start", k=k, from_failed_visits=rt.streak.failed_visits(n))
    try:
        for i in range(1, k + 1):
            routing.restore_design(rt.design, root / "base")
            rt.attempt = i
            u0, p0, t0 = rt.meter.run["usd"], sum(c.get("plan_cost_estimate_usd") or 0 for c in _cc_calls(rt)), time.monotonic()
            out = node_work(state)
            if out.get("stop"):
                stopped = out
                break
            g = node_gate({**state, **out})
            extra = {"wall_s": round(time.monotonic() - t0, 1), "usd": round(rt.meter.run["usd"] - u0, 4),
                     "plan_cost_estimate_usd": round(sum(c.get("plan_cost_estimate_usd") or 0 for c in _cc_calls(rt)) - p0, 4)}
            rows.append(routing.candidate_row(i, st, g.get("evidence") or {}, g.get("fails") or [], extra))
            routing.snapshot_design(rt.design, root / f"cand{i}")
            outs[i] = out
    finally:
        rt.attempt = 0
    if not rows:                                       # the first attempt hit a stop: nothing to choose from
        routing.restore_design(rt.design, root / "base")
        return stopped or {"visits": {**(state.get("visits") or {}), str(n): visit}, "note": ""}
    chosen = routing.select_candidate(rows)
    routing.restore_design(rt.design, root / f"cand{chosen['candidate']}")
    routing.log_candidates(rt.run_dir, st.name, visit, rows, chosen)
    log_routing_event(rt, "kway_chosen", **chosen, candidates=len(rows), k=k)
    return {**outs[chosen["candidate"]], **({"stop": stopped["stop"], "stop_detail": stopped.get("stop_detail")} if stopped and stopped.get("stop") else {})}


def write_soak(rt: Runtime, jtag: bool, stage_name: str) -> dict:
    """Brief 259: ``--soak on``: the soak pieces next to the design's rtl (flow/soak_gen.write_pieces: wrapper, the top with the wrapper in it,
    ops.json, host_soak.py, SOAK.md, and a SOAK section in BRINGUP.md). No model call. A design that cannot take it (a UART board, a top the
    generator does not understand, a register map with nothing to read and write) gets ``soak/status.json`` saying why; the run goes on."""
    from flow import soak_gen
    out = rt.design / "soak"
    status: dict = {"written": False}
    try:
        if not jtag:
            status["why"] = "the soak wrapper sits on the JTAG register bus; this board's design uses another transport"
        else:
            spec = _spec(rt)
            status.update(soak_gen.write_pieces(rt.design, spec, str(spec.get("top") or ""), n_ops=int((spec.get("soak") or {}).get("n_ops", 100_000))),
                          written=True)
    except (soak_gen.SoakError, OSError, ValueError, KeyError) as e:
        status["why"] = f"{type(e).__name__}: {e}"
    out.mkdir(exist_ok=True)
    (out / "status.json").write_text(json.dumps(status, indent=1) + "\n")
    _run_event(rt, "soak", stage_name, written=status["written"], why=status.get("why"))
    return status


def _index_extra(rt: Runtime) -> str:
    """What the review index carries after its own sections (briefs 390 and 396); empty when there is nothing."""
    return ((requirement_record.section_html(rt.run_dir) if switches.on(rt.cfg, "record") else "")
            + (judge.section_html(rt) if judge.on(rt.cfg) else ""))


def _spec_or_empty(rt: Runtime) -> dict:
    try:
        return _spec(rt)
    except SpecError:
        return {}


def _spec(rt: Runtime) -> dict:
    """The parsed spec.yaml. A parse error raises SpecError (05c fix 1: never an empty spec)."""
    return load_spec(rt.design / "spec.yaml")


def _pin_run(rt: "Runtime") -> None:
    """Brief 194: the verification settings are variables, fixed by the user for the run. Write the pin (outside the design directory, where
    no role can reach it) and record who set them in the ledger. A resumed run keeps its first pin."""
    from agent.graph import profiles
    from flow import waiver_trust                          # brief 320: the waiver lists as they are before the first role speaks (a resumed run keeps its first)
    waiver_trust.snapshot(rt.design)
    pin = profiles.write_pin(rt.run_dir, rt.cfg.verif_profile, rt.cfg.verif_sets)
    if pin.get("new"):
        given = bool(rt.cfg.verif_sets) or not getattr(rt.cfg, "verif_ask", False)
        ownership.record(rt.design, "owner" if rt.cfg.verif_sets else "auto", "start", "verification profile",
                         f"{rt.cfg.verif_profile}" + (f" with overrides {rt.cfg.verif_sets}" if rt.cfg.verif_sets else "")
                         + ("" if given else " (the interview will propose one)"))


def _profile_record(cfg: Config) -> dict:
    """Brief 194: the profile, every override and the switches that are only recorded, for the run summary."""
    from agent.graph import assurance, profiles
    rec = profiles.record_of(cfg.verif_profile, cfg.verif_sets)
    return {"profile": rec["profile"], "overrides": rec["overrides"], "effective": rec["effective"], "not_wired": rec["not_wired"],
            "ip_release_gaps": rec["ip_release_gaps"], "method_mix_gaps": rec["method_mix_gaps"], "advisory": assurance.advisory(rec)}


def _request_dirs(rt: Runtime) -> list[Path]:
    """The directory of the request (spec.md as given on the command line), where a ``requirements_waivers.yaml`` may sit beside it."""
    sm = getattr(rt.cfg, "spec_md", None)
    return [Path(sm).resolve().parent] if sm else []


#: how the pin records a profile the harness proposed and nobody confirmed (brief 375): a suggestion, which does not raise the requirements level
PROPOSED_PIN = "the interview (proposed, not confirmed)"
CONFIRMED_PIN = "the interview (the user's answer or the default they accepted)"


def pin_source(status: str, named: bool, by: str | None = None, confirmed: str = CONFIRMED_PIN) -> str:
    """How the pin records the interview's profile: confirmed when the spec named it before the interview, when the question was answered or
    waived, or when a person replied to it; otherwise a proposal."""
    return confirmed if named or status in ("answered", "waived") or by == "human" else PROPOSED_PIN


def _level_profile(rt: Runtime) -> str | None:
    """The profile that counts for the requirements level: none when the pin (outside the design, where no role writes) says it was only proposed."""
    from agent.graph import profiles
    prof = getattr(rt.cfg, "verif_profile", None)
    try:
        pin = json.loads((Path(rt.run_dir) / profiles.PIN).read_text())
    except (AttributeError, OSError, ValueError, TypeError):
        return prof
    return None if pin.get("set_by") == PROPOSED_PIN and pin.get("profile") == prof else prof


def requirements_level(rt: Runtime, spec: dict) -> tuple[str, str]:
    """Brief 210: (level, where it came from) of this run: ``--requirements``, else the request's own line or spec.yaml, else the design
    package's ``requirements`` field, else the default (``agent.graph.requirements.default_level``); production_secure and the high
    verification profiles raise it to at least ``standard`` (not a profile the harness only proposed, brief 375)."""
    from agent.graph import requirements as RQ
    md = (rt.design / "spec.md").read_text(errors="replace") if (rt.design / "spec.md").is_file() else ""
    sets = getattr(rt.cfg, "verif_sets", None) or {}
    return RQ.resolve_level(cli=getattr(rt.cfg, "requirements", "") or None, spec_md=md, spec=spec, package=RQ.load_package(rt.design),
                            default=RQ.default_level(bool(getattr(rt.cfg, "hidden_spec", None)), getattr(rt.cfg, "interview", "off")),
                            production_secure=bool(sets.get("production_secure")) or bool(getattr(rt.cfg, "production_secure", False)),
                            verif_profile=_level_profile(rt))


def _interview(rt: Runtime, spec: dict, state: State) -> tuple[dict, dict]:
    from langgraph.types import interrupt
    from agent.graph import requirements as RQ
    from agent.graph.package_facts import load_facts
    level, level_src = requirements_level(rt, spec)
    waivers, wprobs = RQ.load_waivers(rt.design, *_request_dirs(rt))
    iv = Interview(facts=load_facts(rt.design), level=level, waivers=waivers)   # brief 174: a design package's sourced facts are not asked again
    iv.kept = answers_kept.settled(rt)                            # brief 440: nor is a question the customer has answered
    who = None
    if rt.cfg.interview == "oracle":
        who = _spec_oracle(rt)
    formed = None
    if ask_form.on(rt.cfg) and rt.cfg.interview in ("on", "oracle"):      # brief 487: with nobody to answer, today's route
        formed = ask_form.run(rt, iv, spec, [o for o in spec.get("open_questions") or [] if isinstance(o, dict)], who, level, level_src)
    asks = [] if formed else [(str(o.get("question", "")), str(o.get("default", "")), str(o.get("reason", o.get("default", ""))), o.get("risk"))
                              for o in spec.get("open_questions") or []]
    rates = [r for r in rate_params(spec) if r["cycles"]]
    for r in rates:                                               # 05c fix 3: rates become cycle counts
        clk = f"{clock_hz(spec) / 1e6:g} MHz"
        asks.append((_p("graph/run/interview_1").format(r['name'], r['value'], r['unit'], r['new_name'], clk), str(r["cycles"]),
                     _p("graph/run/interview_2").format(r['cycles'], r['value'], r['unit'], clk), None))
    unproven = [r for r in spec.get("requirements") or [] if isinstance(r, dict) and not r.get("proof")]
    for r in unproven:                                            # 05d: a proof method per requirement, with a default
        methods, why = propose_proof(str(r.get("text", "")))
        asks.append((_p("graph/run/interview_3").format(r['id'], r.get('text'), ', '.join(PROOF_METHODS)), ",".join(methods), why, None))
    from agent.graph import assurance as _assur, profiles as _prof
    sdoc = None
    if getattr(rt.cfg, "settings_file", None) and not (rt.design / "confirmed_settings.yaml").is_file():
        from agent.graph import settings as _set
        fl = rt.cfg.settings_flags or {}
        sdoc = _set.apply_flags(_set.load_proposals(rt.cfg.settings_file), fl.get("board"), fl.get("profile"))
        for k, qt, qd, qr in _set.questions(sdoc):                # brief 194: every proposed setting is an interview question
            asks.append((qt + f" [{k}]", qd, qr, None))
    to_confirm = {t for t, *_ in asks if t.endswith("]")} if sdoc is not None else set()
    named_profile = spec.get("verif_profile")                     # brief 375: what the spec named before the interview wrote its own
    profile_ask = sdoc is None and getattr(rt.cfg, "verif_ask", False) and not any(o.get("question", "").startswith("Which verification profile") for o in spec.get("resolved_questions") or [])
    if profile_ask:                                               # brief 194: the verification profile, with a default and a reason
        asks.append((*_assur.profile_question(spec), None))
    sec_ask = rt.cfg.interview in ("on", "oracle") and getattr(rt.cfg, "verif_ask", False) and "production_secure" not in (rt.cfg.verif_sets or {}) and not any(
        o.get("question", "").startswith(_assur.SECURITY_QUESTION) for o in spec.get("resolved_questions") or [])
    if sec_ask:                                                   # brief 196: production_secure, with a default and a reason
        asks.append((*_assur.security_question(spec), None))
    def ask_one(q: Question) -> None:
        if formed and q.text not in to_confirm:              # brief 487: how a requirement is checked, a rate in clocks: ours to settle (a setting to confirm is asked)
            iv.leave_to_us(q, formed["level"])
        elif rt.cfg.interview == "on" and iv.lookup(q) is None and q.text not in iv.kept:         # one question at a time, to the human (not a package fact)
            ans = interrupt({"kind": "question", "id": q.id, "question": q.text, "default": q.default,
                             "reason": q.reason, "risk": RQ.classify(q.text, q.default, q.reason, q.clarifier_risk).cls, "requirements": level})
            waived = RQ.waiver_from_human(ans, q)                    # brief 210: "accept default" / {waive: true, why} is a recorded decision
            if waived is not None:
                iv.waivers.append(waived)

            class _Human:
                name = "human"

                def answer(self, _q, a=ans, w=waived):
                    if w is not None:
                        return "not specified", None
                    return (str(a.get("answer") or "not specified") if isinstance(a, dict) else str(a)), None
            iv.ask(q, _Human())
        else:
            iv.ask(q, who)

    for i, (qt, qd, qr, qk) in enumerate(asks):
        ask_one(Question(id=f"q{i + 1}", text=qt, default=qd, reason=qr, clarifier_risk=qk if qk in RQ.RANK else None))

    pending = iv.unresolved()
    spec = apply_target_answer(apply_pulse_spacing_answer(apply_mtbf_answer(apply_async_reset_answer(apply_register_answer(answers_kept.once(rt.cfg, iv.resolve_into(spec)))))), getattr(rt.cfg, 'target', ''))
    if switches.on(rt.cfg, "record"):
        spec = requirement_record.mark_invented(spec)     # brief 396: a default nobody answered is marked as the agent's own
    if formed and formed["free"]:                                 # brief 487: what the customer does not care about is no requirement
        spec, freed = ask_form.set_free(spec, formed["free"])
        ask_form.remember_free(rt, spec)
        log_routing_event(rt, "ask_form_set_free", requirements=freed, named=sorted(formed["free"]))
    write_rtl_settings(rt, spec)               # 07a2 fix 5 C: an answered map beats the role's default
    for r in rates:                                               # the answered (or defaulted) integer replaces it
        got = next((q for q in iv.questions if q.text.startswith(f"{r['name']} is given as")), None)
        m = re.search(r"\d+", got.answer or "") if got else None
        params = {k: v for k, v in (spec.get("parameters") or {}).items() if k != r["name"]}
        params[r["new_name"]] = int(m.group()) if m else r["cycles"]
        spec["parameters"] = params
    for r in unproven:                                            # the answered (or defaulted) methods go into the spec
        got = next((q for q in iv.questions if q.text.startswith(_p("graph/run/interview_4").format(r['id']))), None)
        found = [m for m in PROOF_METHODS if got and got.answer and m in got.answer.lower()]
        r["proof"] = found or propose_proof(str(r.get("text", "")))[0]
    if sec_ask:                                                   # the answer is a variable: it joins the overrides and the pin
        got = next((q for q in iv.questions if q.text.startswith(_assur.SECURITY_QUESTION)), None)
        yes = _assur.security_from_answer(got.answer if got else None, _assur.security_question(spec)[1])
        rt.cfg.verif_sets = {**(rt.cfg.verif_sets or {}), "production_secure": yes}
        spec["production_secure"] = {"answer": got.answer if got else None, "status": got.status if got else "defaulted", "value": yes}
        _prof.write_pin(rt.run_dir, rt.cfg.verif_profile, rt.cfg.verif_sets, replace=True, set_by="the interview (security question)")
    unconfirmed: list[str] = []
    if sdoc is not None:                                          # the interview's output: the confirmed settings
        from agent.graph import settings as _set
        ans = {}
        for k, *_ in _set.questions(sdoc):
            got = next((q for q in iv.questions if q.text.endswith(f"[{k}]")), None)
            ans[k] = (got.answer if got else None, got.status if got else "defaulted")
        values, unconfirmed = _set.resolve(sdoc, ans)
        if values.get("board") and values["board"] != rt.cfg.board:
            unconfirmed.append(f"board: the confirmed board {values['board']} is not the run's board {rt.cfg.board}; start the run with --board {values['board']}")
        prof = values.get("profile")
        if prof in _prof.PROFILES:
            rt.cfg.verif_profile, rt.cfg.verif_ask = prof, False
            rt.cfg.__dict__.update(_prof.cfg_fields(_prof.resolve(prof, rt.cfg.verif_sets)["effective"]))
            spec["verif_profile"] = prof
            got = next((q for q in iv.questions if q.text.endswith("[profile]")), None)
            how = pin_source(got.status if got else "defaulted", named_profile == prof or bool((rt.cfg.settings_flags or {}).get("profile")), got.by if got else None,
                             "the interview (settings question)")
            _prof.write_pin(rt.run_dir, prof, rt.cfg.verif_sets, replace=True, set_by=how)
            if how == PROPOSED_PIN:
                spec["verif_profile_suggestion"] = {"profile": prof, "why": got.reason if got else None}
        elif prof is not None:
            unconfirmed.append(f"profile: {prof!r} is not a profile")
        if not unconfirmed:
            (rt.design / "confirmed_settings.yaml").write_text(yaml.safe_dump(_set.confirmed_document(sdoc, values, ans), sort_keys=False))
        spec["settings"] = values
    if profile_ask:                                               # the answered (or defaulted) profile replaces the command line's default
        got = next((q for q in iv.questions if q.text.startswith("Which verification profile")), None)
        proposed, why = _assur.propose_profile(spec)
        name = _assur.profile_from_answer(got.answer if got else None, proposed)
        sets = {k: v for k, v in (rt.cfg.verif_sets or {}).items()}
        rec = _prof.resolve(name, sets)
        rt.cfg.verif_profile, rt.cfg.verif_ask = name, False
        rt.cfg.__dict__.update(_prof.cfg_fields(rec["effective"]))
        spec["verif_profile"] = name
        how = pin_source(got.status if got else "defaulted", named_profile == name, got.by if got else None)
        _prof.write_pin(rt.run_dir, name, sets, replace=True, set_by=how)
        if how == PROPOSED_PIN and name != _prof.DEFAULT_PROFILE:    # recorded as a suggestion, with the word that caused it
            spec["verif_profile_suggestion"] = {"profile": name, "why": why}
        for i, (qt, qd, qr) in enumerate(_assur.structure_questions(spec, rec["effective"])):
            ask_one(Question(id=f"s{i + 1}", text=qt, default=qd, reason=qr))
        spec["dependability"] = [{"question": q.text, "answer": q.answer, "status": q.status} for q in iv.questions if q.id.startswith("s")]
    from flow import safety_points
    spec = safety_points.in_spec(spec)                            # brief 493: "don't care" does not settle what can damage the board
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
    from agent.graph.lab_interview import record_answers as _lab_record
    _lab_record(rt.design, spec.get("resolved_questions") or [])     # brief 221: the answers about the bench go into the design's lab.yaml, with provenance
    summ = iv.summary()
    answers_kept.keep(rt, summ["questions"])                      # brief 440: the harness's own record of the answers, outside the design directory
    summ["level_source"] = level_src
    RQ.write_state(rt.design, level=level, source=level_src, waivers=[w.as_dict() for w in iv.waivers], waiver_problems=wprobs)
    if wprobs:
        summ["waiver_problems"] = wprobs
    if pending:                                                   # brief 210: the run stops here and says what is needed
        (rt.design / RQ.NEEDED_FILE).write_text(RQ.needed_markdown(level, level_src, pending, problems=wprobs))
        summ["requirements_stop"] = RQ.stop_text(pending)
    if lost := links.lost_answers(iv.questions, yaml.safe_load((rt.design / "spec.yaml").read_text()) or {}):   # brief 395: from the file the next stages read
        summ["requirements_stop"] = lost
    summ = merge_summaries(state.get("interview"), summ)
    if unconfirmed:
        summ["unconfirmed"] = unconfirmed
    return spec, summ


def _spec_oracle(rt: Runtime) -> SpecOracle:
    """The customer. In a ``--soc on`` run the hidden spec is read once and kept in this process, so that the file can be removed as soon as the
    interview has ended (brief 337B3); a later question is answered from what was read."""
    llm = rt.oracle_llm or rt.resolver.oracle()
    old = customer.on(rt.cfg, "as_before")      # brief 472: the second asking and quote_mend are on by default
    mends = {"quote_mend": not old or customer.on(rt.cfg, "quote_mend"), "partial": customer.on(rt.cfg, "partial"), "ask_again": not old}
    if getattr(rt.cfg, "soc", "off") != "on":
        return SpecOracle(rt.cfg.hidden_spec, llm, **mends)
    if rt.hidden_text is None:
        rt.hidden_text = rt.cfg.hidden_spec.read_text()
    return SpecOracle(rt.cfg.hidden_spec, llm, text=rt.hidden_text, **mends)


def _readiness(rt: Runtime, spec: dict) -> tuple[dict, dict]:
    """Brief 227: the stage-0 readiness rounds after the interview. ``loose`` runs the standard checks (the gate is only asked for with ``--readiness on``).
    Interview ``oracle`` answers from the hidden spec; otherwise a person's answers file (``requirements_answers.yaml``) is the answerer, and with none the
    run stops with the open questions (exit status 3)."""
    from agent.graph import readiness as RD
    level, _src = requirements_level(rt, spec)
    level = "strict" if level == "strict" else "standard"
    who = _spec_oracle(rt) if rt.cfg.interview == "oracle" and rt.cfg.hidden_spec else None
    return RD.gate_step(rt, spec, level, who)


_ORDER = ["rtl", "synth", "place", "route", "bitstream"]


def _sources_hash(rt: Runtime) -> str:
    import hashlib
    h = hashlib.sha256()
    for p in sorted(rt.design.rglob("*")):
        rel = p.relative_to(rt.design)
        if p.is_file() and rel.parts[0] in ("rtl", "build.yaml", "design.xdc", "design.sdc", "probes.yaml", "lint", "fw"):
            h.update(str(rel).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


#: b82p2: in the 15 measured runs the build was refused with this text in 8 runs (two workers and other sessions' jobs
#: shared the one Vivado slot); the gate then failed, the Designer could do nothing about it and spent every repair visit.
VIVADO_BUSY = "limit FDA_VIVADO_MAX="
VIVADO_POLL_S = 30.0


def vivado_wait_s() -> float:
    """How long a build waits for the Vivado slot before the refusal counts (FDA_VIVADO_WAIT_S, default 45 minutes)."""
    try:
        return float(os.environ.get("FDA_VIVADO_WAIT_S", "2700"))
    except ValueError:
        return 2700.0


def _build_mark(design: Path, variant: str) -> tuple | None:
    """What tells one build from the next: the run record that every build writes anew. None: there is no build."""
    try:
        st = (design / "build" / variant / "run.json").stat()
        return st.st_mtime_ns, st.st_ino, st.st_size
    except OSError:
        return None


def _not_built(design: Path, variant: str, why: str) -> dict:
    """Brief 412: the gates record of a build that was stopped before it started. The reports in ``build/<variant>`` are of earlier files, so no stage has run;
    the record takes the place of the earlier one, which the verification gate, the traceability record and the bring-up also read."""
    g = {"stages": {}, "gates": {}, "pass": False, "first_failed_stage": None, "not_built": cut.clip(why, cut.FIELD_CHARS)}
    f = design / "build" / variant / "gates.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(g, indent=1) + "\n")
    return g


def _build(rt: Runtime, until: str, variant: str = "base") -> dict:
    """Run the Vivado flow to ``until`` unless a build of the same sources already went at least that far (the
    later stages re-read the same reports; a rebuild would only cost time). Gates always re-parsed."""
    key, cache = _sources_hash(rt), rt.run_dir / f"build_cache_{variant}.json"
    c = json.loads(cache.read_text()) if cache.is_file() else {}
    if c.get("sources") == key and _ORDER.index(c.get("until", "synth")) >= _ORDER.index(until) and c.get("ok"):
        b = {"ok": True, "cached": True}
    else:
        _run_event(rt, "build_step", getattr(rt.session, "stage", None), state="start", until=until, variant=variant)
        _t_build = time.time()
        earlier = _build_mark(rt.design, variant)
        b = dispatch(rt.session, "build", {"until": until, "variant": variant})
        waited = 0.0
        while not b.get("ok") and VIVADO_BUSY in str(b.get("output", "")) and waited < vivado_wait_s():
            time.sleep(VIVADO_POLL_S)                   # b82p2: another Vivado holds the PC's slot; that is no fault of the design
            waited += VIVADO_POLL_S
            _run_event(rt, "slot_wait", getattr(rt.session, "stage", None), waited_s=round(waited), reason="another Vivado holds the PC's slot")
            b = dispatch(rt.session, "build", {"until": until, "variant": variant})
        if b.get("vivado_busy"):                          # brief 314: refused, and the wait ran out: no build, no cache entry, no gate on old reports
            from agent.core import vivado_busy as _vb
            raise VivadoBusy(str(b.get("output", ""))[:300], _vb.last_gave_up(rt.run_dir) or {"what": "build", "refusals": b.get("refusals"), "waited_s": b.get("waited_s")})
        if not b.get("ok"):
            rt.last_build_output = cut.log(str(b.get("output", "")))
        cache.write_text(json.dumps({"sources": key, "until": until, "ok": bool(b.get("ok"))}))
        built = b.get("ok") or not (b.get("refused") or b.get("not_run") or (earlier is not None and earlier == _build_mark(rt.design, variant)))
        _run_event(rt, "build_step", getattr(rt.session, "stage", None), state="end", until=until, variant=variant, ok=bool(b.get("ok")), seconds=round(time.time() - _t_build, 1))
        if not built and board_vendor(rt.cfg.board) != "quartus":       # (Quartus's own gate already fails a build that is not of the current files, brief 352)
            return {"build": {k: b.get(k) for k in ("ok", "refused", "returncode", "cached")}, "gates": _not_built(rt.design, variant, str(b.get("output", "")))}
    g = dispatch(rt.session, "gates", {"kind": "stages", "variant": variant})
    if _held_data(rt, variant, g.get("gates") or {}):
        g = dispatch(rt.session, "gates", {"kind": "stages", "variant": variant})
    return {"build": {k: b.get(k) for k in ("ok", "refused", "returncode", "cached")}, "gates": g.get("gates")}


def _held_data(rt: Runtime, variant: str, gates: dict) -> bool:
    """Brief 460: the routed netlist (Quartus) names values that cross without a synchroniser of their own: simulate the design's own bench with monitors on them, and say whether
    the gates must be read again. Run once for one build and one bench; what an earlier process or a model's own command left is not used."""
    import hashlib
    from flow.quartus import held_data as H
    held = ((((gates.get("stages") or {}).get("post_route") or {}).get("crossings") or {}).get("crossings") or {}).get("held")     # the gates' record: {crossings: {held}, mtbf, ...}
    if not held:
        return False
    b = rt.design / "build" / variant
    bench = [p for r in ("tests", "verif", "model.py") for p in ([rt.design / r] if (rt.design / r).is_file() else sorted((rt.design / r).rglob("*.*")))
             if p.is_file() and "__pycache__" not in p.parts]
    now = lambda: (gates.get("sources_sha256"), held, [hashlib.sha256(p.read_bytes()).hexdigest() for p in [*bench, *b.glob(H.EVIDENCE)]])     # noqa: E731
    if getattr(rt, "held_data", {}).get(variant) == now():
        return False
    (b / H.EVIDENCE).unlink(missing_ok=True)
    r = rt.session.runner.run("held_data", [sys.executable, str(ROOT / "flow" / "quartus" / "held_data.py"), str(rt.design), "--build", str(b)], ROOT, timeout=3600)
    if (b / H.EVIDENCE).is_file():                                      # a runner that died is tried again
        rt.held_data = {**getattr(rt, "held_data", {}), variant: now()}
    _run_event(rt, "held_data", getattr(rt.session, "stage", None), variant=variant, paths=len(held), ok=r.returncode == 0)
    return True


def ensure_rtl_record(rt: Runtime, ev: dict, no_build: bool) -> None:
    """Brief 325: stage 2 ends with the flow's RTL-stage record (``methodology_rtl.rpt``, which only a Vivado elaboration writes) or says why not.
    324's p5 r3 and p6 r3 and 310's p4 r3 stopped at the stage 2 visit limit on ``rtl: did not run``: the full build had not run (the pre-synthesis
    constraint check, brief 230, refused it), so the record was never made, and no gate named what makes it. The record must not depend on the model
    remembering to run an elaboration: with lint passing and no record for the current RTL, the harness builds until ``rtl`` itself (the same build
    tool, so the Vivado slot rule and the refusal handling of brief 314 apply: a refusal that outlasts the wait is a harness fault, never a visit).
    ``ev["rtl_record"]`` says why when it still does not exist; ``stages.exit_check`` puts that on the failing line. No-build runs never elaborate."""
    ev.pop("rtl_record", None)
    if no_build:
        return
    gb = ev.get("gates_base") or {}
    if (gb.get("stages") or {}).get("rtl", {}).get("ran"):
        return
    if gb.get("vendor") == "quartus" and (gb.get("stages") or {}).get("post_synth", {}).get("ran"):
        return                                           # brief 352: Quartus's synthesis includes the elaboration and is that record
    if not (ev.get("lint") or {}).get("ok"):
        ev["rtl_record"] = {"started": False, "why": "lint does not pass, so the RTL cannot be elaborated yet; fix lint first"}
        return
    b = _build(rt, "rtl")
    ev["gates_base"] = b["gates"]
    if not (((b["gates"] or {}).get("stages") or {}).get("rtl") or {}).get("ran"):
        tail = " ".join(str(getattr(rt, "last_build_output", "") or "").split())[-400:]
        ev["rtl_record"] = {"started": True, "why": "the RTL elaboration failed" + (f": {tail}" if tail else " and left no report")}


def _contract(rt: Runtime, detail: list) -> dict:
    """Contract-check gate (05c fix 2): import model.py, Model(**spec parameters), reset(), step({})."""
    if not (rt.design / "model.py").is_file():
        res = {"ok": False, "error": "model.py does not exist"}
    else:
        try:
            spec = _spec(rt)
        except SpecError:
            spec = {}
        r = rt.session.runner.run("contract", contract_argv(rt.design, spec), ROOT, None, 120)
        res = parse_result(r.returncode, r.stdout, r.stderr)
    if not res["ok"]:
        detail.append("[model contract] " + str(res.get("error")))
    return res


#: 05l: the V3 evidence is produced by the harness, not by a role. Where the status of the two steps is written
#: (flow/verif_gates.py reads it, to say in the gate's ``why`` why a number is "not measured").
V3_STATUS = ("build", "verif", "v3_evidence.json")
V3_MUTATION_ARGS = {"max_mutants": 20, "seed": 1, "lock_wait_s": 300}


def _evidence_key(design: Path) -> str:
    """What the V3 evidence depends on: the RTL, the tests, the model, the testplan and the spec."""
    import hashlib
    h = hashlib.sha256()
    for p in sorted(design.rglob("*")):
        rel = p.relative_to(design)
        if p.is_file() and rel.parts[0] in ("rtl", "tests", "verif", "model.py", "spec.yaml", "fw") and "__pycache__" not in rel.parts:
            h.update(str(rel).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def v3_evidence(rt: Runtime, sim_ok: bool) -> dict:
    """Run the V3 evidence steps (brief 05l): the Verilator coverage simulation (``simulate(sim="verilator",
    coverage=True)``, every seed the bench runs), then the mutation run (``flow/mutate.py``, 05k caps, heavy lock). Their
    result files are the ones the gates read. Returns the status of each step, also written to ``build/verif/v3_evidence.json``.
    A step that could not run says why ("busy", no Verilator, a failed run) and the gate shows that as the reason a number
    is "not measured". The same sources are not run twice: the earlier status is kept while the key is unchanged."""
    path = rt.design.joinpath(*V3_STATUS)
    key = _evidence_key(rt.design)
    try:
        old = json.loads(path.read_text())
    except (OSError, ValueError):
        old = {}
    mut_file = rt.design / "build" / "verif" / "mutation.json"
    from flow import cdc_inject as _ci
    cdc_ok = (not _ci.design_crosses(rt.design)) or (rt.design / "build" / "verif" / "cdc_inject.json").is_file()
    if (old.get("key") == key and old.get("coverage", {}).get("ok") and old.get("mutation", {}).get("ok") and cdc_ok
            and mut_file.is_file() and list((rt.design / "build" / "verif" / "sim").glob("seed*/coverage*.dat"))):
        return {**old, "reused": True}
    st: dict[str, Any] = {"key": key, "coverage": {"ok": False}, "mutation": {"ok": False}}
    mut_file.unlink(missing_ok=True)                       # never read an old mutation result as the new one
    from agent.core.tools import available_sims
    if "verilator" not in available_sims():
        st["coverage"]["why"] = ("the code-coverage run was not made: the flow offers Verilator only when 5.036 or newer is "
                                 "available where the tests run (the sandbox image fda-sim:2, or the host when there is no "
                                 "image), and it is not, so line, toggle and cover-property coverage are not measured")
    else:
        from flow import mutate as fm            # the machine's heavy-job lock (a Verilator build is heavy too); $FDA_HEAVY_LOCK
        lock, holder = fm.take_lock("v3-coverage", V3_MUTATION_ARGS["lock_wait_s"], 900)
        if lock is None and holder:
            st["coverage"] = {"ok": False, "busy": True, "why": (f"the Verilator coverage run did not start: another heavy job "
                              f"held the machine's lock for the {V3_MUTATION_ARGS['lock_wait_s']} s the run waits (busy); it is "
                              f"retried at the next visit")}
        else:
            try:
                r = dispatch(rt.session, "simulate", {"sim": "verilator", "coverage": True})
            finally:
                if lock is not None:
                    lock.unlink(missing_ok=True)
            st["coverage"] = {"ok": bool(r.get("ok")), "first_failure": r.get("first_failure"),
                              "text": str(r.get("log_tail") or r.get("output", ""))[-3000:], "log": _sim_log(r)}
            if not r.get("ok"):
                failed = (r.get("first_failure") or {}).get("test")       # brief 413: the simulate gate's result can be a pass of another simulator
                st["coverage"]["why"] = ("the Verilator coverage run of the bench failed (" + (f"first failing test {failed}" if failed else "it named no failing test")
                                         + "), so no code coverage was recorded")
    if not st["coverage"]["ok"]:
        st["mutation"]["why"] = "the mutation run was not made: it needs the coverage run to have passed first, and it did not"
    else:
        r = dispatch(rt.session, "mutate", dict(V3_MUTATION_ARGS))
        st["mutation"] = {"ok": bool(r.get("ok")), "busy": bool(r.get("busy")), "text": str(r.get("output", ""))[-1500:]}
        if r.get("busy"):
            st["mutation"]["why"] = (f"the mutation run did not start: another heavy job held the machine's lock for the "
                                     f"{V3_MUTATION_ARGS['lock_wait_s']} s the run waits (busy); it is retried at the next visit")
        elif not r.get("ok"):
            st["mutation"]["why"] = "the mutation run did not complete: " + st["mutation"]["text"][-300:].replace("\n", " ")
    # brief 16: the CDC injection run (the design's own tests with synchroniser-delay injection), for a design with a crossing
    # (not a registered tool: a new tool would change the model's tool list, which the eval-1 golden request test freezes)
    from flow import cdc_inject
    if cdc_inject.design_crosses(rt.design):
        out = rt.design / "build" / "verif" / "cdc_inject.json"
        out.unlink(missing_ok=True)
        r = rt.session.runner.run("cdc_inject", [sys.executable, str(ROOT / "flow" / "cdc_inject_run.py"), str(rt.design),
                                                 "--json", str(out)], ROOT, timeout=3600)
        try:
            ci = json.loads(out.read_text())
        except (OSError, ValueError):
            ci = {}
        st["cdc_inject"] = {"ok": r.returncode == 0 and bool(ci), "why": ci.get("why") or None}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(st, indent=1))
    return st


def _sim_log(res: dict) -> str:
    """A failed simulation's log for the role that mends it (brief 411): its failing lines and its tail; the first failure is told apart from it.
    ``text``, which the routing reads, stays as it was."""
    return cut.log(str(res.get("output", "")).split("[end first failure]\n", 1)[-1])


def _said_if_not_run(design: Path, r: dict) -> dict:
    """Brief 412: the result of a ``simulate`` call that a refusal or a missing piece stopped before it started says so, and the design has no simulation
    result until one runs. Any other result is returned as it is."""
    if r.get("ok") or not (r.get("refused") or r.get("not_run")):
        return r
    from agent.core.tools import set_sim_aside
    why = str(r.get("output", ""))
    set_sim_aside(design, why)
    return {**r, "not_run": why.strip().split("\n")[0] or "no reason given", "output": "the simulation did not run: " + why}


def simulate_gate(session, d=lambda name, r: r) -> dict:
    """07a2 fix 5 E: the stage-2 simulation gate. The bench runs on Verilator first (``simulate(sim="auto")``: a few times
    faster, and a failure comes back in a minute instead of ten); only when that passes does Icarus run the same bench as
    the final cross-check, and the gate passes only if both do. A design that does not build in Verilator runs on Icarus
    alone (the tool falls back). ``d`` records a failed result into the visit's detail.

    Brief 355: the cross-check has the same wall-clock cap as any ``simulate`` call and Icarus can be several times slower, so a cut cross-check is judged by what it
    finished (``agent/core/cross_check.py``): partial when at least one seed passed and nothing failed (the gate passes and says which seeds ran), a time limit for the
    tests role when no seed finished, and a failure when a seed or a test failed or the simulation had stopped advancing."""
    from agent.core import cross_check as xc
    from agent.core.tools import set_sim_aside, sim_journal
    soc = is_soc(session.design)                                       # brief 463: a cut run and the known-good program's verdict, on such a design only
    set_sim_aside(session.design, "the flow did not start it")         # brief 412: from here on no gate can read an earlier visit's simulation
    sr = d("simulate", _said_if_not_run(session.design, dispatch(session, "simulate", {"sim": "auto"})))
    used = sr.get("sim") or "icarus"
    if not (sr.get("ok") and used != "icarus"):
        if soc and visit_cost.cut_while_running(sr.get("hang")):
            return visit_cost.cut_evidence(sr["hang"], used)
        return {"ok": sr.get("ok"), "first_failure": sr.get("first_failure"), "sim": used,
                "text": str(sr.get("log_tail") or sr.get("output", ""))[-3000:], "log": _sim_log(sr),
                **({"not_run": sr["not_run"]} if sr.get("not_run") else {}),            # brief 412
                **({"kind": "firmware"} if sr.get("kind") == "firmware" else {}),        # brief 337B2: the program did not compile: its writer's
                **({"kind": "bench_build", "no_parameter": sr["no_parameter"]} if sr.get("no_parameter") else {}),      # brief 395
                **({"cut": sr["hang"]} if sr.get("hang") else {}),                       # brief 395: what the watchdog saw: the bench's writer is told
                **{k: sr[k] for k in ("fault_owner", "self_test", "top_lacks", "bench_invents", "self_test_why") if sr.get(k)}}      # brief 337B2, 463
    verif = session.design / "build" / "verif"
    first, sim_dir, kept = xc.read_journal(sim_journal(session.design)), verif / "sim", verif / "sim_first"
    shutil.rmtree(kept, ignore_errors=True)
    if sim_dir.is_dir():                                   # the cross-check clears it; a cut one leaves only the seeds it finished
        shutil.copytree(sim_dir, kept)
    sr = _said_if_not_run(session.design, dispatch(session, "simulate", {"sim": "icarus"}))
    ff, text, cut = sr.get("first_failure"), str(sr.get("log_tail") or sr.get("output", ""))[-3000:], sr.get("hang")
    out: dict[str, Any] = {"log": _sim_log(sr), **({"not_run": sr["not_run"]} if sr.get("not_run") else {})}
    if sr.get("no_parameter"):                                     # brief 395
        out.update(kind="bench_build", no_parameter=sr["no_parameter"])
    out.update({k: sr[k] for k in ("fault_owner", "self_test", "top_lacks", "bench_invents", "self_test_why") if sr.get(k)})       # brief 463: only a design with a processor has them
    if sr.get("ok"):
        seeds = sorted({xc._seed(r["unit"]) for r in first if r["event"] == "end"})
        cc = {"status": "full", "sim": "icarus", "seeds_done": seeds, "seeds_not_done": [], "in_progress": None}
    elif cut:
        cc = xc.judge(first, xc.read_journal(sim_journal(session.design)), cut)
    else:
        cc = {"status": "failed", "sim": "icarus", "why": "the simulation did not run" if sr.get("not_run") else "the bench failed"}
    if cc["status"] in ("partial", "time_limit"):
        if kept.is_dir():                                  # the verification gate reads every seed's results: the first simulator's, which are complete
            shutil.rmtree(sim_dir, ignore_errors=True)
            shutil.copytree(kept, sim_dir)
        text = out["log"] = xc.line(cc)
        sr = {**sr, "ok": cc["status"] == "partial", "output": text}
        if cc["status"] == "time_limit":
            out["kind"] = "time_limit"
    elif cut and cut.get("failed"):                        # a test had failed before the cap came: that failure is the result, not the cap
        out["cut"] = cut                                   # brief 395: and the cap is said too
        ff = {"test": cut["failed"][0], "message": [x for x in str(cut.get("failed_text") or "").splitlines() if x.strip()][-6:], "where": None, "log_errors": [], "cause": [],
              "frames": []}
        text = f"[simulate] {cc['why']}\n{cut.get('failed_text')}\n" + text[-1500:]
        out["log"] = f"[simulate] {cc['why']}\n{cut.get('failed_text')}\n" + out["log"]
        if soc and visit_cost.cut_while_running(cut):              # brief 463
            ff = None
            ev = visit_cost.cut_evidence(cut, "icarus (cross-check)")
            text = ev["text"]
            out.update(kind=ev["kind"], log=ev["log"])
    shutil.rmtree(kept, ignore_errors=True)
    d("simulate [icarus cross-check]", {**sr, "first_failure": ff})
    try:
        verif.mkdir(parents=True, exist_ok=True)
        (verif / "cross_check.json").write_text(json.dumps(cc, indent=1) + "\n")
    except OSError:
        pass
    if sr.get("ok"):
        out.pop("log")
    used = {"full": "verilator+icarus", "partial": "verilator+icarus (partial)"}.get(cc["status"], "icarus (cross-check)")
    return {"ok": sr.get("ok"), "first_failure": ff, "sim": used, "text": text, "cross_check": cc, **out}


def no_simulation(design: Path, why: str) -> dict:
    """The evidence of a stage-2 simulation that the gate does not start because an earlier step failed (brief 412: nor is an earlier one read)."""
    from agent.core.tools import set_sim_aside
    set_sim_aside(design, why)
    return {"ok": False, "not_run": why}


def note_cross_check(rt: Runtime, ev: dict, detail: list) -> None:
    """Brief 355: the cross-check's outcome as one ``sim_cross_check`` event of trace.jsonl, and a line of the gate output when it was partial."""
    from agent.core import cross_check as xc
    cc = (ev.get("simulate") or {}).get("cross_check")
    if not cc:
        return
    _run_event(rt, "sim_cross_check", getattr(rt.session, "stage", None), **cc)
    if cc.get("status") == "partial":
        detail.append("[simulate] " + xc.line(cc))


def gate_rows(st, ev: dict) -> list[list]:
    """The passed gates of a stage for the review page, with what a reader must know about one that passed on less than its full run (brief 355)."""
    from agent.core import cross_check as xc
    return [[g, True, xc.line((ev.get("simulate") or {}).get("cross_check")) if g == "simulate" else ""] for g in st.gates]


def constants_gate(rt: Runtime) -> dict:
    """Brief 82P4: the derived-constants check (flow/derived_constants.py, HDL-ORC-01) for the design as it stands now, as stage
    evidence. The table is also written to ``<design>/build/derived_constants.json``. A fault in the check itself is recorded
    (``error``) and never fails a design."""
    from flow import derived_constants as DC
    try:
        t = DC.derive(rt.design, rt.session.root)
        f = rt.design / "build" / "derived_constants.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(t, indent=1) + "\n")
        return {"findings": t["findings"], "notes": t["notes"]}
    except Exception as e:                                       # noqa: BLE001 (the check must never stop a run)
        return {"findings": [], "error": f"{type(e).__name__}: {str(e)[:300]}"}


def write_rtl_settings(rt: Runtime, spec: dict) -> None:
    """Brief 268: the harness-owned ``rtl_settings.yaml`` (a role cannot write it): ``rtl: {target, reset_style}`` from the command line (``--target``) or the
    interview's answers in spec.yaml, which the flow reads first (flow/portable_setting.py). Nothing is written when neither states a value."""
    import yaml as _y
    from flow import portable_setting as PS
    rtl = dict(spec.get("rtl") or {}) if isinstance(spec.get("rtl"), dict) else {}
    if getattr(rt.cfg, 'target', ''):
        rtl["target"] = getattr(rt.cfg, 'target', '')
    out = {k: rtl[k] for k in ("target", "reset_style") if rtl.get(k)}
    if not out:
        return
    PS.write_settings(rt.design, out, source=rtl.get("source") if isinstance(rtl.get("source"), dict) else None, cli=bool(getattr(rt.cfg, 'target', '')))


def portable_gate(rt: Runtime) -> dict | None:
    """Brief 268: with ``rtl.target: portable`` (spec.yaml, architecture.yaml, --target) the ``portable`` and ``portable_synth`` checks of the check suite run
    on the design as it stands, as stage-2 evidence (rules HDL-PORT-01 to HDL-PORT-06). None for an FPGA run, so a default run is unchanged. A check that
    could not run is recorded (``not_run``) and never passes silently: the evidence says which part did not run."""
    from flow import portable_setting as PS
    if PS.resolve(getattr(rt, 'design', None), root=getattr(getattr(rt, 'session', None), 'root', ROOT))["target"] != "portable":
        return None
    from flow import checks as C
    out: dict = {"target": "portable", "findings": [], "not_run": {}}
    for name in ("portable", "portable_synth"):
        try:
            r = C.run_one(name, rt.design, "rtl", root=rt.session.root)
        except Exception as e:                                      # noqa: BLE001 (a fault in the check must not stop a run)
            out["not_run"][name] = f"{type(e).__name__}: {str(e)[:200]}"
            continue
        if r.get("status") == "not_run":
            out["not_run"][name] = r.get("why") or "not run"
        out["findings"] += [f for f in r.get("findings") or []]
        out.setdefault("parts", {})[name] = r.get("parts") or {}
    f = rt.design / "build" / "portable_gate.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return out


def pin_width_records(rt: Runtime) -> list[dict]:
    """Brief 358: the spec.yaml outputs narrower than the board port of the same name (``flow.pin_groups.spec_narrower``); [] without a board, for a block for a
    shell, or when the check cannot run."""
    from flow import pin_groups
    try:
        if not getattr(rt.cfg, "board", None) or srcorder.block_shell(rt.design):
            return []
        return pin_groups.spec_narrower(rt.design, rt.cfg.board)
    except Exception:                                            # noqa: BLE001
        return []


def tell_clarifier_pin_widths(rt: Runtime, prompt: str) -> None:
    """Brief 358: once per run, straight after the Clarifier has written spec.yaml, put to it the ports it declared narrower than the board's where that is worth
    a word. A question, never a gate: keeping a port narrow may be what the customer wants."""
    from flow import pin_groups
    asked = rt.design / "build" / "pin_widths_told.json"
    records = pin_width_records(rt)
    text = pin_groups.clarify_text(records, rt.cfg.board) if records else ""
    if not text or asked.is_file():
        return
    told.part(rt, "clarify", "pin widths", [text])
    mark = turn_mark(rt)
    run_role(rt, "clarify", prompt + text, role_allowed("clarify", 0))
    if cut_short(rt, "clarify", mark).startswith("was given no turn"):
        return                                                              # brief 416: not asked, so not recorded as sent
    asked.parent.mkdir(parents=True, exist_ok=True)
    asked.write_text(json.dumps({"note": text}) + "\n")
    log_routing_event(rt, "pin_widths_sent_to_clarifier", ports=[f["port"] for f in records])


def spec_constants_findings(rt: Runtime) -> list[dict]:
    """Brief 82P6: the blocking findings of ``flow.derived_constants.spec_yaml_findings`` for the design's spec.yaml (the clarify
    stage's output) against its spec.md and the board file. A fault in the check is recorded in the audit-free way (no finding):
    like the stage-2 gate it never fails a design by being unavailable."""
    from flow import derived_constants as DC
    try:
        return [f for f in DC.spec_yaml_findings(rt.design, rt.session.root, board=rt.cfg.board) if f.get("blocking")]
    except Exception:                                            # noqa: BLE001
        return []


def mark_persisted(prev: dict | None, new: dict) -> dict:
    """Brief 82P6: ``new`` (this visit's constants table) gets ``persisted: true`` when a blocking ``CONST-ID-01`` with the same
    bound value was also in ``prev`` (the earlier visit's table): the repair of that visit did not remove it."""
    def ids(t):
        return {f.get("bound") for f in ((t or {}).get("findings") or []) if f.get("code") == "CONST-ID-01" and f.get("blocking")}
    if ids(prev) & ids(new):
        new = {**new, "persisted": True}
    return new


REPORT_GATE_CHECKS = ("logic_levels", "control_sets", "synth_log")


def report_gates_eval(rt: Runtime) -> dict | None:
    """Brief 209a: the report checks of brief 204a on the post-synthesis reports the build just wrote (``logic_levels``: RPT-LL-02,
    ``control_sets``: RPT-CS-02, ``synth_log``: RPT-LOG-03; the rest of what these checks find is an advisory). Reads records only
    (no Vivado session). ``None`` when the build wrote no synthesis timing report (nothing to judge) or the checks could not run:
    the gate never fails a design by being unavailable. Blocking findings are routed to the Designer by ``stages.report_gates_stage``."""
    from flow import checks
    try:
        base = rt.design / "build" / "base"
        if not (base / "timing_summary_synth.rpt").is_file():
            return None
        if (base / "gates.json").is_file() and json.loads((base / "gates.json").read_text()).get("not_built"):
            return None                                          # brief 412: the reports are an earlier build's
        rep = checks.run(rt.design, list(REPORT_GATE_CHECKS), scope="synth", level="standard")
    except Exception as e:                                       # noqa: BLE001
        return {"findings": [], "advisories": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
    fs = [f for c in rep["checks"] for f in (c.get("findings") or []) if "waived" not in f]            # a waived finding (lint/waivers.yaml) is the owner's decision
    from agent.graph.stages import REPORT_GATE_CODES
    return {"findings": [f for f in fs if f["blocking"] and f["code"] in REPORT_GATE_CODES],
            "advisories": [f for f in fs if not f["blocking"] or f["code"] not in REPORT_GATE_CODES],
            "checks": {c["check"]: c["status"] for c in rep["checks"]}, "report": rep.get("report_path")}


def report_gates_detail(ev: dict, detail: list, rt: Runtime | None = None) -> None:
    """The failure text of a blocking report finding, for the repair visit's Designer (the gate's own wording). With ``rt`` the
    decision is also recorded in the run's routing events (the repair prompt itself is private and not logged)."""
    from agent.graph.stages import report_gates_stage
    from agent.graph.repair import report_advisory_text
    ok, why = report_gates_stage(ev.get("report_gates"))
    if rt is not None and ev.get("report_gates") is not None:
        r = ev["report_gates"]
        log_routing_event(rt, "report_gates_checked", blocked=not ok, codes=sorted({f["code"] for f in r.get("findings") or []}),
                          advisories=sorted({a["code"] for a in r.get("advisories") or []}), where=[f.get("where", "")[:120] for f in (r.get("findings") or [])[:3]],
                          text=why[:2] and why[0][:300])
    if not ok:
        detail.append("[report gates] " + cut.listed(why) + report_advisory_text(ev.get("report_gates")))


def _documents_summary(rt: Runtime) -> dict:
    """Brief 267: the status of the three generated documents; the verification plan's approval is advisory (a run continues unapproved, and says so)."""
    try:
        from agent.graph import gendocs
        b = gendocs.summary_block(rt.design)
        b["documents"] = [{k: v for k, v in d.items() if k != "version"} for d in b["documents"]]      # summary.json is frozen before the final refresh: versions are in doc.json
        return b
    except Exception as e:                                 # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"[:200]}


def services_summary(rt: Runtime) -> dict:
    """Brief 261: which services were on, the given artefacts, whether the run changed any of them (it must not), and the findings' counts."""
    from agent.graph import services as S
    rec = S.read_record(rt.design)
    if not rec:
        return {"services": list(rt.cfg.services), "given": {}}
    doc = {}
    try:
        doc = json.loads(S.findings_path(rt.design).read_text())
    except (OSError, ValueError):
        pass
    return {"services": rec.get("services"), "given": rec.get("given"), "given_files_edited": S.edits(rt.design), "new_files_under_locked_folders": S.added_under_locked(rt.design),
            "refused_writes": len(S.refused_writes(rt.design)), "verification_label": rec.get("verification_label"), "verification_measure": rec.get("verification_measure"),
            "findings": doc.get("counts"), "findings_file": "build/findings/FINDINGS.md" if doc else None}


def _requirements_summary(rt: Runtime) -> dict:
    """Brief 210: the level the run used and where it came from, and the conflicts it met (build/requirements/state.json)."""
    from agent.graph import requirements as RQ
    st = RQ.read_state(rt.design)
    out = {"level": st.get("level") or rt.cfg.requirements or None, "source": st.get("source"),
           "conflicts": [{k: c.get(k) for k in ("requirement", "code", "fix_kind", "action")} for c in st.get("conflicts") or []]}
    if getattr(rt.cfg, "readiness", "off") == "on":                    # brief 227: the two-score report's first half (flow/readiness.py two_scores)
        try:
            import json as _json
            from flow import readiness as RR
            rd = _json.loads(rt.design.joinpath(*RR.STATE_DIR, RR.READINESS_FILE).read_text())
            out["readiness"] = RR.two_scores(rd, None)["requirements_quality"]
        except (OSError, ValueError):
            out["readiness"] = {"frozen": False, "note": "no readiness record"}
    if getattr(rt.cfg, "spec_return", "off") == "on":                  # brief 229: returns per run, confirmed against rejected, the stage found at, what was redone
        out["spec_return"] = SR.summary(rt.design)
        out["spec_return"]["locked_file_edits"] = sorted(set(SR.locked_edits(rt.design)) | set(SR.read_state(rt.design).get("locked_edits_flagged") or []))   # brief 257: the flagged list outlives a lapsed lock
    return out


def requirements_conflict_gate(rt: Runtime, ev: dict, out: dict, detail: list) -> None:
    """Brief 210 (item 7): the fix a blocking report finding asks for (pipelining a path) may break a requirement the request states
    (REQ-08, "no register between a and y"). Brief 209a's live run pipelined the chain and left the conflict for someone else to find.
    Now: at ``standard`` and ``strict`` the run stops, naming the conflict (exit status 3), unless a waiver names the requirement; at
    ``loose`` the Designer may go ahead, the conflict is recorded and the requirements report marks that requirement ``fail`` with the
    reason. Never raises: a record must not stop the run by failing."""
    from agent.graph import requirements as RQ
    try:
        r = ev.get("report_gates") or {}
        fs = [f for f in r.get("findings") or [] if f.get("blocking")]
        if not fs:
            return
        spec = _spec(rt)
        found = RQ.fix_conflicts(fs, spec)
        if not found:
            return
        level, src = requirements_level(rt, spec)
        waivers, probs = RQ.load_waivers(rt.design, *_request_dirs(rt))
        waived = {w.requirement: w.as_dict() for w in waivers if w.requirement}
        st = RQ.read_state(rt.design)
        rows = list(st.get("conflicts") or [])
        for c in found:
            c = {**c, "level": level, "stage": rt.session.stage, "waiver": waived.get(c["requirement"]),
                 "action": "proceeded" if (level == "loose" or c["requirement"] in waived) else "stopped"}
            if not any(x["requirement"] == c["requirement"] and x["code"] == c["code"] for x in rows):
                rows.append(c)
        RQ.write_state(rt.design, conflicts=rows, level=level, source=src)
        log_routing_event(rt, "requirements_conflict", level=level, conflicts=[(c["requirement"], c["code"]) for c in found],
                          waived=sorted(set(waived) & {c["requirement"] for c in found}))
        stopping = [c for c in found if level != "loose" and c["requirement"] not in waived]
        if stopping:
            (rt.design / RQ.NEEDED_FILE).write_text(RQ.needed_markdown(level, src, [], conflicts=stopping, problems=probs))
            out["stop"] = RQ.stop_text([], stopping)
            detail.append("[requirements] " + out["stop"])
        else:
            detail.append("[requirements] note for the record: the fix above conflicts with " + ", ".join(c["requirement"] for c in found)
                          + (" (waived)" if waived else f" (level {level}: proceeding; the requirements report marks it failed)"))
    except Exception as e:                                       # noqa: BLE001
        detail.append(f"[requirements] conflict check unavailable: {type(e).__name__}: {str(e)[:160]}")


HW_MOCK_SNIPPET = ("import sys, json; sys.path.insert(0, sys.argv[2]); from flow import host_transport as H; "
                   "r = H.run_mock(__import__('pathlib').Path(sys.argv[1])); print(json.dumps(r))")


def hw_mock_gate(rt: Runtime) -> dict:
    """Brief 209a: the design's hw_checks.py ``run(bus)`` against its own ``make_mock()`` bus plus the common-map checks, run by the
    session's runner (the container for agent-written code). ``ok`` False carries the failing checks, or the traceback."""
    r = rt.session.runner.run("contract", [sys.executable, "-I", "-c", HW_MOCK_SNIPPET, str(rt.design), str(ROOT)], ROOT, None, 120)
    for line in reversed((r.stdout or "").splitlines()):
        try:
            x = json.loads(line)
            if isinstance(x, dict) and "ok" in x:
                return x
        except ValueError:
            continue
    return {"ok": False, "error": cut.log(r.stderr or r.stdout or f"exit {r.returncode}")}


def constants_blocks(ev: dict) -> bool:
    return any(f.get("blocking") for f in ((ev.get("constants") or {}).get("findings") or []))


def spec_test_gate(rt: Runtime) -> dict:
    """08f: run the independent spec-only bench gate (agent.graph.spectest) for the design as it stands now."""
    from agent.graph import spectest
    log = rt.run_dir / "claude_code_calls.jsonl"
    role = rt.spectest_llm or rt.resolver.text("spectest", label="spectest", claude_log=log)
    tri = rt.spectest_triage_llm or rt.resolver.text("spectest", label="spectest_triage", claude_log=log, overrides={"effort": "low"})
    return spectest.gate(rt.design, rt.cfg.board, rt.session.runner, role, tri, max_loops=rt.cfg.spectest_max_loops)


#: Refusals of the bring-up tool that no repair visit can cure: the bench, or the permission. Every other refusal is about the design's files and is repaired as before.
BENCH_RULES = frozenset({"hardware-board", "hw-approval", "hw-approval-used", "hw-approval-hash", "permission-denied", "permission-not-granted", "hardware-budget"})


def bench_problem(br: dict) -> bool:
    """Brief 353: did this bring-up fail for a reason outside the design? A record says so itself (``design_fault``); a refusal has a rule; a run that left no record is one."""
    if br.get("pass") is True or br.get("design_fault"):
        return False
    return "steps" in br or br.get("failed_step") in BENCH_RULES or br.get("failed_step") == "bringup"


def bench_stop(br: dict) -> str:
    """Brief 353: the stop of a stage-9 visit whose bring-up failed for a reason outside the design (the record's ``design_fault`` is not true)."""
    sent = {True: "the image was loaded", False: "nothing was sent to the board"}.get(br.get("image_loaded"), "whether the image was loaded is not known")
    return f"board bring-up did not complete at {br.get('failed_step')}: {str(br.get('why') or 'no reason recorded')[:400]} ({sent}; the build itself is unchanged; approve again when the bench is ready)"


def hw_authorised(rt: Runtime, state: State) -> bool:
    """Brief 222: may stage 9 touch the board now? Yes when a person approved at the hardware pause, or when the mode allows both programming and register
    writes (Full auto, or an override). Either way the decision and who made it go into the run's log, and the run is granted the board actions its
    tools check at each call.

    Brief 329 (E): a person's approval is for one bitstream and one use. It counts only while the record of it (``hw_approval.json``) is unused and the bitstreams in
    ``build/`` have the SHA-256 that was shown at the pause; a used approval, a rebuilt bitstream or a missing record revokes the grants, sets ``rt.hw_revoked`` (the
    reason) and returns False, so the stage asks again. A mode that allows the actions by rule has no record and is not touched."""
    from agent.core import permissions as P
    pol = _policy(rt)
    rt.hw_revoked = None
    if state.get("hw_approved"):
        if pol is not None:
            pol.sync_from_disk()                                       # a tool call may have consumed the grants in another process
        why = P.hw_approval_problem(rt.run_dir, rt.design)
        if why is not None:
            rt.hw_revoked = why
            if pol is not None:
                pol.consume_single_use(9, "hardware approval no longer usable: " + why[:120])
            _run_event(rt, "hw_approval_not_usable", MACHINE[9].name, why=why[:300])
            return False
        if pol is not None and not all(a in pol.granted for a in P.HW_APPROVAL_ACTIONS):
            rec = P.read_hw_approval(rt.run_dir) or {}
            pol.grant(P.HW_APPROVAL_ACTIONS, f"{rec.get('by', 'a person')} at the stage-9 hardware approval", 9, "approved at the hardware pause",
                      single_use=True, by_status=P.BY_LABEL)
        return True
    if pol is not None and pol.hw_by_rule():
        for a in P.HW_APPROVAL_ACTIONS:
            pol.record(pol.decide(a, 9, log=False), 9, "bring-up on the board, no approval pause")
        new = [a for a in P.HW_APPROVAL_ACTIONS if a not in pol.granted]             # brief 330: a grant that already exists (a reusable one from the policy file) is left as it is, bound to the bitstream
        if new:
            pol.grant(new, pol.decide(new[0], 9, log=False).by, 9, "allowed without a pause", by_rule=True)
        return True
    return False


SVC_TEST_FAULT_ROUNDS = 2         # brief 261: visits in which test faults of the Verifier's own bench are sent back to it before the failure is reported as it stands


def _tests_hash(design: Path) -> str:
    h = hashlib.sha256()
    for p in sorted((design / "tests").rglob("*")) if (design / "tests").is_dir() else []:
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(str(p.relative_to(design)).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()[:16]


def services_triage(rt: Runtime, failing: list[dict]) -> list[dict]:
    """Triage each failing check of a run with a given artefact (agent.graph.services.triage; the RTL is never an input), cached by the tests' hash."""
    from agent.graph import services as S
    cache_p = rt.design / "build" / "services" / "triage_cache.json"
    try:
        cache = json.loads(cache_p.read_text())
    except (OSError, ValueError):
        cache = {}
    th = _tests_hash(rt.design)
    todo = [f for f in failing if f"{th}:{f['test']}:{hashlib.sha256(f['message'].encode()).hexdigest()[:10]}" not in cache][:10]
    if todo:
        llm = rt.resolver.text("reqreview", label="triage", claude_log=rt.run_dir / "claude_code_calls.jsonl")
        for r in S.triage(rt.design, todo, llm, _p):
            cache[f"{th}:{r['test']}:{hashlib.sha256(r['message'].encode()).hexdigest()[:10]}"] = r
        cache_p.parent.mkdir(parents=True, exist_ok=True)
        cache_p.write_text(json.dumps(cache, indent=1) + "\n")
    out = []
    for f in failing:
        k = f"{th}:{f['test']}:{hashlib.sha256(f['message'].encode()).hexdigest()[:10]}"
        out.append(cache.get(k) or {"test": f["test"], "message": f["message"], "verdict": "untriaged", "readings": []})
    return out


def services_finish(rt: Runtime, ev: dict, findings: list, out: dict, note: str = "") -> None:
    """Write build/findings (also when empty) and, for a failure, end the run with a ``findings:`` stop."""
    from agent.graph import services as S
    amb = []
    try:
        amb = [S.Finding(id=a["id"], verdict=a["verdict"], failing_test=a.get("failing_test"), requirement=a.get("requirement"), evidence=a["evidence"], kind=a.get("kind", "spec_ambiguity"))
               for a in json.loads((rt.design / "build" / "services" / "ambiguities.json").read_text())]
    except (OSError, ValueError, KeyError):
        pass
    if "verif" not in rt.cfg.services:
        S.write_verification_label(rt.design)
    doc = S.write_findings(rt.design, [*findings, *amb], note)
    ev["findings"] = doc["counts"]
    if findings:
        c = doc["counts"]
        out["stop"] = ("findings: " + ", ".join(f"{n} {k}" for k, n in c.items() if n) + " (build/findings/FINDINGS.md); the given artefacts were not changed")


def icarus_failures(rt: Runtime) -> list[dict]:
    """Brief 261: every failing test of the Verifier's bench on the given RTL, from one Icarus run of the whole bench (no ``-x``), into ``build/services/icarus/``."""
    import sys
    from agent.core.tools import PY
    d = rt.design
    tests = sorted((d / "tests").glob("test_*_rtl.py"))
    if not tests:
        return []
    out = d / "build" / "services" / "icarus"
    shutil.rmtree(out, ignore_errors=True)
    rel = lambda p: str(p.relative_to(ROOT))                                           # noqa: E731
    try:
        rt.session.runner.run("simulate", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", *[rel(t) for t in tests]], ROOT,
                              {"SIM": "icarus", "FDA_SIM_RESULTS_DIR": rel(out)}, timeout=900)
    except Exception:                                                                  # noqa: BLE001 (no extra evidence: the first failure still stands)
        return []
    from agent.graph import services as S
    return S.failing_tests(d, ("build", "services", "icarus"))


def services_failure(rt: Runtime, state: State, ev: dict, owners: dict, out: dict, sim_only_mode: bool, given_tests_mode: bool) -> dict:
    """Brief 261: a failing check of a run with a service off. The failures that would repair a given artefact become findings: each failing check is triaged
    (rtl_bug / test_fault / spec_gap; a suspected RTL bug is re-read independently), a test fault goes back to the Verifier while it can repair its own bench,
    the rest are written to build/findings and end the run. Returns the owners that remain (a repair of an artefact the run itself wrote)."""
    from agent.graph import services as S
    given_roles = ({"rtl"} if sim_only_mode else set()) | ({"model", "tests"} if given_tests_mode else set())
    if not (set(owners) & given_roles) and not (given_tests_mode and not sim_only_mode and "rtl" in owners):        # design on, tests given: a mismatch the Designer would repair is triaged first
        return owners
    rest = {r: v for r, v in owners.items() if r not in given_roles}
    findings: list = []
    n = 0
    lint = ev.get("lint") or {}
    if sim_only_mode and not lint.get("ok"):
        n += 1
        findings.append(S.gate_finding(rt.design, ROOT, n, "the given RTL does not pass the lint gate", str(lint.get("text") or ""), verdict="rtl_bug", kind="lint"))
    sim = ev.get("simulate") or {}
    tf_routed: dict[str, list[str]] = {}
    if lint.get("ok") and sim.get("kind") == "time_limit":                      # brief 355: the given bench is too long for the cross-check; nothing failed, nothing to triage
        n += 1
        findings.append(S.gate_finding(rt.design, ROOT, n, "the given tests do not finish one seed on the second simulator in the time limit", str(sim.get("text") or ""),
                                       verdict="test_fault", kind="time_limit"))
    elif lint.get("ok") and not sim.get("ok"):
        failing = S.merge_failures(S.failing_tests(rt.design), icarus_failures(rt))     # a bound checker ends a Verilator run at its first violation: one Icarus run lists the rest
        ff = sim.get("first_failure")
        role_of = None
        if ff or not failing:
            from agent.graph.repair import classify_sim
            role_of = classify_sim(ff, str(sim.get("text") or ""))
        if not failing and role_of is not None:
            failing = [{"test": (ff or {}).get("test") or "build", "message": ("\n".join((ff or {}).get("message", [])) or str(sim.get("text") or "")[-700:])}]
        if not failing and role_of == ("rtl", "code") and sim_only_mode:        # the given RTL does not elaborate: reported as it is, no triage needed
            n += 1
            findings.append(S.gate_finding(rt.design, ROOT, n, "the given RTL does not elaborate in the simulator", str(sim.get("text") or "")[-1500:], verdict="rtl_bug", kind="build"))
        elif failing:
            tri = services_triage(rt, failing)
            rounds = int(state.get("svc_rounds") or 0)
            can_repair_tests = "verif" in rt.cfg.services
            for r in tri:
                if r["verdict"] == "test_fault" and can_repair_tests and rounds < SVC_TEST_FAULT_ROUNDS:
                    tf_routed.setdefault("tests", []).append(f"[triage: your check {r['test']} expects what the specification does not say] " + "; ".join(x.get("reason", "") for x in r["readings"]) + "\n" + cut.clip(r["message"], cut.LOG_CHARS))
            keep = [r for r in tri if not (r["verdict"] == "test_fault" and can_repair_tests and rounds < SVC_TEST_FAULT_ROUNDS)]
            if given_tests_mode and not sim_only_mode and any(r["verdict"] == "rtl_bug" for r in tri):
                keep = []                                   # design on: a failure the triage blames on the RTL is the Designer's to repair; no finding yet
            findings += S.make_findings(rt.design, ROOT, keep, existing=n)
    if tf_routed:                                           # the Verifier repairs its own bench; the run goes on
        out["svc_rounds"] = int(state.get("svc_rounds") or 0) + 1
        return {**rest, **tf_routed}
    if given_tests_mode and not sim_only_mode and not findings:
        return owners                                       # design on, given tests: the Designer repairs the RTL
    if rest and not findings:
        return rest
    services_finish(rt, ev, findings, out)
    return {} if out.get("stop") else rest             # the run ends with the findings: no role owes a repair


def node_gate(state: State) -> dict:
    """Brief 314: the gate's build can meet a busy machine whose wait ran out; that is a harness fault with the visit given back, never a gate result."""
    if (rt := _RT.get(state.get("run_id"))) is not None:
        rt.to_run = set()                                                    # brief 416: no role of the visit is still to run
    try:
        out = visit_cost.gate_again(_node_gate, state, _node_gate(state))      # brief 395: "did not run" with no cause is tried once more
        out.setdefault("reasons", [])                                          # brief 395: never the reasons of an earlier visit
        return out if state.get("stop") else {**out, "verdict": links.verdict(state, out)}      # brief 395
    except VivadoBusy as e:
        return vivado_busy_fault_stop(state["stage"], state.get("visits") or {}, e.detail)


def gate_reasons(rt: Runtime, state: State, ev: dict, fails: list[str]) -> list[dict]:
    """The typed reasons of a failed stage-2 visit."""
    named = judge_settle.reasons(rt, state, ev.get("simulate") or {}, fails)        # brief 396: it names the simulation's own reason, no more
    out = visit_cost.visit_reasons(fails, ev, named[0] if named else None)
    return visit_cost.mark_judge_cut(out, rt.design, ev.get("simulate") or {})


def _node_gate(state: State) -> dict:
    rt, n = _rt(state), state["stage"]
    if state.get("stop"):
        return {}
    st, ev = MACHINE[n], dict(state.get("evidence") or {})
    out: dict[str, Any] = {}
    rt.session.stage = st.name
    detail: list[str] = []
    hw_ok = False
    bus_snap: str | None = None
    seen0: set[str] = set()
    rc = reverify_built(rt, state, n)                    # brief 316 (review 315 F1): RTL changed after the last passing stage 2 gate is checked again first
    if rc is not None and not rc["ok"]:                  # no build and no later gate on a design that no longer passes stage 2's checks
        o2: dict[str, Any] = {}
        if route_failure(st, classify(st, rc["fails"])) == 2:
            from agent.graph.repair import stage2_owners as _s2o
            o2["owners"], o2["sig"] = _s2o(rc["ev"])[0], ""
            o2["repeat"] = 0
        return {**o2, "evidence": {**ev, "reverify": {"ok": False, "changed": rc["changed"]}}, "fails": rc["fails"], "fail_gates": ["reverify_built"],
                "detail": "\n".join(rc["detail"])}
    rv = bus_reverify_start(rt, n) if not state.get("stop") else None      # brief 265 (concurrency on, stages 3 to 9): an unverified snapshot is simulated while the stage builds it

    def d(name, r):
        if not r.get("ok"):
            out = str(r.get("output", ""))
            ff = r.get("first_failure")
            head = (f"first failing test {ff['test']}: " + " | ".join(ff["message"]) + (f" ({ff['where']})" if ff.get("where") else "")
                    + "\n") if ff else ""
            detail.append(f"[{name}] " + head + cut.log(out.split("[end first failure]\n", 1)[-1] if ff else out))
        return r
    svc = tuple(rt.cfg.services)                          # brief 261: the services that are on
    sim_only_mode, given_tests_mode = "design" not in svc, "verif" not in svc
    no_build = len(svc) < 3 or rt.cfg.sim_only            # brief 261: a run with a service off is simulation only (the build stages need every artefact); brief 455: or one that asks for it
    if n == 0 and "req" not in svc:                       # brief 261: the specification is given and frozen: no interview, no question; an ambiguity is a finding
        from agent.graph import services as _svc
        ev.pop("spec_errors", None)
        try:
            spec = _spec(rt)
            errs = validate(spec, allow_rates=True, need_proof=False)
        except SpecError as e:
            spec, errs = {}, [str(e)]
        if errs:
            ev["spec"], ev["signed_off"], ev["spec_errors"] = spec, False, errs
            detail.append("[given spec.yaml] " + cut.listed(errs, sep="; "))
        else:
            amb = _svc.ambiguity_findings(spec)
            (rt.design / "build" / "services").mkdir(parents=True, exist_ok=True)
            (rt.design / "build" / "services" / "ambiguities.json").write_text(json.dumps([f.as_json() for f in amb], indent=1) + "\n")
            ev["spec"], ev["signed_off"], ev["spec_errors"] = {**spec, "open_questions": []}, True, []
            _svc.freeze_spec(rt.design)
            out["interview"] = {"skipped": "requirements capture is off: the given specification is frozen", "ambiguities_reported": len(amb)}
    elif n == 0:
        ev.pop("spec_errors", None)
        try:
            spec = _spec(rt)
            errs = validate(spec, allow_rates=True, need_proof=False)       # shape first: an invalid spec is never rewritten
        except SpecError as e:
            spec, errs = {}, [str(e)]
        if errs:                                          # fail the gate with the parser's / schema's message
            ev["spec"], ev["signed_off"], ev["spec_errors"] = spec, False, errs
            detail.append("[spec.yaml] " + cut.listed(errs, sep="; "))
        else:
            req = (rt.design / "spec.md").read_text() if (rt.design / "spec.md").is_file() else ""
            spec = answers_kept.put_back(rt, spec)                   # brief 440: the answers a later write of spec.yaml lost are put back before anything reads it
            spec = ask_form.keep_free(rt, spec)                       # brief 487: nor does a requirement set free by "don't care" come back
            spec, _asked = ensure_register_question(req, spec)       # 07a2 fix 7: the harness asks for the register map itself
            spec, _proto = ensure_protocol_questions(req, spec)      # brief 190: the six new-protocol intake questions, with defaults and reasons
            spec, _dma_q = ensure_dma_questions(req, spec)           # brief 241: the six data-movement (DMA) intake questions, with defaults and reasons
            from agent.graph.lab_interview import ensure_lab_questions
            spec, _lab_q = ensure_lab_questions(rt.design, spec, person=rt.cfg.interview == "on")    # brief 221: only the gaps in the lab, with defaults and reasons
            spec, _rm = ensure_reset_model_question(spec, req)       # brief 231: no reset input -> ask the reset model (reset or reprogram)
            spec, _cr = ensure_clock_relation_question(spec)         # brief 242: two or more clocks and no stated relation -> ask how they relate
            spec, _mt = ensure_mtbf_question(req, spec)             # brief 251: an asynchronous crossing -> ask the MTBF requirement (years), with a default
            spec, _ps = ensure_pulse_spacing_question(req, spec)     # brief 252: a pulse across an asynchronous crossing -> ask the closest spacing, default unknown (no pulse synchroniser)
            spec, _tg = ensure_target_question(req, spec, getattr(rt.cfg, 'target', ''))   # brief 268: an ASIC or other-system request -> ask rtl.target (portable or fpga) and the reset style
            spec, _ar = ensure_async_reset_question(req, spec)       # brief 246: an async reset on internal registers is asked once, with its cost; default synchronous
            errs = register_map_errors(req, spec)           # 07a2 fix 1: ask for the register map before the interview
            if errs:
                errs += _judged_before_interview(rt, spec, ev)          # brief 379: every fault visible now, not one kind per visit
                ev["spec"], ev["signed_off"], ev["spec_errors"] = spec, False, errs
                detail.append("[spec.yaml] " + cut.listed(errs, sep="; "))
            else:
                seen0 = stage0_wait.shown(rt.design)                   # brief 396: the statements the Clarifier was given
                spec, summary = _interview(rt, spec, state)
                out["interview"] = summary
                if summary.get("requirements_stop"):                  # brief 210: standard/strict: a question that must be resolved is not
                    out["stop"] = summary["requirements_stop"]
                elif getattr(rt.cfg, "readiness", "off") == "on":      # brief 227: iterate until the readers agree and nothing is open, then freeze
                    spec, rsum = _readiness(rt, spec)
                    out["readiness"] = rsum["readiness"]
                    if rsum.get("requirements_stop"):
                        out["stop"] = rsum["requirements_stop"]
                errs = validate(spec) + requirement_quality_errors(spec) + register_map_errors(req, spec)   # brief 53
                unread = register_map_notes(spec)                  # brief 379: information, never a failure
                if unread:
                    ev["register_map_notes"] = unread
                    log_routing_event(rt, "clarify_register_line_unread", notes=unread)
                cf = spec_constants_findings(rt)                   # brief 82P6: spec.yaml against the derived constants, at the clarify exit
                errs += ["constants " + f"{f['code']} {f['where']}: {f['message']}" for f in cf]
                ev["spec_constants"] = {"findings": cf}
                log_routing_event(rt, "clarify_constants_check", findings=[f["code"] for f in cf], failed=bool(cf))
                errs += ["[interview] unconfirmed variable: " + u for u in summary.get("unconfirmed") or []]      # brief 194: no run leaves the interview with one
                cust = _clarify_customer_links(rt, summary)        # brief 339: the answers join the customer ledger now, and the exit names what the spec does not account for
                omitted = independent.clarify_errors(rt, spec)        # brief 396: what a must-have statement names is in the spec
                cust += omitted
                if omitted:                                          # brief 406: the Clarifier is told what failed (first: the message has a length limit)
                    detail.append("[spec.yaml] " + independent.omission.told(omitted))
                independent.write_record(rt)
                spec, own = _claims_at_gate(rt, state, spec, settled=not (errs or cust or out.get("stop")))      # brief 492
                cust += own
                if own:
                    detail.append("[spec.yaml] " + cut.listed(own, sep="; "))
                ev["spec"], ev["signed_off"], ev["spec_errors"] = spec, not spec.get("open_questions"), errs + cust
                if errs:
                    detail.append("[spec.yaml] " + cut.listed(errs, sep="; "))
    elif n == 1 and sim_only_mode:                        # brief 261: given RTL: the architecture note is written from its declarations; no design gate applies
        from agent.graph import services as _svc
        ev["arch"], ev["arch_check"], ev["inventory"] = True, {"ok": True, "errors": [], "given": True}, {"ok": True, "given": True}
        miss = _svc.top_missing(rt.design, _spec(rt))
        if miss:
            ev["arch_check"] = {"ok": False, "errors": [miss + " (reported, not repaired)"]}
            detail.append("[given RTL] " + miss)
    elif n == 1:
        ev["arch"] = (rt.design / "ARCHITECTURE.md").is_file()
        ev["arch_check"] = arch_mod.check_design(rt.design, rt.session.root / "boards" / rt.cfg.board if getattr(rt.cfg, "board", None) else None)     # brief 336
        if rt.cfg.design_plan and ev["arch_check"].get("ok"):      # closure-loop hook: plan the datapaths before any build
            from flow import timing_plan as _tp
            pr = _tp.plan_design(rt.design, require=True)
            ev["arch_check"] = {**ev["arch_check"], "ok": pr["ok"], "errors": list(ev["arch_check"].get("errors") or []) + pr["problems"]}
        if reuse_route.on(rt.cfg):                                  # brief 386: every reuse key names a recorded, current block at tested parameters
            from flow import reuse as _reuse
            refused = _reuse.check_declarations(rt.design, board_vendor(rt.cfg.board), rt.cfg.hdl)
            if refused:
                ev["arch_check"] = {**ev["arch_check"], "ok": False, "errors": list(ev["arch_check"].get("errors") or []) + refused}
        ev["inventory"] = {"ok": bool(d("check_constraints", dispatch(rt.session, "check_constraints", {})).get("ok"))}
        if hier.on(rt.cfg):                                       # brief 382: every interface has a contract that a checker accepts, before any RTL
            from flow import contracts
            ev["contracts"] = contracts.check_design(rt.design)
            if rt.cfg.hdl != "sv":                                  # spec.yaml's `language: vhdl` can switch it after the start (brief 55)
                ev["contracts"] = {"ok": False, "errors": ["--hier on supports SystemVerilog only"], "map": None}
            hier.record_requirement_map(rt.design, ev["contracts"])
            if not ev["contracts"]["ok"]:
                detail.append("[contracts] " + cut.listed(ev["contracts"]["errors"], sep="; "))
    elif n == 2 and not arch_mod.approval_status(rt.design)[0]:     # nothing below this line runs without an approval
        ok_a, why_a = arch_mod.approval_status(rt.design)
        ev["arch_approval"] = {"ok": ok_a, "why": why_a}
        detail.append("[architecture] " + why_a)
    elif n == 2:
        ev["arch_approval"] = {"ok": True, "why": ""}
        lr = d("lint", dispatch(rt.session, "lint", {}))
        ev["lint"] = {"ok": lr.get("ok"), "text": str(lr.get("output", ""))[-1500:], "log": cut.log(str(lr.get("output", "")))}
        bus_snap = bus_gate_snapshot(rt, "lint_clean") if ev["lint"]["ok"] else None        # brief 265 (concurrency on): the RTL on disk is a snapshot
        synth_job = None
        if sim_only_mode and not ev["lint"]["ok"]:       # brief 261: warnings of the house lint are the style gate's opinion of the user's code, recorded; only an error blocks
            from agent.graph import services as _svc0
            if not _svc0.lint_has_errors(str(lr.get("output", ""))):
                ev["lint_info"], ev["lint"] = {"text": ev["lint"]["text"]}, {"ok": True, "text": "", "warnings_only": True}
                detail[:] = [x for x in detail if not x.startswith("[lint]")]
        ev["contract"] = {"ok": True, "given_tests": True} if given_tests_mode else _contract(rt, detail)      # brief 261: given tests have no blind model to load
        ev.pop("blocks", None)
        ev.pop("contract_violations", None)
        if hier.on(rt.cfg) and ev["lint"]["ok"] and ev["contract"]["ok"]:       # brief 382: a block passes alone before it is used in the whole
            ev["blocks"] = hier.block_gate(rt)
            detail += [f"[block {r['block']}] {r['why']}" for r in ev["blocks"]["blocks"].values() if not r["ok"]]
        blocks_ok = (ev.get("blocks") or {}).get("ok", True)
        ev.pop("reuse", None)
        if reuse_route.on(rt.cfg):                # brief 386: the copies, their use and their re-test list, before the whole design
            ev["reuse"] = reuse_route.stage2_gate(rt, copies_only=not ev["lint"]["ok"])      # brief 465: a changed copy is why no tool would run
            detail += [f"[reuse] {x}" for x in reuse_route.lines(ev["reuse"])]
        reuse_ok = (ev.get("reuse") or {}).get("ok", True)
        if ev["contract"]["ok"] and blocks_ok and reuse_ok:         # fail fast: no simulate on a model the tests cannot load
            bus_snap = bus_gate_sim_start(rt) if bus_snap else bus_snap
            if hier.on(rt.cfg):
                hier.clear_monitor_log(rt.design)
            before, runs = len(detail), []

            def simulated() -> dict:
                at = len(detail)
                runs.append((simulate_gate(rt.session, d), detail[at:]))
                return runs[-1][0]
            ev["simulate"] = judge_settle.settle(rt, state, simulated(), simulated)     # brief 396
            detail[before:] = next(said for r, said in runs if r is ev["simulate"])     # brief 412: the log of a run with a judge's test since set aside is nobody's gate output
            if hier.on(rt.cfg):
                ev["contract_violations"] = hier.monitor_violations(rt.design)
                if ev["contract_violations"]:
                    ev["simulate"] = {**ev["simulate"], "ok": False}
                    detail += [f"[interface contract] {v['why']}" for v in ev["contract_violations"]]
            note_cross_check(rt, ev, detail)
            if not given_tests_mode and switches.on(rt.cfg, "bench_change"):
                bench_change.ran(rt)                         # brief 467: the bench that ran, for the comparison after a change
            synth_job = bus_gate_overlap(rt, bus_snap, ev, no_build)         # brief 265: synthesis starts now and runs beside the rest of the verification gate
            if "R1" in rt.cfg.arms and not ev["simulate"].get("ok") and ev["simulate"].get("first_failure"):
                from agent.graph.repair import classify_sim
                if classify_sim(ev["simulate"]["first_failure"], str(ev["simulate"].get("text") or ""))[1] == "mismatch":
                    from agent.graph import feedback as _fb
                    from flow import sources as _src
                    ev["simulate"]["first_check"] = _fb.first_failing_check(rt.session, rt.design, ev["simulate"], list(_src.design_rtl(rt.design)))
                    log_routing_event(rt, "first_failing_check", **{k: v for k, v in ev["simulate"]["first_check"].items() if k != "text"},
                                      digest_chars=len(ev["simulate"]["first_check"]["text"]))
        else:
            ev["simulate"] = {**no_simulation(rt.design, "the model contract fails" if not ev["contract"]["ok"] else "a block does not pass alone" if not blocks_ok
                                              else "the use of a library block does not pass"),
                              **({} if blocks_ok and reuse_ok else {"kind": "blocks" if not blocks_ok else "reuse", "sim": "none"})}
        ev["verif"] = {} if given_tests_mode else d("verif_gates", dispatch(rt.session, "gates", {"kind": "verif"})).get("gates") or {}
        ev["verif_level"] = rt.cfg.verif_level
        if (not given_tests_mode and rt.cfg.verif_level == "V3" and ev["lint"]["ok"] and ev["simulate"]["ok"]
                and (ev["verif"].get("reached") or "") >= "V2"):      # 05l: V2 passed, so the harness produces the V3 evidence
            ev["v3_evidence"] = v3_evidence(rt, True)
            cov = ev["v3_evidence"]["coverage"]
            if "text" in cov and not cov["ok"]:                  # the Verilator run itself failed: a simulation failure to repair
                ev["simulate"] = {"ok": False, "first_failure": cov.get("first_failure"), "text": cov["text"], "log": cov.get("log")}
                detail.append("[simulate, verilator coverage run] " + cut.log(cov.get("log") or cov["text"]))
            ev["verif"] = d("verif_gates", dispatch(rt.session, "gates", {"kind": "verif"})).get("gates") or {}
            from agent.graph import covsva                       # brief 218 (off by default): rounds of coverage-directed stimulus
            covsva.coverage_gate(rt, ev, d, detail)
            covsva.observe(rt, ev)                               # brief 218: the holes after this evaluation, recorded in either arm
        if (rt.cfg.req_sva == "on" and ev["lint"]["ok"] and ev["simulate"]["ok"]
                and (ev["verif"].get("reached") or "") >= "V2"):        # brief 218 (off by default): a property from each requirement
            from agent.graph import covsva
            ev["req_sva"] = covsva.sva_step(rt)
        ev["trace"] = {} if given_tests_mode else trace_record(rt.design, rt.session.root, n)  # brief 53: the traceability matrix, recorded
        _customer_ledger_refresh(rt, state.get("interview") or {})      # brief 332: the answers join the request's statements (the request's ids do not move)
        ev["customer_reqs"] = _customer_gate(rt, n)           # brief 332: every customer requirement reaches the spec and a test (a gate at stages 2 and 9)
        std = dispatch(rt.session, "gates", {"kind": "standards"})
        ev["standards"] = std.get("gates")
        from agent.graph.stages import standards_stage
        ev["standards_fails"] = standards_stage(ev["standards"], "rtl")[1]
        independent.stage2_evidence(rt, ev, _spec_or_empty(rt), detail)      # brief 396: a bench that cannot fail; what a statement names exists
        if sim_only_mode:                                      # brief 261: the given RTL's style is the user's; the findings are recorded, they do not fail the run
            ev["standards_info"], ev["standards_fails"] = ev["standards_fails"], []
        if ev["standards_fails"]:
            detail.append("[standards] " + cut.listed(ev["standards_fails"]))
        ev["constants"] = {"findings": []} if sim_only_mode else mark_persisted(ev.get("constants"), constants_gate(rt))   # brief 82P4: the derived-constants gate (HDL-ORC-01);
        # ev still holds the earlier visit's table here (82P6: a wrong ID that survived a visit is routed to every holder)
        if constants_blocks(ev):
            from agent.graph.stages import _spec_holder_tag
            detail.append("[constants] " + cut.listed([f["message"] + _spec_holder_tag(ev["constants"], f)
                                                      for f in ev["constants"]["findings"] if f.get("blocking")]))
        ev.pop("portable", None)
        if not sim_only_mode:                                   # brief 268: the portable target's gate (only when rtl.target is portable)
            _pg = portable_gate(rt)
            if _pg is not None:
                ev["portable"] = _pg
                from agent.graph.stages import portable_stage
                _ok, _why = portable_stage(_pg)
                if not _ok:
                    detail.append("[portable] " + cut.listed(_why))
        spec_blocks = False
        if (rt.cfg.spec_tests and ev["lint"]["ok"] and ev["simulate"]["ok"] and not ev["standards_fails"] and not constants_blocks(ev)
                and (ev["verif"].get("reached") or "") >= rt.cfg.verif_level):
            ev["spec_test"] = spec_test_gate(rt)                   # 08f: V2/V3 passed, now the independent spec-only bench
            spec_blocks = ev["spec_test"]["blocks"]
            if spec_blocks:
                detail.append("[spec test] " + cut.clip(ev["spec_test"]["evidence"]))
        if judge.on(rt.cfg):                                      # brief 390: before the synthesis, so that a finding's failing test costs no build
            judge.gate_step(rt, state, ev, detail)
        if ev["lint"]["ok"] and ev["simulate"]["ok"] and not spec_blocks and not constants_blocks(ev) and not no_build:   # no Vivado time on a design that fails its tests (brief 261: none with a service off: simulation only)
            ev["gates_base"] = (synth_job.result() if synth_job is not None else _build(rt, "synth"))["gates"]
            ev["report_gates"] = report_gates_eval(rt)           # brief 209a: the synthesis report is the first the build writes
            report_gates_detail(ev, detail, rt)
            requirements_conflict_gate(rt, ev, out, detail)
        elif synth_job is not None:
            synth_job.discard("a verification gate after the simulation did not pass; the synthesis of this snapshot is not used")
        ensure_rtl_record(rt, ev, no_build)                      # brief 325: the RTL-stage record is the harness's to make, never left to the model
    elif n in (3, 4):
        if n == 3:
            ev["constants"] = constants_gate(rt)                 # brief 82P4: the board clock period against the XDC
            if constants_blocks(ev):
                detail.append("[constants] " + cut.listed([f["message"] for f in ev["constants"]["findings"] if f.get("blocking")]))
        ev["gates_base"] = _build(rt, "synth")["gates"]
        ev["report_gates"] = report_gates_eval(rt)               # brief 209a
        report_gates_detail(ev, detail, rt)
        requirements_conflict_gate(rt, ev, out, detail)
        if n == 4 and rt.cfg.design_plan:                        # closure-loop hook: inferred primitives against the plan
            from flow import timing_plan as _tp
            ev["plan_fails"] = _tp.post_synth_failures(rt.design, ev["gates_base"])
        if n == 4:
            std = dispatch(rt.session, "gates", {"kind": "standards"})
            ev["standards"] = None if (ev["gates_base"] or {}).get("not_built") else std.get("gates")      # brief 412: its rows here read the build's reports
    elif n == 5:
        ev["gates_base"] = _build(rt, "route")["gates"]
    elif n in (6, 7, 8):
        ev["gates_base"] = _build(rt, "route")["gates"]
        if n == 6 and rt.cfg.design_plan:                        # closure-loop hook: planned stage delay against the routed path
            from flow import timing_plan as _tp
            _tp.record_calibration(rt.design, rt.run_dir / "plan_calibration.jsonl")
    elif n == 9:
        from agent.core.tools import board_test_import_errors
        from flow import hw_dry_check
        jtag9 = transport_of(rt) == "jtag_bus"
        ev["bringup_ready"] = hw_dry_check.check_design(rt.design, transport_of(rt))     # before the approval pause, not after it
        if jtag9 and ev["bringup_ready"]["ok"]:                        # brief 209a: and every check against the mock bus
            mk = hw_mock_gate(rt)
            ev["hw_mock"] = mk
            if not mk["ok"]:
                ev["bringup_ready"] = {"ok": False, "problems": ["the checks fail against the mock bus: " + mk["error"]]}
        if ev["bringup_ready"]["ok"] and (errs := board_test_import_errors(rt.session)):       # brief 420: no simulation imports a new board test
            ev["bringup_ready"] = {"ok": False, "problems": errs}
        ev["gates_base"] = _build(rt, "bitstream")["gates"]
        if not no_ila_build(rt):                                       # a JTAG-bus design has no ILA build, nor has a Quartus board (brief 352)
            ev["gates_ila"] = _build(rt, "bitstream", "ila")["gates"]
        hw_ok = hw_authorised(rt, state)                               # brief 222: the approval a person gave, or a mode that allows it
        if hw_ok:
            rt.session.stage = st.name
            (rt.design / "build" / "bringup" / f"{rt.design.name}_bringup.json").unlink(missing_ok=True)       # brief 412: a refused bring-up leaves no earlier record
            br = dispatch(rt.session, "bringup", {}) or {}
            ev["bringup"] = br.get("bringup") or {"pass": False, "failed_step": br.get("rule") or "bringup",
                                                  "why": str(br.get("output", ""))[:300]}
            if br.get("rule") and transport_of(rt) == "uart_no_ila":
                ev["bringup"].setdefault("image_loaded", False)         # refused before the bring-up started
            if transport_of(rt) == "uart_no_ila" and (ev["gates_base"] or {}).get("pass") is True and bench_problem(ev["bringup"]):
                out["stop"] = bench_stop(ev["bringup"])                 # brief 353: no board, no adapter, a held lock, a load that was not confirmed: no change of RTL cures it
            ev["signoff"] = dispatch(rt.session, "gates", {"kind": "verif"}).get("gates")      # traceability with the board result
            if _policy(rt) is not None:
                _policy(rt).sync_from_disk()                           # brief 329: the bring-up consumed the single-use approval; this process's copy must not write it back
    if n == 9 and "gates_base" in ev:                        # brief 332: the matrix again with the stage's evidence (analysis; the board result when it ran), then the customer gate
        trace_record(rt.design, rt.session.root, n)
        ev["customer_reqs"] = _customer_gate(rt, n)
    if n >= 5 and "gates_base" in ev:                       # brief 320: a later build re-synthesises when the RTL changed (a closure fix), and its synthesis report is judged too
        ev["report_gates"] = report_gates_eval(rt)
        report_gates_detail(ev, detail, rt)
    if rt.last_build_output:
        ev["build_output"] = rt.last_build_output           # the repair visit's Designer is shown it (05d live run 3)
        detail.append("[build] " + rt.last_build_output)
        rt.last_build_output = ""
    if n == 9 and not hw_ok:
        from dataclasses import replace as _replace
        checked = _replace(st, gates=tuple(g for g in st.gates if g not in ("bringup", "signoff")
                                           and not (g == "bitstream_ila" and no_ila_build(rt))))
        ok, fails = exit_check(checked, ev)
        if ok:                                   # everything but the board passes: ask before programming
            ok, fails = False, [HW_AWAITING]
    else:
        checked = dataclasses.replace(st, gates=tuple(g for g in st.gates if g != "bitstream_ila")) if (n == 9 and no_ila_build(rt)) else st
        if n == 2 and no_build:      # brief 261: only the gates of the services that are on; given artefacts are simulated, never built here
            drop = ({"stage_rtl", "report_gates"} if no_build else set()) | ({"standards_rtl", "constants"} if sim_only_mode else set()) | ({"model_contract", "verif_v3"} if given_tests_mode else set())
            checked = dataclasses.replace(st, gates=tuple(g for g in st.gates if g not in drop))
        ok, fails = exit_check(checked, ev)
    ok, fails = bus_reverify_finish(rt, rv, ok, fails, detail)           # brief 265
    if n == 2 and (more := independent.stage2_fails(ev))[0]:             # brief 396
        ok, fails = False, more[0] + ([] if ok else fails)
    if n == 2 and reuse_route.on(rt.cfg) and not (ev.get("reuse") or {"ok": True})["ok"]:      # brief 386
        ok, fails = False, reuse_route.lines(ev["reuse"]) + fails
        if ev["reuse"]["fatal"]:                            # a frozen block no role can repair
            out["stop"] = "reuse: " + "; ".join(reuse_route.lines(ev["reuse"]))[:600]
    if n == 9:
        ok, fails = bus_accept_bitstream(rt, ok, fails)                  # brief 265: no bitstream without a passing verification of its own snapshot
    if n > 2 and reuse_route.on(rt.cfg):                                # brief 386: a later stage cannot pass on a changed copy either
        res = reuse_route.later_gate(rt, ev.get("gates_base"), ok)
        if not res["ok"]:
            ok, fails = False, reuse_route.lines(res) + fails
            if res["fatal"]:
                out["stop"] = "reuse: " + "; ".join(reuse_route.lines(res))[:600]
    fail_gates = [] if ok else failed_gates(checked, ev)       # brief 246: the names of the gates that failed, for the failure signature (brief 214's escalation streak)
    if n == 2 and not ok and not (ev.get("reuse") or {"ok": True})["ok"]:
        fail_gates = ["reuse"] + fail_gates
    if n == 2 and not ok:
        fail_gates = independent.stage2_fails(ev)[1] + fail_gates
    if n == 2 and ok and (ev.get("spec_test") or {}).get("blocks"):      # 08f: the independent bench failed and triage blamed the design
        ok, fails = False, ["spec test: an independent bench written from the request alone fails against the design"]
    if n == 2 and ok and "R3" in rt.cfg.arms:   # brief 213 (R3): the fresh-stimulus regrade of a design every gate accepted
        from flow import regrade as _rg
        from flow import sources as _src
        from agent.graph import feedback as _fb
        rg = _rg.run_regrade(rt.design, _fb.session_run(rt.session), sim=_fb.sim_name((ev.get("simulate") or {}).get("sim")),
                             rtl_files=list(_src.design_rtl(rt.design)), py=None)
        rg["blocking"] = _rg.blocks(rg, rt.cfg.verif_level)
        ev["regrade"] = rg
        log_routing_event(rt, "regrade", **{k: v for k, v in rg.items() if k != "digest"})
        if rg["blocking"]:
            ok, fails = False, ["fresh-stimulus regrade: " + str(rg.get("digest") or "")[:200].replace("\n", " ")]
            detail.append("[fresh-stimulus regrade] " + cut.clip(str(rg.get("digest") or "")))
        elif rg["status"] == "fail":
            detail.append("[regrade, reported, not blocking at " + rt.cfg.verif_level + "] " + str(rg.get("digest") or "")[:600])
    if n == 2 and "R2" in rt.cfg.arms:          # brief 213 (R2): this visit's entry in the failure ledger
        from agent.graph import feedback as _fb
        fp = _fb.fingerprint(rt.design)
        out["fp"] = fp
    if n == 2 and ok:                                                    # brief 316: what this gate verified; a later gate compares the files on disk with it
        from agent.graph import built_check as _bc
        _bc.record_pass(rt.design, visit=(state.get("visits") or {}).get("2"))
    if n == 2:
        bus_gate_results(rt, bus_snap, ev, ok)                           # brief 265: pass or fail per requirement id against the snapshot
    if n == 2:                                   # 05c2 fix 1: the roles that own this visit's failures, and the repeat count
        if ok:
            out.update(owners={}, sig="", repeat=0)
            if no_build and (sim_only_mode or given_tests_mode):
                services_finish(rt, ev, [], out)             # brief 261: nothing failed: the findings file says so (and carries the spec ambiguities, if any)
        else:
            ev["other_fails"] = told.stage2_rest(fails)      # brief 411: the gate's lines that no tool's evidence names, each to the role that mends it
            prev, rep = state.get("sig") or "", state.get("repeat") or 0
            _, sig = hier.stage2_owners(ev)                  # this failure's signature
            rep = rep + 1 if (prev and sig == prev) else 0   # unchanged since the last visit: the repair did not work
            events: list[dict] = []
            owners, sig = hier.stage2_owners(ev, repeat=rep, events=events)      # brief 382: a --hier on run names a block or a contract
            if not (ev.get("reuse") or {"ok": True})["ok"]:          # brief 386: how the design uses the block is the Designer's to repair
                kept = {r: [t for t in texts if not t.startswith(("[simulate]", "[gates] a gate failed"))] for r, texts in owners.items()}     # brief 411: no simulation ran
                owners = {**{r: t for r, t in kept.items() if t}, "rtl": ["[reuse] " + x for x in reuse_route.lines(ev["reuse"])] + kept.get("rtl", [])}
                sig = "rtl:reuse:" + "|".join(sorted({p["check"] for p in ev["reuse"]["problems"]}))
                rep = rep + 1 if (prev and sig == prev) else 0
            for e in events:
                log_routing_event(rt, e.pop("event"), repeat=rep, **e)
            out.update(owners=owners, sig=sig, repeat=rep)
            if no_build and (sim_only_mode or given_tests_mode):
                out["owners"] = owners = services_failure(rt, state, ev, owners, out, sim_only_mode, given_tests_mode)     # brief 261: a failure of a given artefact is a finding, never a repair
            if "R2" in rt.cfg.arms:
                from agent.graph import feedback as _fb
                entry = _fb.ledger_entry(rt.visit, sig, owners, ev, fails, _fb.changed_files(state.get("fp"), out["fp"]),
                                         (ev.get("simulate") or {}).get("first_check"))
                out["ledger"] = [*(state.get("ledger") or []), entry]
                log_routing_event(rt, "ledger_entry", **{k: v for k, v in entry.items() if k != "sig"})
            if judge.on(rt.cfg) and route_failure(st, classify(st, fails)) == 2 and "verif" in svc:     # brief 390: "stated nowhere", to the Verifier only
                out["owners"] = judge_settle.route(rt, out["owners"], ev.get("simulate") or {})     # brief 396
    if n == 2 and "R4" in rt.cfg.arms:           # brief 217 (R4): a failing gate that turns into a pass leaves a record in the run's staging folder
        from agent.graph import repair_memory as _rm
        note = str(((getattr(rt, "last_role_message", None) or {}).get("rtl") or {}).get("text") or "")
        new, written = _rm.step(rt.run_dir, rt.design, rt.run_id, state.get("rm"), ev, ok, rt.visit, repair_note=note,
                                bank_root=getattr(getattr(rt.session, "bank", None), "root", None))
        out["rm"] = new
        for rec in written:
            log_routing_event(rt, "repair_record_written", id=rec["id"], gate=rec["trigger"]["gate"], finding_id=rec["trigger"]["finding_id"],
                              signature_class=rec["trigger"]["signature_class"], files=rec["fix"]["files"][:6])
    if n == 0:                                   # brief 396: waiting for answers is not a failed visit
        total, free0, why = stage0_wait.charge(rt.cfg, int(state.get("free0_total") or 0), int(state.get("free0") or 0), fails=[] if ok else fails,
                                                seen=seen0, stopped=str(out.get("stop") or "").startswith("requirements:"))
        out["free0"], out["free0_total"] = free0, total
        if why:
            log_routing_event(rt, "clarify_visit_not_charged", why=why, free_in_a_row=free0)
    reasons = gate_reasons(rt, state, ev, fails) if n == 2 and not ok else []                                    # briefs 395, 396
    return {**out, "evidence": ev, "fails": [] if ok else fails, "fail_gates": [] if ok else fail_gates, "fail_stage": n, "detail": "\n".join(detail), "reasons": reasons}


ARCH_FILES = ("architecture.yaml", "ARCHITECTURE.md")


def _who(by: str) -> str:
    """owner (a person), auto (the run's own default or an oracle)."""
    return "auto" if by in ("auto", "oracle", "default", "limit", "package") else "owner"


def node_review(state: State) -> dict:
    from langgraph.types import interrupt
    rt, n = _rt(state), state["stage"]
    st = MACHINE[n]
    hist = list(state.get("history") or [])
    # 68F: a stop set before the gate ran (the visit limit, the run budget) means this stage was not gated at this entry;
    # `fails` is then still the previous stage's list, and must not be written up as this stage's failure.
    ungated = bool(state.get("stop"))
    passed = not state.get("fails") and not ungated
    gates = ([["not gated", False, f"{state['stop']}; this entry ran no gate"]] if ungated else
             [[f, False, ""] for f in state.get("fails") or []] or gate_rows(st, state.get("evidence") or {}))
    ev = state.get("evidence") or {}
    info = {"gates": gates, "visits": (state.get("visits") or {}).get(str(n), 1), "used": rt.meter.stage,
            "limits": st.limits, "inputs": list(ROLES["rtl"]["read"]) if n else ["spec.md"],
            "outputs": sorted(str(p.relative_to(rt.design)) for p in rt.design.rglob("*")
                              if p.is_file() and "build" not in p.parts)[:40],
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "notes": json.dumps(state.get("interview"), indent=1) if n == 0 and state.get("interview") else "",
            "verif": ev.get("verif"), "standards": ev.get("standards"), "stage_n": n, "board": rt.cfg.board,
            "diff": _stage_diff(rt, n), "owner_rows": ownership.load(rt.design),
            "role_models": rt.cfg.role_models(),
            "role_usage": [u for u in role_usage(rt) if u["stage"] == st.name]}
    if judge.on(rt.cfg):
        info["judge"] = judge.section_html(rt)                    # brief 390
    if switches.on(rt.cfg, "record"):
        info["open_points"] = requirement_record.section_html(rt.run_dir)      # brief 396
    hw_pause = n == 9 and (not state.get("hw_approved") or bool(rt.hw_revoked)) and state.get("fails") == [HW_AWAITING]              # brief 329: also when an earlier approval is used up or the bitstream changed
    from agent.core import permissions as _P329
    hw_hashes = _P329.bitstream_hashes(rt.design) if hw_pause else None
    if n == 9:
        from agent.graph.stages import not_judged_lines
        info["not_judged"] = not_judged_lines(ev)                      # brief 352: empty for a Vivado run
    if hw_hashes is not None:
        info["bitstream"] = hw_hashes                                  # brief 329 (E): the page shows what the approval will be bound to
    decision = {"decision": "approve", "by": "auto", "note": ""}
    key = f"{n}:{len(hist)}"                       # LangGraph re-runs this node on resume: one agent snapshot per visit
    prior = rt.design / "build" / "review" / f"{n:02d}_{st.name}.html"
    if ungated and prior.is_file():                # keep the page of the last visit that was gated
        page = prior
    else:
        page = rv.write_page(rt.design, n, st.name, {**info, "approval": None})
    snap = rt.snaps.take(n, st.name, note="pass" if passed else (f"not gated: {state['stop']}" if ungated else "; ".join(state.get("fails") or [])[:150]), key=key)
    if n == 0 and passed and state.get("interview") and not any(r["what"] == "interview" for r in ownership.load(rt.design)):
        for q in state["interview"].get("questions", []):
            ownership.record(rt.design, _who(q.get("by") or "default"), st.name, "interview",
                             f"{q.get('status')}: {q.get('text', '')[:120]} -> {str(q.get('answer'))[:80]}", n=0)
    hand_only = False
    supplied = None
    reply: dict = {}
    ask_review = bool(_policy(rt) is not None and passed and not ungated and _policy(rt).review_required(n))      # brief 222: the mode asks for this stage's approval
    if rt.cfg.review == "on" or hw_pause or ask_review:
        if hw_hashes is not None:                  # brief 395: what was first shown at this pause is what an approval binds to
            hw_hashes = waiting.shown_hashes(rt.run_dir, key) or hw_hashes
            info["bitstream"] = hw_hashes
        if waiting.enabled():                      # brief 395: the waiting status and the visit's entry, in one step, before the stop
            waiting.write(rt.run_dir, key, {"n": n, "stage": st.name, "page": str(page), "passed": passed or bool(hw_pause), "snapshot": snap["commit"],
                                           "visit": info["visits"], "used": dict(rt.meter.stage), "fails": [str(f)[:300] for f in (state.get("fails") or [])[:6]]}, hw_hashes)
        reply = interrupt({"kind": "review", "stage": n, "stage_name": st.name, "page": str(page),
                           "passed": passed, "fails": state.get("fails"), "hardware": hw_pause,
                           **({"bitstream_sha256": hw_hashes, "approval_binds": "the bitstream hashes above; used once"} if hw_pause else {}),
                           **({"permission": ["approve_architecture"] * (n == 1) + ["approve_stage"]} if ask_review else {})})
        decision = {"decision": reply.get("decision", "approve"), "by": reply.get("by", "human"), "by_status": _P329.BY_LABEL,
                    "note": reply.get("note", ""), "to": reply.get("to"), "role": reply.get("role")}
        if decision["decision"] == "supply" and n == 1:             # the owner supplies the architecture
            supplied = {k: v for k, v in (reply.get("files") or {}).items() if k in ARCH_FILES}
            for k, v in supplied.items():
                bad = check_artefact(k, v)
                if bad:
                    decision["note"] = (decision["note"] + " " if decision["note"] else "") + f"supplied file refused: {bad}"
                    supplied = None
                    break
                (rt.design / k).write_text(v)
        # owner hand edits: any change since the agent's snapshot (the agent does nothing while paused)
        edits = ownership.hand_edits(rt.design, snap["manifest"], harness=ownership.load_harness_writes(rt.run_dir))      # brief 348
        if edits:
            rt.snaps.take(n, st.name, note="owner hand edit: " + ", ".join(edits)[:120], author="owner")
            ownership.record(rt.design, "owner", st.name, "supplied architecture" if supplied else "hand edit",
                             ", ".join(edits), n=n)
            if decision["decision"] in ("approve", "supply"):        # edited files are not yet gated: gates run again
                decision["decision"], hand_only = "edit", not decision["note"]
                decision["note"] = decision["note"] or "owner hand edit: " + ", ".join(edits)[:150]
    if not (ungated and page == prior):
        rv.write_page(rt.design, n, st.name, {**info, "approval": decision})
    hist.append({"n": n, "stage": st.name, "page": str(page), "passed": passed, "approval": decision,
                 "snapshot": snap["commit"], "visit": info["visits"], "used": dict(rt.meter.stage),
                 **({"gated": False} if ungated else {}),
                 **({"fails": [str(f)[:300] for f in (state.get("fails") or [])[:6]], "fail_gates": [str(g) for g in (state.get("fail_gates") or [])]}
                    if not passed and not ungated else {}),
                 **({"reasons": state["reasons"]} if state.get("reasons") and not passed and not ungated else {})})   # brief 234; brief 317: the names of the failed gates, for gates_last
    if n >= 2:                                    # brief 53: refresh the matrix with this stage's evidence for the index
        trace_record(rt.design, rt.session.root, n)
        if (rt.design / "build" / "trace" / "customer_gate.json").is_file():       # brief 340: the saved customer gate follows the saved trace (338: 12:35 gate, 12:38 report)
            _customer_gate(rt, n)
    rv.write_index(rt.design, hist, rt.cfg.role_models(), judge=_index_extra(rt))
    with (rt.design / "BUILD_NOTE.md").open("a") as f:
        f.write(f"\n## review {n:02d} {st.name}\n\n{decision['decision']} by {decision['by']} ({_P329.BY_LABEL})"
                f"{': ' + decision['note'] if decision.get('note') else ''} (gates {'pass' if passed else 'fail'})\n")
    upd: dict[str, Any] = {"history": hist, "hand_edit_only": False}
    if _policy(rt) is not None and (ask_review or hw_pause):                 # brief 222: the person's answer is a permission decision, kept with the rest
        from agent.core import permissions as P
        acts = list(P.HW_APPROVAL_ACTIONS) if hw_pause else (["approve_architecture"] * (n == 1)) + ["approve_stage"]
        for a in acts:
            _policy(rt).record(P.Decision(a, P.ALLOW if decision["decision"] in ("approve", "supply") else P.ASK, f"answered by {decision['by']}"), n,
                             f"stage {n} {st.name}: {decision['decision']} by {decision['by']} ({_P329.BY_LABEL})" + (f" ({decision['note'][:60]})" if decision.get("note") else ""),
                             result="approved" if decision["decision"] in ("approve", "supply") else decision["decision"])
    if rt.cfg.review == "on" or hw_pause or ask_review:
        who = _who(decision["by"])
        what = {"approve": "approved", "edit": "asked for changes", "rewind": f"rewound to stage {decision.get('to')}",
                "supply": "supplied the architecture"}.get(decision["decision"], decision["decision"])
        if decision["decision"] != "edit" or decision.get("note"):
            ownership.record(rt.design, who, st.name, what + (" (prompt)" if decision["decision"] == "edit" and not hand_only
                                                               else ""), decision.get("note", ""), n=n)
    elif passed:
        ownership.record(rt.design, "auto", st.name, "approved (review off)", "", n=n)
    # the architecture approval (Taylor addition 2): before any RTL, by the owner or, with review off, automatic
    plan_only = bool(n == 1 and passed and decision["decision"] == "approve" and _policy(rt) is not None
                     and _policy(rt).decide("approve_architecture", n, "the architecture's approval").result == "deny")
    if plan_only:                                                      # brief 222: Plan mode (or a deny): the architecture is written and left for a person to approve
        upd["stop"] = ("plan complete: the architecture is written and waiting for you; approving it is " + "denied by "
                       + _policy(rt).decide("approve_architecture", n, log=False).by + ". Resume in another mode to go on: python -m agent resume "
                       + rt.run_id + " --permissions ask")
        _write_plan_estimate(rt)
    if n == 1 and passed and decision["decision"] == "approve" and not plan_only:
        who = _who(decision["by"])
        by_owner = any(r["who"] == "owner" and r["what"] in ("hand edit", "supplied architecture") and r["n"] == 1
                       for r in ownership.load(rt.design))
        rec = arch_mod.write_approval(rt.design, "auto" if who == "auto" else "owner", "owner" if by_owner else "agent",
                                      decision.get("note", ""))
        if reuse_route.on(rt.cfg):                                   # brief 386: the approved blocks are copied in by code, frozen
            why_not = reuse_route.approve(rt, n, st.name, str(len(hist)))
            if why_not:
                upd["stop"] = why_not
        with (rt.design / "BUILD_NOTE.md").open("a") as f:
            f.write(f"\n## architecture approval\n\napproved ({rec['by']}); written by the {rec['source']}"
                    + (" (an owner contribution)" if rec["source"] == "owner" else "") + f"; sha256 {rec['sha256'][:12]}\n")
        ownership.record(rt.design, who, st.name, "architecture approved",
                         f"source: {rec['source']}" + (" (owner contribution)" if rec["source"] == "owner" else ""), n=n)
    if decision["decision"] == "rewind" and decision.get("to") is not None:
        to = int(decision["to"])
        r = rt.snaps.rewind(to)
        if reuse_route.on(rt.cfg):                                   # brief 465: the frozen files are those of the stage gone back to
            reuse_route.install(rt)
        hist[-1]["rewind"] = {"to": to, "verified": r["verified"], "commit": r["commit"]}
        with (rt.design / "BUILD_NOTE.md").open("a") as f:        # the restored note predates this decision
            f.write(f"\n## review {n:02d} {st.name}\n\nrewind to stage {to} by {decision['by']}"
                    f"{': ' + decision['note'] if decision.get('note') else ''} (files verified: {r['verified']})\n")
        ownership.record(rt.design, _who(decision["by"]), st.name, f"rewound to stage {to}", decision.get("note", ""), n=n)
        rv.write_index(rt.design, hist, rt.cfg.role_models(), judge=_index_extra(rt))
        upd.update(fails=[], note=decision.get("note", ""))
        return {**upd, "history": hist, "evidence": {}}
    if decision["decision"] == "edit":
        return {**upd, "note": decision.get("note", ""), "note_role": decision.get("role") or "", "hand_edit_only": hand_only,
                "fails": ["reviewer asked for changes"]}
    if hw_pause:
        ok = decision["decision"] == "approve"
        rt.hw_revoked = None
        if ok:                                                 # brief 329 (E): bound to the hashes shown on the page, granted for one use
            _P329.approve_hardware(_policy(rt), rt.run_dir, rt.design, rt.run_id, f"{_who(decision['by'])} ({decision['by']})", decision.get("note", ""), n, hashes=hw_hashes)
        return {**upd, "hw_approved": ok}
    return upd


def _write_plan_estimate(rt: Runtime) -> None:
    """Plan mode's estimate of time and cost: the stage limits and the run caps, labelled as limits (``agent.core.permissions.plan_estimate``)."""
    from agent.core import permissions as P
    est = P.plan_estimate(rt.cfg.run_limits, MACHINE, rt.cfg.stop_after)
    (rt.run_dir / "plan_estimate.json").write_text(json.dumps(est, indent=1))


def _stage_diff(rt: Runtime, n: int) -> list[dict]:
    """The RTL changes of this stage against the previous approved stage's snapshot (review page, brief 05d)."""
    prev = None
    for h in reversed(rt.snaps.records):
        if h["n"] < n or (h["n"] == n and False):
            prev = h["n"]
            break
    try:
        return rt.snaps.diff(prev, None, ("rtl/", "design.xdc", "design.sdc", "spec.yaml", "architecture.yaml", "ARCHITECTURE.md"))
    except (KeyError, IndexError, OSError):
        return []


def route(state: State) -> str:
    if state.get("stop"):
        return "end"                   # through the document node (brief 68 C), which does nothing with docs off
    return "work"


def pending_visit(state: dict, pending: dict) -> dict | None:
    """Brief 355: the stage-9 visit that is waiting for the owner's programming approval, as an entry for ``gates_last``; None for any other pause. The review node
    interrupts before it appends its history entry, so at the pause the history still ends at the visit before: a run whose first stage-9 visit failed, was repaired and
    then built its bitstream was recorded as failed at stage 9. The visit's own gates passed when the approval is the only line it failed on. The entry is given to the
    paused record alone, never to the checkpoint: the node writes the real entry when the answer comes, once."""
    if not pending.get("hardware") or state.get("stage") != 9 or state.get("fails") != [HW_AWAITING] or state.get("stop"):
        return None
    return {"n": 9, "stage": MACHINE[9].name, "passed": True, "approval": {"decision": "pending"}}


def _gated(state: dict) -> list[dict]:
    """The visits whose gates ran, oldest first, with the one that waits for an approval last (``pending_visit``, in a paused record's state only)."""
    return [h for h in [*(state.get("history") or []), *([state["pending_visit"]] if state.get("pending_visit") else [])] if h.get("gated", True)]


def _gate_kind(name: str) -> str:
    """A failed gate's kind: its name without the rule suffix (``standards_rtl:STD-RST-01`` is the ``standards_rtl`` gate)."""
    return str(name).split(":")[0]


def gates_superseded(state: dict) -> dict:
    """Brief 317 (review 315 F12): the stages whose last gate entry failed only on gates that a later, passing entry of another stage checked again. Since
    brief 309 stage 2 may fail on a constraint-type RPT-LL-02 (``report_gates``) and go on to stage 3, whose own gates include the report gate and pass; stage 2
    then never passes, and ``gates_last`` read it as a failed gate (310's pre-registered measure: 2 of 9 against 4 of 9). ``{stage name: [the gates]}``. An entry
    with no recorded gate names (a record made before this) is never superseded, and neither is a stage with a gate no later passing stage checks."""
    hist = _gated(state)
    last: dict[str, int] = {}
    for i, h in enumerate(hist):
        last[h["stage"]] = i
    out: dict[str, list[str]] = {}
    for name, i in last.items():
        h = hist[i]
        failed = [_gate_kind(g) for g in h.get("fail_gates") or []]
        if h["passed"] or not failed:
            continue
        later = {g for x in hist[i + 1:] if x["passed"] and x["stage"] != name for g in MACHINE[x["n"]].gates}
        if all(g in later for g in failed):
            out[name] = sorted(set(failed))
    return out


def gates_last(state: dict) -> dict:
    sup = gates_superseded(state)
    return {h["stage"]: (True if h["stage"] in sup else h["passed"]) for h in _gated(state)}


def node_document(state: State) -> dict:
    """Brief 68 C: the DOC step at the end of a run (agent.graph.document). summary.json is written first and frozen (the
    handover cites it); the DOC result and the sign-off go to doc.json. Never raises: a failure is a failed DOC gate."""
    rt = _rt(state)
    stop = state.get("stop") or ""
    if reuse_route.on(rt.cfg):                              # brief 386: each reused block, its record, what was run again and what was not
        reuse_route.write_report(rt.design)
    if rt.cfg.docs != "on" or stop.startswith("claude_code blocked"):
        _own_handover(rt, state, stop, "the run had documentation off (--docs off), so no Designer prose was written")
        return {}
    out = {"doc": _doc_step(rt, state, stop)}
    if not (rt.design / "handover.yaml").is_file():                   # brief 273: the DOC step ended without writing one
        _own_handover(rt, state, stop, "the DOC step ended without writing a handover")
    return out


def reached_stage(state: dict) -> int:
    """The latest stage the run entered (history rows, the state's own stage), or -1 when it entered none."""
    ns = [h.get("n") for h in state.get("history") or [] if isinstance(h.get("n"), int)]
    ns += [i for i, s in enumerate(MACHINE) if any(h.get("stage") == s.name for h in state.get("history") or [])]
    ns += [state["stage"]] if isinstance(state.get("stage"), int) else []
    return max(ns, default=-1)


def _own_handover(rt: Runtime, state: dict, stop: str, why: str) -> dict | None:
    """Brief 273: a run that ends at or after stage 2 with no handover writes one from code alone (``document.partial_handover``), so
    ``agent resume`` works on its design without hand edits. Never raises and never replaces a handover that exists (the DOC step's
    own, or a human's); a failure is recorded in ``handover_partial.json`` in the run directory."""
    try:
        if (rt.design / "handover.yaml").is_file() or reached_stage(state) < 2 or stop.startswith("claude_code blocked"):
            return None
        from agent.graph import document
        s = summary(rt, state)
        (rt.run_dir / "summary.json").write_text(json.dumps(s, indent=1))
        res = document.partial_handover(rt.design, rt.run_dir, run_id=rt.run_id, board=rt.cfg.board, gates_last=gates_last(state),
                                        stop=stop, verif_level=rt.cfg.verif_level, resumed_from=state.get("resumed_from"),
                                        carried=state.get("carried"), why=why)
    except Exception as e:                                 # noqa: BLE001 (documents never stop a run)
        res = {"partial": False, "error": f"{type(e).__name__}: {e}"[:400]}
    try:
        (rt.run_dir / "handover_partial.json").write_text(json.dumps(res, indent=1))
    except OSError:
        pass
    return res


#: brief 267: the generated documents and the stage whose pass writes each: the requirements at the freeze (stage 0), the verification plan and the design
#: specification once the tests and the RTL exist (stage 2); the DOC step at the end of the run refreshes every one of them
DOC_STAGE = {0: ("requirements",), 2: ("verification_plan", "design_spec")}


def generate_documents(rt: Runtime, state: dict, n: int | None, final: bool = False) -> list[dict]:
    """Brief 267: write the documents due after stage ``n`` (every document when ``final``). Code fills every number from the records; with ``--docs on`` one model call
    per new document writes its prose blocks (a refresh keeps the prose already there). A document the user gave (a service is off) is never replaced. Never raises:
    a failure is recorded in ``build/docs/generated.json`` and the run goes on."""
    if rt.cfg.docs != "on" and not final:
        return []
    out: list[dict] = []
    try:
        from agent.graph import document, gendocs
        if not final and (state.get("fails") or state.get("stop")):
            return []
        svc = tuple(rt.cfg.services)
        given = rt.design / gendocs.GIVEN_DIR
        kinds = list(gendocs.KINDS if final else DOC_STAGE.get(n, ()))
        if "req" not in svc and (given / gendocs.GIVEN_FILES["requirements"]).is_file():
            kinds = [k for k in kinds if k != "requirements"]
        if "design" not in svc:
            kinds = [k for k in kinds if k != "design_spec"]
        if "verif" not in svc and (given / gendocs.GIVEN_FILES["verification_plan"]).is_file():
            kinds = [k for k in kinds if k != "verification_plan"]
        kinds = [k for k in kinds if not (final and not (rt.design / gendocs.FILES[k]).is_file())]
        llm = None if final or rt.cfg.docs != "on" else (rt.doc_llm or document.designer_llm(rt))
        for k in kinds:
            r = gendocs.generate(rt.design, k, llm)
            out.append(r)
            _run_event(rt, "document", MACHINE[n].name if n is not None else None, kind=k, version=r["version"])
    except Exception as e:                                 # noqa: BLE001 (documents never stop a run)
        out.append({"error": f"{type(e).__name__}: {e}"[:300]})
    if out:
        try:
            d = rt.design / "build" / "docs"
            d.mkdir(parents=True, exist_ok=True)
            prev = json.loads((d / "generated.json").read_text()) if (d / "generated.json").is_file() else []
            (d / "generated.json").write_text(json.dumps(prev + [{"stage": n, "final": final, **o} for o in out], indent=1) + "\n")
        except (OSError, ValueError):
            pass
    return out


def _doc_step(rt: Runtime, state: dict, stop: str, paused: dict | None = None) -> dict:
    """summary.json (frozen first), then the DOC step; ``paused`` (brief 219 fix 7) marks both as the record of a run that has not ended."""
    s = summary(rt, state)
    if paused:
        s.update(paused=paused, stop=stop, clean_stop=False)
    (rt.run_dir / "summary.json").write_text(json.dumps(s, indent=1))
    from agent.graph import document
    gl = gates_last(state)
    try:
        llm = rt.doc_llm or document.designer_llm(rt)
        res = document.document(rt.design, rt.run_dir, llm, run_id=rt.run_id, board=rt.cfg.board, gates_last=gl,
                                stop=stop, verif_level=rt.cfg.verif_level, resumed_from=state.get("resumed_from"),
                                carried=state.get("carried"),
                                log=rt.run_dir / "doc_calls.jsonl")
    except Exception as e:                                 # noqa: BLE001 (the run has ended; record why the docs did not)
        res = {"ok": False, "passes": 0, "problems": [f"DOC step error: {type(e).__name__}: {e}"[:600]]}
    generate_documents(rt, state, None, final=True)         # brief 267: after the handover, so the design specification sees handover.yaml; the final versions go to doc.json (summary.json was frozen first)
    try:
        from agent.graph import gendocs
        res["documents"] = gendocs.summary_block(rt.design)
    except Exception as e:                                 # noqa: BLE001
        res["documents"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    res["signed_off"] = bool(not paused and res["ok"] and gl.get(MACHINE[-1].name) is True and all(
        gl.get(s.name) is True or s.name in (state.get("carried") or ()) for s in MACHINE))
    if paused:
        res["paused"] = paused
    (rt.run_dir / "doc.json").write_text(json.dumps(res, indent=1))
    return res


PAUSE_STOP = "paused: awaiting the owner's approval to program the board (stage 9)"


def write_paused_record(rt: Runtime, state: dict, pending: dict) -> dict:
    """Brief 219 fix 7 (209 pilot: a run paused at the programming approval left no summary.json and no DOC step). At that pause the run
    record gets the same files as a finished run, marked ``paused``: summary.json (``paused``, ``clean_stop`` false, ``stop`` the pause) and,
    with docs on, the DOC step (doc.json, ``signed_off`` false). Resuming the run writes the final record over them. Brief 355: ``gates_last`` counts the visit that is
    waiting (``pending_visit``); ``paused.approval`` says the approval is pending, and no ``approvals`` entry is made for it."""
    visit = pending_visit(state, pending)
    if visit:
        state = {**state, "pending_visit": visit}
    paused = {"kind": "hardware approval", "approval": "pending", "stage": pending.get("stage"), "stage_name": pending.get("stage_name"),
              "fails": pending.get("fails"), "resume": f"python -m agent resume {rt.run_id} --reply '{{\"decision\": \"approve\"}}'"}
    before = ownership.manifest(rt.design)
    if rt.cfg.docs == "on":
        _doc_step(rt, state, PAUSE_STOP, paused)
    else:
        s = summary(rt, state)
        s.update(paused=paused, stop=PAUSE_STOP, clean_stop=False)
        waiting.write_atomic(rt.run_dir / "summary.json", json.dumps(s, indent=1))
    ownership.save_harness_writes(rt.run_dir, before, ownership.manifest(rt.design))        # brief 348: the record's own files are not the owner's hand edits
    return paused


def _run_event(rt: Runtime, name: str, stage: str | None = None, **fields: Any) -> None:
    """Brief 182: one ``kind: "event"`` row in the run's trace.jsonl (what the navigator's plain-words status reads). Never fails the run."""
    try:
        from agent.core.trace import Trace
        Trace(rt.run_dir / "trace.jsonl", harness="graph").event(name, stage, **fields)
    except Exception:                                  # noqa: BLE001
        pass


def node_advance(state: State) -> dict:
    """The safe point (brief 182): mid-run requests (``agent request``) are applied here and nowhere else, then the stage machine's own rule."""
    from agent.graph import requests as rq
    rt, n = _rt(state), state["stage"]
    waiting.clear(rt.run_dir)                      # brief 395: the review is answered and checkpointed: nothing waits
    _run_event(rt, "stage_end", MACHINE[n].name, n=n, visit=(state.get("visits") or {}).get(str(n)), passed=not state.get("fails") and not state.get("stop"))
    generate_documents(rt, state, n)
    upd = keep_stop(state, rq.safe_point(rt, state, lambda r, k, st: keep_stop(st, _advance_core(r, k, st))))
    if n == 2 and judge.on(rt.cfg):                # briefs 395, 396: whether a visit is left is known only now that this one is charged
        judge.after_charge(rt, refunded=visit_cost.refunded({**state, **upd}))
    return upd


def keep_stop(state: State, upd: dict) -> dict:
    """Brief 420: the one place where the end of a visit writes the run's stop. A stop that was set during the visit (a budget, a fault, a refusal) is the
    reason the run ends, and nothing the stage machine says afterwards replaces it: a run whose last stage was cut by the turn budget used to be recorded as ``done``."""
    if not state.get("stop"):
        return upd
    return {**upd, "stop": state["stop"], "stop_detail": state.get("stop_detail")}


def route_exhausted_stop(rt: Runtime, n: int, target: int, cause: str | None, rows: list[dict], visits: dict, state: dict) -> dict:
    """Brief 317 (review 315 F4): the failure of stage ``n`` belongs to stage ``target``, whose visits are all used. Entering it would be refused before any gate ran
    (310 p6 r3), so the run stops here instead, with the cause named: which stage failed, which stage owns the cause, the owner's lines and the others."""
    lim = visit_limit(target, rt.cfg.run_limits)
    used = int(visits.get(str(target), 0))
    own = [r["line"] for r in rows if r["target"] == target]
    rest = [r["line"] for r in rows if r["target"] != target]
    tname = MACHINE[target].name
    why = (f"stage {n} {MACHINE[n].name} failed; the cause belongs to stage {target} {tname}, which has no visits left ({used} of {lim} used); "
           f"owner's failing line: {own[0][:200] if own else 'none recorded'}" + (f"; {len(own) - 1} more of its lines" if len(own) > 1 else "")
           + (f"; {len(rest)} other lines are with stage {n}" if rest else ""))
    upd: dict[str, Any] = {"visits": visits, "stop": why,
                           "stop_detail": {"kind": "route_exhausted", "cause": cause, "from_stage": n, "from_stage_name": MACHINE[n].name, "owner_stage": target,
                                           "owner_stage_name": tname, "visits_used": used, "limit": lim, "gates": list(state.get("fail_gates") or []),
                                           "failing_line": own[0][:200] if own else None, "owner_lines": [x[:200] for x in own[:6]],
                                           "other_lines": [x[:200] for x in rest[:6]]}}
    upd.update(hist_mod.annotate(state, {"cause": cause, "routed_to": {"stage": target, "stage_name": tname, "refused": "no visits left"},
                                         "routed_by_line": [{"line": r["line"][:300], "cause": r["cause"], "stage": r["target"]} for r in rows[:12]]}))
    ids = [m.group(1) for r in rows if r["target"] == target for m in [re.match(r"customer (?:requirement|convention) (CUST-\d+[a-p]?)\b", r["line"])] if m]
    if ids:                                                       # brief 339: the stop line names the gate and the ids the spec still does not account for
        upd["stop"] += f"; gate customer_reqs: {len(ids)} customer statements still not in the spec after the reserved clarify visit ({', '.join(ids[:12])}{', ...' if len(ids) > 12 else ''})"
        upd["stop_detail"]["customer_ids"] = ids
    log_routing_event(rt, "route_refused_no_visits", from_stage=n, to_stage=target, visits_used=used, limit=lim)
    return upd


def _advance_core(rt: Runtime, n: int, state: State) -> dict:
    hist = state.get("history") or []
    last = hist[-1] if hist else {}
    if last.get("rewind"):
        return {"stage": last["rewind"]["to"]}
    if state.get("loopback"):                # closure-loop hook: the joint closure plan goes back to the spec or architecture
        lb = state["loopback"]
        return {"stage": lb["stage"], "note": lb["note"], "note_role": lb["note_role"],
                "owners": {**(state.get("owners") or {}), **(lb.get("owners") or {})}, "loopback": {}}
    if n == 9 and state.get("hw_approved") and not (state.get("evidence") or {}).get("bringup"):
        return {"stage": 9}                                   # approved: run stage 9 again with hardware
    fails = state.get("fails") or []
    ch = arch_change_step(rt, n, state)                               # brief 309: a change to the frozen architecture file, asked for by a later stage
    if ch is not None:
        return ch
    if getattr(rt.cfg, "spec_return", "off") == "on" and n >= 1:       # brief 229: a gap report, or a cause the tools found in the specification
        upd = spec_return_step(rt, n, state)
        if upd is not None:
            return upd
    if fails:
        if fails == ["reviewer asked for changes"]:
            return {"stage": n}
        rows = route_lines(MACHINE[n], fails)                       # brief 317: every line on its own; the earliest owner decides, all the lines are kept
        cause = classify(MACHINE[n], fails)
        target = route_failure(MACHINE[n], cause)
        if n == 2 and target == 0 and any("held by spec.yaml" in f for f in fails):
            log_routing_event(rt, "const_id_routed_to_spec_yaml_owner", to_stage=0)       # brief 82P6
        old_v = state.get("visits") or {}
        charge = visit_cost.decide(state, n, fails)                 # brief 395: the failure is sorted before the visit is charged
        noted = hist_mod.annotate(state, {"cost": {"kind": charge["kind"], "charged": charge["charged"] and "freed" not in charge,
                                                   **({"by": charge["freed"]} if "freed" in charge else {})}})
        state = {**state, **noted}
        if not charge["charged"]:
            old_v = visit_cost.refund(old_v, n)
            log_routing_event(rt, "visit_not_charged", stage=n, kind=charge["kind"], place=len(state.get("history") or []) - 1)
        if charge["stop"]:
            return {**noted, "visits": old_v, "stop": charge["stop"], "stop_detail": charge["stop_detail"]}
        visits = visits_after_route(old_v, n, target)               # brief 234: a loop back re-validates the stages it passes again
        if target != n and stage0_wait.charged(target, int(visits.get(str(target), 0)), int(state.get("free0_total") or 0)) >= visit_limit(target, rt.cfg.run_limits):
            return route_exhausted_stop(rt, n, target, cause, rows, visits, state)      # brief 317: never route to a stage with no visits left
        if visits != old_v:
            log_routing_event(rt, "route_back_fresh_visits", from_stage=n, to_stage=target,
                              reset=[k for k in sorted(old_v) if visits.get(k) != old_v.get(k)])
        upd: dict[str, Any] = {"stage": target, "visits": visits}
        upd.update(hist_mod.annotate(state, {"cause": cause, "routed_to": {"stage": target, "stage_name": MACHINE[target].name},   # brief 234: where this failure went
                                             "routed_by_line": [{"line": r["line"][:300], "cause": r["cause"], "stage": r["target"]} for r in rows[:12]]}))    # brief 317: and why, line by line
        return upd
    if n == 9 or (rt.cfg.stop_after is not None and n >= rt.cfg.stop_after):
        return {"stop": stop_status(rt)}
    return {"stage": n + 1}


def arch_change_step(rt: Runtime, n: int, state: State) -> dict | None:
    """Brief 309: the change path for the approved, frozen ``architecture.yaml``. A sub-agent after stage 1 cannot write it (``roles.RoleJail``); when a repair needs
    a change it writes ``ARCH_CHANGE_REQUEST.yaml`` (a reason and the proposed change). At the end of the visit the request is taken, logged, and the run goes to
    stage 1 with both texts as the note, whatever else the visit ended on. Stage 1's own exit gate and its approval step then decide, exactly as for the first
    approval (the owner, or automatic with ``--review off``; ``flow.architecture.write_approval`` records the diff, the reason and who approved it in
    ``build/approvals/architecture_changes.json``). Brief 319: stage 1's visit count starts again from zero (the earlier visits repaired the plan this request replaces), and a loop of requests is ended by their own cap (``ARCH_CHANGE_CAP``), not by stage 1's limit. ``None`` when there
    is no request, the stage is not after stage 1, or the request is not usable (it stays in place, and its problems go to the next visit as a note)."""
    if n < 2:
        return None
    req = arch_mod.read_change_request(rt.design)
    if req is None:
        return None
    if req["problems"]:
        log_routing_event(rt, "arch_change_request_unusable", from_stage=n, problems=req["problems"])
        (rt.design / arch_mod.CHANGE_REQUEST).unlink()
        return None
    if arch_mod.change_request_count(rt.design) >= arch_mod.ARCH_CHANGE_CAP:          # brief 319: the requests' own budget ends a loop of them
        log_routing_event(rt, "arch_change_request_cap", from_stage=n, cap=arch_mod.ARCH_CHANGE_CAP)
        return {"stop": f"architecture change requests: this run has already made {arch_mod.ARCH_CHANGE_CAP} (the cap); a further request from stage {n} is not taken. "
                        f"Its reason: {req['reason'][:300]}"}
    rec = arch_mod.take_change_request(rt.design, n)
    log_routing_event(rt, "arch_change_requested", from_stage=n, to_stage=1, reason=rec["reason"][:300])
    old_v = state.get("visits") or {}
    upd: dict[str, Any] = {"stage": 1, "visits": visits_after_arch_change(old_v, n), "note_role": "rtl",
                           "note": ("A later stage asks for a change to the approved architecture (brief 309). Reason: " + rec["reason"]
                                    + "\nProposed change: " + rec["change"]
                                    + "\nChange architecture.yaml and ARCHITECTURE.md only as far as this needs, and keep the rest as approved; the "
                                    "change is recorded with its diff and goes through the architecture approval again.")}
    upd.update(hist_mod.annotate(state, {"cause": "arch_change_request", "routed_to": {"stage": 1, "stage_name": MACHINE[1].name}}))
    return upd


def spec_return_step(rt: Runtime, n: int, state: State) -> dict | None:
    """Brief 229: the spec return at the end of a stage visit (agent.graph.specreturn). ``None``: nothing to do, the normal routing goes on (also when a role's
    claim was rejected: the checker's reason goes to the role as a note and the stage is a normal repair). Otherwise the state update: a rewind to the
    earliest stage that owns an artefact tracing to a changed requirement (the visit it happened in is given back; the repair roles get a diff task), a pause
    (stop reason ``requirements: ...``, exit status 3, the run resumes with ``python -m agent resume``), or the cap. The model calls use the ``reqreview`` purpose."""
    fails = state.get("fails") or []
    if fails == ["reviewer asked for changes"]:
        fails = []
    cause = classify(MACHINE[n], fails) if fails else None
    try:
        spec = _spec(rt)
    except Exception:                                         # noqa: BLE001 (no readable spec: nothing to return to)
        return None
    SR.configure(rt.design, cap=getattr(rt.cfg, "spec_return_cap", None), calls=getattr(rt.cfg, "spec_return_calls", None))
    planted = SR.plant_from_env(rt.design, n)                 # brief 253: a hand-written gap report placed at this stage boundary (test hook, off unless set)
    if planted:
        log_routing_event(rt, "spec_return_planted", stage=n, file=planted)
    edited = SR.locked_edits(rt.design)                       # a file the spec return locked, changed since: flagged in the record (not a gate)
    if edited:
        st_ = SR.read_state(rt.design)
        if sorted(st_.get("locked_edits_flagged") or []) != edited:
            st_["locked_edits_flagged"] = edited
            SR.write_state(rt.design, st_)
            log_routing_event(rt, "spec_return_locked_file_edited", files=edited)
    if SR.lapse_lock(rt.design, n, passed=not (state.get("fails") or [])):       # brief 257 (tt): the stage the rewind went back to has passed its gate again
        log_routing_event(rt, "spec_return_lock_lapsed", stage=n)
    log = rt.run_dir / "claude_code_calls.jsonl"
    llm = rt.resolver.text("reqreview", label="reqreview", claude_log=log)
    # the oracle answers a spec-return question from the hidden full spec when one is given (``--hidden-spec``), also with ``--interview off``: a run whose stage 0
    # asked nothing (the seeded-gap runs of brief 229) still has someone to answer the one question a later stage raises
    who = _spec_oracle(rt) if rt.cfg.interview in ("oracle", "off") and rt.cfg.hidden_spec else None
    from agent.graph import readiness as RD
    level, _src = requirements_level(rt, spec)
    out = SR.handle(rt.design, spec, n, fails, cause, llm=lambda sysm, usr: llm(sysm, usr), answerer=who, answers=RD.load_answers(rt.design),
                    loose=(level == "loose"), level="strict" if level == "strict" else "standard", raised_by=MACHINE[n].name)
    if out.action == "none":
        return None
    log_routing_event(rt, "spec_return", action=out.action, stage=n, rewind_to=out.rewind_to, gap=(out.record.get("gap") or {}).get("id"))
    _run_event(rt, "spec_return", MACHINE[n].name, action=out.action, rewind_to=out.rewind_to)
    rec = {"action": out.action, "gap": (out.record.get("gap") or {}).get("id"), "rewind_to": out.rewind_to}
    if out.action == "no_change":          # brief 257 (ss): an answer that leaves the requirements as written: a rejected claim, no rewind; the stage goes on as it would have
        return {"note": out.note, "note_role": state.get("note_role") or ("rtl" if n >= 2 else "clarify"), "spec_return": rec} if fails else None
    if out.action == "rejected":
        return {"note": out.note, "note_role": state.get("note_role") or ("rtl" if n >= 2 else "clarify"), "spec_return": rec} if fails else {"spec_return": rec}
    if out.action in ("pause", "cap"):
        return {"stop": out.stop, "spec_return": rec}
    target = int(out.rewind_to if out.rewind_to is not None else n)
    visits = visits_after_spec_return(state.get("visits") or {}, n, target)
    return {**({"free0": 0, "free0_total": 0} if target == 0 else {}), "stage": target, "visits": visits, "fails": [], "note": out.note, "note_role": "rtl", "owners": out.owners, "spec_return": rec, "sig": "", "repeat": 0}


UNRESOLVED_STOP = "unresolved: the spec-test verdict is unresolved (not a clean stop)"


def stop_status(rt: Runtime) -> str:
    """Brief 82P4 (owner decision 10, 2026-11-19): a run that reaches its last stage with the spec-test verdict ``unresolved``
    (the independent bench still fails against the design after the round trips, or the bench could not be settled) is not a
    clean stop. Its stop reason says so; every other end stays ``done``."""
    if rt.cfg.spec_tests:
        from agent.graph import spectest
        if spectest.record(rt.design).get("outcome") == "unresolved":
            return UNRESOLVED_STOP
    return "done"


def node_route_skills(state: State) -> dict:
    """Brief 36 router (``Config.skill_routing = "router"`` only): the stage's ranked shortlist of skill names and
    descriptions (rules + optional cheap model + the hybrid skill index), and the cited notes of earlier stages. The state
    keeps names, descriptions and citations only; a skill body lives only inside the role turn that loaded it."""
    rt, n = _rt(state), state["stage"]
    st = MACHINE[n]
    notes = list(state.get("skill_notes") or [])
    if rt.session.bank is None:
        rt.skill_shortlist, rt.skill_notes = {}, notes
        return {"skill_shortlist": {}, "skill_notes": notes}
    from agent.core.skill_index import open_index
    from agent.graph import router
    audit = rt.design / "build" / "audit.jsonl"
    seen = {(x["stage"], x["skill"], x.get("heading")) for x in notes}
    for prev in MACHINE:                                    # context hygiene: citations of what earlier stages loaded
        if prev.name != st.name:
            for x in router.stage_notes(audit, prev.name):
                if (x["stage"], x["skill"], x.get("heading")) not in seen:
                    seen.add((x["stage"], x["skill"], x.get("heading")))
                    notes.append(x)
    spec = (rt.design / "spec.md").read_text(errors="replace") if (rt.design / "spec.md").is_file() else ""
    vocab = router.section_vocab(rt.session.bank.root)
    extra: list[str] = []
    if rt.resolver.entry("route").model:
        try:
            extra, reply = router.classify(rt.resolver.chat("route"), spec, n, st.name, vocab)
            rt.meter.add(reply)
            rt.llm_log.append({"role": "router", "stage": n, "cost": reply.cost,
                               "tokens": reply.prompt_tokens + reply.completion_tokens, "sections": extra})
        except BudgetExceeded:
            raise
        except Exception as e:                              # a failed classifier call adds nothing; the rules still apply
            rt.llm_log.append({"role": "router", "stage": n, "error": f"{type(e).__name__}: {e}"[:200]})
    idx = open_index(rt.session.bank, rt.session.board, rt.session.family, part=rt.session.part)
    sl = router.shortlist(idx, spec, n, st.name, vocab, k=rt.cfg.router_k, extra_sections=extra)
    rt.skill_shortlist, rt.skill_notes = sl, notes
    with (rt.run_dir / "skill_routing.jsonl").open("a") as f:
        f.write(json.dumps({"stage": n, "visit": (state.get("visits") or {}).get(str(n), 0) + 1, **sl,
                            "notes": len(notes)}) + "\n")
    return {"skill_shortlist": sl, "skill_notes": notes}


def build_graph(checkpointer, routing: bool = False, pages: bool = False):
    """``routing`` (brief 36): a ``route_skills`` node before every ``work``; ``pages`` (brief 461): a ``pages`` node after every ``review``. With both off the
    graph is exactly the eval-1 one."""
    from langgraph.graph import END, START, StateGraph
    g = StateGraph(State)
    g.add_node("work", node_work)
    g.add_node("gate", node_gate)
    g.add_node("review", links.checked_review(node_review))      # brief 395: only with this visit's gate verdict
    g.add_node("advance", node_advance)
    g.add_node("document", node_document)
    first = "work"
    if routing:
        g.add_node("route_skills", node_route_skills)
        g.add_edge("route_skills", "work")
        first = "route_skills"
    g.add_edge(START, first)
    g.add_edge("work", "gate")
    g.add_edge("gate", "review")
    if pages:
        g.add_node("pages", customer_pages.node)
        g.add_edge("review", "pages")
    g.add_edge("pages" if pages else "review", "advance")
    g.add_conditional_edges("advance", route, {"work": first, "end": "document"})
    g.add_edge("document", END)
    return g.compile(checkpointer=checkpointer)


# --- set-up -------------------------------------------------------------------------------------------------------

def install_data_files(design: Path, data_dir: Path) -> list[str]:
    """07a2-prep: the task's ``data/`` files (weights, images, databases) reach the run: copied to ``<design>/data`` (read-only
    for the agent: ``data`` is in the path jail's write-deny list), listed at the end of the design's spec.md, and found by
    the simulators and the Vivado build (``flow.cocotb_run.link_data_files``, ``flow/prepare.py``) under both ``data/<name>``
    and ``<name>``. Returns the relative names."""
    import shutil
    dst = design / "data"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(data_dir, dst)
    names = [str(p.relative_to(dst)) for p in sorted(dst.rglob("*")) if p.is_file()]
    if names:
        with (design / "spec.md").open("a") as f:
            f.write(_p("graph/run/install_data_files_1")
                    + "".join(f"- data/{n} ({(dst / n).stat().st_size} bytes)\n" for n in names)
                    + _p("graph/run/install_data_files_2"))
    return names


def follow_spec_language(rt) -> bool:
    """Brief 55: a run started without ``--hdl vhdl`` whose signed spec.yaml says ``language: vhdl`` switches to VHDL from the
    next stage on: the VHDL conventions in the prompts, the design's language marker, and the sandbox image with GHDL.
    Returns True when it switched. ``--hdl vhdl`` itself never switches back."""
    from flow import vhdl as vh
    if rt.cfg.hdl == "vhdl":
        return False
    spec = rt.design / "spec.yaml"
    try:
        lang = (yaml.safe_load(spec.read_text()) or {}).get("language") if spec.is_file() else None
    except yaml.YAMLError:
        return False
    if not (isinstance(lang, str) and lang.strip().lower() in ("vhdl", "vhdl-2008", "vhdl2008")):
        return False
    rt.cfg.hdl = "vhdl"
    (rt.design / vh.HDL_MARKER).write_text("vhdl\n")
    from agent.core.runner import SIM_IMAGE_VHDL, ContainerRunner, container_available
    runner = getattr(rt.session, "runner", None)
    if isinstance(runner, ContainerRunner) and container_available(image=SIM_IMAGE_VHDL):
        runner.image = SIM_IMAGE_VHDL
    return True


def new_runtime(cfg: Config, client: Callable | None = None, run_id: str | None = None, runner=None,
                oracle_llm: Callable | None = None, replay: str | Path | None = None, record: str | Path | None = None,
                tape_spec: dict | None = None) -> Runtime:
    from agent.access import require_or_exit      # brief 94: every run is created here
    require_or_exit("new_runtime")
    from agent.core import permissions as _perm_cap       # brief 222: a cost cap above the hard cap is refused in every mode, before anything is created
    bad_cap = _perm_cap.check_hard_cap(cfg.run_limits.get("usd"))
    if bad_cap:
        raise _perm_cap.NeverRefused("hard_cap", bad_cap)
    if cfg.soc == "on":                                           # brief 337B3: the processor's UART is the board's serial pins, which the test shell takes
        cfg.no_shell = True
    if cfg.block_shell:                                           # brief 235: a block inside a supplied shell is built, linted and simulated without the UART test shell
        cfg.no_shell = True
    if not cfg.no_shell and transport_of(cfg) == "jtag_bus":     # brief 209a: a board with no UART has no test shell to build in
        cfg.no_shell = True
    if reuse_route.on(cfg):                                      # brief 386: refused before anything is created; a scored run keeps the library withheld
        why = reuse_route.refusals(cfg, not ip_lookup_allowed(cfg), board_vendor(cfg.board))
        if why:
            raise ArmBlocked("; ".join(why))
    from flow import design_guard                                # brief 374: before stage 0, and before anything is created
    graded = design_guard.graded_reachable(ROOT, design_guard.graded_candidates(cfg.spec_md, cfg.hidden_spec, cfg.graded_paths))
    if graded and os.environ.get(design_guard.GRADED_OPT_OUT) != "1":
        raise ArmBlocked(f"the run does not start: graded folders of its task are inside the tree it runs from ({', '.join(graded)}). Run "
                         f"from a checkout without them (a sparse worktree), with the customer's file in a folder outside the tree, or set "
                         f"{design_guard.GRADED_OPT_OUT}=1 to accept it (the run records it)")
    run_id = run_id or time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    run_dir = RUNS / run_id
    design = run_dir / cfg.name
    first = not design.exists()
    design.mkdir(parents=True, exist_ok=True)
    if first:
        (design / "spec.md").write_text(Path(cfg.spec_md).read_text())
        if "req" in cfg.services:                            # brief 332: the customer's statements, numbered, before the Clarifier writes the spec (answers join them at the end of the interview)
            from flow import customer_ledger as _cl
            _cl.write_ledger(design, (design / "spec.md").read_text(errors="replace"), None)
        (design / "__init__.py").write_text("")
        if cfg.no_shell:
            (design / srcorder.NO_SHELL_MARKER).write_text("")
        if cfg.soc == "on":                                  # brief 337B3: flow/softcpu/agent.outside_reads applies to this design
            (design / ".soc_run").write_text("")
        if cfg.block_shell:
            (design / srcorder.BLOCK_SHELL_MARKER).write_text(cfg.block_shell + "\n")
        if cfg.hdl == "vhdl":                                # brief 55: flow.vhdl.design_language reads it
            from flow.vhdl import HDL_MARKER
            (design / HDL_MARKER).write_text("vhdl\n")
        if cfg.data_dir:
            install_data_files(design, Path(cfg.data_dir))
        from agent.graph import services as _svc
        if not _svc.is_default(tuple(cfg.services), _svc.Given(cfg.given_spec, cfg.given_rtl, cfg.given_tests)):    # brief 261: the given artefacts, locked from the first moment
            _svc.install(design, tuple(cfg.services), _svc.Given(cfg.given_spec, cfg.given_rtl, cfg.given_tests, cfg.hdl))
            if "verif" not in cfg.services:
                _svc.write_verification_label(design)
        from agent.graph.role_models import describe
        with (design / "BUILD_NOTE.md").open("a") as f:      # 05f: who ran which role, from the first snapshot on
            f.write(f"\n## models by role (profile {cfg.profile})\n\n{describe(cfg.role_models())}. "
                    f"Interview oracle: {cfg.model_table().entry('oracle').model} (the oracle purpose). The stage machine is plain code.\n")
    from flow.verif_gates import seed_macros
    seed_macros(design)                      # 05i: the checker macro file the V1 gate reads, in every run (also on resume)
    isolation = None
    if runner is None:
        from agent.core.runner import SandboxMissing, sandbox_runner
        try:                                                 # brief 374: every run; the host only when the person starting it chose it
            runner, isolation = sandbox_runner(design, ROOT, cfg.hdl, host_reason=cfg.soc != "on")
        except SandboxMissing as e:
            raise ArmBlocked(str(e)) from None
    bank = None
    from agent.core.bank import SkillStop
    try:
        from agent.core.bank import LocalBank
        bank = LocalBank()
    except SkillStop:                                      # brief 393: a bank that is not the pinned one stops the run here
        raise
    except Exception:                                      # CI: no private knowledge bank
        bank = None
    sess = Session(design=design, board=cfg.board, runner=runner, bank=bank, skill_routing=cfg.skill_routing,
                   harness_arms=cfg.arms, policy_run_dir=run_dir, permissions_run_dir=run_dir, agent_run=True)
    from agent.models.resolver import Resolver
    table = cfg.model_table()
    tape, det = None, None
    if tape_spec:                                           # brief 107: --deterministic, --record-tape, --replay-tape
        from agent.models import determinism
        from agent.models.tape import DeterminismError, Tape
        rel = str(run_dir.relative_to(ROOT)) if run_dir.is_relative_to(ROOT) else None
        subs = [(str(run_dir), "<<run_dir>>"), (rel or "", "<<run_rel>>"), (run_id, "<<run_id>>"), (str(ROOT), "<<repo>>"), (str(Path.home()), "<<home>>")]
        tape = Tape.open(tape_spec["dir"], tape_spec["mode"], subs, table_hash=table.hash, level1_seed=cfg.level1_seed)
        if tape.mode == "replay" and tape.header.get("table_hash") != table.hash:
            raise DeterminismError(f"replay: the model table differs from the recorded run (table hash {tape.header.get('table_hash')} then, "
                                   f"{table.hash} now); use the same models.yaml files and --model-config")
        det = determinism.describe(tape.mode, tape_spec["level"], tape, table, seed=cfg.level1_seed, note=tape_spec["note"]) \
            if tape_spec["level"] else {"requested": False, "level": 0, "mode": tape.mode, "tape": str(tape.root), "note": tape_spec["note"],
                                        "pinned": determinism.versions(table)}
    from agent.core import console as _console           # brief 182: every tool run leaves console/<step>.log for the navigator's live console
    _console.install(sess.runner, run_dir, lambda: sess.stage)
    resolver = Resolver(table, run_dir=run_dir, injected=client, replay=replay, record=record, tape=tape,
                        level1=bool(tape_spec and tape_spec["level"] == 1))
    scale = float(table.budget_scale)                         # brief 209b: budget_scale of the model config / --budget-scale
    if scale != 1.0 and cfg.run_limits.get("usd") == RUN_LIMITS["usd"]:      # the default run cap follows the scale; an explicit --max-usd does not
        cfg.run_limits["usd"] = round(RUN_LIMITS["usd"] * scale, 6)
        bad_scaled = _perm_cap.check_hard_cap(cfg.run_limits["usd"])          # brief 222: the scaled default cap is held to the hard cap too
        if bad_scaled:
            raise _perm_cap.NeverRefused("hard_cap", bad_scaled)
    from agent.core import permissions as _perm          # brief 222: the run's permission policy; a resume keeps the run's own (its grants and refusals included)
    policy = _perm.Policy.load(run_dir) or _perm.Policy.from_spec(cfg.permissions, run_dir)
    rt = Runtime(cfg, run_id, run_dir, design, sess, client, Meter(cfg.run_limits, usd_scale=scale, final_reserve=FINAL_STAGE_TURN_RESERVE, final_stage=FINAL_STAGE), Snapshots(run_dir, design),
                 oracle_llm=oracle_llm, resolver=resolver, policy=policy)
    policy.save()
    rt.compiler = skill_compiler.start(rt)          # brief 393: pinned commit, registry and skill digests, before any model call
    _RT[run_id] = rt
    _pin_run(rt)
    prior = None
    try:                                                    # brief 107: a resume keeps the earlier determinism block in a history
        pj = json.loads((run_dir / "config.json").read_text())
        prior = [*(pj.get("determinism_history") or []), *([pj["determinism"]] if pj.get("determinism") else [])] or None
    except (OSError, ValueError):
        pass
    (run_dir / "config.json").write_text(json.dumps({**{k: str(v) for k, v in cfg.__dict__.items() if (not k.startswith("customer_pages") or customer_pages.on(cfg)) and (k != "claims" or v != "off")},
                                                     **({"determinism_history": prior} if prior else {}),
                                                     "run_limits": cfg.run_limits, "profile": cfg.profile,
                                                     "roles": cfg.roles or {}, "role_models": cfg.role_models(),
                                                     "oracle_model": oracle_model_name(cfg),
                                                     "models_file": str(cfg.models_file) if cfg.models_file else None,
                                                     "model_config": cfg.model_config or {}, "explicit": list(cfg.explicit),
                                                     "allow_fable": cfg.allow_fable, "models": table.record(), "permissions": policy.spec(),
                                                     **({"determinism": det} if det else {}),
                                                     "isolation": isolation or type(runner).__name__,
                                                     **({"graded_in_tree": graded} if graded else {})}, indent=1))
    return rt


def determinism_level_at_end(resolver) -> int:
    """The level the run truly had, from what happened (brief 107): 2 only when every call was served from the tape, nothing was live and
    no sub-agent turn escaped it; 1 when the live calls ran at temperature 0 and nothing escaped; 0 otherwise (sampled, even if recorded)."""
    t = resolver.tape
    if t is None:
        return 0
    if t.mode == "replay":
        return 2 if t.live == 0 and t.misses == 0 and t.unused() == 0 else 0      # a partial replay (unused recordings) is not the whole run
    return 1 if resolver.level1 and t.unreplayable == 0 and t.record_failures == 0 else 0


def checkpointer_for(run_dir: Path):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver
    return SqliteSaver(sqlite3.connect(str(run_dir / "checkpoints.sqlite"), check_same_thread=False))


def _cc_calls(rt: Runtime) -> list[dict]:
    f = rt.run_dir / "claude_code_calls.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def knowledge_use(rt: Runtime) -> dict:
    """Which knowledge tools each role called in each stage, from the audit log (05f): call counts per tool, and for
    ``load_skill`` the section names and the skill files returned (so the device layers' use by the Designer shows)."""
    f = rt.design / "build" / "audit.jsonl"
    out: dict[str, dict] = {}
    for line in (f.read_text().splitlines() if f.exists() else []):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("tool") not in KNOWLEDGE_TOOLS or r.get("refused"):
            continue
        d = out.setdefault(f"{r.get('role') or '?'}/{r.get('stage')}", {})
        t = d.setdefault(r["tool"], {"calls": 0})
        t["calls"] += 1
        if r["tool"] == "load_skill":
            t.setdefault("sections", [])
            t.setdefault("skills", [])
            t.setdefault("empty_calls", 0)
            t["sections"] = sorted({*t["sections"], *(r.get("arguments") or {}).get("sections", [])})
            t["skills"] = sorted({*t["skills"], *(r.get("skills") or [])})
            t["empty_calls"] += not r.get("skills")                  # 05g: a call that returned no skill file
            if r.get("sections_empty"):
                t["sections_empty"] = sorted({*t.get("sections_empty", []), *r["sections_empty"]})
            if r.get("procedures_fallback"):
                t["procedures_fallback"] = sorted({*t.get("procedures_fallback", []), *r["procedures_fallback"]})
        elif r["tool"] == "search_docs":
            t.setdefault("hits", [])
            t["hits"] = sorted({*t["hits"], *(r.get("hits") or [])})[:40]
    return out


def knowledge_bank_status(rt: Runtime) -> dict:
    """Whether the frozen bank was reachable in this run's environment (05g): its path, how the path was chosen
    (``FDA_KNOWLEDGE`` or the sibling checkout), and the checkout's HEAD. The Claude Code arm's tool server resolves the
    same path, so one answer covers both harnesses."""
    from agent.core.bank import DEFAULT_BANK
    root = Path(DEFAULT_BANK)
    head = None
    try:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    return {"root": root.name, "chosen_by": "FDA_KNOWLEDGE" if os.environ.get("FDA_KNOWLEDGE") else "sibling checkout",
            "present": root.is_dir(), "loaded": getattr(getattr(rt, "session", None), "bank", None) is not None, "head": head}


def role_usage(rt: Runtime) -> list[dict]:
    f = rt.run_dir / "role_usage.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def usage_by(rows: list[dict], key: str) -> dict:
    """Sum role_usage rows by ``key`` (role or stage): calls, turns, tokens, wall_s, reported USD, plan estimate and tools."""
    out: dict[str, dict] = {}
    for u in rows:
        d = out.setdefault(str(u[key]), {"calls": 0, "turns": 0, "tokens": 0, "wall_s": 0.0, "cost_usd": 0.0,
                                         "plan_cost_estimate_usd": 0.0})
        d["calls"] += 1
        for name, n in (u.get("model_tool_calls") or {}).items():       # brief 374: the tools by name
            d.setdefault("tools", {})[name] = d.get("tools", {}).get(name, 0) + n
        d["turns"] += u["turns"]
        d["tokens"] += u["tokens"]
        d["wall_s"] = round(d["wall_s"] + u["wall_s"], 1)
        d["cost_usd"] = round(d["cost_usd"] + (u.get("cost_usd") or 0), 6)
        d["plan_cost_estimate_usd"] = round(d["plan_cost_estimate_usd"] + (u.get("plan_cost_estimate_usd") or 0), 4)
    return out


def usage_trace(rows: list[dict]) -> list[dict]:
    """The per-stage, per-role turn trace of a run (05g): one line per sub-agent call, in the order they ran."""
    keep = ("stage", "visit", "role", "repair", "turns_allowed", "turns", "ended", "wall_s", "tools", "model_tool_calls", "refused",
            "files_written", "files_changed")
    return [{k: u.get(k) for k in keep} for u in rows]


def oracle_model_name(cfg: Config) -> str:
    return cfg.model_table().entry("oracle").model


ROUTING_EVENTS = "routing_events.jsonl"


def log_routing_event(rt: Runtime, event: str, **kw: Any) -> None:
    """Brief 82P6: one line per routing decision of the new repair paths (P1 hint sent, consequence checks covered, clarify-exit constants
    check, owner routing of a persisting CONST-ID-01), so a run record says whether each change fired. Facts only; never raises."""
    try:
        with (rt.run_dir / ROUTING_EVENTS).open("a") as f:
            f.write(json.dumps({"event": event, "stage": getattr(rt.session, "stage", None), "visit": rt.visit,
                                **({"attempt": rt.attempt} if getattr(rt, "attempt", 0) else {}), **kw}) + "\n")
    except OSError:
        pass


def routing_events(rt: Runtime) -> list[dict]:
    f = rt.run_dir / ROUTING_EVENTS
    try:
        return [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def cost_routing_summary(rt: Runtime, usage: list[dict]) -> dict:
    """Brief 214: what routing and k-way attempts did in this run: calls and plan-estimated cost per tier and model, escalations, and every k-way candidate."""
    per: dict[str, dict] = {}
    for r in usage:
        t = (r.get("routing") or {}).get("tier", "standard")
        d = per.setdefault(t, {"calls": 0, "plan_cost_estimate_usd": 0.0, "cost_usd": 0.0, "models": []})
        d["calls"] += 1
        d["plan_cost_estimate_usd"] = round(d["plan_cost_estimate_usd"] + (r.get("plan_cost_estimate_usd") or 0), 4)
        d["cost_usd"] = round(d["cost_usd"] + (r.get("cost_usd") or 0), 6)
        if r.get("model") not in d["models"]:
            d["models"].append(r.get("model"))
    kw = []
    try:
        kw = [json.loads(x) for x in (rt.run_dir / "kway.jsonl").read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        pass
    return {"routing": rt.cfg.routing, "kway": rt.cfg.kway, "per_tier": per,
            "escalated_calls": sum(1 for r in usage if (r.get("routing") or {}).get("escalated")),
            "kway_candidates": kw}


def constants_summary(rt: Runtime) -> dict:
    """The run record's view of the derived-constants gate: its last table (build/derived_constants.json), or not run."""
    f = rt.design / "build" / "derived_constants.json"
    try:
        t = json.loads(f.read_text())
    except (OSError, ValueError):
        return {"ran": False}
    fs = t.get("findings") or []
    return {"ran": True, "blocking": [x["code"] for x in fs if x.get("blocking")], "advice": [x["code"] for x in fs if not x.get("blocking")]}


def portable_summary(rt: Runtime) -> dict:
    """Brief 268: for a portable run, the run summary says which evidence applies to a user whose system is not an FPGA. ``{}`` for an FPGA run (a default run record is unchanged)."""
    from flow import portable_setting as PS
    st = PS.resolve(getattr(rt, 'design', None), root=getattr(getattr(rt, 'session', None), 'root', ROOT))
    if st["target"] != "portable":
        return {}
    g = {}
    try:
        g = json.loads((rt.design / "build" / "portable_gate.json").read_text())
    except (OSError, ValueError):
        pass
    open_ = [f for f in g.get("findings") or [] if f.get("blocking") and "waived" not in f]
    return {"portable": {"target": "portable", "reset_style": st["reset_style"], "settings_source": {"target": st["target_source"], "reset_style": st["reset_style_source"]},
                         "portable_findings_open": len(open_), "checks_not_run": g.get("not_run") or {},
                         "applies_to_a_non_fpga_user": ["the portable check (flow/checks/portable.py: a text scan and a Yosys elaboration)",
                                                        "Yosys generic synthesis with no FPGA mapping (cell counts and a gate-equivalent estimate, illustrative)",
                                                        "the simulation and formal results (the design's own RTL, no vendor model)"],
                         "fpga_only_cross_check": ["Vivado utilisation and timing on the named part (what the block costs on an FPGA, not on the user's system)"],
                         "not_evidence": ["ASIC sign-off: no scan or DFT, no power intent, no library-cell clock-crossing sign-off, no physical design, no foundry PDK"]}}


def _built_check_summary(rt: Runtime) -> dict:
    """Brief 316: ``waivers`` (the lint/waivers.yaml in force, written by a person: copied to ``waivers_in_force.yaml`` with its hash; None when the design has none),
    ``waiver_proposals`` (what the agent proposed, copied likewise; no gate read it) and ``reverify_built`` (each re-check of changed verified sources)."""
    from agent.graph import built_check as bc
    try:
        w = bc.waiver_record(rt.design, rt.run_dir)
    except OSError as e:
        w = {"waivers": None, "proposals": None, "error": str(e)[:200]}
    rec = bc.load_record(rt.design) or {}
    return {"waivers": w["waivers"], "approved_waivers": w.get("approved_waivers"), "waiver_baseline": w.get("waiver_baseline"),
            "waiver_proposals": w["proposals"], "reverify_built": bc.recheck_summary(rt.run_dir),
            "verified_sources_sha256": rec.get("sha256")}


def vendor_summary(state: dict) -> dict:
    """Brief 352: for a run on a board Quartus builds: the vendor, the debug build as not available, and every check the run was not judged on, by name. Nothing for a Vivado run."""
    from agent.graph.stages import not_judged_lines
    ev = state.get("evidence") or {}
    g = ev.get("gates_base") or {}
    if g.get("vendor") != "quartus":
        return {}
    return {"vendor": "quartus", "debug_build": "not available", "not_judged": not_judged_lines(ev), "sof": g.get("bitstream"),
            "pass_covers": "fewer checks than a Vivado pass: see not_judged"}


def _regrade_record(rt: Runtime, state: dict) -> dict | None:
    """Brief 395 (grader to record): with arm R3 on, a passed stage 2 was regraded; a record without that grade says so."""
    got = (state.get("evidence") or {}).get("regrade")
    if got or not links.enabled() or "R3" not in rt.cfg.arms:
        return got or None
    passed2 = any(h.get("n") == 2 and h.get("passed") and h.get("gated", True) for h in state.get("history") or [])
    return {"status": "not_recorded", "why": "stage 2 passed with arm R3 on, but no grade of it reached this record"} if passed2 else None


def summary(rt: Runtime, state: dict) -> dict:
    hist = hist_mod.view(state)
    roles = rt.cfg.role_models()
    harnesses = sorted({r["harness"] for r in roles.values()})
    models = sorted({r["model"] for r in roles.values()})
    cc = "claude_code" in harnesses
    calls = _cc_calls(rt) if cc else []
    mixed = len(harnesses) > 1
    extra = {"harness": "mixed" if mixed else harnesses[0]}
    if cc:
        extra.update(claude_code_version=(calls[0]["claude_code_version"] if calls else None),
                     plan_cost_estimate_usd=round(sum(c.get("plan_cost_estimate_usd") or 0 for c in calls), 4),
                     oracle_model=oracle_model_name(rt.cfg))
    usage = role_usage(rt)
    out = {"run_id": rt.run_id, "design": rt.cfg.name, "model": models[0] if len(models) == 1 else "per-role", **extra,
            "harness_arm": ",".join(rt.cfg.arms) or "A0",      # the arm this run used (H1 is the CLI default since 2026-11-12)
            "profile": rt.cfg.profile, "role_models": roles, "model_table_hash": rt.resolver.table.hash, "oracle_model": oracle_model_name(rt.cfg), "oracle": rt.cfg.oracle,
            **({"model_tape": {**rt.resolver.tape.state(), "level_at_end": determinism_level_at_end(rt.resolver)}} if getattr(rt.resolver, "tape", None) is not None else {}),
            "stage_overrides": __import__("agent.graph.role_models", fromlist=["x"]).stage_overrides(rt.cfg),
            "knowledge_use": knowledge_use(rt), "knowledge_bank": knowledge_bank_status(rt),
            "skill_compiler": skill_compiler.summary(rt),
            "turn_trace": usage_trace(usage),
            "per_role": usage_by(usage, "role"), "per_stage": usage_by(usage, "stage"),
            "interview": rt.cfg.interview, "requirements": _requirements_summary(rt), "services": services_summary(rt), "documents": _documents_summary(rt),
            **({"sim_only": True} if rt.cfg.sim_only else {}),                     # brief 455: no elaboration, synthesis or timing was run
            **({"hier": hier.summary(rt.design)} if hier.on(rt.cfg) else {}),      # brief 382
            **({"judge": judge.summary(rt)} if judge.on(rt.cfg) else {}),          # brief 390
            **({"customer_pages": customer_pages.summary(rt)} if customer_pages.on(rt.cfg) else {}),      # brief 461
            **({"outcome_note": n} if (n := judge.outcome_note(rt)) else {}),
            **independent.summary(rt),                                              # brief 396
            **({"waiting_for_answers": True} if str(state.get("stop") or "").startswith("requirements") else {}),       # brief 396: never a plain pass
            **({"checks_off": list(rt.cfg.checks_off)} if rt.cfg.checks_off else {}),
            **({"customer": list(rt.cfg.customer)} if rt.cfg.customer else {}),     # brief 407
            **({"customer_check": "asks twice"} if rt.cfg.interview == "oracle" and not customer.on(rt.cfg, "as_before") else {}),     # brief 472: not comparable with a run without it
            **({"quote_refused": lost} if (lost := (state.get("interview") or {}).get("quote_refused")) else {}),     # brief 472
            **({"answers_note": "on"} if rt.cfg.answers_note == "on" else {}),      # brief 444
            **({"ask_form": "choices"} if ask_form.on(rt.cfg) else {}),      # brief 487
            **({"reuse": reuse_route.summary(rt.design)} if reuse_route.on(rt.cfg) else {}),      # brief 386
            **({"library_trial": True} if rt.cfg.library_trial else {}),            # brief 465: the library was offered beside a stand-in customer: never a benchmark figure
            "user_requests": __import__("agent.graph.requests", fromlist=["x"]).counts(rt.run_dir),     # brief 182: mid-run requests and questions
            "review": rt.cfg.review, "stages_visited": [h["n"] for h in hist],
            "loops": sum(1 for a, b in zip(hist, hist[1:]) if b["n"] <= a["n"] and not a.get("rewind")),
            "rewinds": [h["rewind"] for h in hist if h.get("rewind")],
            "tokens": rt.meter.run["tokens"], "cost_usd": rt.meter.run["usd"], "unreported_cost_calls": rt.meter.unreported,
            "token_split": token_split(rt),
            "context_management": context_management(rt.cfg, sorted({u.get("harness") for u in usage if u.get("harness")})), "budget_scale": getattr(rt.meter, "usd_scale", 1.0), "truncated_calls": getattr(rt.meter, "truncated", 0),       # brief 209b: input / output / cache write / cache read tokens
            "turns": rt.meter.run["turns"], "wall_s": rt.meter.run["seconds"],
            "questions": (state.get("interview") or {}), "stop": state.get("stop"), "stop_detail": state.get("stop_detail"),
            "open_assumptions": requirement_record.assumption_count((state.get("interview") or {}).get("questions")),     # brief 407: counted, stops nothing
            "unconfirmed": requirement_record.unconfirmed((state.get("interview") or {}).get("questions"), requirement_record.spec_rows(rt.design),
                                                          resumed=bool(state.get("resumed_from"))),      # brief 532: every choice nobody confirmed
            "vivado_busy": __import__("agent.core.vivado_busy", fromlist=["x"]).summarise(rt.run_dir),      # brief 314: refusals for the Vivado limit, apart from agent failures
            "harness_fault": state["stop_detail"] if (state.get("stop_detail") or {}).get("kind") == "harness_fault" else None,      # brief 280: a fault of the harness, not a design failure
            "last_rtl_message": (getattr(rt, "last_role_message", None) or {}).get("rtl"),
            # brief 68 D: what the DOC step and doccheck need to re-derive; brief 481: on every route that writes a summary (with --docs off the field was missing)
            **({"resumed_from": state["resumed_from"], "gates_carried": list(state.get("carried") or [])} if state.get("resumed_from") else {}),
            "routing_events": (events := routing_events(rt)), "told": told.summary(events),      # brief 411: failing lines no role was given
            **_built_check_summary(rt),                      # brief 316: the waivers in force (file and hash), the agent's proposals, the re-checks of changed RTL
            **({"cost_routing": cost_routing_summary(rt, usage)} if (rt.cfg.routing == "on" or rt.cfg.kway > 1) else {}),     # brief 214
            **({"repair_feedback": {"arms": [a for a in rt.cfg.arms if a in ("R1", "R2", "R3", "R4")], "ledger": state.get("ledger") or [],
                                    "regrade": _regrade_record(rt, state)}}
               if any(a in rt.cfg.arms for a in ("R1", "R2", "R3", "R4")) else {}),
            "clean_stop": state.get("stop") == "done" or str(state.get("stop") or "").startswith("findings:"),
            "verification_profile": {**_profile_record(rt.cfg), "policy_breaches": __import__("agent.graph.profiles", fromlist=["x"]).check_pin(
                rt.run_dir, rt.cfg.verif_profile, rt.cfg.verif_sets, rt.design)},
            "constants": constants_summary(rt),
            **portable_summary(rt),
            "gates_last": gates_last(state),      # 68F: not an entry that ran no gate; brief 317: a later passing gate of the same kind supersedes an earlier false
            "gates_superseded": gates_superseded(state),   # brief 317: which stages that rewrote, and on which gates
            "approvals": [{"n": h["n"], **h["approval"]} for h in hist],
            "permissions": __import__("agent.core.permissions", fromlist=["x"]).summarise(rt.run_dir, _policy(rt)),      # brief 222: the mode and every gated decision
            **({"plan_estimate": json.loads((rt.run_dir / "plan_estimate.json").read_text())} if (rt.run_dir / "plan_estimate.json").is_file() else {}),
            "bringup": ((state.get("evidence") or {}).get("bringup") or {}).get("pass"),
            **vendor_summary(state),
            **({"spec_test": __import__("agent.graph.spectest", fromlist=["x"]).record(rt.design)} if rt.cfg.spec_tests else {})}
    return failure_kind.attach(out, hist, rt.design)           # brief 394: the kind of failure, set by code (docs/failure_kind.md)


__getattr__ = _prompts.module_getattr(__name__, {'HW_FORMAT': 'graph/run/hw_format', 'FRESH_TESTS': 'graph/run/fresh_tests', 'CONVENTIONS': 'graph/run/conventions', 'NO_SHELL_BULLET': 'graph/run/no_shell_bullet'})
