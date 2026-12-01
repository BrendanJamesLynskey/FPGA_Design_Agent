class Model:
    def __init__(self, WIDTH=8, DEPTH=8, AF_LEVEL=6):
        self.WIDTH = WIDTH
        self.DEPTH = DEPTH
        self.AF_LEVEL = AF_LEVEL
        self.reset()

    def reset(self):
        self.q = []
        self.af = 0
        self.inp = {"rst": 0, "wr_en": 0, "wr_data": 0, "rd_en": 0}
        self._last = 0

    def _outputs(self):
        n = len(self.q)
        # rd_data undefined while empty; this model commits to 0.
        return {
            "rd_data": self.q[0] if n else 0,
            "full": int(n == self.DEPTH),
            "empty": int(n == 0),
            "almost_full": self.af,
            "count": n,
        }

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self.inp:
                    self.inp[k] = int(v)
        i = self.inp
        if i["rst"]:
            self.q = []
            self.af = 0
        else:
            n = len(self.q)
            # decisions use state before the edge
            wr = i["wr_en"] and n < self.DEPTH
            rd = i["rd_en"] and n > 0  # empty: read ignored even with write
            if rd:
                self.q.pop(0)
            if wr:
                self.q.append(i["wr_data"] & ((1 << self.WIDTH) - 1))
            self.af = int(len(self.q) >= self.AF_LEVEL)
        return self._outputs()

    def read_reg(self, offset):
        if offset == 0:
            return len(self.q)
        return 0

    def write_reg(self, offset, value):
        pass  # no writable registers
