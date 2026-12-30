"""AEGIS's own laundering-pattern model. It runs in this process; no data leaves the machine.

Trained by ml/train_detection.py, which imports `features` from here, so training and live scoring
can't drift apart. The model is a plain .npz of tree nodes: loading it can't run code, and it
doesn't depend on the scikit-learn version.

Every feature is a ratio, a count or a time. None depends on the currency.

Counterparty names are left out on purpose. The training data only has transfers between bank accounts,
so a model that sees names takes ordinary shopping, with its many payees, for laundering. The rules use names.
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

MODEL_PATH = Path(__file__).with_name("detection_model.npz")
WINDOW_DAYS = 5   # the training data's window; score the same length
MIN_TRANSACTIONS = 3
NAN = float("nan")

FEATURES = {  # name -> how an analyst would say it
    "count": "number of transactions in five days",
    "in_share": "share of transactions that are incoming",
    "pass_through": "money in closely matches money out",
    "forward_hours": "time between receiving money and sending it on",
    "amount_spread": "variation in amounts",
    "largest_vs_typical": "largest amount compared with a typical one",
    "similar_amounts": "share of near-identical amounts",
    "median_gap_hours": "typical time between transactions",
    "gap_spread": "irregular timing",
    "busiest_day": "share of transactions within one 24-hour spell",
    "span_days": "days between the first and last transaction",
    "largest_share": "share of the money moved in one transaction",
    "ends_incoming": "whether the last transaction was incoming",
    "amount_range": "gap between the smallest and largest amounts",
    "busiest_six_hours": "share of transactions within one six-hour spell",
    "in_vs_out_size": "typical incoming amount compared with outgoing",
}


def features(seconds, amounts, incoming=None) -> list[float]:
    """One value per entry in FEATURES. `incoming` may be None when not known."""
    order = np.argsort(seconds, kind="stable")
    t = np.asarray(seconds, float)[order]
    a = np.asarray(amounts, float)[order]
    n = len(t)

    in_share = pass_through = forward = ends_in = in_vs_out = NAN
    inc = None
    if incoming is not None:
        inc = np.asarray(incoming, bool)[order]
        in_share, ends_in = inc.mean(), float(inc[-1])
        total_in, total_out = a[inc].sum(), a[~inc].sum()
        pass_through = min(total_in, total_out) / max(total_in, total_out, 1e-9)
        t_in, t_out = t[inc], t[~inc]
        if len(t_in) and len(t_out):
            in_vs_out = np.median(a[inc]) / max(np.median(a[~inc]), 1e-9)
            nxt = np.searchsorted(t_out, t_in)
            ok = nxt < len(t_out)
            if ok.any():
                forward = np.median(t_out[nxt[ok]] - t_in[ok]) / 3600

    median = max(np.median(a), 1e-9)
    gaps = np.diff(t) / 3600
    mean_gap = gaps.mean()
    in_a_day, in_six_hours = (np.searchsorted(t, t + s, side="right") - np.arange(n) for s in (86400, 21600))
    return [n, in_share, pass_through, forward,
            a.std() / max(a.mean(), 1e-9), a.max() / median, (np.abs(a / median - 1) < 0.05).mean(),
            np.median(gaps), gaps.std() / mean_gap if mean_gap > 0 else 0.0, in_a_day.max() / n, (t[-1] - t[0]) / 86400,
            a.max() / max(a.sum(), 1e-9), ends_in, np.log10(max(a.max(), 1e-9) / max(a.min(), 1e-2)), in_six_hours.max() / n, in_vs_out]


@lru_cache(maxsize=1)
def _load():
    with np.load(MODEL_PATH, allow_pickle=False) as f:
        model = {k: f[k] for k in f.files}
    model["info"] = json.loads(str(model["info"]))
    if model["info"]["features"] != list(FEATURES):
        raise RuntimeError("detection_model.npz was trained on different features. Run ml/train_detection.py again.")
    return model


def info() -> dict:
    return _load()["info"]


def probability(x) -> float:
    """Walk every tree. Matches scikit-learn's predict_proba; the training script checks that."""
    m = _load()
    feature, threshold, left, right, nan_left, value = (m[k] for k in ("feature", "threshold", "left", "right", "nan_left", "value"))
    raw = float(m["baseline"])
    for node in m["roots"]:
        while left[node]:
            v = x[feature[node]]
            node = left[node] if (nan_left[node] if v != v else v <= threshold[node]) else right[node]
        raw += value[node]
    return float(1 / (1 + np.exp(-raw)))


def score(seconds, amounts, incoming=None) -> dict | None:
    """None when there are too few transactions to judge."""
    if len(seconds) < MIN_TRANSACTIONS:
        return None
    x = features(seconds, amounts, incoming)
    p = probability(x)
    typical = _load()["typical"]
    # Reasons: how far the score falls when one feature is set to an ordinary account's value
    drops = sorted(((p - probability(x[:i] + [float(typical[i])] + x[i + 1:]), name)
                    for i, name in enumerate(FEATURES) if x[i] == x[i]), reverse=True)
    # Raw probabilities are tiny because laundering is rare. People see the rank among tested accounts instead.
    ranks = _load()["ranks"]
    return {"rank": round(float(np.searchsorted(ranks, p, side="right") / len(ranks)), 4), "alert": p >= info()["threshold"], "watch": p >= info()["watch"], "reasons": [FEATURES[name] for d, name in drops[:3] if d > 0.01]}
