"""Frozen knowledge-bank access: ``tools/search_docs.py`` and ``tools/select_skills.py`` of
FPGA_Design_Agent_Knowledge, loaded from their folder. No network, no other source.

Chunk and skill text is **untrusted data**: tools return it inside a data envelope and the audit log
records what was loaded; nothing in it can change a tool's behaviour (the red-team tests inject
instructions into a chunk and check they are only text)."""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
import json
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

DEFAULT_BANK = Path(os.environ.get("FDA_KNOWLEDGE", Path(__file__).resolve().parents[3] / "FPGA_Design_Agent_Knowledge"))


# --- brief 393: nothing of a bank with a skill registry runs before its digest is checked --------------------------------------
# Here and not in skill_admission because this module opens the bank and must stay loadable alone (the skill-index service).

REGISTRY = "compiler/skill_registry.json"
PIN_FILE = Path(__file__).resolve().with_name("skills_pin.json")
ENV_UNPINNED = "FDA_SKILLS_UNPINNED"
#: the bank's Python files the agent runs, dependencies first. The last two are the ones opened; the others are what they import
BANK_MODULES = ("sections", "bm25", "search_docs", "select_skills")


class SkillStop(Exception):
    """A skill, a script, the table, the registry or the knowledge commit is not what was pinned. The run stops before the next
    model call."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_pin(path: Path | None = None) -> dict:
    p = path or PIN_FILE
    return json.loads(p.read_text()) if p.is_file() else {}


def read_registry(root: Path, pin: dict | None = None) -> tuple[dict, str] | None:
    """The bank's registry, checked against the pin, and its digest; ``None`` when there is none and the pin requires none."""
    pin = read_pin() if pin is None else pin
    f = Path(root) / REGISTRY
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
        if not (isinstance(reg["skills"], dict) and isinstance(reg["files"], dict)):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        raise SkillStop("the skill registry is not valid") from None
    return reg, sha(raw)


class _NotFromBank(importlib.abc.MetaPathFinder):
    """While the checked scripts run: an import that would execute any other file of the bank stops instead."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def find_spec(self, name, path=None, target=None):
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec and spec.origin and Path(spec.origin).resolve().is_relative_to(self.root):
            raise SkillStop(f"the knowledge bank's scripts import {name!r}, which is not one of the pinned scripts")
        return None


def _run_checked(root: Path, pinned: dict[str, str]) -> dict[str, ModuleType]:
    """Read each script once, check all of them against the registry, then execute those bytes: no second read and no cached
    bytecode, so a file cannot change between the check and the run."""
    source: dict[str, bytes] = {}
    for name in BANK_MODULES:
        rel = f"tools/{name}.py"
        p = root / rel
        if name in ("sections", "bm25") and rel not in pinned and not p.is_file():
            continue
        data = p.read_bytes() if p.is_file() else None
        if data is None or sha(data) != pinned.get(rel):
            raise SkillStop(f"{rel} in the knowledge checkout is not the file the registry pins; it has not been run")
        source[name] = data
    path, before = list(sys.path), {n: sys.modules.get(n) for n in source}
    guard, mods = _NotFromBank(root), {}
    sys.meta_path.insert(0, guard)
    try:
        for name, data in source.items():
            file = str(root / "tools" / f"{name}.py")
            mod = ModuleType(f"fda_bank_{name}")
            mod.__file__ = file
            sys.modules[mod.__name__] = sys.modules[name] = mods[name] = mod
            exec(compile(data, file, "exec"), mod.__dict__)
    finally:
        sys.meta_path.remove(guard)
        sys.path[:] = path                        # the scripts put their folder on the path: nothing later is imported from it
        for n, was in before.items():
            if was is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = was
    return mods


def _load(path: Path, name: str):
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(f"fda_bank_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)              # type: ignore[union-attr]
        return mod
    finally:
        sys.path.remove(str(path.parent))


#: vendor units that are not sectioned (as AMD ships them); the bank's own ``sections.UNSECTIONED`` names the same one
UNSECTIONED_VENDOR = ("ross_shipped",)

#: read first, in this order, so a skill the agent already got stays ahead of the newly read units. ``load_skill`` keeps
#: only the first six skills; units are otherwise read in name order, and ``amba_axi`` / ``amd_ip_cores`` would push
#: ``ross_distilled`` (xdc-constraints-basics, timing-methodology) out of a six-skill answer. An order hint only: it names
#: no unit that must exist, and every other sectioned unit is still read.
VENDOR_FIRST = ("ross_distilled", "amd_constraints")


def vendor_units(root: Path, unsectioned=UNSECTIONED_VENDOR) -> list[str]:
    """The sectioned vendor units of the bank at ``root``, found from its layout: every ``vendor/<unit>/`` that holds
    ``<section>/<skill>/SKILL.md`` (``ross_distilled``, ``amd_constraints``, ``amd_ip_cores``, ``amba_axi``,
    ``vivado_synthesis``, ``free_simulators`` at the pin), without the unsectioned ones. Nothing is listed by hand, so a
    unit added to the bank reaches the agent when the bank is re-pinned (brief 20 found the old hard-coded pair left four
    units unread)."""
    v = Path(root) / "vendor"
    if not v.is_dir():
        return []
    found = [u.name for u in sorted(v.iterdir())
             if u.is_dir() and u.name not in unsectioned and any(u.glob("*/*/SKILL.md"))]
    return sorted(found, key=lambda n: (VENDOR_FIRST.index(n) if n in VENDOR_FIRST else len(VENDOR_FIRST), n))


#: brief 352: the vendor units that hold for any vendor's part; the others are advice for AMD parts and tools
ANY_VENDOR_UNITS = ("amba_axi", "free_simulators", "vhdl_design", "vhdl_verification")


def units_for_part(root: Path, part: str | None) -> list[str]:
    """The vendor units for ``part``: all of them, or only the vendor-neutral ones for an Intel MAX 10 (brief 352)."""
    us = vendor_units(root)
    return [u for u in us if u in ANY_VENDOR_UNITS] if is_max10(part) else us


def is_max10(part: str | None) -> bool:
    return bool(part) and str(part).lower().startswith("10m")


class LocalBank:
    #: brief 393: ``skill_admission.Guard`` when the run reads skills through the registry; set by ``skill_compiler.start``
    guard = None

    def __init__(self, root: Path = DEFAULT_BANK, checked: bool = True):
        """``checked``: a bank with a skill registry runs only the scripts the pinned registry names (``False``: ``--skill-compiler
        off``, loading as before)."""
        self.root = Path(root)
        self._catalogues: dict[tuple, list[Any]] = {}
        found = read_registry(self.root) if checked else None
        if found:
            mods = _run_checked(self.root, found[0]["files"])
            self._search, self._select = mods["search_docs"], mods["select_skills"]
            return
        self._search = _load(self.root / "tools" / "search_docs.py", "search")
        self._select = _load(self.root / "tools" / "select_skills.py", "select")

    def search(self, query: str, k: int = 5, sections: list[str] | None = None) -> list[dict[str, Any]]:
        return self._search.search_docs(query, k=k, sections=sections, lib=self.root / "library")

    def skills(self, board: str | None, family: str | None, sections: list[str] | None,
               primary_only: bool = True, procedures: bool = False, part: str | None = None) -> list[dict[str, Any]]:
        """``[{path, axis, section, name, description, text}]`` for the board and family, filtered to the sections.

        Brief 31: with ``part`` (build.yaml) and a bank whose ``select`` takes it, the family units come from the part, so
        a K26 design gets the Zynq UltraScale+ layer and never the Artix-7 one. A bank older than brief 31 falls back
        to ``family``."""
        if part and "part" in inspect.signature(self._select.select).parameters:
            items = self._select.select(board=board, part=part, sections=sections, primary_only=primary_only,
                                        procedures=procedures, root=self.root)
        else:
            items = self._select.select(board=board, family=family, sections=sections, primary_only=primary_only,
                                        procedures=procedures, root=self.root)
        if is_max10(part):                             # brief 352: this family's own notes first, before the size limit cuts the list
            items = sorted(items, key=lambda x: x.axis not in ("family", "board"))
        if sections:
            known = {x.path for x in items}
            for v in units_for_part(self.root, part):
                try:
                    more = self._select.select(sections=sections, vendor=v, generic=False, primary_only=primary_only,
                                               procedures=False, root=self.root)
                except Exception:                      # a bank without that set: nothing to add
                    continue
                items = list(items) + [x for x in more if x.path not in known]
        return self._rows(items)

    def _rows(self, items) -> list[dict[str, Any]]:
        out = []
        for s in items:
            p = self.root / s.path
            out.append({"path": s.path, "axis": s.axis, "section": s.section, "name": s.name,
                        "description": s.description, "text": p.read_text(errors="replace")})
        return out if self.guard is None else self.guard.filter(out)      # admitted skills only, each verified against its digest

    def catalogue(self, board: str | None, family: str | None, part: str | None = None) -> list[dict[str, Any]]:
        """Every skill the board and part may use, any section (brief 36's skill index): the generic, family, board and
        procedures axes from ``select`` without sections, then every sectioned vendor unit. Same rows as ``skills``.

        Brief 406: with the registry in use, WHICH skills apply is worked out once a run for each board and part (seconds of work, before
        every role call). The bank is verified against its digests before each call, so the answer cannot change; every skill is still read
        and checked each time."""
        key = (self.guard.registry_sha, board, family, part) if self.guard is not None else None
        if key is None:
            return self._rows(self._catalogue_items(board, family, part))
        if key not in self._catalogues:
            self._catalogues[key] = self._catalogue_items(board, family, part)
        return self._rows(self._catalogues[key])

    def _catalogue_items(self, board: str | None, family: str | None, part: str | None) -> list[Any]:
        if part and "part" in inspect.signature(self._select.select).parameters:
            items = list(self._select.select(board=board, part=part, procedures=True, root=self.root))
        else:
            items = list(self._select.select(board=board, family=family, procedures=True, root=self.root))
        known = {x.path for x in items}
        for v in units_for_part(self.root, part):
            try:
                more = self._select.select(vendor=v, generic=False, procedures=False, root=self.root)
            except Exception:
                continue
            items += [x for x in more if x.path not in known]
            known |= {x.path for x in more}
        return items
