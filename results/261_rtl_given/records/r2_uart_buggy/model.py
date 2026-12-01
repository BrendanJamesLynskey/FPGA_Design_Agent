class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.inp = {"rst": 0, "rx": 1}
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.last = 1
        self.state = 0  # 0 idle, 1 start, 2 data, 3 stop
        self.cnt = 0
        self.nbit = 0
        self.shift = 0
        self.data = 0
        self.valid = 0
        self.err = 0

    def _out(self):
        return {"data": self.data, "valid": self.valid, "frame_err": self.err}

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                self.inp[k] = int(v)
        if self.inp.get("rst", 0):
            self.reset()
            return self._out()
        line = self.s2
        self.valid = 0
        self.err = 0
        if self.state == 0:
            # new frame only on a high->low fall (low stop + low line is not a start)
            if self.last == 1 and line == 0:
                self.state = 1
                self.cnt = 0
        elif self.state == 1:
            self.cnt += 1
            if self.cnt >= self.cpb // 2:
                if line:
                    self.state = 0
                else:
                    self.state = 2
                    self.cnt = 0
                    self.nbit = 0
                    self.shift = 0
        elif self.state == 2:
            self.cnt += 1
            if self.cnt >= self.cpb:
                self.cnt = 0
                self.shift = (self.shift >> 1) | (line << 7)
                self.nbit += 1
                if self.nbit == 8:
                    self.state = 3
        elif self.state == 3:
            self.cnt += 1
            if self.cnt >= self.cpb:
                self.cnt = 0
                if line:
                    self.data = self.shift
                    self.valid = 1
                else:
                    self.err = 1
                self.state = 0
        self.last = line
        self.s2 = self.s1
        self.s1 = self.inp.get("rx", 1)
        return self._out()

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        return None
