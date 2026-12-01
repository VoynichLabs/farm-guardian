"""Freeze one labeled-image + CLIP-embedding snapshot for offline head experiments.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: The reaction-labels backfill keeps adding labels, so comparisons need one fixed dataset.
         Copies labels.json from a collect.py output folder, encodes every eligible image once with
         the frozen CLIP ViT-B/32 and writes embeddings.npy, rows.json (votes, day, camera, dhash,
         burst group) and SNAPSHOT.md (date, counts) under the snapshot folder. Burst groups join
         images within 5 dhash bits, or the same camera within 120 s, so near-duplicate frames
         from one burst always land on the same side of a split.
         Usage: python tools/reaction_classifier/snapshot.py --data DIR --output DIR
SRP/DRY check: Pass — reuses classifier.labeled_images / Encoder / REACTIONS; only adds grouping + freezing.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classifier  # noqa: E402

BURST_SECONDS = 120
DHASH_BITS = 5


def burst_groups(rows):
    """Union-find over rows: near-identical dhash, or same camera posted within BURST_SECONDS."""
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    stamps = [datetime.fromisoformat(r["timestamp"]).timestamp() for r in rows]
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            near = (rows[i]["dhash"] ^ rows[j]["dhash"]).bit_count() <= DHASH_BITS
            burst = rows[i]["camera"] == rows[j]["camera"] and abs(stamps[i] - stamps[j]) <= BURST_SECONDS
            if near or burst:
                parent[find(i)] = find(j)
    roots = {}
    return [roots.setdefault(find(i), len(roots)) for i in range(len(rows))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=classifier.DATA_ROOT / "model")
    args = parser.parse_args()
    torch.set_num_threads(2)
    if args.output.exists():
        raise SystemExit(f"{args.output} exists; a snapshot is frozen, pick a new folder")
    manifest = json.loads((args.data / "labels.json").read_text())
    rows, exclusions = classifier.labeled_images(args.data, manifest)
    counts = Counter(label for row in rows for label in row["labels"])
    classes = sorted(label for label, count in counts.items() if count >= 2)
    rows = [row for row in rows if any(label in row["labels"] for label in classes)]
    groups = burst_groups(rows)
    encoder = classifier.Encoder(args.model)
    batches = []
    for start in range(0, len(rows), 8):
        batch = rows[start:start + 8]
        batches.append(encoder.embed([classifier.read_image(args.data / "images" / r["image"]) for r in batch]))
    x = torch.cat(batches).numpy()
    args.output.mkdir(parents=True)
    shutil.copy(args.data / "labels.json", args.output / "labels.json")
    np.save(args.output / "embeddings.npy", x)
    meta = [{"image": r["image"], "day": r["day"], "timestamp": r["timestamp"], "camera": r["camera"],
             "dhash": str(r["dhash"]), "group": g, "votes": dict(r["labels"])}
            for r, g in zip(rows, groups)]
    (args.output / "rows.json").write_text(json.dumps({"classes": classes, "rows": meta}, indent=1, ensure_ascii=False))
    per_day = Counter(r["day"] for r in rows)
    digest = hashlib.sha256((args.output / "labels.json").read_bytes()).hexdigest()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (args.output / "SNAPSHOT.md").write_text(
        f"Snapshot frozen {now} UTC from {args.data}\n\nlabels.json sha256 {digest}\n"
        f"Rated images in manifest: {manifest['counts']['labeled_images']}; eligible after class filter: {len(rows)}\n"
        f"Classes: {classes}; image counts by label: {dict(counts)}\n"
        f"Burst groups: {len(set(groups))} (dhash <= {DHASH_BITS} bits or same camera within {BURST_SECONDS} s)\n"
        f"Images per UTC day: {dict(sorted(per_day.items()))}\nExclusions: {dict(exclusions)}\n")
    print((args.output / "SNAPSHOT.md").read_text())


if __name__ == "__main__":
    main()
