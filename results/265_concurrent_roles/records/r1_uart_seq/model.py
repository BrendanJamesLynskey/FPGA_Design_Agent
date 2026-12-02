class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.reset()

    def reset(self):
        # sync flops reset low: a line held low through reset starts nothing
        self.s1 = 0
        self.s2 = 0
        self.active = False
        self.n = 0
        self.bits = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def step(self, inputs=None):
        inputs = inputs or {}
        if "rx" in inputs:
            self.rx = inputs["rx"] & 1
        if inputs.get("rst", 0):
            self.reset()
            return self._out()
        old = self.s2
        self.s2 = self.s1
        self.s1 = self.rx
        self.valid = 0
        self.frame_err = 0
        if not self.active:
            if old == 1 and self.s2 == 0:
                self.active = True
                self.n = 0
                self.bits = 0
        else:
            self.n += 1
            half = self.cpb // 2
            if self.n == half:
                if self.s2:
                    self.active = False
            elif self.n > half and (self.n - half) % self.cpb == 0:
                k = (self.n - half) // self.cpb  # 1..8 data bits, 9 stop
                if k <= 8:
                    self.bits |= self.s2 << (k - 1)
                else:
                    if self.s2:
                        self.data = self.bits
                        self.valid = 1
                    else:
                        self.frame_err = 1
                    self.active = False
        return self._out()

    def _out(self):
        return {"data": self.data, "valid": self.valid, "frame_err": self.frame_err}

    def read_reg(self, offset):
        return self.data

    def write_reg(self, offset, value):
        pass
