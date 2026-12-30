"""Train AEGIS's detection model from scratch and compare it with the fixed rules. See ml/README.md."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from app.services import detection_model as dm
from app.services import risk_analysis_service as rules

NAMES = list(dm.FEATURES)
DIRECTION = [NAMES.index(n) for n in ("in_share", "pass_through", "forward_hours", "ends_incoming", "in_vs_out_size")]
MAX_PER_WINDOW = 1000  # a few hub accounts have over 100,000


def load(path):
    d = pd.read_csv(path, header=0, names=["ts", "fb", "fa", "tb", "ta", "received", "rc", "paid", "pc", "kind", "y"], dtype={"fb": str, "tb": str})
    d["ts"] = pd.to_datetime(d.ts, format="%Y/%m/%d %H:%M")
    start = d.ts.min().normalize()
    # After day 10 the simulator only finishes laundering schemes, so almost everything left is
    # laundering. A model would learn the date; drop it.
    d = d[d.ts < start + pd.Timedelta(days=10)]
    d["window"] = (d.ts >= start + pd.Timedelta(days=5)).astype("int8")
    d["sec"] = (d.ts - start).dt.total_seconds()
    src, dst = d.fb + "/" + d.fa, d.tb + "/" + d.ta
    keep = src != dst  # moves within one account carry no counterparty
    codes, _ = pd.factorize(pd.concat([src[keep], dst[keep]], ignore_index=True))
    half = len(codes) // 2
    d = d[keep]
    def side(account, other, amount, currency, incoming):
        return pd.DataFrame({"account": account, "other": other, "amount": amount.values, "usd": (currency == "US Dollar").values,
                             "incoming": incoming, "sec": d.sec.values, "window": d.window.values, "y": d.y.values})
    return pd.concat([side(codes[:half], codes[half:], d.paid, d.pc, False), side(codes[half:], codes[:half], d.received, d.rc, True)])


def work(chunk):
    out = []
    for account, window, sec, amount, inc, other, usd, y in chunk:
        x = dm.features(sec, amount, inc)
        out.append((account, window, usd, y, x, by_rules(sec, amount, inc, other) if account % 5 == 0 and window == 1 else False))
    return out


def by_rules(sec, amount, incoming, other):
    """Whether the fixed rules find anything, using the app's own code"""
    tx = [SimpleNamespace(txn_id=i, amount=a, timestamp=datetime.fromtimestamp(s, timezone.utc), txn_type="", direction="in" if d else "out",
                          counterparty=str(c), country=None) for i, (s, a, d, c) in enumerate(zip(sec, amount, incoming, other))]
    return bool(rules.rule_findings(SimpleNamespace(expected_monthly_volume=None), tx))


def windows(d):
    d = d.sort_values(["account", "window", "sec"], kind="stable")
    key = d.account.values.astype("int64") * 2 + d.window.values
    starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    ends = np.r_[starts[1:], len(key)]
    cols = [d[c].values for c in ("sec", "amount", "incoming", "other")]
    usd, y, account, window = d.usd.values, d.y.values, d.account.values, d.window.values
    small = [(s, e) for s, e in zip(starts, ends) if e - s < dm.MIN_TRANSACTIONS]
    missed = sum(y[s:e].any() for s, e in small)
    jobs = [(int(account[s]), int(window[s]), *(c[s:min(e, s + MAX_PER_WINDOW)] for c in cols), bool(usd[s:e].all()), bool(y[s:e].any()))
            for s, e in zip(starts, ends) if e - s >= dm.MIN_TRANSACTIONS]
    size = 4000
    with ProcessPoolExecutor(6) as pool:
        rows = [r for part in pool.map(work, [jobs[i:i + size] for i in range(0, len(jobs), size)]) for r in part]
    return rows, int(missed)


def export(clf, info, typical, ranks):
    parts = {k: [] for k in ("feature", "threshold", "left", "right", "nan_left", "value")}
    roots, offset = [], 0
    for (tree,) in clf._predictors:
        n = tree.nodes
        inner = n["is_leaf"] == 0
        roots.append(offset)
        parts["feature"].append(n["feature_idx"].astype("int16"))
        parts["threshold"].append(n["num_threshold"])
        parts["left"].append(np.where(inner, n["left"].astype("int64") + offset, 0).astype("int32"))   # 0 marks a leaf
        parts["right"].append(np.where(inner, n["right"].astype("int64") + offset, 0).astype("int32"))
        parts["nan_left"].append(n["missing_go_to_left"].astype(bool))
        parts["value"].append(n["value"])
        offset += len(n)
    np.savez_compressed(dm.MODEL_PATH, roots=np.array(roots), baseline=np.ravel(clf._baseline_prediction)[0], typical=typical, ranks=ranks,
                        info=json.dumps(info), **{k: np.concatenate(v) for k, v in parts.items()})
    dm._load.cache_clear()


def at(flag, y):
    hits = int((flag & y).sum())
    return {"alerts": int(flag.sum()), "caught": hits, "recall": round(hits / max(int(y.sum()), 1), 4), "precision": round(hits / max(int(flag.sum()), 1), 4)}


def main(path):
    rows, too_small = windows(load(path))
    account, window, usd, y, x, rule = (np.array(c) for c in zip(*rows))
    y, usd, rule = y.astype(bool), usd.astype(bool), rule.astype(bool)
    fold = account % 5
    # Different accounts AND different days, so nothing about a tested account was seen in training
    train, tune, test = (fold >= 2) & (window == 0), (fold == 1) & (window == 0), (fold == 0) & (window == 1)

    # Real imports often lack a direction. Train on a copy with it blanked too.
    xt = x[train]
    no_dir = xt.copy()
    no_dir[:, DIRECTION] = np.nan
    clf = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.02, max_leaf_nodes=15, min_samples_leaf=100,
                                         l2_regularization=5.0, max_features=0.5, early_stopping=False, random_state=0)
    clf.fit(np.vstack([xt, no_dir]), np.tile(y[train], 2))

    p_tune = clf.predict_proba(x[tune])[:, 1]
    threshold = float(np.quantile(p_tune, 0.99))  # the top 1% of accounts get a drafted report
    watch = float(np.quantile(p_tune, 0.95))      # the next 4% go to a person to check
    p = clf.predict_proba(x[test])[:, 1]
    yt, rt, ut = y[test], rule[test], usd[test]
    same = np.zeros(len(p), bool)
    same[np.argsort(-p)[:rt.sum()]] = True
    usd_same = np.zeros(int(ut.sum()), bool)
    usd_same[np.argsort(-p[ut])[:rt[ut].sum()]] = True
    blank = x[test].copy()
    blank[:, DIRECTION] = np.nan
    pb = clf.predict_proba(blank)[:, 1]
    report = {
        "data": "IBM synthetic AML transactions, HI-Small, first 10 days",
        "windows": {"train": int(train.sum()), "test": int(test.sum()), "laundering_in_test": int(yt.sum()),
                    "laundering_windows_too_small_to_score": too_small, "laundering_windows_scored": int(y.sum())},
        "model": {"roc_auc": round(roc_auc_score(yt, p), 4), "average_precision": round(average_precision_score(yt, p), 4), **at(p >= threshold, yt)},
        "model_including_those_sent_for_a_check": at(p >= watch, yt),
        "model_without_direction": {"roc_auc": round(roc_auc_score(yt, pb), 4), "average_precision": round(average_precision_score(yt, pb), 4), **at(pb >= threshold, yt)},
        "rules": at(rt, yt),
        "model_with_as_many_alerts_as_rules": at(same, yt),
        "us_dollar_accounts_only": {"rules": at(rt[ut], yt[ut]), "model_with_as_many_alerts": at(usd_same, yt[ut])},
    }
    export(clf, {"version": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "features": NAMES, "threshold": threshold, "watch": watch, "report": report},
           np.nanmedian(xt[~y[train]], axis=0), np.quantile(p_tune, np.linspace(0, 1, 1001)))
    probe = x[test][:300]
    mine = np.array([dm.probability(list(r)) for r in np.vstack([probe, blank[:300]])])
    assert np.allclose(mine, clf.predict_proba(np.vstack([probe, blank[:300]]))[:, 1], atol=1e-6), "exported model disagrees with scikit-learn"
    Path(__file__).with_name("report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), "threshold", threshold)


if __name__ == "__main__":
    main(sys.argv[1])
