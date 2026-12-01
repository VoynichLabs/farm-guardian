"""Run baselines, boosting and ensembles on one frozen snapshot and write metrics.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Loads a snapshot made by snapshot.py, builds one temporal holdout (UTC day >= --holdout-from)
         with burst-grouped splitting (training images sharing a burst group with any test image are
         dropped), then fits every model with five seeds and writes metrics.json plus per-seed test
         probabilities. Gradient-boosting stage counts are chosen on a validation day inside the
         training period, never on the test day. A paired bootstrap over burst groups compares each
         combined model with the best single head.
         Usage: python tools/reaction_classifier/run_boosting.py --snapshot DIR --output DIR
SRP/DRY check: Pass — models live in boosting.py/classifier.py/hopfield.py; this file only orchestrates.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boosting as B  # noqa: E402
import hopfield  # noqa: E402

SEEDS = (0, 1, 2, 3, 4)


def load_snapshot(path):
    meta = json.loads((Path(path) / "rows.json").read_text())
    classes, rows = meta["classes"], meta["rows"]
    x = torch.from_numpy(np.load(Path(path) / "embeddings.npy"))
    votes = torch.tensor([[r["votes"].get(c, 0) for c in classes] for r in rows], dtype=torch.float32)
    return classes, rows, x, votes / votes.sum(1, keepdim=True)


def split(rows, holdout_from, validation_day):
    test = [i for i, r in enumerate(rows) if r["day"] >= holdout_from]
    test_groups = {rows[i]["group"] for i in test}
    train = [i for i, r in enumerate(rows) if r["day"] < holdout_from and r["group"] not in test_groups]
    dropped = sum(r["day"] < holdout_from for r in rows) - len(train)
    val = [i for i in train if rows[i]["day"] == validation_day]
    fit = [i for i in train if rows[i]["day"] != validation_day]
    return train, test, val, fit, dropped


def model_zoo(x, y, train, val, fit, test):
    """name -> function(seed) returning test probabilities."""
    xt, yt, xe = x[train], y[train], x[test]
    hop = lambda v: B.fit_hopfield(v)
    pool = {"linear": B.fit_linear, "mlp8": lambda *a, **k: B.fit_mlp(*a, width=8, **k),
            "hop_linear": hop("linear"), "hop_leaky": hop("leaky_relu")}
    big = {"linear": B.fit_linear, "mlp32": B.fit_mlp, "hop_linear": hop("linear"),
           "hop_leaky": hop("leaky_relu"), "hop_highway": hop("highway")}
    zoo = {
        "single_linear": lambda s: B.fit_linear(xt, yt, s).predict(xe),
        "single_mlp32": lambda s: B.fit_mlp(xt, yt, s).predict(xe),
    }
    for v in hopfield.VARIANTS:
        zoo[f"single_hopfield_{v}"] = (lambda v: lambda s: B.fit_hopfield(v)(xt, yt, s).predict(xe))(v)
    for width in (4, 8):
        zoo[f"ada_mlp{width}"] = (lambda w: lambda s: B.samme(
            xt, yt, s, {"mlp": lambda *a, **k: B.fit_mlp(*a, width=w, max_iter=50, **k)}, 10)(xe))(width)
    zoo["samme_mixed"] = lambda s: B.samme(xt, yt, s, pool, 10)(xe)
    for name, kinds in (("gb_linear", ["linear"]), ("gb_mlp", ["mlp"]), ("gb_alt", ["linear", "mlp"])):
        def run(s, kinds=kinds):
            m, _ = B.gradient_boost_early_stop(x[fit], y[fit], x[val], y[val], s, kinds, 30)
            return B.gradient_boost(xt, yt, s, kinds, max(m, 1))(xe) if m else yt.mean(0).expand(len(xe), -1)
        zoo[name] = run
    zoo["vote_matched"] = lambda s: B.soft_vote(xt, yt, s, pool)(xe)
    zoo["vote_all"] = lambda s: B.soft_vote(xt, yt, s, big)(xe)
    return zoo


def paired_bootstrap(rows_test, y_test, p_a, p_b, draws=2000, seed=0):
    """Difference (a - b) in log loss and accuracy, resampling burst groups. Negative log-loss diff = a better."""
    groups = np.array([r["group"] for r in rows_test])
    unique = np.unique(groups)
    index = {g: np.where(groups == g)[0] for g in unique}
    top, truth = y_test.max(1)
    clear = ((y_test == top[:, None]).sum(1) == 1).numpy()
    truth = truth.numpy()
    ll = lambda p: -(y_test * p.clamp_min(1e-12).log()).sum(1).numpy()
    la, lb = ll(p_a), ll(p_b)
    ca, cb = (p_a.argmax(1).numpy() == truth), (p_b.argmax(1).numpy() == truth)
    rng = np.random.default_rng(seed)
    dl, da = [], []
    for _ in range(draws):
        pick = np.concatenate([index[g] for g in rng.choice(unique, len(unique))])
        c = pick[clear[pick]]
        dl.append(la[pick].mean() - lb[pick].mean())
        if len(c):
            da.append(ca[c].mean() - cb[c].mean())
    q = lambda v: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
    return {"logloss_diff_mean": float(np.mean(dl)), "logloss_diff_ci95": q(dl),
            "accuracy_diff_mean": float(np.mean(da)), "accuracy_diff_ci95": q(da)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--holdout-from", default="2026-11-30")
    parser.add_argument("--validation-day", default="2026-11-29")
    parser.add_argument("--only", nargs="*", help="Run only these model names (debugging)")
    args = parser.parse_args()
    torch.set_num_threads(2)
    classes, rows, x, y = load_snapshot(args.snapshot)
    train, test, val, fit, dropped = split(rows, args.holdout_from, args.validation_day)
    zoo = model_zoo(x, y, train, val, fit, test)
    args.output.mkdir(parents=True, exist_ok=True)
    y_train, y_test = y[train], y[test]
    seed_metrics, mean_probs = {}, {}
    for name, run in zoo.items():
        if args.only and name not in args.only:
            continue
        per_seed, probs = [], []
        for s in SEEDS:
            p = run(s)
            probs.append(p)
            per_seed.append(B.report(y_test, p, y_train, classes))
        seed_metrics[name] = per_seed
        mean_probs[name] = torch.stack(probs).mean(0)
        np.save(args.output / f"test_probs_{name}.npy", torch.stack(probs).numpy())
        print(name, "logloss %.4f acc %.3f" % (np.mean([m["log_loss"] for m in per_seed]),
                                               np.mean([m["accuracy"] for m in per_seed])), flush=True)
    keys = [k for k in next(iter(seed_metrics.values()))[0] if isinstance(next(iter(seed_metrics.values()))[0][k], (float, type(None)))]
    summary = {}
    for name, per_seed in seed_metrics.items():
        summary[name] = {}
        for k in keys:
            vals = [m[k] for m in per_seed if m[k] is not None]
            summary[name][k] = {"mean": float(np.mean(vals)), "sd": float(np.std(vals))} if vals else None
    singles = [n for n in summary if n.startswith("single_")]
    best = min(singles, key=lambda n: summary[n]["log_loss"]["mean"]) if singles else None
    test_rows = [rows[i] for i in test]
    boots = {}
    if best:
        for name in summary:
            if name != best:
                boots[name] = paired_bootstrap(test_rows, y_test, mean_probs[name], mean_probs[best])
    out = {"classes": classes, "holdout_from": args.holdout_from, "validation_day": args.validation_day,
           "train_images": len(train), "test_images": len(test), "dropped_burst_overlap": dropped,
           "train_counts": dict(zip(classes, (y_train > 0).sum(0).tolist())),
           "test_counts": dict(zip(classes, (y_test > 0).sum(0).tolist())),
           "best_single_by_test_logloss": best, "summary": summary, "bootstrap_vs_best_single": boots,
           "per_seed": seed_metrics}
    (args.output / "metrics.json").write_text(json.dumps(out, indent=1))
    print("best single:", best)


if __name__ == "__main__":
    main()
