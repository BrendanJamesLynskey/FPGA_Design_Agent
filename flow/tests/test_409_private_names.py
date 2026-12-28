"""Brief 409: some names must not appear in any tracked text file of this public repository. The list is private, so it is not here in any form
(a hash of a short name is as good as the name): it is a file outside the repository, one phrase a line, named by ``FDA_PRIVATE_NAMES`` or at
``~/.config/fpga_design_agent/private_names.txt``. Without it the scan skips, as it does in CI, so it is run before a push on the machine that has
the list. A hit reports the file and line, never the word."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LIST = Path(os.environ.get("FDA_PRIVATE_NAMES") or Path.home() / ".config" / "fpga_design_agent" / "private_names.txt")
RUN = re.compile(r"[a-z]+")
#: the one public sentence the author has agreed to; only these exact words are passed over, so any other mention is still a hit
AGREED = "auto-FDE, by the same author, is an early prototype of a service that interviews an expert and builds a small, tested agent for one job. It has tried one FPGA job, with invented teams, and is not yet good enough to use."


def phrases(text: str) -> set[tuple[str, ...]]:
    """Each line's letter runs, lower case; blank lines and lines that start with ``#`` are left out."""
    return {tuple(RUN.findall(ln.lower())) for ln in text.splitlines() if RUN.search(ln.lower()) and not ln.lstrip().startswith("#")}


def hits(text: str, banned: set[tuple[str, ...]]) -> list[int]:
    """Line numbers on which a banned phrase stands, whatever joins its words (a space, an underscore, a dash, a slash)."""
    low = text.replace(AGREED, "").lower()               # the sentence stands on one line, so line numbers do not move
    out = set()
    for p in banned:
        if all(w in low for w in p):          # a plain search first: most files hold no phrase, and the expression is slow
            find = re.compile(r"(?<![a-z])" + r"[^a-z\n]+".join(p) + r"(?![a-z])")
            out |= {low.count("\n", 0, m.start()) + 1 for m in find.finditer(low)}
    return sorted(out)


def test_the_scan_finds_a_planted_phrase():
    banned = phrases("# a comment\nZebra quince lantern\n\nqzx\n")
    assert banned == {("zebra", "quince", "lantern"), ("qzx",)}
    assert hits("one\nsee Zebra_Quince-Lantern/x.py here\nthe QZX lane\n", banned) == [2, 3]
    assert hits("zebra quince\nlantern\nqzxy\n", banned) == []


def test_only_the_agreed_sentence_is_passed_over():
    banned = {("fde",)}
    assert hits(f"one\n<li>{AGREED}</li>\n", banned) == []
    assert hits(f"one\n{AGREED}\nthe " + "FD" + "E lane\n", banned) == [3]
    assert hits(AGREED.replace("invented", "real"), banned) == [1]


@pytest.mark.skipif(not LIST.is_file(), reason="the private list of names is not on this machine")
def test_no_private_name_in_any_tracked_text_file():
    banned = phrases(LIST.read_text())
    assert banned, "the private list of names is empty"
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    found = []
    for name in filter(None, names):
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:2000]:
            continue
        found += [f"{name}:{n}" for n in hits(data.decode("utf-8", "replace") + "\n" + name, banned)]
    assert not found, "a private name is in: " + ", ".join(found[:40])
