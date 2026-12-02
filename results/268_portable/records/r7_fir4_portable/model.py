class Model:
    def __init__(self, C0=3, C1=-7, C2=7, C3=-3, IN_WIDTH=12, OUT_WIDTH=26, LATENCY_CYCLES=3):
        self.C = [C0, C1, C2, C3]
        self.IW = IN_WIDTH
        self.OW = OUT_WIDTH
        self.L = LATENCY_CYCLES
        self.rst = 0
        self.in_valid = 0
        self.in_data = 0
        self.reset()

    def _sx(self, v, w):
        v &= (1 << w) - 1
        return v - (1 << w) if v >> (w - 1) else v

    def reset(self):
        self.hist = [0, 0, 0, 0]
        self.pipe = [None] * self.L
        self.out_valid = 0
        self.out_data = 0

    def step(self, inputs=None):
        inputs = inputs or {}
        self.rst = inputs.get("rst", self.rst)
        self.in_valid = inputs.get("in_valid", self.in_valid)
        self.in_data = inputs.get("in_data", self.in_data)
        if self.rst:
            # Reading: a sample accepted on the same edge as rst is discarded (reset wins).
            self.reset()
            return {"out_valid": 0, "out_data": 0}
        new = None
        if self.in_valid:
            x = self._sx(self.in_data, self.IW)
            self.hist = [x] + self.hist[:3]
            y = sum(c * h for c, h in zip(self.C, self.hist))
            new = self._sx(y, self.OW)
        self.pipe.insert(0, new)
        out = self.pipe.pop()
        if out is None:
            self.out_valid, self.out_data = 0, 0  # data undefined when invalid; use 0
        else:
            self.out_valid = 1
            self.out_data = out & ((1 << self.OW) - 1)
        return {"out_valid": self.out_valid, "out_data": self.out_data}

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
