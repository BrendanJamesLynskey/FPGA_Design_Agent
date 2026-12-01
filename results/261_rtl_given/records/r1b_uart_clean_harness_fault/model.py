class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.N = int(CLKS_PER_BIT)
        self.rx = 1
        self.rst = 0
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.prev = 1
        self.state = 0  # 0 idle, 1 start, 2 data, 3 stop
        self.cnt = 0
        self.bit = 0
        self.shift = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def _out(self):
        return {"data": self.data, "valid": self.valid, "frame_err": self.frame_err}

    def step(self, inputs=None):
        if inputs:
            if "rx" in inputs:
                self.rx = inputs["rx"] & 1
            if "rst" in inputs:
                self.rst = inputs["rst"] & 1
        if self.rst:
            self.reset()
            return self._out()
        s2 = self.s2
        edge = (s2 == 0 and self.prev == 1)
        self.valid = 0
        self.frame_err = 0
        st = self.state
        if st == 0:
            if edge:
                self.state = 1
                self.cnt = 0
        elif st == 1:
            if self.cnt >= max(self.N // 2, 1) - 1:
                if s2:
                    self.state = 0  # glitch: abandon
                else:
                    self.state = 2
                    self.cnt = 0
                    self.bit = 0
                    self.shift = 0
            else:
                self.cnt += 1
        elif st == 2:
            if self.cnt >= self.N - 1:
                self.cnt = 0
                self.shift |= s2 << self.bit  # LSB first
                self.bit += 1
                if self.bit == 8:
                    self.state = 3
            else:
                self.cnt += 1
        elif st == 3:
            if self.cnt >= self.N - 1:
                self.state = 0  # idle; new falling edge required
                if s2:
                    self.data = self.shift
                    self.valid = 1
                else:
                    self.frame_err = 1
            else:
                self.cnt += 1
        self.prev = s2
        self.s2 = self.s1
        self.s1 = self.rx
        return self._out()

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
