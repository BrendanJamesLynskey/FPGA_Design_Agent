"""Sub-agent separation, enforced in code (brief 05b).

Each sub-agent works through a :class:`RoleJail`, a path jail that narrows what the design-directory jail allows:

- ``model`` (the **Modeller**, blind golden model): reads only ``spec.yaml``; writes only ``model.py``. No RTL, no tests.
- ``tests`` (the **Verifier**): reads ``spec.yaml`` and ``model.py``; writes ``tests/`` and ``verif/``. No RTL.
- ``rtl`` (the **Designer**, every later stage and every repair): reads the design (and ``@shell/``); never the
  hidden full spec or the oracle's material, which live outside the design directory and are never mounted.
- ``clarify`` (the **Clarifier**): reads ``spec.md``; writes ``spec.yaml``.

The role's prompt is built from files read through the same jail (:func:`role_inputs`), so a test can prove
exactly what each sub-agent was given.
"""

from __future__ import annotations

import fnmatch
import json
from dataclasses import replace
from pathlib import Path

import yaml

from agent.core.security import PathJail, SecurityError
from agent.core.session import Session
from agent.graph.built_check import PROPOSALS_FILE
from flow import contracts
from flow.architecture import CHANGE_REQUEST

#: brief 254: the gap report of brief 229. Every role the note reaches (the Modeller, the Verifier and the Designer, stages 1 to 9) may write it; before this the
#: write tool refused it ("the rtl sub-agent may not write GAP_REPORT.yaml", brief 253's plant_r7 log), so no role could ever raise a gap. The Clarifier (stage 0)
#: is not told about it and still may not.
GAP_REPORT = "GAP_REPORT.yaml"

#: brief 267: the three generated documents (agent/graph/gendocs.py). Code writes them, so no role's write list names them. The requirements document is readable by
#: the roles that work from the requirements, the verification plan by the Verifier (and the Designer, who reads everything), and the design specification is
#: designer-side: the Modeller and the Verifier are denied it by name (below), so a later change to a read list cannot open it to them.
REQUIREMENTS_DOC = "docs/REQUIREMENTS.md"
VERIFICATION_PLAN_DOC = "docs/VERIFICATION_PLAN.md"
DESIGN_SPEC_DOC = "docs/DESIGN_SPEC.md"
APPROVALS_FILE = "docs/approvals.json"
#: role -> the generated documents it may read on top of its ROLES read list (kept out of ROLES so the prompt's role rules, and the request golden hashed from them, do not change)
DOC_READ_ALLOW = {"clarify": (REQUIREMENTS_DOC,), "model": (REQUIREMENTS_DOC,), "tests": (REQUIREMENTS_DOC, VERIFICATION_PLAN_DOC)}
#: role -> the generated documents it may never read
DOC_READ_DENY = {"clarify": (DESIGN_SPEC_DOC, VERIFICATION_PLAN_DOC), "model": (DESIGN_SPEC_DOC, VERIFICATION_PLAN_DOC), "tests": (DESIGN_SPEC_DOC,)}

#: brief 275: the files a change request names (``resume --attach FILE``, or a design file the request's text names), copied here by ``pickup.prepare``. Every
#: role may read them, none may write them, and nothing outside the design directory becomes readable: the copy is a regular file inside the design, so
#: the jail's resolved-path check still applies. Before this the Clarifier, the Modeller and the Verifier were refused a diff under ``docs/notes/`` (brief 272,
#: run 2) because their read lists name only their own inputs.
CHANGE_INPUTS_DIR = "docs/change_inputs"

#: brief 332: the customer ledger (``flow/customer_ledger.py``), the numbered statements of the request and the customer's answers. The Clarifier reads it to
#: fill ``from: [CUST-nn]`` on each requirement; no role writes it (the harness does).
CUSTOMER_LEDGER = "build/trace/customer_ledger.json"

ROLES: dict[str, dict[str, tuple[str, ...]]] = {
    "clarify": {"read": ("spec.md", "spec.yaml", "data/*", CUSTOMER_LEDGER), "write": ("spec.yaml",)},
    "model": {"read": ("spec.yaml", "model.py", "data/*", GAP_REPORT), "write": ("model.py", GAP_REPORT)},      # its own output, to edit on a repair
    "tests": {"read": ("spec.yaml", "model.py", "data/*", "tests/*", "verif/*", "probes.yaml", "BRINGUP.md", "hw_checks.py", GAP_REPORT),
              "write": ("tests/*", "verif/*", "hw_checks.py", GAP_REPORT)},       # hw_checks.py: stage 9 bring-up checks, against the model
    "rtl": {"read": ("*",), "write": ("rtl/*", "build.yaml", "design.xdc", "probes.yaml", "BRINGUP.md",
                                      "ARCHITECTURE.md", "architecture.yaml", "hw_checks.py", "lint/*", "BUILD_NOTE.md", GAP_REPORT,
                                      PROPOSALS_FILE)},       # brief 316: lint/* stays for stubs; a waiver file in it is refused (resolve), proposals go to PROPOSALS_FILE
}
#: tool names each role may call at all (on top of the stage's own list)
ROLE_TOOLS = {"clarify": {"read_file", "write_file", "list_files", "search_docs", "load_skill"},
              "model": {"read_file", "write_file"},
              "tests": {"read_file", "write_file", "list_files", "search_docs", "load_skill", "formal"},
              "rtl": None}                                      # None: whatever the stage allows


#: brief 337B2: the firmware writer of a design with a supplied soft processor (build.yaml ``soc:``). Kept out of ROLES and ROLE_TOOLS (their hashes are in
#: the request golden, and no other design has this role). It reads the requirements, the architecture and the generated interface sheet; it writes its program.
EXTRA_ROLES: dict[str, dict[str, tuple[str, ...]]] = {
    "firmware": {"read": ("spec.yaml", "ARCHITECTURE.md", "build.yaml", "build/soc/interface.md", "build/soc/fda_soc.h", "fw/*", GAP_REPORT),
                 "write": ("fw/*", GAP_REPORT)},
}
EXTRA_ROLE_TOOLS = {"firmware": {"read_file", "write_file", "list_files"}}
#: brief 382 (``--hier on``): the author of one block's bench. It reads the packet code made for that block (its contract slice and requirement texts) and its own
#: bench, and writes that bench: no RTL, no spec, no other block's files.
EXTRA_ROLES["blocktests"] = {"read": ("build/hier/block_packet.yaml", "blocktests/*"), "write": ("blocktests/*",)}
EXTRA_ROLE_TOOLS["blocktests"] = {"read_file", "write_file"}


#: every role that writes a file of the design (brief 463: the lists of roles elsewhere are checked against this one, agent/tests/test_463_role_lists.py)
ALL_ROLES = (*ROLES, *EXTRA_ROLES)
#: a role with no model entry of its own -> the role whose model it runs on (briefs 337B2 and 382)
MODEL_OF = {"firmware": "rtl", "blocktests": "tests"}


def model_role(role: str) -> str:
    """The role whose model entry ``role`` uses."""
    return MODEL_OF.get(role, role)


#: brief 463: on a design with a supplied processor the bench's writer reads the interface sheet, which holds the supplied system's own figures (its bit time), made
#: by code from the parameters the Designer chose in build.yaml; the sheet says that the requirements come first. Kept out of ROLES, whose hash is in the request golden.
SOC_SHEET = "build/soc/interface.md"


def reads_sheet(design: Path, role: str) -> bool:
    from flow.softcpu.agent import is_soc
    return role == "tests" and is_soc(design)


def tools_of(role: str):
    """The tool names a role may call at all (None: whatever the stage allows)."""
    return EXTRA_ROLE_TOOLS[role] if role in EXTRA_ROLE_TOOLS else ROLE_TOOLS[role]


#: what the Verifier may read of ``@shell/`` (read-only): the frame protocol and the host classes it must import
TESTS_SHELL_VIEW = ("PROTOCOL.md", "host/protocol.py", "host/fpga_shell.py")


class RoleJail(PathJail):
    def __init__(self, base: PathJail, role: str):
        super().__init__(base.root, base.write_deny, base.shell_root if role in ("rtl", "tests") else None)
        self.role, self.rules = role, EXTRA_ROLES.get(role) or ROLES[role]
        self.policy = base.policy                              # brief 102: a narrowed jail keeps the project's ownership and scope
        if role == "tests":     # brief 05g: the test shell's protocol and host classes (what the hw tests import), not its RTL
            self.READ_ONLY_ENTRIES = TESTS_SHELL_VIEW

    def _block(self) -> str:
        try:
            return (self.root / "build" / "hier" / "current_block").read_text().strip()
        except OSError:
            return ""

    def locked(self) -> set[str]:
        """The files the last spec return kept (``build/requirements/locked_files.json``, written at each rewind and replaced by the next one, so a file
        a later rewind lists as redone is no longer in it). Empty when there was no rewind or the file cannot be read."""
        try:
            return set(json.loads((self.root / "build" / "requirements" / "locked_files.json").read_text()))
        except (OSError, ValueError, TypeError):
            return set()

    def _ok(self, rel: str, pats: tuple[str, ...]) -> bool:
        return any(fnmatch.fnmatch(rel, p) for p in pats)

    def resolve(self, rel: str, write: bool = False) -> Path:
        real = super().resolve(rel, write)
        if self.shell_root is not None and (real == self.shell_root or self.shell_root in real.parents):
            return real                                        # rtl role, read-only shell view
        inside = str(real.relative_to(self.root)) if real != self.root else "."
        if inside == "." and not write:
            return real
        if self.role == "blocktests" and inside.startswith("blocktests/") and inside != f"blocktests/{self._block()}_bench.py":
            raise SecurityError("role", f"the blocktests sub-agent may not {'write' if write else 'read'} {inside}: only the bench of the block it was asked for")
        frozen = ("architecture.yaml", "ARCHITECTURE.md") + (("contracts.yaml",) if contracts.is_on(self.root) else ())
        if write and self.role == "rtl" and inside in frozen \
                and (self.root / "build" / "approvals" / "architecture.json").is_file():
            raise SecurityError("role", f"{inside} is approved and frozen; a change goes back to the architecture stage "
                                        f"for a new approval (brief 05d). To ask for one, write {CHANGE_REQUEST} in the design directory: a mapping with "
                                        f"'reason' (why the architecture must change) and 'change' (the edit you propose, as a diff or in words); the run "
                                        f"then goes back to the architecture stage with both, and the approval step decides (brief 309)")
        if write:                                              # brief 316 (review 315 F3): a file the gates read to excuse a finding is a person's, in every role
            from agent.graph.built_check import waiver_refusal
            why = waiver_refusal(inside)
            if why:
                raise SecurityError("role", f"the {self.role} sub-agent may not write {inside}: {why}")
        if write and inside in (APPROVALS_FILE, REQUIREMENTS_DOC, VERIFICATION_PLAN_DOC, DESIGN_SPEC_DOC):
            raise SecurityError("role", f"the {self.role} sub-agent may not write {inside}: the generated documents are written by code from the records, "
                                        f"and an approval ({APPROVALS_FILE}) is the user's alone (brief 267)")
        if not write and inside in DOC_READ_DENY.get(self.role, ()):
            raise SecurityError("role", f"the {self.role} sub-agent may not read {inside}: it is on the other side of the wall (brief 267)")
        if write:                                              # brief 261: an artefact the user gave (a service is off) is locked for the whole run, in every role
            from agent.graph import services as _svc
            why = _svc.is_locked(self.root, inside)
            if why:
                _svc.note_refused(self.root, self.role, inside)
                raise SecurityError("role", f"the {self.role} sub-agent may not write {inside}: {why}")
        if write and inside in self.locked():                  # brief 256: a file the spec return kept stays kept
            raise SecurityError("role", f"{inside} was kept by a spec return (the rewind lists it as unchanged, its hash is locked) and may not be written; "
                                        f"if it must change, write {GAP_REPORT} saying which requirement needs it, so a later return can list it as redone")
        if inside == CHANGE_INPUTS_DIR or inside.startswith(CHANGE_INPUTS_DIR + "/"):
            if write:                                          # brief 275: the attachments are the user's input, read-only for every role
                raise SecurityError("role", f"the {self.role} sub-agent may not write {inside}: change inputs are read-only")
            return real
        if not write and inside in DOC_READ_ALLOW.get(self.role, ()):
            return real
        if not write and inside == SOC_SHEET and reads_sheet(self.root, self.role):
            return real
        if write and self.role == "rtl" and inside == "design.sdc":
            return real                                        # brief 352: design.xdc's counterpart on a Quartus board; kept out of ROLES for the same reason as the next line
        if write and self.role == "rtl" and inside == "contracts.yaml" and contracts.is_on(self.root):
            return real                                        # brief 382: the interface contracts, written with the architecture; only in a --hier on design
        if write and self.role == "rtl" and inside == CHANGE_REQUEST:
            return real                                        # brief 309: kept out of ROLES (its hash is in the request golden), as the generated documents are
        if not self._ok(inside, self.rules["write" if write else "read"]):
            raise SecurityError("role", f"the {self.role} sub-agent may not {'write' if write else 'read'} {inside}")
        return real


def content_refusal(self, rel: str, content: str) -> str | None:
    """The text a write is refused with, else None: a waiver comment added to a source file (brief 316: the count in the file may not rise), or a Python
    file the source scan refuses (brief 420)."""
    from agent.graph.built_check import inline_waiver_refusal
    from flow.softcpu import agent as soc_agent
    if soc_agent.is_guarded(self.root):                                                          # brief 337B3
        repo = Path(__file__).resolve().parents[2]
        if found := soc_agent.outside_reads(rel, content, repo):
            return f"an include or $readmem must name a plain file of the design as a literal: {found[0]}"
        if Path(rel).name == "build.yaml":
            try:
                cfg = yaml.safe_load(content)
            except yaml.YAMLError:
                cfg = None                                  # load_build_cfg refuses it
            if isinstance(cfg, dict) and (found := soc_agent.source_refusals(cfg, repo, self.root)):
                return "; ".join(found[:3])
    if rel.endswith(".py"):                                      # brief 420: what `simulate`, `mutate` and the bring-up would refuse is said when it is written
        from flow import py_scan
        if found := py_scan.findings(rel, content):
            py_scan.note_refused(self.root, rel, found)
            return ("a design's Python may not reach outside the simulator or the board's serial link, and no gate runs a file that does:\n" + "\n".join(found[:10]))
    try:
        old = (self.root / rel).read_text(errors="replace") if (self.root / rel).is_file() else None
    except OSError:
        old = None
    return inline_waiver_refusal(rel, content, old)


RoleJail.content_refusal = content_refusal


def role_session(s: Session, role: str) -> Session:
    """A view of ``s`` for one sub-agent: same design, runner, audit and budget; a narrowed jail."""
    v = replace(s, jail=RoleJail(s.jail, role))
    v.audit, v.hw = s.audit, s.hw
    return v


def role_inputs(s: Session, role: str, previous: bool = False) -> dict[str, str]:
    """The files a sub-agent's first prompt carries, read through its own jail. ``previous`` (a repair visit) adds
    the role's own earlier output, which it edits: ``model.py`` for the Modeller, ``tests/`` and ``verif/``
    for the Verifier. Never anything the role may not read."""
    if role == "blocktests":                                 # brief 382
        from agent.graph import hier
        j = RoleJail(s.jail, role)
        return {f: p.read_text() for f in hier.role_files(s.design, previous) if (p := j.resolve(f)).is_file()}
    want = {"clarify": ["spec.md", "spec.yaml"], "model": ["spec.yaml"], "tests": ["spec.yaml", "model.py"],
            "rtl": ["spec.yaml", "ARCHITECTURE.md"],
            "firmware": ["spec.yaml", "ARCHITECTURE.md", "build.yaml", "build/soc/interface.md", "build/soc/fda_soc.h"]}[role]
    j = RoleJail(s.jail, role)
    if role == "tests" and s.stage == "configuration-and-debug":      # stage 9: the bring-up files (probe names, guide)
        want = want + ["probes.yaml", "BRINGUP.md", "hw_checks.py"] + sorted(
            str(p.relative_to(s.design)) for p in (s.design / "tests").glob("test_*_hw.py"))
    if s.stage != "configuration-and-debug" and reads_sheet(s.design, role):
        want = want + [SOC_SHEET]                                       # brief 463
    if previous and role == "model":
        want = want + ["model.py"]
    if previous and role == "tests":
        want = want + sorted(str(p.relative_to(s.design)) for d in ("tests", "verif")
                             for p in (s.design / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts
                             and p.name != "__init__.py" and p.stat().st_size < 60_000)
    if previous and role == "firmware":
        want = want + sorted(str(p.relative_to(s.design)) for p in (s.design / "fw").rglob("*") if p.is_file() and p.stat().st_size < 60_000)
    if role == "tests" and (s.design / "verif" / "checkers" / "v_macros.svh").is_file():
        want = want + ["verif/checkers/v_macros.svh"]       # 05i: the macros the tests role declares assertions with
    out = {}
    for f in want:
        p = j.resolve(f)
        if p.is_file():
            out[f] = p.read_text()
    if role == "tests":                  # brief 05g: the shell's protocol and host classes, read-only, for the bench and the hw tests
        refs = ["PROTOCOL.md"] + (["host/fpga_shell.py", "host/protocol.py"] if s.stage == "configuration-and-debug" else [])
        for f in refs:
            try:
                p = j.resolve("@shell/" + f)
            except SecurityError:
                continue
            if p.is_file():
                out["shell_ref/" + f] = p.read_text()
    return out
