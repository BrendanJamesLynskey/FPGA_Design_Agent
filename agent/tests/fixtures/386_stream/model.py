"""Behavioural model of rstream: the word that each accepted byte gives."""


class Model:
    def __init__(self, **parameters):
        self.reset()

    def reset(self):
        pass

    def step(self, inputs=None):
        """``inputs``: {'data': byte} for an accepted byte, else {}. Returns {'word': w} for an accepted byte."""
        if not inputs or "data" not in inputs:
            return {}
        return {"word": inputs["data"] + 1}
