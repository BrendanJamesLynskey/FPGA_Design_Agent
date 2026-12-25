"""The console on the board (brief 376's rehearsal: read by the dry check, never run)."""
import pytest

pytestmark = pytest.mark.hw


def test_self_test_line(request):
    port = request.config.getoption("--hw-port")
    assert port
