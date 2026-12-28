"""Brief 455: an endless monitor process may hold a bounded inner loop. Its ``break`` leaves the inner loop, not the monitor."""

import pytest

from agent.core.cocotb_lint import unbounded_waits

INNER = """
async def _monitor(dut):
    while True:
        await RisingEdge(dut.valid)
        for _ in range(9):
            if dut.valid.value != 1:
                break
            await FallingEdge(dut.clk)
        assert dut.valid.value != 1
"""


def found(tmp_path, src: str) -> int:
    (tmp_path / "b.py").write_text(src)
    return len(unbounded_waits(tmp_path / "b.py"))


def test_a_break_of_an_inner_loop_does_not_end_the_monitor(tmp_path) -> None:
    assert found(tmp_path, INNER) == 0


@pytest.mark.parametrize("old,new", [
    ("        assert dut.valid.value != 1\n", "        if dut.done.value:\n            break\n"),          # someone waits for this loop
    ("                break\n", "                return\n"),
    ("        assert dut.valid.value != 1\n", "        else:\n            break\n"),
])
def test_a_loop_that_can_be_left_still_needs_a_bound(tmp_path, old: str, new: str) -> None:
    assert INNER.count(old) == 1
    assert found(tmp_path, INNER.replace(old, new)) == 1


def test_an_inner_wait_without_a_bound_is_still_refused(tmp_path) -> None:
    assert found(tmp_path, "async def m(dut):\n    while True:\n        while dut.v.value == 1:\n            await FallingEdge(dut.clk)\n") == 1
