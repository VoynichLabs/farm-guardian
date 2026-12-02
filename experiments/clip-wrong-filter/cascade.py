#!/usr/bin/env python3
# Author: Claude Opus 5.5 (Bubba)
# Date: 02-December-2026
# PURPOSE: OpenMind's cascade idea (Arena #farm, 02-Dec-2026): run the CLIP
#          zero-shot "animal showing back" vs "chicken" ❌ filter FIRST; any
#          picture it flags is called reject, everything else gets the existing
#          trained reaction classifier's call (tools/reaction_classifier on the
#          reaction-svm branch). Uses the frozen snapshot_20261201 and the exact
#          same temporal holdout (UTC day >= 2026-11-30, burst-overlapping train
#          images dropped) as the boosting/SVM docs, and their saved per-seed
#          test probabilities, so the comparison is matched. The ❌ threshold is
#          chosen on TRAIN days only, never on the holdout. Read-only on all inputs.
# SRP/DRY check: Pass — the split rule is copied from run_boosting.split (one line
#                of logic, not importable without torch-side deps of that branch);
#                head probabilities are reused from saved .npy files, not retrained.
import argparse, json, sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from open_clip.openai import load_openai_model
from open_clip.tokenizer import tokenize
from open_clip.transform import image_transform

PROMPTS = ["animal showing back", "chicken"]
CLASSES = ["approve", "reject", "unsure"]


def split(rows, holdout_from):
    test = [i for i, r in enumerate(rows) if r["day"] >= holdout_from]
    tg = {rows[i]["group"] for i in test}
    train = [i for i, r in enumerate(rows) if r["day"] < holdout_from and r["group"] not in tg]
    return train, test


def x_scores(paths, ckpt):
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    model = load_openai_model(ckpt, device=dev).float().eval()
    pre = image_transform(model.visual.image_size, is_train=False)
    with torch.no_grad():
        t = model.encode_text(tokenize(PROMPTS).to(dev)).float()
        t = t / t.norm(dim=-1, keepdim=True)
        out = []
        for i in range(0, len(paths), 16):
            ims = torch.stack([pre(Image.open(p).convert("RGB")) for p in paths[i:i + 16]]).to(dev)
            f = model.encode_image(ims).float()
            f = f / f.norm(dim=-1, keepdim=True)
            out.extend((100.0 * f @ t.T).softmax(-1)[:, 0].cpu().tolist())
    return np.array(out)


def metrics(pred, y):
    """pred, y: class indices. y = majority vote class."""
    acc = float((pred == y).mean())
    r = {"accuracy": round(acc, 3)}
    for c, name in enumerate(CLASSES[:2]):
        tp = int(((pred == c) & (y == c)).sum())
        r[f"{name}_recall"] = round(tp / max(1, int((y == c).sum())), 3)
        r[f"{name}_precision"] = round(tp / int((pred == c).sum()), 3) if (pred == c).any() else None
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--probs", required=True, nargs="+", help="saved test_probs_*.npy (seeds x test x 3)")
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--holdout-from", default="2026-11-30")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    rows = json.loads((Path(a.snapshot) / "rows.json").read_text())["rows"]
    train, test = split(rows, a.holdout_from)
    votes = np.array([[r["votes"].get(c, 0) for c in CLASSES] for r in rows], float)
    y = votes.argmax(1)
    s = x_scores([str(Path(a.images) / r["image"]) for r in rows], a.checkpoint)
    tr, te = np.array(train), np.array(test)

    # Pick the ❌ threshold on train days only: highest reject recall while the
    # flagged train pictures are still at least 70% real rejects.
    best = None
    for th in sorted(set(np.round(s[tr], 4))):
        f = s[tr] >= th
        if f.sum() < 3:
            continue
        prec = float((y[tr][f] == 1).mean())
        rec = float((f & (y[tr] == 1)).sum() / max(1, (y[tr] == 1).sum()))
        if prec >= 0.7 and (best is None or rec > best[2]):
            best = (float(th), prec, rec, int(f.sum()))
    th = best[0] if best else 0.5
    report = {"n_train": len(tr), "n_test": len(te),
              "test_counts": {c: int((y[te] == i).sum()) for i, c in enumerate(CLASSES)},
              "x_threshold_from_train": th,
              "x_filter_on_train": {"reject_precision": best and round(best[1], 3),
                                    "reject_recall": best and round(best[2], 3), "flagged": best and best[3]},
              "x_filter_alone_on_test": metrics(np.where(s[te] >= th, 1, 0), y[te]),
              "x_flagged_on_test": int((s[te] >= th).sum()), "heads": {}}
    for p in a.probs:
        probs = np.load(p).mean(0)  # mean over seeds, matches the docs' seed means
        head = probs.argmax(1)
        casc = np.where(s[te] >= th, 1, head)
        report["heads"][Path(p).stem.replace("test_probs_", "")] = {
            "head_alone": metrics(head, y[te]), "cascade": metrics(casc, y[te]),
            "flips_to_reject": int(((s[te] >= th) & (head != 1)).sum())}
    Path(a.out).write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
