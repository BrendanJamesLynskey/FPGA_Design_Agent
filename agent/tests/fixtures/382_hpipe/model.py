"""Behavioural model of hpipe: what comes out for a list of accepted bytes."""


class Model:
    def __init__(self, **parameters):
        self.reset()

    def reset(self):
        self.acc, self.n, self.seq, self.count = 0, 0, 0, 0

    def step(self, inputs=None):
        """``inputs``: {'data': byte} for an accepted byte, else {}. Returns {'word': w} when a result is due."""
        if not inputs or "data" not in inputs:
            return {}
        self.count = (self.count + 1) % 256
        self.acc += 2 * inputs["data"]
        self.n += 1
        if self.n < 4:
            return {}
        word = (self.seq << 11) | self.acc
        self.seq, self.acc, self.n = (self.seq + 1) % 32, 0, 0
        return {"word": word}
