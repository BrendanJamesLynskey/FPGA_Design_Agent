class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.s1 = 1
        self.s2 = 1
        self.reset()

    def reset(self):
        # Synchroniser flops are not reset: a line held low through reset
        # does not create a falling edge (only a high-to-low edge starts a frame).
        self.state = 'idle'
        self.cnt = 0
        self.nbit = 0
        self.shift = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def step(self, inputs=None):
        inputs = inputs or {}
        if 'rx' in inputs:
            self.rx = inputs['rx'] & 1
        if inputs.get('rst', 0):
            self.s2 = self.s1
            self.s1 = self.rx
            self.reset()
            return self._out()
        prev = self.s2
        self.s2 = self.s1
        self.s1 = self.rx
        self.valid = 0
        self.frame_err = 0
        if self.state == 'idle':
            # frame starts on a falling edge of the synchronised line
            if prev == 1 and self.s2 == 0:
                self.state = 'start'
                self.cnt = 0
        elif self.state == 'start':
            self.cnt += 1
            if self.cnt >= self.cpb // 2:
                if self.s2:
                    self.state = 'idle'  # glitch
                else:
                    self.state = 'data'
                    self.cnt = 0
                    self.nbit = 0
                    self.shift = 0
        elif self.state == 'data':
            self.cnt += 1
            if self.cnt >= self.cpb:
                self.cnt = 0
                self.shift |= self.s2 << self.nbit  # LSB first
                self.nbit += 1
                if self.nbit == 8:
                    self.state = 'stop'
        elif self.state == 'stop':
            self.cnt += 1
            if self.cnt >= self.cpb:
                if self.s2:
                    self.data = self.shift
                    self.valid = 1
                else:
                    self.frame_err = 1
                self.state = 'idle'
        return self._out()

    def _out(self):
        return {'data': self.data, 'valid': self.valid,
                'frame_err': self.frame_err}

    def read_reg(self, offset=0):
        return self.data

    def write_reg(self, offset, value):
        pass
