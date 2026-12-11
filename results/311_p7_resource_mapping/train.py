#!/usr/bin/env python3
"""Brief 311 stage B step 1: train one small quantised CNN on Fashion-MNIST at 1, 2, 4 and 8 bits, freeze conv2.

    ~/Claude_sandbox/_worktrees/311-venv/bin/python results/311_p7_resource_mapping/train.py

One fixed recipe (no tuning): 32x32 input (28x28 padded by 2), seed 311, Adam lr 3e-3, batch 128, 6 epochs, weight clip at 2.5 sigma, CPU.
Data (MIT licence, Zalando Research) is downloaded to build/311/data/ and is not committed.
Writes accuracy.json and frozen/b<bits>/{weights.json, vectors.json} (conv2 integer weights, integer input patches, expected integer accumulators).
Integer semantics of the frozen layer (conv2: 8 input channels x 3x3 = 72 inputs, 8 output channels, valid convolution):
  bits = 1: activation and weight are one bit, 1 = +1, 0 = -1; acc = sum over 72 taps of (+1 if equal else -1), range -72..72.
  bits >= 2: activation unsigned 0..2^b-1 (clipped, quantised ReLU), weight signed -L..L with L = 2^(b-1)-1; acc = sum of products.
"""
import gzip, json, hashlib, sys, time
from pathlib import Path
import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "build" / "311" / "data"
torch.manual_seed(311); np.random.seed(311)
torch.set_num_threads(2)


def load(name):
    with gzip.open(DATA / name, "rb") as f:
        b = f.read()
    return np.frombuffer(b, np.uint8, offset=16 if "images" in name else 8)


def prep():
    xs = []
    for n in ("train-images-idx3-ubyte.gz", "t10k-images-idx3-ubyte.gz"):
        a = load(n).reshape(-1, 28, 28).astype(np.float32) / 255.0
        xs.append(np.pad(a, ((0, 0), (2, 2), (2, 2))))
    ys = [load("train-labels-idx1-ubyte.gz").astype(np.int64), load("t10k-labels-idx1-ubyte.gz").astype(np.int64)]
    return [torch.from_numpy(x)[:, None] for x in xs], [torch.from_numpy(y) for y in ys]


class SignSTE(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x):
        ctx.save_for_backward(x)
        return torch.where(x >= 0, torch.ones_like(x), -torch.ones_like(x))

    @staticmethod
    def backward(ctx, g):
        (x,) = ctx.saved_tensors
        return g * (x.abs() <= 1).float()


def qw(w, bits):
    """Weight quantiser: returns (integer-valued tensor with STE, scale)."""
    if bits == 1:
        return SignSTE.apply(w), 1.0
    L = 2 ** (bits - 1) - 1
    s = 2.5 * w.detach().std() / L          # clip at 2.5 standard deviations (max-scaling collapsed 2-bit weights to almost all zeros)
    q = torch.clamp(torch.round(w / s), -L, L)
    return w / s + (q - w / s).detach(), s


def qa(x, bits):
    """Activation quantiser after batch norm: bits=1 -> +-1; else clip to 0..1 and quantise to 2^b-1 levels; returns integer-valued tensor."""
    if bits == 1:
        return SignSTE.apply(x)
    n = 2 ** bits - 1
    y = torch.clamp(x, 0, 1) * n
    return y + (torch.round(y) - y).detach()


class Net(nn.Module):
    def __init__(self, bits):
        super().__init__()
        self.b = bits
        self.c1 = nn.Conv2d(1, 8, 3, padding=1, bias=False); self.n1 = nn.BatchNorm2d(8)
        self.c2 = nn.Conv2d(8, 8, 3, bias=False); self.n2 = nn.BatchNorm2d(8)
        self.c3 = nn.Conv2d(8, 16, 3, bias=False); self.n3 = nn.BatchNorm2d(16)
        self.fc = nn.Linear(400, 10, bias=False)

    def act_scale(self):
        return 1.0 if self.b == 1 else float(2 ** self.b - 1)

    def conv_q(self, conv, a):
        w, s = qw(conv.weight, self.b)
        return F.conv2d(a, w)

    def forward(self, x, taps=False):
        b = self.b
        a1 = qa(self.n1(F.conv2d(x, qw(self.c1.weight, b)[0], padding=1)), b)       # 8x32x32 integer-valued
        p1 = F.max_pool2d(a1, 2)                                                       # 8x16x16 = conv2 input (integers)
        z2 = self.conv_q(self.c2, p1)                                                  # integer accumulators (taps)
        a2 = qa(self.n2(z2 / 8.0), b)
        p2 = F.max_pool2d(a2, 2)                                                       # 8x7x7
        a3 = qa(self.n3(self.conv_q(self.c3, p2) / 8.0), b)                            # 16x5x5
        lw = 1 if b == 1 else 2 ** (b - 1) - 1
        out = F.linear(a3.flatten(1), qw(self.fc.weight, b)[0]) / (self.act_scale() * lw * 4.0)   # logits at a scale independent of the precision (8-bit logits were ~1e5 in the first attempt)
        return (out, p1, z2) if taps else out


def accuracy(m, X, Y):
    m.eval(); c = 0
    with torch.no_grad():
        for i in range(0, len(X), 1000):
            c += (m(X[i:i + 1000]).argmax(1) == Y[i:i + 1000]).sum().item()
    return c / len(X)


def export(m, bits, Xte):
    d = HERE / "frozen" / f"b{bits}"; d.mkdir(parents=True, exist_ok=True)
    w, _ = qw(m.c2.weight.detach(), bits)
    w = w.round().numpy().astype(np.int64)                    # (8 out, 8 in, 3, 3)
    wflat = w.reshape(8, 72)                                  # tap index t = ci*9 + ky*3 + kx
    m.eval()
    with torch.no_grad():
        _, p1, z2 = m(Xte[:400], taps=True)
    p1 = p1.numpy().astype(np.int64); z2 = z2.numpy().astype(np.int64)
    rng = np.random.RandomState(311)
    pats, exp = [], []
    for n in range(400):
        for _ in range(1):
            y, x = rng.randint(0, 14), rng.randint(0, 14)
            pat = p1[n, :, y:y + 3, x:x + 3].reshape(72)
            acc = z2[n, :, y, x]
            pats.append(pat)
            exp.append(acc)
    pats = np.array(pats); exp = np.array(exp)
    if bits == 1:
        pats = (pats > 0).astype(np.int64)                     # torch carries +-1; the stored bit is 1 for +1
    top = 1 if bits == 1 else 2 ** bits - 1
    ext = [np.full(72, top), np.zeros(72, np.int64), np.array([(i % 2) * top for i in range(72)])]
    if bits == 1:
        ext.append(np.array([(i // 2 % 2) for i in range(72)]))
    ext = np.array(ext)
    pats = np.vstack([pats, ext])
    # expected from the integer rule (independent of torch)
    if bits == 1:
        wbits = (wflat > 0).astype(int)
        accs = np.array([[int(np.sum(np.where(p == wr, 1, -1))) for wr in wbits] for p in pats])
        wstore = wbits
    else:
        accs = pats @ wflat.T
        wstore = wflat
    # torch's conv2 on +-1 inputs (bits=1) equals the same accumulator; on b>=2 it equals sum a*w exactly
    chk = np.array(exp)
    if bits == 1:
        assert np.array_equal(chk, accs[:len(chk)]), "int rule vs torch (b=1)"
    else:
        assert np.array_equal(chk, accs[:len(chk)]), "int rule vs torch"
    accw = {1: 8, 2: 9, 4: 14, 8: 23}[bits]
    assert np.abs(accs).max() < 2 ** (accw - 1)
    (d / "weights.json").write_text(json.dumps({"bits": bits, "acc_bits": accw, "taps": 72, "outputs": 8, "weights": wstore.tolist()}) + "\n")
    (d / "vectors.json").write_text(json.dumps({"bits": bits, "patches": pats.tolist(), "acc": accs.tolist()}) + "\n")
    return {"weights_sha256": hashlib.sha256((d / "weights.json").read_bytes()).hexdigest(), "n_vectors": len(pats),
            "acc_min": int(accs.min()), "acc_max": int(accs.max()),
            "weight_value_counts": {str(int(k)): int(v) for k, v in zip(*np.unique(wstore, return_counts=True))}}


def main():
    (Xtr, Xte), (Ytr, Yte) = prep()
    res = {"dataset": "Fashion-MNIST (Zalando Research, MIT licence), 60000 train / 10000 test, 28x28 padded to 32x32",
           "recipe": "seed 311, Adam lr 3e-3, batch 128, 6 epochs, weight clip at 2.5 sigma, CPU, straight-through estimator, no tuning", "models": {}}
    for bits in (1, 2, 4, 8):
        t0 = time.time()
        torch.manual_seed(311)
        m = Net(bits)
        opt = torch.optim.Adam(m.parameters(), lr=3e-3)
        for ep in range(6):
            m.train(); perm = torch.randperm(len(Xtr))
            for i in range(0, len(Xtr), 128):
                idx = perm[i:i + 128]
                loss = F.cross_entropy(m(Xtr[idx]), Ytr[idx])
                opt.zero_grad(); loss.backward(); opt.step()
        acc = accuracy(m, Xte, Yte)
        info = export(m, bits, Xte)
        info.update({"test_accuracy": acc, "train_seconds": round(time.time() - t0)})
        res["models"][str(bits)] = info
        print(bits, acc, info["train_seconds"], "s", flush=True)
    (HERE / "accuracy.json").write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
