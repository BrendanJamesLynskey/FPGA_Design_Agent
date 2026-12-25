"""The user's own requests (brief 388): typed or pasted in the page, saved OUTSIDE the repository, so git cannot see them.

``inputs/`` lies inside the repository, which may be public, so a request typed in the page does not go there. It goes to
``$FDA_REQUESTS_DIR`` or ``~/.local/share/fpga_design_agent/requests``, one folder per request: ``<name>/spec.md``. A directory inside the repository is
refused. The browser sends a **name** (lower-case letters, digits and underscores) and the text; it never sends or receives a path to read or write.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,39}")
MIN_CHARS, MAX_CHARS = 40, 8000
CTRL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]")


class OwnError(ValueError):
    """Refused; the message is the reason shown to the user."""


def base_dir() -> Path:
    env = os.environ.get("FDA_REQUESTS_DIR")
    return Path(env) if env else Path.home() / ".local" / "share" / "fpga_design_agent" / "requests"


def folder(root: Path, base: Path | None = None) -> Path:
    """The requests folder, refused when it is inside the repository (where git could see a request)."""
    d = (Path(base) if base else base_dir()).expanduser().resolve()
    r = Path(root).resolve()
    if d == r or r in d.parents:
        raise OwnError("the folder for your own requests is inside the repository, where it could be committed: set FDA_REQUESTS_DIR to a folder outside it")
    return d


def listing(root: Path, base: Path | None = None) -> list[dict[str, str]]:
    try:
        d = folder(root, base)
        names = sorted(p.name for p in d.iterdir() if NAME_RE.fullmatch(p.name) and p.is_dir() and not p.is_symlink() and (p / "spec.md").is_file())
    except (OSError, OwnError):
        return []
    return [{"name": n, "request_md": (d / n / "spec.md").read_text(errors="replace")[:MAX_CHARS]} for n in names]


def check(name: object, request: object) -> tuple[str, str]:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise OwnError("give the design a short name: lower-case letters, digits and underscores, starting with a letter (for example door_chime)")
    if not isinstance(request, str):
        raise OwnError("write the request in the box")
    body = CTRL.sub("", request.replace("\r\n", "\n").replace("\r", "\n")).strip()
    if len(body) < MIN_CHARS:
        raise OwnError(f"the request is too short to build from: write at least {MIN_CHARS} characters saying what the design must do")
    if len(body) > MAX_CHARS:
        raise OwnError(f"the request is {len(body)} characters; the limit is {MAX_CHARS}")
    return name, body + "\n"


def save(root: Path, name: object, request: object, base: Path | None = None) -> Path:
    """Write ``<folder>/<name>/spec.md`` (owner-only) and return it. The latest text under a name replaces the earlier one; a run keeps its own copy."""
    n, body = check(name, request)
    d = folder(root, base) / n
    if d.is_symlink() or (d / "spec.md").is_symlink():
        raise OwnError("that name is a link in the requests folder; choose another name")
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = d / "spec.md"
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(body)
    return f
