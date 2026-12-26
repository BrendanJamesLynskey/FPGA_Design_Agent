"""Brief 261: choose any combination of the three services (requirements capture, design, verification); a service that is off takes a given artefact,
locked for the whole run.

- ``req``: the requirements are captured with the user (the Clarifier, the interview, the readiness gate). Off: ``--given-spec`` is frozen; no interview;
  an ambiguity is reported as a ``spec_gap`` finding, never asked and never edited.
- ``design``: the Designer writes the RTL (and repairs it). Off: ``--given-rtl`` is copied into ``rtl/`` and locked; a failure is a finding, never a repair.
- ``verif``: the Modeller and the Verifier write the blind model and the bench. Off: ``--given-tests`` is copied into ``tests/`` and locked and run as the gate.

The lock is the role jail's (agent.graph.roles.RoleJail): every path in ``build/services/given_lock.json`` and every path under a locked prefix refuses a
write from every role for the whole run (never lapses, unlike the spec-return lock of brief 256). Nothing here calls a model except :func:`triage`, whose
prompt text is in the private knowledge repository; the rest is plain code, tested with fixtures.

The Verifier stays blind to the RTL (a test derived from the code confirms the code's bugs): the triage reads the specification, the failing check and the
test, never the RTL body.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from agent.core import cut

SERVICES = ("req", "design", "verif")
DEFAULT = SERVICES
DIR = ("build", "services")
RECORD = "services.json"
LOCK = "given_lock.json"
FINDINGS_DIR = ("build", "findings")
RTL_EXT = (".sv", ".v", ".svh", ".vh", ".vhd", ".vhdl")
VHDL_EXT = (".vhd", ".vhdl")
TEST_EXT = (".py", ".sv", ".svh", ".vhd", ".vhdl", ".yaml", ".yml", ".md", ".txt", ".json")
SPEC_EXT = (".md", ".yaml", ".yml")
MAX_FILES, MAX_BYTES = 200, 2_000_000
VERDICTS = ("rtl_bug", "test_fault", "spec_gap")
#: the only stages a run with the design service off reaches in this version (the build stages write constraints and build files with the design role)
SIM_ONLY_LAST_STAGE = 2

WHAT_YOU_SUPPLY = {
    "req": "a specification file (--given-spec, spec.md or spec.yaml). It is frozen for the whole run; no interview is held; an ambiguity in it is reported as a finding, never edited.",
    "design": "a folder of RTL (--given-rtl; .sv, .v or .vhd files, one language). It is locked for the whole run; a failing check is reported as a finding, never repaired.",
    "verif": "a folder of tests (--given-tests; a cocotb, SystemVerilog or VHDL bench, or an explicitly empty folder, which means unverified). It is locked and run as the verification gate.",
}
WHAT_HAPPENS_ON = {
    "req": "the Clarifier and the interview capture the requirements with you",
    "design": "the Designer writes the RTL and repairs it when a check fails",
    "verif": "the Modeller and the Verifier write the blind model and the bench, from the specification only",
}
WHAT_HAPPENS_OFF = {
    "req": "the specification you give is frozen; ambiguities are reported, not asked",
    "design": "your RTL is locked and never edited; a failure is a finding with a replay command",
    "verif": "your tests are locked and run as the gate; the run says how thin they are",
}


class ServicesError(ValueError):
    """A combination or an artefact the run refuses; the message is the plain reason."""


@dataclass
class Given:
    spec: Path | None = None
    rtl: Path | None = None
    tests: Path | None = None
    rtl_hdl: str | None = None          # sv | vhdl, detected from the files when None

    def as_json(self) -> dict[str, Any]:
        return {"spec": str(self.spec) if self.spec else None, "rtl": str(self.rtl) if self.rtl else None,
                "tests": str(self.tests) if self.tests else None, "rtl_hdl": self.rtl_hdl}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# --- parsing and refusals --------------------------------------------------------------------------------------------------------------
def parse(text: str | None) -> tuple[str, ...]:
    """``req,design,verif`` (any order, any subset, also ``none``) -> the services that are on, in the canonical order."""
    if text is None or str(text).strip() == "":
        return DEFAULT
    t = str(text).strip().lower()
    if t in ("none", "-"):
        return ()
    parts = [x.strip() for x in t.split(",")]
    bad = [x for x in parts if x not in SERVICES]
    if bad or any(not x for x in parts):
        raise ServicesError(f"--services takes a comma-separated list of {', '.join(SERVICES)} (or none); got {text!r}")
    if len(set(parts)) != len(parts):
        raise ServicesError(f"--services names a service twice: {text!r}")
    return tuple(s for s in SERVICES if s in parts)


def is_default(services: tuple[str, ...], given: Given | None = None) -> bool:
    return tuple(services) == DEFAULT and not (given and (given.spec or given.rtl or given.tests))


#: brief 267: a document in the format of agent/graph/gendocs.py may come with the artefact it belongs to; it is read, not built from or trusted as more than it is
DOC_OF = {"spec": ("requirements", "REQUIREMENTS.md"), "design": ("design_spec", "DESIGN_SPEC.md"), "verif": ("verification_plan", "VERIFICATION_PLAN.md")}


def _files(root: Path, exts: tuple[str, ...], skip: tuple[str, ...] = ()) -> tuple[list[Path], list[str]]:
    out, bad = [], []
    for p in sorted(root.rglob("*")):
        if p.parent == root and p.name in skip and p.is_file() and not p.is_symlink():
            continue
        if p.is_symlink():
            bad.append(f"{p.relative_to(root)}: a symbolic link is refused")
        elif p.is_file():
            if "__pycache__" in p.parts or p.name.startswith("."):
                continue
            if p.suffix.lower() not in exts:
                bad.append(f"{p.relative_to(root)}: a {p.suffix or 'file with no suffix'} file is not accepted here (accepted: {', '.join(exts)})")
            elif p.stat().st_size > MAX_BYTES:
                bad.append(f"{p.relative_to(root)}: larger than {MAX_BYTES // 1_000_000} MB")
            else:
                out.append(p)
    if len(out) > MAX_FILES:
        bad.append(f"more than {MAX_FILES} files")
    return out, bad


def detect_hdl(files: list[Path]) -> str:
    v = [p for p in files if p.suffix.lower() in VHDL_EXT]
    s = [p for p in files if p.suffix.lower() in (".sv", ".v", ".svh", ".vh")]
    if v and s:
        raise ServicesError("the given RTL mixes VHDL and Verilog/SystemVerilog files; give one language per run")
    return "vhdl" if v else "sv"


def under(path: Path, roots: tuple[Path, ...]) -> bool:
    rp = Path(path).resolve()
    return any(rp == Path(r).resolve() or Path(r).resolve() in rp.parents for r in roots)


def refusals(services: tuple[str, ...], given: Given, areas: tuple[Path, ...] | None = None, hdl: str | None = None) -> list[str]:
    """Every reason the combination cannot start (plain words), or ``[]``. Pure: reads the given artefacts to check them, writes nothing.
    ``areas``: when set, every given path must be inside one of these folders (the navigator's user-inputs area)."""
    why: list[str] = []
    on = set(services)
    flag = {"req": "--given-spec", "design": "--given-rtl", "verif": "--given-tests"}
    have = {"req": given.spec, "design": given.rtl, "verif": given.tests}
    for s in SERVICES:
        if s not in on and have[s] is None:
            why.append(f"the {s} service is off, so you supply its artefact: {flag[s]} is required ({WHAT_YOU_SUPPLY[s]})")
        if s in on and have[s] is not None:
            why.append(f"{flag[s]} is given but the {s} service is on: it would be rewritten. Turn {s} off (leave it out of --services) to keep your artefact, or drop {flag[s]}")
    if why:
        return why
    if given.spec is not None:
        p = Path(given.spec)
        if not p.is_file() or p.is_symlink():
            why.append(f"--given-spec {p}: not a regular file")
        elif p.suffix.lower() not in SPEC_EXT:
            why.append(f"--given-spec {p.name}: a specification is a .md, .yaml or .yml file")
        elif p.stat().st_size > MAX_BYTES:
            why.append(f"--given-spec {p.name}: larger than {MAX_BYTES // 1_000_000} MB")
        elif is_requirements_doc(p):
            why += _doc_refusals(p, "requirements", "--given-spec")
    if given.rtl is not None:
        p = Path(given.rtl)
        if not p.is_dir() or p.is_symlink():
            why.append(f"--given-rtl {p}: not a folder")
        else:
            files, bad = _files(p, RTL_EXT, skip=(DOC_OF["design"][1],))
            why += [f"--given-rtl {b}" for b in bad]
            if (p / DOC_OF["design"][1]).is_file():
                why += _doc_refusals(p / DOC_OF["design"][1], "design_spec", "--given-rtl")
            if not bad:
                if not files:
                    why.append(f"--given-rtl {p}: no RTL files (.sv, .v or .vhd) in it")
                else:
                    try:
                        det = detect_hdl(files)
                    except ServicesError as e:
                        why.append(str(e))
                    else:
                        if hdl and hdl != det:
                            why.append(f"--hdl {hdl} does not match the given RTL, which is {det}")
    if given.tests is not None:
        p = Path(given.tests)
        if not p.is_dir() or p.is_symlink():
            why.append(f"--given-tests {p}: not a folder (an empty folder is allowed and means unverified; it must exist)")
        else:
            _, bad = _files(p, TEST_EXT, skip=(DOC_OF["verif"][1],))
            why += [f"--given-tests {b}" for b in bad]
            if (p / DOC_OF["verif"][1]).is_file():
                why += _doc_refusals(p / DOC_OF["verif"][1], "verification_plan", "--given-tests")
    if areas is not None:
        for flagname, pth in (("--given-spec", given.spec), ("--given-rtl", given.rtl), ("--given-tests", given.tests)):
            if pth is not None and not under(pth, areas):
                why.append(f"{flagname} must be inside the user inputs area ({', '.join(str(a) for a in areas)})")
    return why


def is_requirements_doc(p: Path) -> bool:
    """A given ``.md`` specification that is a generated-format requirements document (named REQUIREMENTS.md, or opening with ``# Requirements:``)."""
    p = Path(p)
    if p.suffix.lower() != ".md":
        return False
    try:
        head = p.read_text(errors="replace")[:200]
    except OSError:
        return False
    return p.name == "REQUIREMENTS.md" or head.lstrip().startswith("# Requirements:")


def _doc_refusals(p: Path, kind: str, flag: str) -> list[str]:
    """A malformed document is refused with the line and the reason (agent/graph/gendocs.py ``parse``)."""
    from agent.graph import gendocs
    try:
        gendocs.parse_file(p, kind)
    except gendocs.DocError as e:
        return [f"{flag} {e}"]
    return []


_LINT_ERROR = re.compile(r"%Error|\berror\b\s*:|: error\b|\bERROR\b")


def lint_has_errors(text: str) -> bool:
    """Whether a lint log holds a real error (a syntax or elaboration failure), as opposed to warnings only. Warnings are the house style gate's opinion of the user's code."""
    text = re.sub(r"%Error: Exiting due to \d+ warning\(s\)", "", text or "")       # Verilator's own summary of a run that had warnings only
    return bool(_LINT_ERROR.search(text))


def sim_only(services: tuple[str, ...] | None) -> bool:
    """The design service is off: the run stops after stage 2 (simulation and the findings; no build of given RTL in this version)."""
    return services is not None and "design" not in services


def stop_after_refusal(services: tuple[str, ...], stop_after: int | None) -> str | None:
    if sim_only(services) and (stop_after is None or stop_after > SIM_ONLY_LAST_STAGE):
        return (f"with the design service off the run ends after stage {SIM_ONLY_LAST_STAGE} (simulation and the findings report): pass --stop-after {SIM_ONLY_LAST_STAGE}. "
                "The build stages (constraints, synthesis, implementation) write constraints and build files with the design role, so they need those files supplied; that is not part of this version")
    return None


def summary_line(services: tuple[str, ...]) -> str:
    """One plain line of what the run will do (the navigator shows it live)."""
    on = [s for s in SERVICES if s in services]
    off = [s for s in SERVICES if s not in services]
    if not off:
        return "All three services on: requirements are captured with you, the Designer writes the RTL, the Verifier tests it."
    parts = [f"{WHAT_HAPPENS_ON[s]}" for s in on] + [f"{WHAT_HAPPENS_OFF[s]}" for s in off]
    s = "; ".join(parts)
    return s[:1].upper() + s[1:] + "."


# --- installing the given artefacts and the lock -----------------------------------------------------------------------------------------
def _copy_tree(src: Path, dst: Path, files: list[Path]) -> list[str]:
    out = []
    for f in files:
        rel = f.relative_to(src)
        t = dst / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, t)
        out.append(str(rel))
    return out


def record_path(design: Path) -> Path:
    return Path(design).joinpath(*DIR, RECORD)


def install(design: Path, services: tuple[str, ...], given: Given) -> dict[str, Any]:
    """Copy the given artefacts into the design and write the record and the lock (hashes). Called once, when the run's design directory is made."""
    design = Path(design)
    d = design.joinpath(*DIR)
    d.mkdir(parents=True, exist_ok=True)
    locked: dict[str, str] = {}
    rec: dict[str, Any] = {"schema": "fpga-design-agent/services/v0", "services": list(services), "given": {}, "installed": time.strftime("%Y-%m-%d %H:%M:%S")}
    from agent.graph import gendocs

    def keep_document(src: Path, kind: str, key: str) -> None:
        """brief 267: the given document is kept beside the design as ``docs/given/<NAME>.md`` (locked) and recorded; a design specification is context, not requirements."""
        t = design / gendocs.GIVEN_DIR / src.name
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, t)
        rec["given"].setdefault(key, {})["document"] = gendocs.given_summary(src, kind)
        locked[f"{gendocs.GIVEN_DIR}/{src.name}"] = sha(t)
    if given.spec is not None:
        sp = Path(given.spec)
        if sp.suffix.lower() == ".md":
            shutil.copyfile(sp, design / "spec.md")
            rec["given"]["spec"] = {"file": sp.name, "as": "spec.md", "sha256": sha(sp), "structured": False}
            if is_requirements_doc(sp):
                keep_document(sp, "requirements", "spec")
                rec["given"]["spec"]["requirement_ids"] = [r["id"] for r in gendocs.parse_file(sp, "requirements")["rows"]]
        else:
            shutil.copyfile(sp, design / "spec.yaml")
            (design / "spec.md").write_text(f"# Given specification\n\nThe specification is the given file {sp.name}, installed as spec.yaml and frozen for the whole run.\n")
            rec["given"]["spec"] = {"file": sp.name, "as": "spec.yaml", "sha256": sha(sp), "structured": True}
            locked.update({"spec.yaml": sha(design / "spec.yaml"), "spec.md": sha(design / "spec.md")})
            rec["frozen_spec"] = ["spec.yaml", "spec.md"]
    if given.rtl is not None:
        src = Path(given.rtl)
        files, _ = _files(src, RTL_EXT, skip=(DOC_OF["design"][1],))
        names = _copy_tree(src, design / "rtl", files)
        hdl = given.rtl_hdl or detect_hdl(files)
        rec["given"]["rtl"] = {"files": ["rtl/" + n for n in names], "hdl": hdl}
        if (src / DOC_OF["design"][1]).is_file():
            keep_document(src / DOC_OF["design"][1], "design_spec", "rtl")
        locked.update({"rtl/" + n: sha(design / "rtl" / n) for n in names})
    if given.tests is not None:
        src = Path(given.tests)
        files, _ = _files(src, TEST_EXT, skip=(DOC_OF["verif"][1],))
        names = _copy_tree(src, design / "tests", files)
        rec["given"]["tests"] = {"files": ["tests/" + n for n in names], "empty": not [n for n in names if n.endswith((".py", ".sv", ".vhd", ".vhdl"))]}
        if (src / DOC_OF["verif"][1]).is_file():
            keep_document(src / DOC_OF["verif"][1], "verification_plan", "tests")
        locked.update({"tests/" + n: sha(design / "tests" / n) for n in names})
    rec["locked_prefixes"] = list(prefixes_for(services))
    if locked:
        (d / LOCK).write_text(json.dumps(locked, indent=1, sort_keys=True) + "\n")
    record_path(design).write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def prefixes_for(services: tuple[str, ...]) -> tuple[str, ...]:
    """Paths no role may write in this run, by prefix (a trailing slash is a folder): a new file under a given folder is refused as well as an edit."""
    out: list[str] = []
    if "design" not in services:
        out.append("rtl/")
    if "verif" not in services:
        out += ["tests/", "verif/", "model.py"]
    return tuple(out)


def read_record(design: Path) -> dict[str, Any]:
    try:
        return json.loads(record_path(design).read_text())
    except (OSError, ValueError):
        return {}


def locked_files(design: Path) -> set[str]:
    try:
        return set(json.loads(Path(design).joinpath(*DIR, LOCK).read_text()))
    except (OSError, ValueError, TypeError):
        return set()


def locked_prefixes(design: Path) -> tuple[str, ...]:
    return tuple(read_record(design).get("locked_prefixes") or ())


def spec_locked(design: Path) -> tuple[str, ...]:
    """Spec files frozen from the start (req off): the structured spec is frozen too once stage 0 has produced it (see :func:`freeze_spec`)."""
    return tuple(read_record(design).get("frozen_spec") or ())


def is_locked(design: Path, rel: str) -> str | None:
    """Why a write to ``rel`` (design-relative) is refused by the services lock, or None."""
    if rel in locked_files(design) or any(rel.startswith(p) if p.endswith("/") else rel == p for p in locked_prefixes(design)):
        return f"{rel} is given by you and locked for the whole run (the service that would write it is off); the run reports a finding instead of changing it"
    if rel in spec_locked(design):
        return f"{rel} is the frozen specification (requirements capture is off); an ambiguity in it is reported as a finding, never edited"
    return None


def note_refused(design: Path, role: str, rel: str) -> None:
    """One line per refused write (the run record counts them; expected 0 from a well-behaved role)."""
    try:
        p = Path(design).joinpath(*DIR, "refused_writes.jsonl")
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "role": role, "path": rel}) + "\n")
    except OSError:
        pass


def refused_writes(design: Path) -> list[dict[str, Any]]:
    try:
        return [json.loads(l) for l in Path(design).joinpath(*DIR, "refused_writes.jsonl").read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def freeze_spec(design: Path) -> list[str]:
    """After stage 0 with ``req`` off: hash spec.md and spec.yaml and refuse every later write."""
    design = Path(design)
    rec = read_record(design)
    files = [f for f in ("spec.md", "spec.yaml") if (design / f).is_file()]
    lock = json.loads(design.joinpath(*DIR, LOCK).read_text()) if design.joinpath(*DIR, LOCK).is_file() else {}
    lock.update({f: sha(design / f) for f in files})
    design.joinpath(*DIR, LOCK).write_text(json.dumps(lock, indent=1, sort_keys=True) + "\n")
    rec["frozen_spec"] = files
    record_path(design).write_text(json.dumps(rec, indent=1) + "\n")
    return files


def edits(design: Path) -> list[str]:
    """The given files that changed or were removed since the install (the headline number: 0)."""
    design = Path(design)
    return sorted(rel for rel, h in _lock_map(design).items() if not (design / rel).is_file() or sha(design / rel) != h)


def _lock_map(design: Path) -> dict[str, str]:
    try:
        return dict(json.loads(Path(design).joinpath(*DIR, LOCK).read_text()))
    except (OSError, ValueError, TypeError):
        return {}


#: files the harness itself writes under a locked folder in every run (the checker macro file of brief 05i), never a role
HARNESS_SEEDED = ("verif/checkers/v_macros.svh",)


def added_under_locked(design: Path) -> list[str]:
    """New files under a locked folder (a role wrote one although the jail refuses it; expected none)."""
    design = Path(design)
    out = []
    for pre in locked_prefixes(design):
        if pre.endswith("/") and (design / pre).is_dir():
            for p in (design / pre).rglob("*"):
                rel = str(p.relative_to(design))
                if p.is_file() and "__pycache__" not in p.parts and rel not in _lock_map(design) and rel not in HARNESS_SEEDED:
                    out.append(rel)
    return sorted(out)


# --- the stage map -------------------------------------------------------------------------------------------------------------------
def stage_labels(services: tuple[str, ...]) -> dict[int, str]:
    """Skipped services as 'given (locked)', never as missing: stage number -> label."""
    lab: dict[int, str] = {}
    if "req" not in services:
        lab[0] = "given (locked): the specification is yours and frozen; no interview"
    if "design" not in services:
        lab[1] = "given (locked): the RTL is yours; the architecture note lists its modules, nothing is designed"
        lab[2] = "given (locked): the RTL is simulated; a failure is a finding, never a repair"
    return lab


def stage_map_block(design: Path) -> dict[str, Any] | None:
    rec = read_record(design)
    if not rec:
        return None
    svc = tuple(rec.get("services") or DEFAULT)
    return {"services": list(svc), "off": [s for s in SERVICES if s not in svc], "labels": {str(k): v for k, v in stage_labels(svc).items()},
            "verification": rec.get("verification_label"), "given": {k: (v.get("file") or v.get("files") and f"{len(v['files'])} files" or "") for k, v in (rec.get("given") or {}).items()}}


# --- the thin-verification label ---------------------------------------------------------------------------------------------------------
REQ_ID = re.compile(r"\bREQ-\d+\b")


def requirement_ids(design: Path) -> list[str]:
    try:
        import yaml
        spec = yaml.safe_load((Path(design) / "spec.yaml").read_text()) or {}
    except (OSError, ValueError, ImportError):
        return []
    return [str(r.get("id")) for r in (spec.get("requirements") or []) if isinstance(r, dict) and r.get("id")]


def tests_measure(design: Path) -> dict[str, Any]:
    """What the given tests exercise, by what they say about themselves: a requirement id (``REQ-nn``) cited in a test file, or listed in
    ``tests/covers.yaml`` (``covers: {REQ-01: [test names]}``). Citation is a claim by the test's author, not a coverage result; line and toggle coverage are
    reported only where a coverage run was made (never invented here)."""
    design = Path(design)
    tdir = design / "tests"
    srcs = [p for p in sorted(tdir.rglob("*")) if p.is_file() and p.suffix in (".py", ".sv", ".vhd", ".vhdl")] if tdir.is_dir() else []
    ids = requirement_ids(design)
    cited: set[str] = set()
    for p in srcs:
        cited |= set(REQ_ID.findall(p.read_text(errors="replace")))
    cov = tdir / "covers.yaml"
    if cov.is_file():
        try:
            import yaml
            cited |= {str(k) for k in ((yaml.safe_load(cov.read_text()) or {}).get("covers") or {})}
        except (OSError, ValueError, ImportError):
            pass
    exercised = sorted(i for i in ids if i in cited)
    if not srcs:
        label = "unverified"
    else:
        label = f"thinly verified: {len(exercised)} of {len(ids)} requirements exercised"
    return {"label": label, "requirements": len(ids), "exercised": exercised, "test_files": [str(p.relative_to(design)) for p in srcs],
            "basis": "requirement ids cited in the given test files or in tests/covers.yaml; a claim by the tests' author, not a coverage measurement"}


def write_verification_label(design: Path) -> dict[str, Any]:
    m = tests_measure(design)
    rec = read_record(design)
    rec["verification_label"] = m["label"]
    rec["verification_measure"] = m
    record_path(design).write_text(json.dumps(rec, indent=1) + "\n")
    return m


# --- the given architecture (stage 1 with design off) ------------------------------------------------------------------------------------
def rtl_interface(design: Path) -> dict[str, Any]:
    """Modules (or entities) and their ports of the given RTL: the interface only; no body is read."""
    from flow import sources as _src
    files = list(_src.design_rtl(Path(design)))
    mods: dict[str, Any] = {}
    sv = [f for f in files if f.suffix.lower() in (".sv", ".v", ".svh", ".vh")]
    vh = [f for f in files if f.suffix.lower() in VHDL_EXT]
    if sv:
        from flow.sva_req import rtl_modules
        for m, ports in rtl_modules(sv).items():
            mods[m] = {"language": "sv", "ports": ports}
    if vh:
        from flow import vhdl
        for f in vh:
            for m in re.findall(r"^\s*entity\s+([A-Za-z]\w*)\s+is\b", f.read_text(errors="replace"), re.M | re.I):
                ports = vhdl.entity_ports(f.read_text(errors="replace"), m) or {}
                mods[m] = {"language": "vhdl", "ports": [{"name": k, "dir": v, "width": None} for k, v in ports.items()]}
    return {"files": [str(f.relative_to(design)) for f in files], "modules": mods}


def write_given_architecture(design: Path) -> dict[str, Any]:
    """ARCHITECTURE.md for given RTL: the interface the files declare, and a plain statement that nothing was designed. Records the approval so later checks that ask for one find it."""
    from flow import architecture as arch
    design = Path(design)
    iface = rtl_interface(design)
    lines = ["# Architecture: given RTL", "", "The RTL in `rtl/` was given by the user and is locked for the whole run. No block was designed or changed. "
             "The interface below is read from the files' module (entity) declarations only; behaviour comes from the specification.", ""]
    for m, info in sorted(iface["modules"].items()):
        lines.append(f"## `{m}` ({info['language']})")
        lines += [f"- `{p['name']}` {p['dir']}" + (f" [{p['width']}]" if p.get("width") else "") for p in info["ports"]] or ["- (no ports read)"]
        lines.append("")
    lines += ["Files: " + ", ".join(f"`{f}`" for f in iface["files"]), ""]
    (design / "ARCHITECTURE.md").write_text("\n".join(lines))
    (design / DIR[0] / DIR[1]).mkdir(parents=True, exist_ok=True)
    design.joinpath(*DIR, "rtl_interface.json").write_text(json.dumps(iface, indent=1) + "\n")
    return arch.write_approval(design, "auto", "owner", "the RTL is given by the user (services: design off)")


def write_given_build(design: Path, root: Path, board: str, top: str, hdl: str) -> dict[str, Any]:
    """build.yaml and an empty constraints file for the given RTL, so the lint and simulation tools find the files they read (the Designer writes these in a normal run).
    Deterministic: the board's part, the spec's top, every file under ``rtl/``; nothing here is a design decision."""
    import yaml
    design = Path(design)
    part = yaml.safe_load((Path(root) / "boards" / board / "board.yaml").read_text())["part"]
    (design / "design.xdc").write_text("# given RTL: no constraints (the run is simulation only)\n")
    cfg: dict[str, Any] = {"top": top, "part": part, "board": board, "sources": ["" + str(design.relative_to(root)) + "/rtl/*"], "constraints": [str(design.relative_to(root)) + "/design.xdc"]}
    if hdl == "vhdl":
        cfg["hdl"] = "vhdl"
    (design / "build.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    return cfg


def top_missing(design: Path, spec: dict[str, Any]) -> str | None:
    """A top module the specification names that the given RTL does not declare (a finding, not a repair)."""
    top = str((spec or {}).get("top") or "")
    if not top:
        return None
    mods = {m.lower() for m in json.loads(Path(design).joinpath(*DIR, "rtl_interface.json").read_text()).get("modules", {})} \
        if Path(design).joinpath(*DIR, "rtl_interface.json").is_file() else set()
    return None if not mods or top.lower() in mods else f"the specification names the top `{top}`; the given RTL declares {', '.join(sorted(mods)) or 'nothing'}"


# --- the findings ----------------------------------------------------------------------------------------------------------------------
PREMATURE = "Simulator shut down prematurely"


def failing_tests(design: Path, sub: tuple[str, ...] = ("build", "verif", "sim"), genuine_only: bool = True) -> list[dict[str, str]]:
    """Per-test failures of a simulation, from cocotb's results.xml files (never from a model's words). A test that only says the simulator shut down is not evidence about the
    design (a bound checker ended the run at the first violation: the tests after it never ran), so it is left out unless ``genuine_only`` is false."""
    import xml.etree.ElementTree as ET
    out: list[dict[str, str]] = []
    base = Path(design).joinpath(*sub)
    seen: set[str] = set()
    for xml in sorted(base.rglob("results.xml")) if base.is_dir() else []:
        try:
            root = ET.parse(xml).getroot()
        except ET.ParseError:
            continue
        for tc in root.iter("testcase"):
            f = tc.find("failure")
            f = tc.find("error") if f is None else f
            name = f"{tc.get('classname') or ''}.{tc.get('name', '?')}".strip(".")
            if f is None or name in seen:
                continue
            msg = (f.get("message") or f.get("error_msg") or f.text or "").strip()
            if genuine_only and msg.startswith(PREMATURE):
                continue
            seen.add(name)
            out.append({"test": name, "message": msg})
    return out


def merge_failures(*lists: list[dict[str, str]]) -> list[dict[str, str]]:
    seen, out = set(), []
    for l in lists:
        for f in l:
            if f["test"] not in seen:
                seen.add(f["test"])
                out.append(f)
    return out


def requirement_of(design: Path, test: str) -> str | None:
    """The requirement a test is traced to in the Verifier's test plan (``verif/testplan.yaml``) or that its name or message cites."""
    short = test.rsplit(".", 1)[-1]
    try:
        import yaml
        plan = yaml.safe_load((Path(design) / "verif" / "testplan.yaml").read_text()) or {}
        for r in plan.get("requirements") or []:
            if any(str(t).rsplit(".", 1)[-1] == short for t in (r.get("tests") or [])):
                return str(r.get("id"))
    except (OSError, ValueError, ImportError):
        pass
    m = REQ_ID.search(test)
    return m.group(0) if m else None


def replay_command(design: Path, repo: Path) -> str:
    """Simulation only: run the design's own test wrapper again (the run's tests, unchanged, on the given RTL)."""
    rel = Path(design).resolve().relative_to(Path(repo).resolve()) if Path(design).resolve().is_relative_to(Path(repo).resolve()) else Path(design)
    return f"cd {repo} && SIM=icarus python -m pytest {rel}/tests -q -x   # simulation only; the failing test is named in the finding"


@dataclass
class Finding:
    id: str
    verdict: str                         # rtl_bug | test_fault | spec_gap | rtl_error
    failing_test: str | None
    requirement: str | None
    evidence: str
    readings: list[dict[str, str]] = field(default_factory=list)
    replay: str = ""
    kind: str = "check"                  # check | lint | interface | spec_ambiguity

    def as_json(self) -> dict[str, Any]:
        return {"id": self.id, "verdict": self.verdict, "kind": self.kind, "requirement": self.requirement, "failing_test": self.failing_test,
                "replay": self.replay, "readings": self.readings, "evidence": self.evidence}


def findings_path(design: Path) -> Path:
    return Path(design).joinpath(*FINDINGS_DIR, "findings.json")


def load_findings(design: Path) -> list[dict[str, Any]]:
    try:
        return list(json.loads(findings_path(design).read_text()).get("findings") or [])
    except (OSError, ValueError, TypeError):
        return []


def write_findings(design: Path, findings: list[Finding], note: str = "") -> dict[str, Any]:
    """``build/findings/findings.json`` and ``FINDINGS.md``: per finding the requirement, the failing test, a replay command (simulation only), the verdict and the evidence."""
    design = Path(design)
    rec = read_record(design)
    doc = {"schema": "fpga-design-agent/findings/v0", "services": rec.get("services") or list(DEFAULT), "given_files_edited": edits(design),
           "verification_label": rec.get("verification_label"), "note": note, "findings": [f.as_json() for f in findings],
           "counts": {v: sum(1 for f in findings if f.verdict == v) for v in (*VERDICTS, "rtl_error")}}
    d = design.joinpath(*FINDINGS_DIR)
    d.mkdir(parents=True, exist_ok=True)
    (d / "findings.json").write_text(json.dumps(doc, indent=1) + "\n")
    md = ["# Findings", "", f"Services on: {', '.join(doc['services']) or 'none'}. Given files edited by the run: {len(doc['given_files_edited'])}."
          + (f" Verification: {doc['verification_label']}." if doc["verification_label"] else ""), ""]
    if note:
        md += [note, ""]
    if not findings:
        md += ["No finding: none of the checks that ran failed on the given artefacts.", ""]
    for f in findings:
        md += [f"## {f.id}: {f.verdict}" + (f" ({f.requirement})" if f.requirement else ""), "",
               f"- Failing check: {f.failing_test or 'none (a gate, not a test)'}", f"- Replay (simulation only): `{f.replay}`" if f.replay else "- Replay: not available",
               "- Verdict readings: " + ("; ".join(f"reading {r.get('reading')}: {r.get('verdict')}" for r in f.readings) or "none"), "", "```", f.evidence, "```", ""]
    (d / "FINDINGS.md").write_text("\n".join(md))
    return doc


# --- the triage ----------------------------------------------------------------------------------------------------------------------
LLM = Callable[[str, str], str]


def parse_verdict(text: str) -> dict[str, str]:
    t = (text or "").strip()
    d = None
    for cand in (t, re.sub(r"^```(?:json)?\s*|\s*```$", "", t)):
        try:
            d = json.loads(cand)
            break
        except ValueError:
            d = None
    if d is None:
        m = re.search(r"\{.*\}", t, re.S)
        try:
            d = json.loads(m.group()) if m else None
        except ValueError:
            d = None
    if not isinstance(d, dict) or d.get("verdict") not in VERDICTS:
        return {"verdict": "spec_gap", "reason": "the reply was not understood; recorded as a specification question, never as an RTL bug"}
    return {"verdict": d["verdict"], "reason": cut.clip(str(d.get("reason", "")), cut.FIELD_CHARS)}


def combine(first: dict[str, str], second: dict[str, str] | None) -> str:
    """The final verdict. ``rtl_bug`` needs both readings to say so (a suspected test fault is re-read independently before the RTL is blamed); a reading that
    says ``test_fault`` in the second pass turns it into one; any disagreement short of that is a ``spec_gap`` (the specification does not settle it)."""
    a = first["verdict"]
    if a != "rtl_bug" or second is None:
        return a
    b = second["verdict"]
    if b == "rtl_bug":
        return "rtl_bug"
    return "test_fault" if b == "test_fault" else "spec_gap"


def _read(p: Path, limit: int) -> str:
    try:
        return cut.head(Path(p).read_text(errors="replace"), limit)
    except OSError:
        return ""


def triage_inputs(design: Path, failing: list[dict[str, str]], limit: int = 14_000) -> dict[str, str]:
    """What the triage may read: the specification, the test sources and the failing checks. Never the RTL."""
    design = Path(design)
    tests = ""
    tdir = design / "tests"
    for p in sorted(tdir.glob("*.py")) if tdir.is_dir() else []:
        if p.name.startswith("test_") and p.name.endswith("_rtl.py"):
            continue
        tests += f"--- tests/{p.name} ---\n{_read(p, limit)}\n"
    return {"spec": _read(design / "spec.md", limit) + ("\n" + _read(design / "spec.yaml", limit) if (design / "spec.yaml").is_file() else ""),
            "tests": cut.head(tests, limit), "failing": cut.listed([f"- {f['test']}: {cut.clip(f['message'])}" for f in failing])}


def triage(design: Path, failing: list[dict[str, str]], llm: LLM, prompt: Callable[[str], str]) -> list[dict[str, Any]]:
    """One triage per failing check: reading 1; when it says ``rtl_bug``, reading 2 by an independent call that is given the same facts and not reading 1's answer.
    ``prompt(name)`` returns the private prompt text (``graph/services/...``); the RTL body is never an input."""
    inp = triage_inputs(design, failing)
    out = []
    for f in failing:
        facts = {**inp, "failing": f"- {f['test']}: {f['message']}"}
        r1 = parse_verdict(llm(prompt("graph/services/triage_system"), prompt("graph/services/triage_user").format(facts["spec"], facts["tests"], facts["failing"])))
        r2 = None
        if r1["verdict"] == "rtl_bug":
            r2 = parse_verdict(llm(prompt("graph/services/triage_system"), prompt("graph/services/triage_second").format(facts["spec"], facts["tests"], facts["failing"])))
        out.append({"test": f["test"], "message": f["message"], "verdict": combine(r1, r2),
                    "readings": [{"reading": 1, **r1}] + ([{"reading": 2, **r2}] if r2 else [])})
    return out


def make_findings(design: Path, repo: Path, results: list[dict[str, Any]], existing: int = 0, kind: str = "check") -> list[Finding]:
    out = []
    for i, r in enumerate(results, existing + 1):
        out.append(Finding(id=f"F-{i:02d}", verdict=r["verdict"], failing_test=r["test"], requirement=requirement_of(design, r["test"]),
                           evidence=r["message"], readings=r.get("readings") or [], replay=replay_command(design, repo), kind=kind))
    return out


def gate_finding(design: Path, repo: Path, n: int, what: str, evidence: str, verdict: str = "rtl_error", kind: str = "lint") -> Finding:
    """A gate that is not a single test (the given RTL does not lint or compile, the spec's top is missing): reported as it is, never repaired."""
    return Finding(id=f"F-{n:02d}", verdict=verdict, failing_test=None, requirement=None, evidence=cut.clip(f"{what}\n{evidence}"),
                   replay=replay_command(design, repo), kind=kind)


def ambiguity_findings(spec: dict[str, Any], start: int = 1) -> list[Finding]:
    """With requirements capture off: the open questions the specification leaves are reported, never asked."""
    out = []
    for i, q in enumerate((spec or {}).get("open_questions") or [], start):
        text = q.get("question") if isinstance(q, dict) else str(q)
        out.append(Finding(id=f"S-{i:02d}", verdict="spec_gap", failing_test=None, requirement=(q.get("id") if isinstance(q, dict) else None),
                           evidence=str(text)[:600], kind="spec_ambiguity"))
    return out
