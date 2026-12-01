class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.rst = 0
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.state = 0  # 0 idle, 1 start, 2 data, 3 stop
        self.cnt = 0
        self.bit = 0
        self.sh = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def step(self, inputs=None):
        if inputs:
            if "rx" in inputs:
                self.rx = inputs["rx"] & 1
            if "rst" in inputs:
                self.rst = inputs["rst"] & 1
        if self.rst:
            self.reset()
            return self._out()
        # two-flop synchroniser; FSM sees the new second-stage value
        self.s2 = self.s1
        self.s1 = self.rx
        line = self.s2
        self.valid = 0
        self.frame_err = 0
        if self.state == 0:
            if line == 0:
                self.state = 1
                self.cnt = 0
        elif self.state == 1:
            self.cnt += 1
            if self.cnt == self.cpb // 2:
                if line:
                    self.state = 0  # glitch
                else:
                    self.state = 2
                    self.cnt = 0
                    self.bit = 0
                    self.sh = 0
        elif self.state == 2:
            self.cnt += 1
            if self.cnt == self.cpb:
                self.cnt = 0
                self.sh |= line << self.bit  # LSB first
                self.bit += 1
                if self.bit == 8:
                    self.state = 3
        else:
            self.cnt += 1
            if self.cnt == self.cpb:
                self.state = 0
                if line:
                    self.data = self.sh
                    self.valid = 1
                else:
                    self.frame_err = 1
        return self._out()

    def _out(self):
        return {"data": self.data, "valid": self.valid, "frame_err": self.frame_err}

    def read_reg(self, offset):
        return self.data

    def write_reg(self, offset, value):
        pass
