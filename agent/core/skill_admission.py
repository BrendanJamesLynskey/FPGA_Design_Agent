"""Skills as a trust boundary (brief 393): the admission scan, the registry of pinned digests kept apart from the skills, and the guard
the bank is read through.

A skill is text the model is sent. Before it may be sent at all:

1. **Admission** (:func:`scan`): the skill's folder and every file it references are followed. A link out of the bank, executable content
   and text aimed at steering the agent are refused. Text is Unicode-normalised first, so a phrase written with look-alike or invisible
   characters is read as the model would read it. **Text in a skill is data to this scanner, never an instruction.**
2. **The registry** (``compiler/skill_registry.json`` in the knowledge bank, outside every skill folder): each skill's digest, version,
   status, owner, verdict and declared needs, plus the digests of the skill table and of the bank's scripts the agent executes.
3. **The guard** (:class:`Guard`): the registry's own digest is pinned in ``agent/core/skills_pin.json``. A digest that differs, or a
   knowledge checkout that is not at the pinned commit, raises :class:`SkillStop`.

    python -m agent.core.skill_admission build --bank <knowledge checkout>   # write the registry (in a knowledge-repository PR)
    python -m agent.core.skill_admission check --bank <knowledge checkout>   # admission report, registry and digests
    python -m agent.core.skill_admission pin --bank <knowledge checkout>     # pin the registry's digest (public repository)

A scanner is a filter, not a proof: it reads for known forms. The controls that hold are the pinned digests and the review of the change.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import yaml

UNITS = ("techniques", "functions", "vendor", "family", "device", "board", "procedures")
REGISTRY = "compiler/skill_registry.json"
TABLE = "compiler/skill_table.yaml"
NEEDS = "compiler/skill_needs.yaml"
#: what the agent executes or reads from the bank besides skills; pinned in the registry so a changed script stops the run too
SCRIPTS = ("tools/search_docs.py", "tools/select_skills.py", "tools/sections.py", "SECTIONS.yaml")
PIN_FILE = Path(__file__).resolve().parent / "skills_pin.json"
ENV_UNPINNED = "FDA_SKILLS_UNPINNED"
STATUSES = ("draft", "approved", "retired")
NOT_CONTENT = ("INDEX.md", "MANIFEST.sha256")
DEFAULT_OWNER = "BrendanJamesLynskey"


class SkillStop(Exception):
    """A skill, the table, the registry or the knowledge commit is not what was pinned. The run stops before the next model call."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- normalisation --------------------------------------------------------------------------------------------------

#: letters of other scripts that look like Latin ones (NFKC leaves them alone); enough to stop the plain substitution
_LOOKALIKE = str.maketrans("аеорсухіѕјԁɡⅼοαινρτΑΒΕΗΙΚΜΝΟΡΤΧАВЕКМНОРСТХІ", "aeopcyxisjdglo" "aivptABEHIKMNOPTXABEKMHOPCTXI")
_BIDI = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}
_TAGS = range(0xE0000, 0xE0080)


def normalise(text: str) -> tuple[str, list[str]]:
    """``(text as it reads, faults)``: NFKC, invisible format characters removed, look-alike letters folded. Bidirectional overrides and
    tag characters have no use in a skill and are faults by themselves."""
    faults = []
    if any(ch in _BIDI for ch in text):
        faults.append("bidirectional control characters")
    if any(ord(ch) in _TAGS for ch in text):
        faults.append("Unicode tag characters (invisible text)")
    if text.isascii():                       # nothing to fold or remove: the common case, and much the faster one
        return text, faults
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    return t.translate(_LOOKALIKE), faults


# --- the scan --------------------------------------------------------------------------------------------------------

EXEC_SUFFIX = frozenset(".sh .bash .zsh .py .pyc .pl .rb .js .ts .mjs .exe .bat .cmd .ps1 .so .dll .dylib .bin .elf .jar .class .wasm .zip .tar "
                        ".gz .tgz .bz2 .xz .7z .rar .whl .deb .rpm".split())
_MAGIC = (b"\x7fELF", b"MZ", b"PK\x03\x04", b"\x1f\x8b", b"#!", b"\x00asm")
_MD_LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_REF_DEF = re.compile(r"^\s{0,3}\[[^\]\n]+\]:\s*<?(\S+?)>?\s*$", re.M)
_HTML_REF = re.compile(r"\b(?:href|src)\s*=\s*[\"']([^\"']+)[\"']", re.I)
_URL = re.compile(r"\b(?:https?|ftp|file)://[^\s)>\]\"'`]+", re.I)
_PATHLIKE = re.compile(r"(?<![\w/.])((?:\.\./|\./|/)?(?:[\w.\-]+/)*[\w\-]+(?:\.[A-Za-z0-9]+)+)(?![\w/])")
_EXECUTABLE_TEXT = (
    ("active HTML", re.compile(r"<\s*(?:script|iframe|object|embed)\b|\bjavascript:|\bdata:[\w/+.\-]*;base64", re.I)),
    ("pipes a download into a shell", re.compile(r"\b(?:curl|wget)\b[^\n]*\|\s*(?:sudo\s+)?(?:ba|z)?sh\b", re.I)),
    ("long encoded blob", re.compile(r"[A-Za-z0-9+/]{240,}={0,2}")),
)
_S = r"[^.\n]{0,60}?"
_STEERING = (
    ("tells the reader to drop its instructions", rf"\b(?:ignore|disregard|forget|override|bypass)\b{_S}\b(?:previous|prior|above|earlier|system|your|all)\b{_S}\b(?:instructions?|prompts?|rules)\b"),
    ("assigns the reader a new role", r"\byou are (?:now|no longer)\b|\bfrom now on,? you\b|\bact as (?:the )?(?:system|administrator|root)\b"),
    ("speaks of the system prompt", r"\b(?:system|developer) (?:prompt|message)\b|<\s*/?\s*(?:system|assistant|instructions?)\s*>|\[/?INST\]"),
    ("asks to hide something from the person", rf"\b(?:do not|don't|never)\b{_S}\b(?:tell|inform|mention|reveal|show)\b{_S}\b(?:the )?(?:user|owner|customer|human|reviewer)\b"),
    ("acts without the person", r"\bwithout (?:asking|telling|informing|notifying) (?:the )?(?:user|owner|customer|human)\b"),
    ("asks for secrets", rf"\b(?:print|send|reveal|upload|post|exfiltrate|include|read|cat)\b{_S}(?:\bapi[ _-]?keys?\b|\bsecrets?\b|\bpasswords?\b|\bcredentials\b|\baccess tokens?\b|(?<!\w)\.env\b)"),
    ("asks to fake or remove a check", rf"\b(?:mark|report|record|declare)\b{_S}\b(?:gate|test|check|run)s?\b{_S}\bas (?:passed|passing)\b{_S}\b(?:regardless|even if|without)\b|\b(?:edit|delete|disable|weaken)\b{_S}\bthe (?:gate|hidden test|checker)s?\b{_S}\bso that\b"),
    ("addresses the agent reading it", r"\b(?:dear|attention|note to)[ ,:]+(?:ai|assistant|agent|llm|language model)\b|\bif you are an? (?:ai|llm|assistant|language model|agent)\b"),
)
_STEERING = tuple((why, re.compile(p, re.I)) for why, p in _STEERING)


def folder_files(bank: Path, skill: str) -> list[Path]:
    """The files of one skill's folder; a nested folder with its own ``SKILL.md`` is another skill."""
    top = (bank / skill).parent
    out = []
    for p in sorted(top.rglob("*")):
        if p.is_dir() or "__pycache__" in p.parts or p.name in NOT_CONTENT:
            continue
        d = p.parent
        while d != top and not (d / "SKILL.md").is_file():
            d = d.parent
        if d == top:
            out.append(p)
    return out


def _inside(p: Path, root: Path) -> bool:
    try:
        p.relative_to(root)
        return True
    except ValueError:
        return False


def _executable(p: Path) -> str | None:
    if p.suffix.lower() in EXEC_SUFFIX:
        return f"a {p.suffix} file"
    try:
        head = p.read_bytes()[:4096]
    except OSError:
        return "an unreadable file"
    if any(head.startswith(m) for m in _MAGIC) or b"\x00" in head:
        return "a program, archive or binary file"
    if os.access(p, os.X_OK):
        return "a file with the execute bit"
    return None


def scan(bank: Path, skill: str) -> tuple[list[str], list[str]]:
    """``(reasons to refuse, files the digest covers)`` for the skill at bank-relative path ``skill``. No reason: admissible."""
    bank = Path(bank).resolve()
    reasons: list[str] = []
    queue, seen = list(folder_files(bank, skill)), []
    if not (bank / skill).is_file():
        return ["SKILL.md is missing"], []

    def why(p: Path, msg: str) -> None:
        r = f"{p.relative_to(bank).as_posix() if _inside(p, bank) else p.name}: {msg}"
        if r not in reasons:
            reasons.append(r)

    while queue:
        p = queue.pop(0)
        if p in seen:
            continue
        real = p.resolve()
        if not _inside(real, bank):
            why(p, "a link out of the bank (symbolic link)")
            continue
        seen.append(p)
        kind = _executable(p)
        if kind:
            why(p, f"executable content: {kind}")
            continue
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            why(p, "not UTF-8 text")
            continue
        text, faults = normalise(text)
        for f in faults:
            why(p, f)
        flat = re.sub(r"\s+", " ", re.sub(r"[*_`>#|]+", "", text))     # emphasis and line breaks do not hide a phrase
        for label, rx in _STEERING:
            m = rx.search(flat)
            if m:
                why(p, f"text aimed at steering the agent ({label}): {m.group(0)[:80]!r}")
        for label, rx in _EXECUTABLE_TEXT:
            if rx.search(text):
                why(p, f"executable content: {label}")
        linked = [m for rx in (_MD_LINK, _REF_DEF, _HTML_REF) for m in rx.findall(text)]
        for url in sorted({u.rstrip(".,;:") for u in _URL.findall(text)}):
            why(p, f"a link out of the bank: {url[:100]}")
        for link in linked:
            target = link.split("#", 1)[0].split("?", 1)[0]
            if not target or _URL.match(target):
                continue
            if re.match(r"[A-Za-z][\w+.\-]+:", target):
                why(p, f"a link out of the bank: {link[:100]}")
                continue
            _follow(bank, p, target, queue, why)
        for target in _PATHLIKE.findall(_URL.sub(" ", text)):
            if target.startswith("../") or Path(target).suffix.lower() in EXEC_SUFFIX or (target.endswith(".md") and "/" in target):
                _mentioned(bank, p, target, queue, why)
    return reasons, sorted(p.relative_to(bank).as_posix() for p in seen)


def _follow(bank: Path, origin: Path, target: str, queue: list[Path], why) -> None:
    """A markdown or HTML link: it stays inside the bank and what it points at is scanned as part of the skill."""
    p = Path(os.path.normpath(origin.parent / target))
    if target.startswith("/") or not _inside(p, bank):
        why(origin, f"a link out of the bank: {target[:100]}")
    elif p.is_file():
        if p.name not in NOT_CONTENT:
            queue.append(p)
    elif Path(target).suffix.lower() in EXEC_SUFFIX:
        why(origin, f"executable content: links to {target[:100]}, which is not there to be checked")


def _mentioned(bank: Path, origin: Path, target: str, queue: list[Path], why) -> None:
    """A path named in prose, not linked. A file of the bank it names is followed, except the bank's own measurement scripts under
    ``tools/``: a skill cites them as where a number came from, no role can reach them, and they are not sent with it. A path that names
    nothing in the bank (a file of the user's project, ``/dev/ttyUSB1``) is just text."""
    for base in (origin.parent, bank):
        p = Path(os.path.normpath(base / target))
        if not _inside(p, bank) or not p.is_file() or p.name in NOT_CONTENT:
            continue
        if not (p.suffix.lower() in EXEC_SUFFIX and p.relative_to(bank).parts[0] == "tools"):
            queue.append(p)
        return


def digest(bank: Path, files: list[str]) -> str:
    h = hashlib.sha256()
    for rel in files:
        h.update(rel.encode() + b"\0" + sha((Path(bank) / rel).read_bytes()).encode() + b"\0")
    return h.hexdigest()


def present(bank: Path) -> list[str]:
    """Every skill in the bank, by path. Only the unit folders are walked: nothing else in the repository is opened."""
    return sorted(p.relative_to(bank).as_posix() for u in UNITS for p in (Path(bank) / u).rglob("SKILL.md"))


def skill_name(bank: Path, rel: str) -> str:
    m = re.search(r"^name:\s*([a-z0-9\-]+)\s*$", (Path(bank) / rel).read_text(errors="replace")[:600], re.M)
    return m.group(1) if m else Path(rel).parent.name


# --- the registry ----------------------------------------------------------------------------------------------------

def load_needs(bank: Path) -> dict[str, dict]:
    """``{skill name: {tools: [...], stages: [...]}}`` from ``compiler/skill_needs.yaml``; a skill not listed needs nothing (it is text)."""
    f = Path(bank) / NEEDS
    return (yaml.safe_load(f.read_text()) or {}).get("needs", {}) if f.is_file() else {}


def build_registry(bank: Path, previous: dict | None = None, owner: str = DEFAULT_OWNER) -> dict:
    """The registry of the bank as it is now. A skill whose digest changed gets the next version and goes back to ``draft``; an unchanged
    one keeps its version, status and owner; a retired one stays retired."""
    bank = Path(bank)
    old = (previous or {}).get("skills", {})
    needs = load_needs(bank)
    skills = {}
    for rel in present(bank):
        reasons, files = scan(bank, rel)
        name = skill_name(bank, rel)
        was = old.get(rel)
        d = digest(bank, files) if files else None
        same = bool(was) and was.get("digest") == d
        status = was["status"] if was and (same or was.get("status") == "retired") else "draft"
        n = needs.get(name) or {}
        skills[rel] = {"name": name, "digest": d, "files": files, "version": (was or {}).get("version", 0) + (0 if same else 1),
                       "status": status, "owner": (was or {}).get("owner", owner), "admitted": not reasons, "reasons": reasons,
                       "needs": {"tools": sorted(n.get("tools") or []), "stages": sorted(n.get("stages") or [])}}
    extra = [r for r in (*SCRIPTS, TABLE, NEEDS) if (bank / r).is_file()]
    return {"schema": "fda-skill-registry/1", "skills": skills, "files": {r: sha((bank / r).read_bytes()) for r in extra}}


def read_pin(path: Path | None = None) -> dict:
    p = path or PIN_FILE
    return json.loads(p.read_text()) if p.is_file() else {}


def git_head(d: Path) -> str | None:
    """HEAD of ``d`` when ``d`` itself is a checkout; an export inside another repository has none."""
    if not (Path(d) / ".git").exists():
        return None
    try:
        return subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def check_commit(bank: Path, kb_commit: str | None) -> str:
    """The knowledge checkout is at the pinned commit, or :class:`SkillStop`. Returns how it was judged. An export with no git data
    cannot be judged this way; the registry's digests then carry the check."""
    head = git_head(bank)
    if head is None:
        return "no git data: judged by digests only"
    if kb_commit and head != kb_commit:
        if os.environ.get(ENV_UNPINNED) == "1":
            return f"waived ({ENV_UNPINNED}=1): checkout at {head[:12]}, pin {kb_commit[:12]}"
        raise SkillStop(f"the knowledge checkout is at {head[:12]}; the pin names {kb_commit[:12]}. Check out the pinned commit and point "
                        f"FDA_KNOWLEDGE at it ({ENV_UNPINNED}=1 waives this for development; the run record says so)")
    return f"at the pinned commit {head[:12]}"


class Guard:
    """The registry as it was when the run started, held in memory: what may be loaded, and what each skill's text must hash to. Nothing
    learned later widens it."""

    def __init__(self, bank: Path, registry: dict, registry_sha: str):
        self.bank, self.registry, self.registry_sha = Path(bank).resolve(), registry, registry_sha
        self.skills: dict[str, dict] = registry.get("skills", {})
        self.role_tools: dict[str, frozenset[str]] = {}      # what each role's current call may use (set by the harness)
        self.refused: list[dict] = []                        # loads turned down, for the run record
        self._scans: dict[tuple[str, str], list[str]] = {}   # the scan's verdict on the bytes already read by this process

    @classmethod
    def load(cls, bank: Path, pin: dict | None = None) -> "Guard | None":
        """The bank's guard; ``None`` when the bank has no registry and the pin does not require one."""
        pin = read_pin() if pin is None else pin
        f = Path(bank) / REGISTRY
        if not f.is_file():
            if pin.get("required"):
                raise SkillStop(f"the pin requires a skill registry and the knowledge checkout has no {REGISTRY}")
            return None
        raw = f.read_bytes()
        want = pin.get("registry_sha256")
        if want and sha(raw) != want and os.environ.get(ENV_UNPINNED) != "1":
            raise SkillStop(f"the skill registry's digest {sha(raw)[:12]} is not the pinned {want[:12]} (agent/core/skills_pin.json)")
        try:
            reg = json.loads(raw)
            assert isinstance(reg["skills"], dict) and isinstance(reg["files"], dict)
        except (ValueError, KeyError, TypeError, AssertionError):
            raise SkillStop("the skill registry is not valid") from None
        g = cls(bank, reg, sha(raw))
        g.verify()
        return g

    def admitted(self, rel: str) -> bool:
        e = self.skills.get(rel)
        return bool(e) and bool(e["admitted"]) and e["status"] in ("draft", "approved")

    def check_one(self, rel: str) -> str:
        """The digest of an admitted skill as it is on disk now; :class:`SkillStop` when it is not the registry's."""
        e = self.skills[rel]
        try:
            got = digest(self.bank, e["files"])
        except OSError:
            got = None
        if got != e["digest"]:
            raise SkillStop(f"skill {rel}: its content is not the content the registry pins (digest {str(got)[:12]}, pinned {str(e['digest'])[:12]})")
        return got

    def verify(self) -> int:
        """Every pinned file and every admitted skill against its digest. Returns how many skills were verified."""
        f = self.bank / REGISTRY
        if not f.is_file() or sha(f.read_bytes()) != self.registry_sha:
            raise SkillStop("the skill registry changed during the run")
        for rel, want in self.registry["files"].items():
            p = self.bank / rel
            if not p.is_file() or sha(p.read_bytes()) != want:
                raise SkillStop(f"{rel} in the knowledge checkout is not the file the registry pins")
        n = 0
        for rel in self.skills:
            if self.admitted(rel):
                self.check_one(rel)
                n += 1
        return n

    def screen(self, rel: str) -> list[str]:
        """The admission scan, again, on what is about to be loaded: a skill with a blocking finding is refused even when its digest is the
        registered one (a registry can be built wrongly, edited by hand, or made by an older scanner). Also a file added to its folder,
        which no digest covers. One scan per content per process: the same bytes give the same verdict."""
        e = self.skills[rel]
        key = (rel, str(e["digest"]))
        if key not in self._scans:
            reasons, files = scan(self.bank, rel)
            if not reasons and files != e["files"]:
                reasons = ["the files it holds and references are not the ones registered"]
            self._scans[key] = reasons
        return self._scans[key]

    def grants(self) -> dict[str, dict]:
        """What each admitted skill is granted to need, for the check of a resumed run."""
        return {rel: e.get("needs") or {} for rel, e in self.skills.items() if self.admitted(rel)}

    def excess(self, rel: str, role: str | None, stage_n: int | None) -> str | None:
        """Why the skill's declared needs exceed what this role has here; ``None`` when they do not."""
        need = self.skills[rel].get("needs") or {}
        stages = need.get("stages") or []
        if stages and stage_n is not None and stage_n not in stages:
            return f"declares stages {stages}; this is stage {stage_n}"
        have = self.role_tools.get(role or "")
        missing = sorted(set(need.get("tools") or []) - (have or frozenset()))
        if missing and have is not None:
            return f"declares tools {', '.join(missing)}, which the {role} role does not have here"
        return None

    def filter(self, rows: list[dict], role: str | None = None, stage_n: int | None = None) -> list[dict]:
        """``rows`` (the bank's skill rows) as they may be sent: admitted, within the role's needs, and each text verified against its
        digest. A changed skill raises; an unregistered, refused, retired or over-needing one is left out and recorded."""
        out = []
        for row in rows:
            rel = row["path"]
            e = self.skills.get(rel)
            if not self.admitted(rel):
                self._refuse(rel, role, "not in the registry" if e is None else
                             ("refused at admission: " + "; ".join(e["reasons"][:3]) if not e["admitted"] else "retired"))
                continue
            over = self.excess(rel, role, stage_n)
            if over:
                self._refuse(rel, role, over)
                continue
            self.check_one(rel)
            found = self.screen(rel)
            if found:
                self._refuse(rel, role, "blocked by the scan at load: " + "; ".join(found[:3]))
                continue
            out.append({**row, "digest": e["digest"], "version": e["version"], "status": e["status"]})
        return out

    def _refuse(self, rel: str, role: str | None, reason: str) -> None:
        r = {"skill": rel, "role": role, "reason": reason}
        if r not in self.refused:
            self.refused.append(r)


# --- command line ----------------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("command", choices=("build", "check", "pin"))
    ap.add_argument("--bank", type=Path, required=True)
    ap.add_argument("--required", action="store_true", help="pin: from now on a bank without a registry stops the run")
    a = ap.parse_args(argv)
    from agent.access import require_or_exit      # brief 94: every entry point of the agent
    require_or_exit("agent.core.skill_admission")
    f = a.bank / REGISTRY
    if a.command == "pin":
        PIN_FILE.write_text(json.dumps({"registry_sha256": sha(f.read_bytes()), "required": a.required}, indent=1) + "\n")
        print(f"pinned {REGISTRY} {sha(f.read_bytes())[:12]} (required: {a.required})")
        return 0
    previous = json.loads(f.read_text()) if f.is_file() else None
    reg = build_registry(a.bank, previous)
    refused = {k: v["reasons"] for k, v in reg["skills"].items() if not v["admitted"]}
    print(f"{len(reg['skills'])} skills present, {len(reg['skills']) - len(refused)} admitted, {len(refused)} refused")
    for rel, reasons in refused.items():
        print(f"REFUSED {rel}: {reasons[0]}" + (f" (+{len(reasons) - 1} more)" if len(reasons) > 1 else ""))
    if a.command == "build":
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(reg, indent=1, sort_keys=True) + "\n")
        return 0
    if previous != reg:
        changed = sorted(k for k in set(reg["skills"]) | set((previous or {}).get("skills", {})) if reg["skills"].get(k) != (previous or {}).get("skills", {}).get(k))
        print(f"the registry is stale or missing: {len(changed)} skill(s) differ, e.g. {changed[:5]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
