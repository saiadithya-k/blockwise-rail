"""Optional: neural duration model on a GPU, trained on millions of SIMULATED block records.

    python scripts/train_gpu.py                    # uses CUDA when PyTorch can see it
    python scripts/train_gpu.py --rows 200000 --epochs 4      # quick run

The planner does not need this. It answers one question: does a bigger model with far more data beat the small boosted model
that trains in seconds? The report compares both on the same test rows,
next to the best score any model could reach.
"""
from __future__ import annotations

import argparse
import json
import math
import time

import numpy as np

from blockwise import world
from blockwise.config import MODELS
from blockwise.duration import LEVELS, DurationModel, _matrix, pinball
from blockwise.history import duration_history

try:
    import torch
    from torch import nn
except ImportError:
    raise SystemExit("PyTorch is missing. Pick the CUDA build for your card at "
                     "https://pytorch.org/get-started/locally/") from None


class QuantileNet(nn.Module):
    """Predicts all quantiles at once. Later quantiles add a positive step, so they can never cross."""

    def __init__(self, n_num: int, n_types: int, width: int, depth: int):
        super().__init__()
        self.emb = nn.Embedding(n_types, 16)
        layers, d = [], 16 + n_num
        for _ in range(depth):
            layers += [nn.Linear(d, width), nn.LayerNorm(width), nn.SiLU()]
            d = width
        self.body, self.head = nn.Sequential(*layers), nn.Linear(d, len(LEVELS))

    def forward(self, types, num):
        h = self.head(self.body(torch.cat([self.emb(types), num], 1)))
        return torch.cat([h[:, :1], h[:, :1] + torch.cumsum(nn.functional.softplus(h[:, 1:]) + 1e-4, 1)], 1)


def score(y, q) -> dict:
    return {"pinball": float(np.mean([pinball(y, q[:, i], t) for i, t in enumerate(LEVELS)])),
            "coverage_p50": float((y <= q[:, 3]).mean()), "coverage_p90": float((y <= q[:, 7]).mean())}


def oracle(df, draws: int = 2000, chunk: int = 2000) -> np.ndarray:
    """True quantiles of the hidden world: the score nobody can beat except by luck."""
    rng, out = np.random.default_rng(1), []
    for i in range(0, len(df), chunk):
        part = {c: df[c].to_numpy()[i:i + chunk] for c in df.columns}
        out.append(np.quantile(np.log(world.sample_ratio(rng, part, draws)), LEVELS, axis=0).T)
    return np.vstack(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=2_000_000)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--width", type=int, default=512)
    ap.add_argument("--depth", type=int, default=4)
    a = ap.parse_args()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print("device:", torch.cuda.get_device_name(0) if dev == "cuda" else "CPU (no CUDA device visible)")
    torch.manual_seed(0)

    print(f"simulating {a.rows:,} training records ...")
    tr, te = duration_history(a.rows, seed=91001), duration_history(20_000, seed=91002)
    x, xt = _matrix(tr.type, tr.requested, tr), _matrix(te.type, te.requested, te)
    y, yt = np.log(tr.ratio.to_numpy()), np.log(te.ratio.to_numpy())
    mu, sd = x[:, 1:].mean(0), x[:, 1:].std(0) + 1e-9
    n_cal = min(100_000, a.rows // 10)
    ty = torch.tensor(x[:, 0], dtype=torch.long, device=dev)
    nu = torch.tensor((x[:, 1:] - mu) / sd, dtype=torch.float32, device=dev)
    tg = torch.tensor(y, dtype=torch.float32, device=dev)
    lv = torch.tensor(LEVELS, dtype=torch.float32, device=dev)

    net = QuantileNet(nu.shape[1], 11, a.width, a.depth).to(dev)
    n = a.rows - n_cal
    steps = a.epochs * math.ceil(n / a.batch)
    opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=2e-3, total_steps=steps)
    t0 = time.time()
    for ep in range(a.epochs):
        perm, total = torch.randperm(n, device=dev), 0.0
        for i in range(0, n, a.batch):
            idx = perm[i:i + a.batch]
            with torch.autocast(dev, dtype=torch.bfloat16, enabled=dev == "cuda"):
                q = net(ty[idx], nu[idx])
            d = tg[idx, None] - q.float()
            loss = torch.maximum(lv * d, (lv - 1) * d).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sch.step()
            total += loss.item() * len(idx)
        print(f"epoch {ep + 1}/{a.epochs}  pinball {total / n:.5f}  {time.time() - t0:.0f}s", flush=True)

    net.eval()
    with torch.no_grad():
        def predict(t, z):
            return np.vstack([net(t[i:i + 65536], z[i:i + 65536]).float().cpu().numpy()
                              for i in range(0, len(t), 65536)])
        shift = DurationModel._shift(y[n:, None] - predict(ty[n:], nu[n:]))
        q = np.sort(predict(torch.tensor(xt[:, 0], dtype=torch.long, device=dev),
                            torch.tensor((xt[:, 1:] - mu) / sd, dtype=torch.float32, device=dev)) + shift, axis=1)
    print("training the small boosted model for comparison ...")
    small = DurationModel().fit()
    rep = {"simulated": True, "device": dev, "rows": a.rows, "parameters": sum(p.numel() for p in net.parameters()),
           "train_seconds": round(time.time() - t0, 1), "neural": score(yt, q),
           "boosted_12k_rows": score(yt, small._conformal(small._raw(xt), te.type.to_numpy())),
           "best_possible": score(yt, oracle(te))}
    MODELS.mkdir(exist_ok=True)
    torch.save({"state": net.state_dict(), "mu": mu, "sd": sd, "shift": shift, "args": vars(a)},
               MODELS / "neural_duration.pt")
    (MODELS / "neural_report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
