"""Compare the deployed S7 gem head with retrained candidates on pictures none of them saw.

Author: Claude Opus 5.6 (Bubba)
Date: 25-Dec-2026
PURPOSE: Decides whether a retrained ada_mlp4 head should replace the deployed one. The archive
         backfill added about 2000 pictures from before anybody used the reject emoji, so "train on
         everything" and "train only since DAY" are different models. Each candidate is a training
         start day. The start day is chosen on a validation window inside the training period; the
         final test window (day >= --holdout-from) is only used to report. The CLIP-L reject filter
         threshold is re-picked on training days with the rule from experiments/clip-wrong-filter
         (highest reject recall at >= 70% precision). The deployed head and threshold are scored on
         the same test pictures. Balanced accuracy (mean of approve and reject recall) is the
         selection number because the two classes are very uneven.
         Usage: python tools/reaction_classifier/retrain_eval.py --snapshot DIR --images DIR
                --old-head FILE --old-snapshot DIR --output FILE
SRP/DRY check: Pass — fit is export_ada_head.fit_ada_mlp4, loading is run_boosting.load_snapshot,
               old head is boosting.load_samme, filter scores are experiments' cascade.x_scores.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "experiments" / "clip-wrong-filter")]
import boosting  # noqa: E402
import cascade  # noqa: E402
import cascade_rule  # noqa: E402
import classifier  # noqa: E402
import run_boosting  # noqa: E402
from export_ada_head import fit_ada_mlp4  # noqa: E402

SEEDS = (0, 1, 2, 3, 4)


def pick_threshold(score, truth):
    best = None
    for th in sorted(set(np.round(score, 4))):
        flagged = score >= th
        if flagged.sum() < 3:
            continue
        precision = float((truth[flagged] == 1).mean())
        recall = float((flagged & (truth == 1)).sum() / max(1, (truth == 1).sum()))
        if precision >= 0.7 and (best is None or recall > best[1]):
            best = (float(th), recall)
    return best[0] if best else None


def measure(pred, truth):
    recall = [float((pred[truth == c] == c).mean()) if (truth == c).any() else None for c in range(3)]
    return {"accuracy": round(float((pred == truth).mean()), 3),
            "balanced_approve_reject": round((recall[0] + recall[1]) / 2, 3),
            "approve_recall": round(recall[0], 3), "reject_recall": round(recall[1], 3),
            "unsure_recall": None if recall[2] is None else round(recall[2], 3)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--old-head", type=Path, required=True)
    ap.add_argument("--old-snapshot", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--validate-from", default="2026-11-30")
    ap.add_argument("--holdout-from", default="2026-12-02")
    ap.add_argument("--starts", nargs="+", default=["2026-05-01", "2026-10-27", "2026-11-18"])
    args = ap.parse_args()
    torch.set_num_threads(4)
    classes, rows, x, y = run_boosting.load_snapshot(args.snapshot)
    assert classes == ["approve", "reject", "unsure"], classes
    truth = y.argmax(1).numpy()
    day = np.array([r["day"] for r in rows])
    group = np.array([r["group"] for r in rows])
    cache = args.snapshot / "x_scores.npy"
    if cache.exists():
        filter_score = np.load(cache)
    else:
        filter_score = cascade.x_scores([str(args.images / r["image"]) for r in rows],
                                        str(classifier.DATA_ROOT / "model-vit-l-14" / "ViT-L-14.pt"))
        np.save(cache, filter_score)
    old_images = {r["image"] for r in json.loads((args.old_snapshot / "rows.json").read_text())["rows"]}
    seen = np.array([r["image"] in old_images for r in rows])
    seen_groups = set(group[seen])

    def fit_eval(start, end, test):
        """Fit on start <= day < end minus test burst groups; score five seeds on test."""
        train = np.where((day >= start) & (day < end) & ~np.isin(group, group[test]))[0]
        th = pick_threshold(filter_score[train], truth[train])
        out = {"start": start, "train": len(train), "train_counts": np.bincount(truth[train], minlength=3).tolist(),
               "x_threshold": th, "head_alone": [], "cascade_new_threshold": [], "cascade_old_threshold": []}
        for seed in SEEDS:
            pred = fit_ada_mlp4(x[train], y[train], seed)(x[test]).argmax(1).numpy()
            out["head_alone"].append(measure(pred, truth[test]))
            for key, t in (("cascade_new_threshold", th), ("cascade_old_threshold", cascade_rule.X_THRESHOLD)):
                p = pred if t is None else np.where(filter_score[test] >= t, 1, pred)
                out[key].append(measure(p, truth[test]))
        for key in ("head_alone", "cascade_new_threshold", "cascade_old_threshold"):
            runs = out[key]
            out[key] = {"seed0": runs[0], "mean": {k: round(float(np.mean([r[k] for r in runs])), 3)
                                                   for k in runs[0] if runs[0][k] is not None}}
        return out

    val = np.where((day >= args.validate_from) & (day < args.holdout_from))[0]
    test = np.where((day >= args.holdout_from) & ~seen & ~np.isin(group, list(seen_groups)))[0]
    old, _, _ = boosting.load_samme(args.old_head)
    old_pred = old(x[test]).argmax(1).numpy()
    report = {"validation": {"from": args.validate_from, "counts": np.bincount(truth[val], minlength=3).tolist(),
                             "candidates": [fit_eval(s, args.validate_from, val) for s in args.starts]},
              "test": {"from": args.holdout_from, "counts": np.bincount(truth[test], minlength=3).tolist(),
                       "always_approve": measure(np.zeros_like(test), truth[test]),
                       "deployed_head_alone": measure(old_pred, truth[test]),
                       "deployed_cascade": measure(np.where(filter_score[test] >= cascade_rule.X_THRESHOLD, 1, old_pred),
                                                   truth[test]),
                       "candidates": [fit_eval(s, args.holdout_from, test) for s in args.starts]}}
    args.output.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
