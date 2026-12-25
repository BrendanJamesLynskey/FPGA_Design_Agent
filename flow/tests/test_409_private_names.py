"""Brief 409: some names must not appear in any tracked text file of this public repository. They are held as salted
hashes so that the scan does not print them. A hit reports the file and line, never the word.

To add a name: hash its letter runs, lower case and joined by one space, with `_h` below, and add the first run's hash to STARTS."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SALT = "fda-private-names-409:"
BANNED = {
    "f92948cdb784553295fcd6fa15062cba58cf8524eb4e20ef8aac134961aa3456",
    "d31025792e9e6fecc24aecc564a80de05c4942ae84d198fd821ebe08bd9be38f",
    "1044e06b834f4c8ef55f77a5127e4ffa36312623056647860652fda7717d5b8f",
    "e4f865393969a57839301e345a5510a172f845da1ce9dfbd2f51672189184fa2",
}
STARTS = {
    "f92948cdb784553295fcd6fa15062cba58cf8524eb4e20ef8aac134961aa3456",
    "d31025792e9e6fecc24aecc564a80de05c4942ae84d198fd821ebe08bd9be38f",
    "d11ba18b267bec299ae3946d6d974ca32bd21efcd937c1c7c010897b48d06f11",
    "e4f865393969a57839301e345a5510a172f845da1ce9dfbd2f51672189184fa2",
}
RUN = re.compile(r"[a-z]+")


def _h(phrase: str) -> str:
    return hashlib.sha256((SALT + phrase).encode()).hexdigest()


def hits(text: str, banned: set[str], starts: set[str], seen: dict[str, str]) -> list[int]:
    """Line numbers on which a banned phrase begins. A phrase is one letter run, or up to three joined by one space:
    `starts` holds the hashes of first words, so that longer phrases are only hashed where one of them could begin."""
    low = text.lower()
    first = set()
    for word in set(RUN.findall(low)):
        if word not in seen:
            seen[word] = _h(word)
        if seen[word] in starts:
            first.add(word)
    if not first:
        return []
    out = []
    for number, line in enumerate(low.split("\n"), 1):
        words = RUN.findall(line)
        for i, word in enumerate(words):
            if word in first and any(_h(" ".join(words[i:i + n])) in banned for n in (1, 2, 3)):
                out.append(number)
                break
    return out


def test_the_scan_finds_a_planted_phrase():
    banned, starts = {_h("zebra quince lantern")}, {_h("zebra")}
    assert hits("one\nsee Zebra_Quince-Lantern/x.py here\n", banned, starts, {}) == [2]
    assert hits("zebra quince\nlantern\n", banned, starts, {}) == []


def test_no_private_name_in_any_tracked_text_file():
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    seen: dict[str, str] = {}
    found = []
    for name in filter(None, names):
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:2000]:
            continue
        found += [f"{name}:{n}" for n in hits(data.decode("utf-8", "replace") + "\n" + name, BANNED, STARTS, seen)]
    assert not found, "a private name is in: " + ", ".join(found[:40])
