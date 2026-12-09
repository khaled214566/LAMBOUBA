"""
Neural and sequence challengers (PyTorch, CPU), plus the label-free detectors.

* ``MLPModel``        — feed-forward net on the same 50 tabular features.
* ``MiniRocketModel`` — MiniRocket-style random dilated convolution features on
  raw causal windows, then a linear soft-max head. Own compact implementation
  (fixed {-1, 2} kernels, quantile biases, PPV + max pooling); not the
  reference sktime/aeon code.
* ``TCNModel``        — causal dilated 1-D CNN on raw windows.
* ``GRUModel``        — recurrent net on raw windows.
* ``IsolationForestModel`` / ``AutoencoderModel`` — trained on NORMAL rows only,
  no anomaly labels at all; scored as binary detectors.
"""

from __future__ import annotations

import copy
from typing import Callable, Optional

import numpy as np

from src.benchmark.context import BenchContext
from src.benchmark.data import gather_windows
from src.benchmark.models_tabular import BenchModel


def _torch():
    import torch

    return torch


def train_classifier(
    net,
    get_x: Callable[[np.ndarray], "object"],
    n_train: int,
    y: np.ndarray,
    w: np.ndarray,
    get_x_val: Callable[[np.ndarray], "object"],
    y_val: np.ndarray,
    epochs: int = 6,
    batch: int = 1024,
    lr: float = 2e-3,
    patience: int = 2,
    seed: int = 42,
):
    """Weighted cross-entropy with Adam; keeps the epoch with the lowest val NLL."""
    torch = _torch()
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs))
    yt = torch.from_numpy(y.astype(np.int64))
    wt = torch.from_numpy(w.astype(np.float32))
    ce = torch.nn.CrossEntropyLoss(reduction="none")

    best, best_state, bad = float("inf"), None, 0
    for _ in range(epochs):
        net.train()
        order = rng.permutation(n_train)
        for i in range(0, n_train, batch):
            b = order[i : i + batch]
            logits = net(get_x(b))
            loss = (ce(logits, yt[b]) * wt[b]).sum() / wt[b].sum()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            opt.step()
        sched.step()

        net.eval()
        with torch.no_grad():
            nll = 0.0
            for i in range(0, len(y_val), 8192):
                b = np.arange(i, min(i + 8192, len(y_val)))
                nll += float(ce(net(get_x_val(b)), torch.from_numpy(y_val[b].astype(np.int64))).sum())
            nll /= len(y_val)
        if nll < best - 1e-4:
            best, best_state, bad = nll, copy.deepcopy(net.state_dict()), 0
        else:
            bad += 1
            if bad >= patience:
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    return net


def predict_softmax(net, get_x: Callable[[np.ndarray], "object"], n: int, batch: int = 8192) -> np.ndarray:
    torch = _torch()
    out = []
    with torch.no_grad():
        for i in range(0, n, batch):
            out.append(torch.softmax(net(get_x(np.arange(i, min(i + batch, n)))), dim=1).numpy())
    return np.concatenate(out).astype(np.float64)


# ── Tabular MLP ───────────────────────────────────────────────────────────────


class MLPModel(BenchModel):
    name = "mlp"
    family = "Neural (tabular)"
    why = "With ~0.5 M weighted rows it can learn smooth feature interactions that trees approximate in steps; the standard 'does deep learning beat boosting on this table?' check."

    def fit(self, ctx):
        torch = _torch()
        from sklearn.preprocessing import StandardScaler

        torch.set_num_threads(ctx.n_threads)
        Xt = ctx.train.X_dense[ctx.train_idx]
        self.scaler = StandardScaler().fit(Xt)
        Zt = torch.from_numpy(self._z(Xt))
        Zv = torch.from_numpy(self._z(ctx.val.X_dense[ctx.val_idx]))
        d = Zt.shape[1]
        self.net = torch.nn.Sequential(
            torch.nn.Linear(d, 256), torch.nn.ReLU(), torch.nn.Dropout(0.1),
            torch.nn.Linear(256, 128), torch.nn.ReLU(), torch.nn.Dropout(0.1),
            torch.nn.Linear(128, ctx.n_classes),
        )
        train_classifier(
            self.net, lambda b: Zt[b], len(Zt), ctx.train.y[ctx.train_idx], ctx.train_w,
            lambda b: Zv[b], ctx.val.y[ctx.val_idx], epochs=12, patience=3, seed=ctx.seed,
        )
        self.train_rows = int(len(Zt))
        return self

    def _z(self, X):
        return np.clip(self.scaler.transform(X), -10, 10).astype(np.float32)

    def predict_proba(self, ctx, split, rows=None):
        torch = _torch()
        X = ctx.split(split).X_dense
        Z = torch.from_numpy(self._z(X if rows is None else X[rows]))
        return predict_softmax(self.net, lambda b: Z[b], len(Z))


# ── Sequence models on raw causal windows ─────────────────────────────────────


class _SequenceModel(BenchModel):
    family = "Sequence (raw windows)"

    def _windows(self, ctx: BenchContext, split: str, rows: np.ndarray):
        torch = _torch()
        s = ctx.seq[split]
        return torch.from_numpy(gather_windows(s.channels, s.starts, rows, ctx.window))

    def _build(self, ctx, n_channels: int):
        raise NotImplementedError

    def fit(self, ctx):
        torch = _torch()
        torch.set_num_threads(ctx.n_threads)
        c = ctx.seq["train"].channels.shape[1]
        self.net = self._build(ctx, c)
        tr, va = ctx.train_idx, ctx.val_idx
        train_classifier(
            self.net, lambda b: self._windows(ctx, "train", tr[b]), len(tr), ctx.train.y[tr], ctx.train_w,
            lambda b: self._windows(ctx, "val", va[b]), ctx.val.y[va], epochs=self.epochs, patience=2, seed=ctx.seed,
        )
        self.train_rows = int(len(tr))
        return self

    def predict_proba(self, ctx, split, rows=None):
        n = len(ctx.split(split).y)
        rows = np.arange(n) if rows is None else rows
        return predict_softmax(self.net, lambda b: self._windows(ctx, split, rows[b]), len(rows))


class GRUModel(_SequenceModel):
    name = "gru"
    epochs = 6
    why = "Its hidden state accumulates evidence minute by minute, a learned CUSUM; it should see drift ramps and bias steps directly instead of through EWMA summaries."

    def _build(self, ctx, c):
        torch = _torch()

        class Net(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.gru = torch.nn.GRU(c, 96, batch_first=True)
                self.head = torch.nn.Sequential(torch.nn.Linear(96 + c, 128), torch.nn.ReLU(), torch.nn.Linear(128, ctx.n_classes))

            def forward(self, x):
                _, h = self.gru(x)
                return self.head(torch.cat([h[-1], x[:, -1, :]], dim=1))

        return Net()


class TCNModel(_SequenceModel):
    name = "tcn_1d_cnn"
    epochs = 6
    why = "Causal dilated convolutions see the shape of the last 32 minutes (a ramp, a step, intermittent flags) while staying streaming-safe like the EWMA."

    def _build(self, ctx, c):
        torch = _torch()

        class CausalConv(torch.nn.Module):
            def __init__(self, cin, cout, d):
                super().__init__()
                self.pad = 2 * d
                self.conv = torch.nn.Conv1d(cin, cout, kernel_size=3, dilation=d)

            def forward(self, x):
                return torch.relu(self.conv(torch.nn.functional.pad(x, (self.pad, 0))))

        class Net(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.blocks = torch.nn.ModuleList([CausalConv(c, 64, 1), CausalConv(64, 64, 2), CausalConv(64, 64, 4), CausalConv(64, 64, 8)])
                self.head = torch.nn.Sequential(torch.nn.Linear(64 * 2 + c, 128), torch.nn.ReLU(), torch.nn.Linear(128, ctx.n_classes))

            def forward(self, x):
                h = x.transpose(1, 2)
                for i, blk in enumerate(self.blocks):
                    out = blk(h)
                    h = out + h if i > 0 else out
                return self.head(torch.cat([h[:, :, -1], h.amax(dim=2), x[:, -1, :]], dim=1))

        return Net()


class MiniRocketModel(_SequenceModel):
    name = "minirocket"
    why = "Thousands of random dilated convolutions pooled by 'proportion of positive values' are a top time-series classifier; slow ramps and level shifts light up specific kernels."

    def __init__(self, n_kernels: int = 168, n_biases: int = 3):
        self.n_kernels = n_kernels
        self.n_biases = n_biases

    def _make_kernels(self, c: int, window: int, seed: int):
        torch = _torch()
        rng = np.random.default_rng(seed)
        dilations = [d for d in (1, 2, 3) if 8 * d < window]
        self.groups = []
        for d in dilations:
            k = self.n_kernels // len(dilations)
            w = np.full((k, c, 9), 0.0, dtype=np.float32)
            for j in range(k):
                pattern = np.full(9, -1.0, dtype=np.float32)
                pattern[rng.choice(9, 3, replace=False)] = 2.0
                chans = rng.choice(c, size=rng.integers(1, 4), replace=False)
                w[j, chans, :] = pattern
            self.groups.append((d, torch.from_numpy(w)))

    def _conv(self, x):
        torch = _torch()
        xt = x.transpose(1, 2)
        return [torch.nn.functional.conv1d(xt, w, dilation=d, padding=4 * d) for d, w in self.groups]

    def _features(self, x):
        torch = _torch()
        with torch.no_grad():
            feats = []
            for g, out in enumerate(self._conv(x)):
                b = self.biases[g]  # (k, n_biases)
                ppv = (out[:, :, :, None] > b[None, :, None, :]).float().mean(dim=2)  # (B, k, nb)
                feats += [ppv.flatten(1), out.amax(dim=2), out[:, :, -1]]
            f = torch.cat(feats, dim=1)
            return (f - self.f_mean) / self.f_std

    def fit(self, ctx):
        torch = _torch()
        torch.set_num_threads(ctx.n_threads)
        c = ctx.seq["train"].channels.shape[1]
        self._make_kernels(c, ctx.window, ctx.seed)
        tr, va = ctx.train_idx, ctx.val_idx
        rng = np.random.default_rng(ctx.seed)

        # Biases: quantiles of each kernel's output on a random training sample.
        probe = self._windows(ctx, "train", rng.choice(tr, size=min(4096, len(tr)), replace=False))
        qs = torch.tensor(np.linspace(0.25, 0.75, self.n_biases), dtype=torch.float32)
        with torch.no_grad():
            self.biases = [torch.quantile(o.transpose(0, 1).flatten(1), qs, dim=1).T.contiguous() for o in self._conv(probe)]
            self.f_mean, self.f_std = 0.0, 1.0
            raw = self._features(probe)
            self.f_mean, self.f_std = raw.mean(0), raw.std(0).clamp_min(1e-3)

        def feats(split, rows):
            out = [self._features(self._windows(ctx, split, rows[i : i + 8192])) for i in range(0, len(rows), 8192)]
            return torch.cat(out)

        Ft, Fv = feats("train", tr), feats("val", va)
        self.head = torch.nn.Linear(Ft.shape[1], ctx.n_classes)
        train_classifier(
            self.head, lambda b: Ft[b], len(Ft), ctx.train.y[tr], ctx.train_w,
            lambda b: Fv[b], ctx.val.y[va], epochs=12, patience=3, lr=3e-3, seed=ctx.seed,
        )
        self.train_rows = int(len(tr))
        return self

    def predict_proba(self, ctx, split, rows=None):
        n = len(ctx.split(split).y)
        rows = np.arange(n) if rows is None else rows
        return predict_softmax(self.head, lambda b: self._features(self._windows(ctx, split, rows[b])), len(rows))


# ── Label-free detectors (NORMAL rows only) ───────────────────────────────────


class _AnomalyModel(BenchModel):
    kind = "anomaly"
    family = "Unsupervised (no labels)"
    calibrated = False
    max_normal_rows = 300_000

    def _normal_train(self, ctx: BenchContext) -> np.ndarray:
        rows = ctx.normal_rows(ctx.train)
        rng = np.random.default_rng(ctx.seed)
        if len(rows) > self.max_normal_rows:
            rows = np.sort(rng.choice(rows, size=self.max_normal_rows, replace=False))
        return ctx.train.X_dense[rows]

    def anomaly_score(self, ctx, split, rows=None) -> np.ndarray:
        raise NotImplementedError


class IsolationForestModel(_AnomalyModel):
    name = "isolation_forest"
    why = "Most anomalies are rare extremes (999 V, zeros, neutral surges) that random splits isolate in a few cuts; needs no labels, as with real STEG data."

    def fit(self, ctx):
        from sklearn.ensemble import IsolationForest

        X = self._normal_train(ctx)
        self.model = IsolationForest(n_estimators=300, max_samples=2048, n_jobs=ctx.n_threads, random_state=ctx.seed).fit(X)
        self.train_rows = int(len(X))
        return self

    def anomaly_score(self, ctx, split, rows=None):
        X = ctx.split(split).X_dense
        return -self.model.score_samples(X if rows is None else X[rows])


class AutoencoderModel(_AnomalyModel):
    name = "autoencoder"
    why = "Learns to rebuild normal Q1–Q4 rows only; anything it cannot rebuild (tamper, fault, drift residuals) has high reconstruction error."

    def fit(self, ctx):
        torch = _torch()
        from sklearn.preprocessing import StandardScaler

        torch.manual_seed(ctx.seed)
        torch.set_num_threads(ctx.n_threads)
        X = self._normal_train(ctx)
        self.scaler = StandardScaler().fit(X)
        Z = torch.from_numpy(self._z(X))
        d = Z.shape[1]
        self.net = torch.nn.Sequential(
            torch.nn.Linear(d, 64), torch.nn.ReLU(), torch.nn.Linear(64, 12), torch.nn.ReLU(),
            torch.nn.Linear(12, 64), torch.nn.ReLU(), torch.nn.Linear(64, d),
        )
        opt = torch.optim.Adam(self.net.parameters(), lr=2e-3)
        rng = np.random.default_rng(ctx.seed)
        for _ in range(8):
            order = rng.permutation(len(Z))
            for i in range(0, len(Z), 1024):
                b = Z[order[i : i + 1024]]
                loss = ((self.net(b) - b) ** 2).mean()
                opt.zero_grad()
                loss.backward()
                opt.step()
        self.net.eval()
        self.train_rows = int(len(Z))
        return self

    def _z(self, X):
        return np.clip(self.scaler.transform(X), -10, 10).astype(np.float32)

    def anomaly_score(self, ctx, split, rows=None):
        torch = _torch()
        X = ctx.split(split).X_dense
        Z = torch.from_numpy(self._z(X if rows is None else X[rows]))
        out = []
        with torch.no_grad():
            for i in range(0, len(Z), 65536):
                b = Z[i : i + 65536]
                out.append(((self.net(b) - b) ** 2).mean(dim=1).numpy())
        return np.concatenate(out).astype(np.float64)
