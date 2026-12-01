"""RBF-SVM head, source-only baseline and bootstrap metrics for the reaction classifier.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Pure functions used by run_svm.py: an RBF-kernel SVM head with Platt probabilities (and
         forward-chaining, burst-grouped validation for C/gamma), a source-only predictor (smoothed
         label frequencies per labeling pipeline), a numpy metric set that matches boosting.report
         (log loss on all images; accuracy/recall/precision/AUC on clear-plurality images), and
         group-resampling bootstrap helpers (single-model and paired) that average over seeds.
SRP/DRY check: Pass — split/snapshot loading are reused from run_boosting; metrics mirror
         boosting.report definitions and are cross-checked against it in test_svm.py.
"""
import numpy as np
from sklearn.svm import SVC

CLASSES = ("approve", "reject", "unsure")


def hard_labels(y):
    return np.asarray(y).argmax(1)


def full_probs(model, x, k=3):
    """SVC probabilities padded to k classes (a class absent from training gets ~0)."""
    p = np.full((len(x), k), 1e-6)
    p[:, model.classes_] = model.predict_proba(x)
    return p / p.sum(1, keepdims=True)


def fit_svm(x, y, c, gamma, balanced, seed):
    labels = hard_labels(y)
    model = SVC(kernel="rbf", C=c, gamma=gamma, probability=True,
                class_weight="balanced" if balanced else None, random_state=seed)
    model.fit(np.asarray(x), labels)
    return model


def log_loss_np(y, p):
    return float(-(np.asarray(y) * np.log(np.clip(p, 1e-12, None))).sum(1).mean())


def forward_folds(rows, train, cuts, y=None, min_fit=20):
    """Forward-chaining folds inside the training set: validation = days in [cut_i, cut_i+1),
    fit = earlier days only, with fit images sharing a burst group with validation dropped."""
    bounds = list(cuts) + ["9999"]
    folds = []
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        val = [i for i in train if lo <= rows[i]["day"] < hi]
        groups = {rows[i]["group"] for i in val}
        fit = [i for i in train if rows[i]["day"] < lo and rows[i]["group"] not in groups]
        if val and len(fit) >= min_fit and (y is None or len(set(np.asarray(y)[fit].argmax(1))) >= 2):
            folds.append((fit, val))
    return folds


def tune_svm(x, y, rows, train, cuts, c_grid, gamma_grid, balanced, seed=0):
    """Pick (C, gamma) by mean pooled validation log loss over forward folds. Returns (best, table)."""
    folds = forward_folds(rows, train, cuts, y)
    table = []
    for c in c_grid:
        for g in gamma_grid:
            losses, n = 0.0, 0
            for fit, val in folds:
                m = fit_svm(x[fit], y[fit], c, g, balanced, seed)
                losses += log_loss_np(y[val], full_probs(m, x[val])) * len(val)
                n += len(val)
            table.append({"C": c, "gamma": g, "val_log_loss": losses / n})
    best = min(table, key=lambda r: r["val_log_loss"])
    return best, table, [(len(f), len(v)) for f, v in folds]


def source_only_probs(train_sources, y_train, test_sources, alpha=1.0):
    """Per-source label frequencies from training (additive smoothing alpha); unseen source -> overall prior."""
    y_train = np.asarray(y_train)
    prior = y_train.mean(0)
    table = {}
    for s in set(train_sources):
        mask = np.array([t == s for t in train_sources])
        counts = y_train[mask].sum(0) + alpha * prior * len(prior)
        table[s] = counts / counts.sum()
    return np.stack([table.get(s, prior) for s in test_sources]), table


def auc_np(score, positive):
    positive = np.asarray(positive, bool)
    n_pos, n_neg = positive.sum(), (~positive).sum()
    if n_pos == 0 or n_neg == 0:
        return None
    ranks = np.argsort(np.argsort(score, kind="stable"), kind="stable").astype(float)
    # average ranks over ties
    for v in np.unique(score):
        idx = score == v
        if idx.sum() > 1:
            ranks[idx] = ranks[idx].mean()
    ranks += 1
    return float((ranks[positive].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def metrics_np(y, p, idx=None):
    """Same definitions as boosting.report. idx restricts to a subset (bootstrap resample/with repeats)."""
    y, p = np.asarray(y), np.asarray(p)
    if idx is not None:
        y, p = y[idx], p[idx]
    top = y.max(1)
    clear = (y == top[:, None]).sum(1) == 1
    truth = y.argmax(1)[clear]
    pc = p[clear]
    pred = pc.argmax(1)
    out = {"log_loss": log_loss_np(y, p), "accuracy": float((pred == truth).mean()) if len(truth) else None}
    for i, name in enumerate(CLASSES):
        sup, npred = (truth == i).sum(), (pred == i).sum()
        out[f"{name}_recall"] = float((pred[truth == i] == i).mean()) if sup else None
        out[f"{name}_precision"] = float((truth[pred == i] == i).mean()) if npred else None
        out[f"{name}_auc"] = auc_np(pc[:, i], truth == i) if name != "unsure" else None
    return out


def seed_mean(y, probs, idx=None):
    """probs: (seeds, n, k). Metrics per seed averaged (None values skipped)."""
    per = [metrics_np(y, p, idx) for p in probs]
    return {k: (float(np.mean([m[k] for m in per if m[k] is not None])) if any(m[k] is not None for m in per) else None)
            for k in per[0]}


def bootstrap_indices(groups, draws, seed=0):
    groups = np.asarray(groups)
    unique = np.unique(groups)
    members = {g: np.where(groups == g)[0] for g in unique}
    rng = np.random.default_rng(seed)
    return [np.concatenate([members[g] for g in rng.choice(unique, len(unique))]) for _ in range(draws)]


def _ci(values):
    v = [x for x in values if x is not None]
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] if len(v) > 20 else None


def bootstrap_model(y, probs, draws_idx, keys):
    """95% percentile intervals per metric."""
    res = {k: [] for k in keys}
    for idx in draws_idx:
        m = seed_mean(y, probs, idx)
        for k in keys:
            res[k].append(m[k])
    return {k: _ci(v) for k, v in res.items()}


def bootstrap_diff(y, probs_a, probs_b, draws_idx, keys):
    """Paired a - b: mean difference and 95% interval per metric (same resamples for both models)."""
    res = {k: [] for k in keys}
    for idx in draws_idx:
        ma, mb = seed_mean(y, probs_a, idx), seed_mean(y, probs_b, idx)
        for k in keys:
            res[k].append(None if ma[k] is None or mb[k] is None else ma[k] - mb[k])
    out = {}
    for k, v in res.items():
        clean = [x for x in v if x is not None]
        out[k] = {"mean": float(np.mean(clean)), "ci95": _ci(clean)} if clean else None
    return out
