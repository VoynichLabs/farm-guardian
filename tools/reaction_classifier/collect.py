"""Build the classifier dataset from the farm-guardian archive (no Discord access).

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Replaces Horst's Discord-scraping collector. Reads per-rater reactions from the
         archive_reactions table (plus Arena image_labels) through
         tools.pipeline.reaction_labels.export_rows, copies each labeled image next to the dataset
         and writes labels.json in the layout classifier.py consumes: rows with image (sha256.jpg),
         timestamp (posted date), camera, message_id, votes {rater number: [emoji]}.
         Needs no token and makes no network call. Read-only against the database.
         Usage (from the repo root):
           venv/bin/python tools/reaction_classifier/collect.py --db data/guardian.db \
               --output "/Volumes/Team 4TB/data/farm-guardian-clip/data_all" [--rater USER_ID]
SRP/DRY check: Pass — reuses export_rows (label source) and classifier.py's own REACTIONS mapping
               stays the single place that turns an emoji into approve/reject/unsure; this file
               only reshapes rows and copies images.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from tools.pipeline.reaction_labels import export_rows  # noqa: E402

DEFAULT_OUTPUT = Path("/Volumes/Team 4TB/data/farm-guardian-clip/data_all")
# The archive stores emoji without the U+FE0F variation selector. classifier.py's REACTIONS keys
# use the emoji exactly as listed here, so restore the spelling for the eight mapped ones.
# Anything else (other hearts, custom emoji) passes through and the classifier ignores it.
CANONICAL = {"👍": "👍", "❤": "❤️", "✅": "✅", "💯": "💯",
             "❌": "❌", "👎": "👎", "🤔": "🤔", "❓": "❓"}


def build_manifest(rows, rater=None, resolve_image=None):
    """Turn export rows into labels.json rows.

    One entry per archive image; votes keyed by anonymous rater number, as in Horst's collector.
    `resolve_image(row)` returns the readable image Path or None (counted as image_missing).
    Returns (manifest_rows, counts). Images are not copied here."""
    by_gem = {}
    numbers = {}
    counts = Counter()
    for row in rows:
        if rater is not None and row["rater_id"] != rater:
            continue
        counts["reaction_rows"] += 1
        emoji = CANONICAL.get(row["emoji"], row["emoji"])
        entry = by_gem.setdefault(row["gem_id"], {"row": row, "votes": {}})
        entry["votes"].setdefault(row["rater_id"], set()).add(emoji)
    out = []
    for gem_id, entry in sorted(by_gem.items()):
        row = entry["row"]
        source = resolve_image(row) if resolve_image else Path(row["absolute_path"])
        if source is None or not Path(source).is_file():
            counts["image_missing"] += 1
            continue
        out.append({
            "message_id": str(gem_id),
            "timestamp": row["posted_at"],
            "camera": row["camera_id"],
            "votes": {
                str(numbers.setdefault(user, len(numbers) + 1)): sorted(emojis)
                for user, emojis in sorted(entry["votes"].items())
            },
            "_source": str(source),
        })
    counts["human_raters"] = len(numbers)
    return out, counts


def copy_image(source, images):
    """Copy to images/<sha256>.jpg (content-addressed, so duplicates collapse). Returns the name."""
    digest = hashlib.sha256(Path(source).read_bytes()).hexdigest()
    name = f"{digest}.jpg"
    target = images / name
    if not target.exists():
        temporary = images / f".{name}.partial"
        shutil.copyfile(source, temporary)
        temporary.replace(target)
    return name


def collect(args):
    if not args.db.is_file():
        sys.exit(f"Database not found: {args.db}")
    rows = export_rows(args.db, include_arena=not args.no_arena)
    manifest_rows, counts = build_manifest(rows, args.rater)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    images = args.output / "images"
    images.mkdir(exist_ok=True)
    for row in manifest_rows:
        row["image"] = copy_image(row.pop("_source"), images)
    stamps = sorted(row["timestamp"] for row in manifest_rows)
    report = {"source": "archive_reactions" + ("" if args.no_arena else "+image_labels"),
              "database": str(args.db), "rater_id": args.rater,
              "human_raters": counts["human_raters"],
              "counts": {"reaction_rows": counts["reaction_rows"],
                         "labeled_images": len(manifest_rows),
                         "image_missing": counts["image_missing"]},
              "oldest": stamps[0] if stamps else None,
              "newest": stamps[-1] if stamps else None,
              "download_failures": [], "rows": manifest_rows}
    temporary = args.output / "labels.partial"
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    temporary.replace(args.output / "labels.json")
    emojis = Counter(e for row in manifest_rows for votes in row["votes"].values() for e in votes)
    print(f"Archive rows {counts['reaction_rows']}, labeled images {len(manifest_rows)}, "
          f"raters {counts['human_raters']}, missing image files {counts['image_missing']}")
    print(emojis)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=REPO_ROOT / "data" / "guardian.db")
    parser.add_argument("--rater", help="Limit to one Discord user ID (default: all humans)")
    parser.add_argument("--no-arena", action="store_true",
                        help="Only archive_reactions; leave out Arena #farm image_labels")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    collect(parser.parse_args())
