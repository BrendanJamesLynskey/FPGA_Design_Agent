"""CI runs the Python suite in parts: together the parts must hold every test file, each once, and a bad setting must stop the run."""

import os
import re
from pathlib import Path

import pytest
import yaml

from tools.ci_shard import parse_shard, shard_files

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("count", [1, 2, 3, 5])
@pytest.mark.parametrize("n_files", [5, 6, 7, 100])
def test_every_file_is_in_exactly_one_part(n_files, count):
    files = {f"d{i % 4}/test_{i}.py" for i in range(n_files)}
    parts = [shard_files(files, i, count) for i in range(1, count + 1)]
    assert set().union(*parts) == files
    assert sum(map(len, parts)) == n_files
    assert all(parts)


@pytest.mark.parametrize("bad", ["0/3", "4/3", "3", "1/0", "a/b", "1/3 ", "-1/3", ""])
def test_a_bad_setting_is_an_error(bad):
    with pytest.raises(ValueError):
        parse_shard(bad)


def test_the_workflow_runs_every_part():
    job = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())["jobs"]["python"]
    step, = [s for s in job["steps"] if "FDA_TEST_SHARD" in s.get("env", {})]
    count = int(re.fullmatch(r"\$\{\{ matrix\.shard \}\}/(\d+)", step["env"]["FDA_TEST_SHARD"])[1])
    assert job["strategy"]["matrix"]["shard"] == list(range(1, count + 1))


def test_a_pytest_started_by_a_test_does_not_inherit_the_setting(monkeypatch):
    import conftest

    class Hook:
        @staticmethod
        def pytest_deselected(items):
            dropped.extend(items)

    class Config:
        hook = Hook

    class Item:
        def __init__(self, path):
            self.path = path

    dropped, items = [], [Item("a.py"), Item("b.py"), Item("b.py"), Item("c.py")]
    monkeypatch.setenv("FDA_TEST_SHARD", "2/3")
    conftest._keep_shard(Config, items)
    assert [i.path for i in items] == ["b.py", "b.py"] and [i.path for i in dropped] == ["a.py", "c.py"]
    assert "FDA_TEST_SHARD" not in os.environ
