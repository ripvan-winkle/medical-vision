"""Evaluate out-of-fold frequency of NIH report mentions on the exploration cohort."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold

LABELS = ["E1", "E2", "E3", "E4", "E5"]
SEED = 20261120


def fit(logits, targets, with_intercept):
    def loss(par):
        eta = logits * par[0] + (par[1] if with_intercept else 0.0)
        return (np.logaddexp(0, eta) - targets * eta).mean()
    init = [1.0, 0.0] if with_intercept else [1.0]
    bounds = [(1e-4, None)] + ([(None, None)] if with_intercept else [])
    result = minimize(loss, init, method="L-BFGS-B", bounds=bounds)
    if not result.success:
        raise RuntimeError(result.message)
    return result.x


def groups(predicted, raw, y):
    result = []
    for lo, hi in [(0, .2), (.2, .5), (.5, 1)]:
        mask = (raw >= lo) & ((raw <= hi) if hi == 1 else (raw < hi))
        if not mask.any():
            result.append({"range": [lo, hi], "n": 0})
            continue
        result.append({"range": [lo, hi], "n": int(mask.sum()), "listed": int(y[mask].sum()),
                       "mean_raw": float(raw[mask].mean()), "observed": float(y[mask].mean()),
                       "mean_platt": float(predicted[mask].mean())})
    return result


def examine(logits, y):
    raw = expit(logits)
    estimates = {"raw": raw, **{k: np.zeros_like(raw) for k in ["rate", "temperature", "platt"]}}
    for train, check in StratifiedKFold(5, shuffle=True, random_state=SEED).split(logits, y):
        estimates["rate"][check] = y[train].mean()
        scale, = fit(logits[train], y[train], False)
        a, b = fit(logits[train], y[train], True)
        estimates["temperature"][check] = expit(logits[check] * scale)
        estimates["platt"][check] = expit(logits[check] * a + b)
    metrics = {k: {"brier": brier_score_loss(y, p), "log_loss": log_loss(y, p)} for k, p in estimates.items()}
    delta = (estimates["platt"] - y)**2 - (estimates["rate"] - y)**2
    rng = np.random.default_rng(SEED)
    boot = [delta[rng.integers(len(y), size=len(y))].mean() for _ in range(2000)]
    return {"n": len(y), "listed": int(y.sum()), "rate": y.mean(), "raw_auc": roc_auc_score(y, raw),
            "raw_ap": average_precision_score(y, raw), "metrics": metrics, "brier_platt_minus_rate": delta.mean(),
            "exploratory_paired_ci": np.quantile(boot, [.025,.975]).tolist(),
            "raw_score_bins": groups(estimates["platt"], raw, y)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.input.read_text())
    scores = np.array([r["logit"] for r in rows])
    y = np.array([r["listed"] for r in rows])
    assert scores.shape == y.shape == (1500, 5)
    results = {label:examine(scores[:,i], y[:,i]) for i,label in enumerate(LABELS)}
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
