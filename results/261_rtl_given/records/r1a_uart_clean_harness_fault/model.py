class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.inp = {"rst": 0, "rx": 1}
        self.reset()

    def reset(self):
        # Sync flops reset to 0: a line held low at reset release gives no
        # falling edge, so it is not a start (resolved question).
        self.s1 = 0
        self.s2 = 0
        self.busy = False
        self.n = 0
        self.bits = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def _out(self):
        return {"data": self.data, "valid": self.valid, "frame_err": self.frame_err}

    def step(self, inputs=None):
        if inputs:
            self.inp.update({k: int(v) for k, v in inputs.items() if k in ("rst", "rx")})
        if self.inp["rst"] & 1:
            self.reset()
            return self._out()
        self.valid = 0
        self.frame_err = 0
        prev = self.s2
        self.s2 = self.s1
        self.s1 = self.inp["rx"] & 1
        if not self.busy:
            if prev == 1 and self.s2 == 0:
                self.busy = True
                self.n = 0
                self.bits = 0
        else:
            self.n += 1
            half = self.cpb // 2
            if self.n == half:
                if self.s2:  # false start: abandon
                    self.busy = False
            elif self.n > half and (self.n - half) % self.cpb == 0:
                k = (self.n - half) // self.cpb  # 1..8 data, 9 stop
                if k <= 8:
                    self.bits |= self.s2 << (k - 1)
                else:
                    if self.s2:
                        self.data = self.bits & 0xFF
                        self.valid = 1
                    else:
                        self.frame_err = 1
                    self.busy = False
        return self._out()

    def read_reg(self, offset=0):
        return self.data

    def write_reg(self, offset, value):
        pass
