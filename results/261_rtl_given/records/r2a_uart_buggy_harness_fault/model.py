class Model:
    def __init__(self, CLKS_PER_BIT=16):
        self.cpb = int(CLKS_PER_BIT)
        self.rx = 1
        self.reset()

    def reset(self):
        self.s1 = 1
        self.s2 = 1
        self.state = 'idle'   # idle, start, data, stop
        self.cnt = 0
        self.bit = 0
        self.shift = 0
        self.data = 0
        self.valid = 0
        self.frame_err = 0

    def step(self, inputs=None):
        inputs = inputs or {}
        if 'rx' in inputs:
            self.rx = inputs['rx'] & 1
        rst = inputs.get('rst', 0) & 1
        if rst:
            # Reading: synchroniser flops go to idle level (1) on reset.
            self.reset()
            return self._out()
        self.valid = 0
        self.frame_err = 0
        prev = self.s2
        self.s2 = self.s1
        self.s1 = self.rx
        s = self.s2
        if self.state == 'idle':
            if prev == 1 and s == 0:
                self.state = 'start'
                self.cnt = 0
        else:
            self.cnt += 1
            if self.state == 'start':
                if self.cnt == self.cpb // 2:
                    if s:
                        self.state = 'idle'
                    else:
                        self.state = 'data'
                        self.cnt = 0
                        self.bit = 0
                        self.shift = 0
            elif self.state == 'data':
                if self.cnt == self.cpb:
                    self.cnt = 0
                    self.shift |= s << self.bit
                    self.bit += 1
                    if self.bit == 8:
                        self.state = 'stop'
            elif self.state == 'stop':
                if self.cnt == self.cpb:
                    # pulse at stop-bit centre; idle afterwards
                    if s:
                        self.data = self.shift & 0xFF
                        self.valid = 1
                    else:
                        self.frame_err = 1
                    self.state = 'idle'
        return self._out()

    def _out(self):
        return {'data': self.data, 'valid': self.valid, 'frame_err': self.frame_err}

    def read_reg(self, offset):
        return self.data

    def write_reg(self, offset, value):
        pass
