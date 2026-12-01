"""Map each snapshot image to the pipeline that produced its labels.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: The snapshot's labels.json does not record where a label came from, and the camera is
         the same (s7-cam) for every image, so the only source signal is the labeling pipeline.
         message_id in labels.json is image_archive.id (gem_id). This reads guardian.db read-only
         and tags each image "image_labels" (Arena #farm labels) or "archive_reactions" (reactions
         on the #farm-2026 archive posts, channel recorded), or "both"/"none" if they overlap.
         Writes source_map.json (image -> source). Usage:
           python tools/reaction_classifier/source_map.py --db guardian.db --snapshot DIR --output FILE
SRP/DRY check: Pass — same table filters as tools.pipeline.reaction_labels.export_rows; read-only.
"""
import argparse
import json
from pathlib import Path
import sqlite3


def tag(has_archive, has_arena):
    return {(True, True): "both", (True, False): "archive_reactions",
            (False, True): "image_labels", (False, False): "none"}[(bool(has_archive), bool(has_arena))]


def build(db, labels_rows):
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        out = {}
        for row in labels_rows:
            gem = int(row["message_id"])
            archive = conn.execute("SELECT count(*) FROM archive_reactions WHERE gem_id=? AND removed_at IS NULL", (gem,)).fetchone()[0]
            arena = conn.execute("SELECT count(*) FROM image_labels WHERE gem_id=? AND user_id!='(silence)' AND removed_at IS NULL", (gem,)).fetchone()[0]
            out[row["image"]] = tag(archive, arena)
        return out
    finally:
        conn.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    rows = json.loads((a.snapshot / "labels.json").read_text())["rows"]
    mapping = build(a.db, rows)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(mapping, indent=1))
    print({s: sum(v == s for v in mapping.values()) for s in set(mapping.values())})
