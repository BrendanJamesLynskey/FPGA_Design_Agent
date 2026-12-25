"""The captures of the debug build (brief 376's rehearsal: read by the dry check, never run)."""

CAPTURES: list = [
    {"name": "first_byte", "condition": "AND", "position": 16, "compares": {"uart_rx_pin": 0}},
]


def restore(sh):
    """Nothing to put back: the console holds no state a capture changes."""
