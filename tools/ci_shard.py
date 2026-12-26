"""Which test files belong to which part of the suite, when CI runs it in parts (``FDA_TEST_SHARD``, read by the root ``conftest.py``)."""

from __future__ import annotations

import re
from collections.abc import Iterable


def parse_shard(value: str) -> tuple[int, int]:
    """``"2/3"`` -> ``(2, 3)``. Anything else is an error: a part that quietly ran nothing, or everything, would look like a pass."""
    m = re.fullmatch(r"([1-9]\d*)/([1-9]\d*)", value)
    if not m or int(m[1]) > int(m[2]):
        raise ValueError(f"FDA_TEST_SHARD must be 'part/parts', such as 2/3; got {value!r}")
    return int(m[1]), int(m[2])


def shard_files(files: Iterable[str], index: int, count: int) -> set[str]:
    """Part ``index`` (from 1) of ``count``: every ``count``-th file of the sorted list. The parts are disjoint and together hold every file."""
    return set(sorted(files)[index - 1::count])
