class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.rst = 0
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.prev = 1  # idle line assumed high after reset
        self.state = 'IDLE'
        self.cnt = 0
        self.bit = 0
        self.shift = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def _out(self):
        return {'data': self.data, 'valid': self.valid, 'frame_err': self.frame_err}

    def step(self, inputs=None):
        if inputs:
            if 'rx' in inputs:
                self.rx = inputs['rx'] & 1
            if 'rst' in inputs:
                self.rst = inputs['rst'] & 1
        if self.rst:
            self.reset()
            return self._out()
        s2 = self.s2
        self.valid = 0
        self.frame_err = 0
        if self.state == 'IDLE':
            if self.prev == 1 and s2 == 0:  # falling edge of synchronised rx
                self.state = 'START'
                self.cnt = 0
        elif self.state == 'START':
            self.cnt += 1
            if self.cnt == self.cpb // 2:
                if s2:
                    self.state = 'IDLE'
                else:
                    self.state = 'DATA'
                    self.cnt = 0
                    self.bit = 0
                    self.shift = 0
        elif self.state == 'DATA':
            self.cnt += 1
            if self.cnt == self.cpb:
                self.cnt = 0
                self.shift |= s2 << self.bit  # LSB first
                self.bit += 1
                if self.bit == 8:
                    self.state = 'STOP'
        elif self.state == 'STOP':
            self.cnt += 1
            if self.cnt == self.cpb:
                if s2:
                    self.data = self.shift
                    self.valid = 1
                else:
                    self.frame_err = 1
                self.state = 'IDLE'
        self.prev = s2
        self.s2 = self.s1
        self.s1 = self.rx
        return self._out()

    def read_reg(self, offset):
        return self.data

    def write_reg(self, offset, value):
        pass
