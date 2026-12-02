"""Refit the AdaBoost MLP 4 reaction head on every eligible snapshot image and export it.

Author: Claude Opus 5.5 (Bubba)
Date: 02-Dec-2026
PURPOSE: The deployed S7 gem emoji (serve_cascade.py) uses the best head from the boosting
         comparison, AdaBoost-SAMME over 4-unit MLPs (run_boosting.py model "ada_mlp4": 10 rounds,
         max_iter 50). Like the README's other exported heads, the deployed one is refit on ALL
         eligible images of the frozen snapshot (no holdout) with seed 0, and written with
         boosting.save_samme next to the other heads, by default
         /Volumes/Team 4TB/data/farm-guardian-clip/result_compare/ada_mlp4_head.npz, plus a small
         .json with the fit facts (snapshot, image count, rounds kept, class order).
         Usage (repo root, T4 venv python):
           python tools/reaction_classifier/export_ada_head.py --snapshot DIR [--output FILE]
SRP/DRY check: Pass — snapshot loading is run_boosting.load_snapshot, the fit is boosting.samme with
               the exact ada_mlp4 settings from run_boosting.model_zoo; only the refit-and-save is new.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boosting as B  # noqa: E402
import classifier  # noqa: E402
import run_boosting  # noqa: E402

WIDTH, MAX_ITER, ROUNDS, SEED = 4, 50, 10, 0  # = run_boosting.model_zoo "ada_mlp4", seed 0


def fit_ada_mlp4(x, y, seed=SEED):
    return B.samme(x, y, seed, {"mlp": lambda *a, **k: B.fit_mlp(*a, width=WIDTH, max_iter=MAX_ITER, **k)}, ROUNDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path,
                        default=classifier.DATA_ROOT / "result_compare" / "ada_mlp4_head.npz")
    args = parser.parse_args()
    torch.set_num_threads(2)
    classes, rows, x, y = run_boosting.load_snapshot(args.snapshot)
    predict = fit_ada_mlp4(x, y)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    B.save_samme(args.output, predict, classes, classifier.REVISION)
    # Round-trip check: the saved file must reproduce the in-memory predictor.
    loaded, _, _ = B.load_samme(args.output)
    diff = float((loaded(x) - predict(x)).abs().max())
    if diff > 1e-5:
        raise SystemExit(f"exported head does not reproduce the fit (max diff {diff})")
    train_acc = float((predict(x).argmax(1) == y.argmax(1)).float().mean())
    meta = {"head": "ada_mlp4 (AdaBoost-SAMME, 4-unit GELU MLP learners)", "seed": SEED,
            "width": WIDTH, "max_iter": MAX_ITER, "max_rounds": ROUNDS, "rounds_kept": predict.rounds_used,
            "classes": classes, "images": len(rows), "snapshot": str(args.snapshot),
            "rows_json_sha256": hashlib.sha256((args.snapshot / "rows.json").read_bytes()).hexdigest(),
            "encoder_revision": classifier.REVISION, "train_accuracy_in_sample": round(train_acc, 3),
            "exported_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    args.output.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
