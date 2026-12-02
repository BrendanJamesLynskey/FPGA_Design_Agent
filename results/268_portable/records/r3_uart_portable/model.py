class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.rst = 0
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.state = 'idle'
        self.cnt = 0
        self.nbit = 0
        self.shift = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def step(self, inputs=None):
        if inputs:
            if 'rx' in inputs:
                self.rx = inputs['rx'] & 1
            if 'rst' in inputs:
                self.rst = inputs['rst'] & 1
        if self.rst:
            self.reset()
            return self._out()
        self.valid = 0
        self.frame_err = 0
        prev = self.s2
        self.s2 = self.s1
        self.s1 = self.rx
        line = self.s2
        if self.state == 'idle':
            if prev == 1 and line == 0:  # held-low line is not an edge
                self.state = 'start'
                self.cnt = 0
        elif self.state == 'start':
            self.cnt += 1
            if self.cnt == self.cpb // 2:
                if line:
                    self.state = 'idle'
                else:
                    self.state = 'data'
                    self.cnt = 0
                    self.nbit = 0
                    self.shift = 0
        elif self.state == 'data':
            self.cnt += 1
            if self.cnt == self.cpb:
                self.cnt = 0
                self.shift |= line << self.nbit
                self.nbit += 1
                if self.nbit == 8:
                    self.state = 'stop'
        elif self.state == 'stop':
            self.cnt += 1
            if self.cnt == self.cpb:
                if line:
                    self.valid = 1
                    self.data = self.shift
                else:
                    self.frame_err = 1
                self.state = 'idle'
        return self._out()

    def _out(self):
        return {'data': self.data, 'valid': self.valid, 'frame_err': self.frame_err}

    def read_reg(self, offset):
        return self.data if offset == 0 else 0

    def write_reg(self, offset, value):
        pass
