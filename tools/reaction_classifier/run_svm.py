"""Run the RBF-SVM and source-only comparison on the frozen reaction snapshot.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Uses the same snapshot, temporal holdout (UTC day >= 2026-11-30), burst-grouped split and
         CLIP embeddings as run_boosting.py. Tunes the SVM's C and gamma on forward-chaining
         validation folds carved from the training days (never the holdout), for class weighting
         none and balanced separately. Fits the source-only baseline (labeling pipeline only), then
         compares SVM, source-only, training-majority and the saved test probabilities of the
         boosting run (Hopfield-linear, MLP 32, AdaBoost MLP 4, gradient-boost MLP) with bootstrap
         95% intervals over burst groups, per-source breakdowns and label mix per source.
         Usage: python tools/reaction_classifier/run_svm.py --snapshot DIR --boosting DIR
                --source-map FILE --output DIR
SRP/DRY check: Pass — split/load from run_boosting, models/metrics from svm_eval.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_boosting as RB  # noqa: E402
import svm_eval as S  # noqa: E402

SEEDS = (0, 1, 2, 3, 4)
C_GRID = (0.1, 0.3, 1, 3, 10, 30, 100)
GAMMA_MULT = (0.25, 0.5, 1, 2, 4, 8)
CUTS = ("2026-11-17", "2026-11-25", "2026-11-29")
EXISTING = {"hopfield_linear": "single_hopfield_linear", "mlp32": "single_mlp32",
            "ada_mlp4_boosted": "ada_mlp4", "gb_mlp_boosted": "gb_mlp"}
KEYS = ["log_loss", "accuracy", "approve_recall", "approve_precision", "reject_recall", "reject_precision",
        "unsure_recall", "unsure_precision", "approve_auc", "reject_auc"]


def label_mix(y, sources, idx):
    out = {}
    for s in sorted(set(sources[i] for i in idx)):
        mine = [i for i in idx if sources[i] == s]
        counts = Counter(S.CLASSES[int(y[i].argmax())] for i in mine)
        out[s] = {"n": len(mine), **{c: counts.get(c, 0) for c in S.CLASSES}}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--boosting", type=Path, required=True)
    ap.add_argument("--source-map", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--holdout-from", default="2026-11-30")
    ap.add_argument("--draws", type=int, default=2000)
    a = ap.parse_args()
    classes, rows, xt, yt = RB.load_snapshot(a.snapshot)
    assert tuple(classes) == S.CLASSES, classes
    x, y = xt.numpy(), yt.numpy()
    smap = json.loads(a.source_map.read_text())
    sources = [smap[r["image"]] for r in rows]
    train, test, _, _, dropped = RB.split(rows, a.holdout_from, "2026-11-29")
    ytr, yte = y[train], y[test]
    prior = ytr.mean(0)
    gscale = 1.0 / (x.shape[1] * x[train].var())
    gammas = [float(gscale * m) for m in GAMMA_MULT]
    models, tuning = {}, {}
    for name, balanced in (("svm_unweighted", False), ("svm_balanced", True)):
        best, table, fold_sizes = S.tune_svm(x, y, rows, train, CUTS, C_GRID, gammas, balanced)
        tuning[name] = {"best": best, "grid": table, "fold_sizes_fit_val": fold_sizes}
        probs = []
        for s in SEEDS:
            m = S.fit_svm(x[train], ytr, best["C"], best["gamma"], balanced, s)
            probs.append(S.full_probs(m, x[test]))
        models[name] = np.stack(probs)
    src_p, src_table = S.source_only_probs([sources[i] for i in train], ytr, [sources[i] for i in test])
    models["source_only"] = src_p[None]
    models["majority_prior"] = np.tile(prior, (len(test), 1))[None]
    models["majority_prior"][0] = np.eye(3)[prior.argmax()] * (1 - 3e-6) + 1e-6  # hard "always approve"
    for label, file in EXISTING.items():
        arr = np.load(a.boosting / f"test_probs_{file}.npy")
        assert arr.shape[1] == len(test), (arr.shape, len(test))
        models[label] = arr
    # note: the boosting doc scored the majority baseline's log loss with the training prior
    models["majority_prior"] = np.tile(prior, (len(test), 1))[None]
    groups = [rows[i]["group"] for i in test]
    draws = S.bootstrap_indices(groups, a.draws)
    point = {n: S.seed_mean(yte, p) for n, p in models.items()}
    ci = {n: S.bootstrap_model(yte, p, draws, KEYS) for n, p in models.items()}
    # majority accuracy is argmax of prior (always approve); metrics_np handles via argmax
    ref = "source_only"
    vs_source = {n: S.bootstrap_diff(yte, p, models[ref], draws, ["log_loss", "accuracy", "reject_recall", "approve_auc", "reject_auc"])
                 for n, p in models.items() if n != ref}
    heads = list(EXISTING)
    best_head = min(heads, key=lambda n: point[n]["log_loss"])
    best_svm = min(("svm_unweighted", "svm_balanced"), key=lambda n: point[n]["log_loss"])
    vs_best_head = {n: S.bootstrap_diff(yte, models[n], models[best_head], draws, ["log_loss", "accuracy", "reject_recall", "approve_auc", "reject_auc"])
                    for n in ("svm_unweighted", "svm_balanced")}
    src_test = [sources[i] for i in test]
    per_source = {}
    for s in sorted(set(src_test)):
        idx = np.array([k for k, v in enumerate(src_test) if v == s])
        per_source[s] = {n: {k: v for k, v in S.seed_mean(yte, p, idx).items()
                             if k in ("log_loss", "accuracy", "reject_recall", "approve_recall", "approve_auc", "reject_auc")}
                         for n, p in models.items()}
    out = {"holdout_from": a.holdout_from, "train_images": len(train), "test_images": len(test),
           "dropped_burst_overlap": dropped, "validation_cuts": CUTS, "tuning": tuning,
           "source_only_table": {k: v.tolist() for k, v in src_table.items()},
           "label_mix_train": label_mix(y, sources, train), "label_mix_test": label_mix(y, sources, test),
           "best_head_by_log_loss": best_head, "best_svm_by_test_log_loss": best_svm,
           "point": point, "ci95": ci, "diff_vs_source_only": vs_source, "svm_diff_vs_best_head": vs_best_head,
           "per_source_point": per_source}
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / "svm_metrics.json").write_text(json.dumps(out, indent=1))
    for n, p in models.items():
        np.save(a.output / f"test_probs_{n}.npy", p)
    print(json.dumps({"label_mix_train": out["label_mix_train"], "label_mix_test": out["label_mix_test"],
                      "best": {n: tuning[n]["best"] for n in tuning}, "folds": tuning["svm_unweighted"]["fold_sizes_fit_val"]}, indent=1))
    for n in point:
        m = point[n]
        f = lambda k: "-" if m[k] is None else "%.2f" % m[k]
        print(f"{n:18s} ll {m['log_loss']:.3f} acc {f('accuracy')} apprR {f('approve_recall')} apprP {f('approve_precision')} "
              f"rejR {f('reject_recall')} rejP {f('reject_precision')} aucA {f('approve_auc')} aucR {f('reject_auc')}")


if __name__ == "__main__":
    main()
