"""The path jail's policy for the library blocks that ``--reuse on`` copied into a design (brief 386): frozen for every role."""

from __future__ import annotations

import re
from pathlib import Path

from agent.core import managed as M
from flow import reuse


def policy(design: Path):
    """The path jail's policy for a design with copied blocks: they are frozen (agent.core.managed.ManagedPolicy), and no other file
    may declare one of their modules. None when the design has no copies. No project.yaml is involved."""
    design = Path(design).resolve()
    rec = reuse.load_record(design)
    if not rec.get("files"):
        return None

    class ReusePolicy(M.ManagedPolicy):
        def mounts(self) -> list[Path]:
            """Brief 465: what a container runner mounts read-only: the frozen copies, and the library entries they came from. Without the
            entries the re-test has no bench there, and the standards scan cannot tell a genuine copy from the design's own file."""
            return [*self.protected_files(), *reuse.library_paths(rec)]

        def check_build(self, cfg: dict) -> None:            # the build file is checked by the stage-2 gate, globs and all
            root = self.project.design.parent.parent
            frozen = {(self.project.design / r).resolve() for r in rec["files"]}
            for g in cfg.get("sources") or []:
                for p in sorted(root.glob(str(g))):
                    if p.resolve() not in frozen and p.suffix in (".v", ".sv") and p.is_file():
                        self._no_shadow(str(g), p.read_text(errors="replace"))

    comps = []
    for rel, f in rec["files"].items():
        text = re.sub(r"//[^\n]*|/\*.*?\*/", "", (design / rel).read_text(errors="replace"), flags=re.S) if (design / rel).is_file() else ""
        for mod in re.findall(r"^\s*module\s+(\w+)", text, re.M) or [Path(rel).stem]:
            comps.append(M.Component(name=f"reused_{mod}", ownership="frozen", level="rtl", paths=[rel], module=mod,
                                     description=f"library entry {f['entry']}"))
    pol = ReusePolicy(M.Project(name=design.name, top="reuse", components=comps, design=design, agent_may_write_waivers=True))
    pol.snapshot()
    return pol
