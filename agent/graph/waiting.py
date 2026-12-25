"""The record of a run that waits for a person (brief 395): one file, written in one step, before the run stops to ask.

``<run>/waiting.json`` holds the history entry of the visit that waits and the status ``waiting``, together with the bitstream hashes that
were shown. It is replaced with one rename, so a process killed at any moment leaves either the whole record or none; LangGraph's checkpoint
stays the truth for where the run goes on. An approval of the programming pause binds to the hashes of this record, not to whatever is in
the build folder when the answer arrives. ``FDA_WAITING_RECORD=0`` turns it off.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

FILE = "waiting.json"
SWITCH = "FDA_WAITING_RECORD"


def enabled() -> bool:
    return os.environ.get(SWITCH) != "0"


def read(run_dir: Path) -> dict[str, Any] | None:
    try:
        rec = json.loads((Path(run_dir) / FILE).read_text())
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) else None


def write_atomic(path: Path, text: str) -> None:
    """The whole text or the old file: write beside it, flush to disk, rename over it."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write(run_dir: Path, key: str, entry: dict[str, Any], hashes: dict[str, str] | None) -> None:
    """``key`` names this pause (stage and visit count); ``entry`` is the history entry as it stands while it waits. A failure to write is
    loud: a run must not stop to ask without saying that it did."""
    rec = {"status": "waiting", "key": key, "history_entry": entry, "bitstream_sha256": hashes, "written_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    Path(run_dir).mkdir(parents=True, exist_ok=True)
    write_atomic(Path(run_dir) / FILE, json.dumps(rec, indent=1, default=str))


def shown_hashes(run_dir: Path, key: str) -> dict[str, str] | None:
    """The hashes first shown at this pause, or None when this pause has no record yet."""
    rec = read(run_dir) if enabled() else None
    return rec.get("bitstream_sha256") if rec and rec.get("key") == key else None


def clear(run_dir: Path) -> None:
    (Path(run_dir) / FILE).unlink(missing_ok=True)
