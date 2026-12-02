#!/usr/bin/env python3
# Author: Claude Opus 5.5 (Bubba)
# Date: 02-December-2026 (round 2 prompt sets added same day)
# PURPOSE: One-off experiment asked for by OpenMind in Arena #farm: can a CLIP
#          zero-shot text classifier ("animal showing back" vs "chicken") catch
#          most S7 gem pictures that people marked with an X (image_labels.label
#          = 'wrong')? Reads data/guardian.db READ-ONLY (image_labels joined to
#          image_archive), scores every labeled picture with open_clip ViT-L-14
#          (OpenAI weights) against a few prompt sets, and writes per-image
#          scores (scores.csv) plus a summary (recall of X pictures vs flag rate
#          on liked and silent pictures, ROC AUC) as summary.json. Touches no
#          pipeline state.
# SRP/DRY check: Pass — standalone experiment over the image_labels table that
#                scripts/arena-label-sync.py already maintains; adds no new store.
import argparse, csv, json, sqlite3, sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
import open_clip
from open_clip.openai import load_openai_model
from open_clip.transform import image_transform

REPO = Path(__file__).resolve().parents[2]

# In every set the LAST prompt is the "good picture" class; score = 1 - P(last).
PROMPT_SETS = {
    "literal": ["animal showing back", "chicken"],
    "templated": ["a photo of an animal showing its back to the camera",
                  "a photo of a chicken"],
    "multi": ["a photo of an animal showing its back to the camera",
              "a blurry photo",
              "a photo of an empty yard with no animals",
              "a close-up of feathers with no head visible",
              "a photo of a chicken looking at the camera"],
    # Round 2 (OpenMind, 02-Dec-2026): add classes for the missed ❌ kinds seen in
    # round 1 — bird cut off at the frame edge, comb filling the frame, head cut off.
    "failure_short": ["animal showing back",
                      "chicken cut off at the edge of the photo",
                      "extreme close-up of a chicken comb",
                      "chicken with its head cut off by the frame",
                      "chicken"],
    "failure_templated": ["a photo of a chicken showing its back to the camera",
                          "a photo of a chicken cut off at the edge of the frame",
                          "an extreme close-up of a red chicken comb filling the frame",
                          "a photo of a chicken whose head is outside the frame",
                          "a photo of a whole chicken with its head and face clearly visible"],
}


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    if len(pos) == 0 or len(neg) == 0:
        return None
    allv = np.concatenate([pos, neg])
    order = allv.argsort()
    ranks = np.empty(len(allv)); ranks[order] = np.arange(1, len(allv) + 1)
    _, inv, cnt = np.unique(allv, return_inverse=True, return_counts=True)
    ranks = (np.bincount(inv, ranks) / cnt)[inv]  # average ranks over ties
    return round(float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2)
                       / (len(pos) * len(neg))), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(REPO / "data/guardian.db"))
    ap.add_argument("--data", default=str(REPO / "data"))
    ap.add_argument("--checkpoint", required=True, help="OpenAI ViT-L-14.pt TorchScript file (farm NAS)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT a.id, a.image_path, GROUP_CONCAT(DISTINCT l.label) FROM image_labels l "
        "JOIN image_archive a ON a.id = l.gem_id WHERE l.removed_at IS NULL "
        "GROUP BY a.id").fetchall()
    items, missing = [], 0
    for gid, path, labels in rows:
        labels = set((labels or "").split(",")) - {""}
        if "wrong" in labels:
            group = "wrong"
        elif labels & {"like", "underscored"}:
            group = "liked"
        elif labels == {"overscored"}:
            group = "silent"   # nobody reacted
        else:
            group = "other"
        p = Path(args.data) / path
        if p.exists():
            items.append((gid, str(p), group))
        else:
            missing += 1
    print(f"{len(items)} labeled pictures on disk, {missing} missing", file=sys.stderr)

    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    # The OpenAI release is a TorchScript archive; open_clip 3.x loader rebuilds it
    # as a normal model without needing the Hugging Face hub.
    model = load_openai_model(args.checkpoint, device=dev).float()  # loader casts to half off-CPU
    pre = image_transform(model.visual.image_size, is_train=False)
    tok = open_clip.get_tokenizer("ViT-L-14")
    model.eval()
    with torch.no_grad():
        text_feats = {}
        for k, prompts in PROMPT_SETS.items():
            t = model.encode_text(tok(prompts).to(dev)).float()
            text_feats[k] = t / t.norm(dim=-1, keepdim=True)
        scores = {k: [] for k in PROMPT_SETS}
        B = 16
        for i in range(0, len(items), B):
            batch = items[i:i + B]
            ims = torch.stack([pre(Image.open(p).convert("RGB")) for _, p, _ in batch]).to(dev)
            f = model.encode_image(ims).float()
            f = f / f.norm(dim=-1, keepdim=True)
            for k, t in text_feats.items():
                prob = (100.0 * f @ t.T).softmax(dim=-1).cpu().numpy()
                scores[k].extend((1.0 - prob[:, -1]).tolist())
            if (i // B) % 10 == 0:
                print(f"{i + len(batch)}/{len(items)}", file=sys.stderr)

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    with open(out / "scores.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["gem_id", "group", "path"] + list(PROMPT_SETS))
        for j, (gid, p, g) in enumerate(items):
            w.writerow([gid, g, p] + [f"{scores[k][j]:.4f}" for k in PROMPT_SETS])

    groups = np.array([g for _, _, g in items])
    summary = {"n": {g: int((groups == g).sum()) for g in ("wrong", "liked", "silent", "other")},
               "missing_files": missing}
    for k in PROMPT_SETS:
        s = np.array(scores[k])
        wr, lk, sl = s[groups == "wrong"], s[groups == "liked"], s[groups == "silent"]
        res = {"auc_wrong_vs_liked": auc(wr, lk), "auc_wrong_vs_silent": auc(wr, sl),
               "auc_wrong_vs_all_others": auc(wr, s[groups != "wrong"]), "operating_points": []}
        for th in (0.5,) + tuple(float(np.quantile(wr, 1 - r)) for r in (0.5, 0.7, 0.8, 0.9)):
            res["operating_points"].append({
                "threshold": round(th, 4),
                "recall_wrong": round(float((wr >= th).mean()), 3),
                "flag_rate_liked": round(float((lk >= th).mean()), 3),
                "flag_rate_silent": round(float((sl >= th).mean()), 3)})
        summary[k] = res
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
