"""Rolling day-by-day test: does adding newer labels beat the deployed S7 gem head?

Author: Claude Opus 5.6 (Bubba)
Date: 25-Dec-2026
PURPOSE: retrain_eval.py holds out all of December, so it cannot show what December's labels are
         worth. Here each December day is predicted by a head fitted only on earlier days (from
         --start on, pictures sharing a burst group with that day dropped), and all days are pooled
         and compared with the deployed head on the same pictures, same reject filter for both.
         Reports counts of pictures each got right that the other missed, and a burst-group bootstrap.
         Usage: python tools/reaction_classifier/retrain_rolling.py --snapshot DIR --old-head FILE
                --old-snapshot DIR --output FILE [--start DAY] [--from DAY]
SRP/DRY check: Pass — reuses measure() from retrain_eval and fit_ada_mlp4; needs x_scores.npy cached
               in the snapshot by retrain_eval.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boosting  # noqa: E402
import cascade_rule  # noqa: E402
import run_boosting  # noqa: E402
from export_ada_head import fit_ada_mlp4  # noqa: E402
from retrain_eval import measure  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--old-head", type=Path, required=True)
    ap.add_argument("--old-snapshot", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--start", default="2026-11-18")
    ap.add_argument("--from", dest="first", default="2026-12-02")
    args = ap.parse_args()
    torch.set_num_threads(4)
    _, rows, x, y = run_boosting.load_snapshot(args.snapshot)
    truth = y.argmax(1).numpy()
    day = np.array([r["day"] for r in rows])
    group = np.array([r["group"] for r in rows])
    flagged = np.load(args.snapshot / "x_scores.npy") >= cascade_rule.X_THRESHOLD
    old_images = {r["image"] for r in json.loads((args.old_snapshot / "rows.json").read_text())["rows"]}
    old_groups = {g for g, r in zip(group, rows) if r["image"] in old_images}
    old, _, _ = boosting.load_samme(args.old_head)
    index, new_pred = [], []
    for d in sorted(set(day[day >= args.first])):
        test = np.where((day == d) & ~np.isin(group, list(old_groups)))[0]
        if not len(test):
            continue
        train = np.where((day >= args.start) & (day < d) & ~np.isin(group, group[test]))[0]
        probs = torch.stack([fit_ada_mlp4(x[train], y[train], s)(x[test]) for s in range(5)])
        index.append(test)
        new_pred.append(probs.argmax(2).numpy())
    index, new_pred = np.concatenate(index), np.concatenate(new_pred, axis=1)
    fire, t = flagged[index], truth[index]
    old_pred = np.where(fire, 1, old(x[index]).argmax(1).numpy())
    new_pred = np.where(fire[None], 1, new_pred)
    new_right, old_right = (new_pred == t).mean(0), (old_pred == t).astype(float)
    rng, g = np.random.default_rng(0), group[index]
    unique = np.unique(g)
    where = {u: np.where(g == u)[0] for u in unique}
    diffs = []
    for _ in range(2000):
        pick = np.concatenate([where[u] for u in rng.choice(unique, len(unique))])
        diffs.append((new_right[pick] - old_right[pick]).mean())
    out = {"start": args.start, "pictures": len(index), "counts": np.bincount(t, minlength=3).tolist(),
           "deployed": measure(old_pred, t), "retrained_by_seed": [measure(p, t) for p in new_pred],
           "retrained_mean_accuracy": round(float(new_right.mean()), 3),
           "accuracy_diff_ci95": [round(float(v), 3) for v in np.percentile(diffs, [2.5, 97.5])],
           "seed0_only_new_right": int(((new_pred[0] == t) & (old_pred != t)).sum()),
           "seed0_only_old_right": int(((new_pred[0] != t) & (old_pred == t)).sum())}
    args.output.write_text(json.dumps(out, indent=1))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
