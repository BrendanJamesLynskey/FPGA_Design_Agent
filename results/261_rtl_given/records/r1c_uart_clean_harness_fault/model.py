class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.rst = 0
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.prev = 1
        self.state = 0  # 0 idle, 1 start, 2 data, 3 stop
        self.cnt = 0
        self.idx = 0
        self.sh = 0
        self.data = 0
        self.valid = 0
        self.ferr = 0

    def _out(self):
        return {"data": self.data, "valid": self.valid, "frame_err": self.ferr}

    def step(self, inputs=None):
        inputs = inputs or {}
        if "rx" in inputs:
            self.rx = inputs["rx"] & 1
        if "rst" in inputs:
            self.rst = inputs["rst"] & 1
        if self.rst:
            # reset wins; line assumed idle high; data cleared
            self.reset()
            return self._out()
        self.valid = 0
        self.ferr = 0
        s2 = self.s2
        if self.state == 0:
            if self.prev == 1 and s2 == 0:
                self.state = 1
                self.cnt = 0
        elif self.state == 1:
            self.cnt += 1
            if self.cnt == self.cpb // 2:
                if s2:
                    self.state = 0
                else:
                    self.state = 2
                    self.cnt = 0
                    self.idx = 0
        elif self.state == 2:
            self.cnt += 1
            if self.cnt == self.cpb:
                self.cnt = 0
                self.sh = (self.sh >> 1) | (s2 << 7)
                self.idx += 1
                if self.idx == 8:
                    self.state = 3
        else:
            self.cnt += 1
            if self.cnt == self.cpb:
                self.state = 0
                if s2:
                    self.data = self.sh
                    self.valid = 1
                else:
                    self.ferr = 1
        self.prev = s2
        self.s2 = self.s1
        self.s1 = self.rx
        return self._out()

    def read_reg(self, offset):
        return self.data

    def write_reg(self, offset, value):
        pass
