#!/usr/bin/env python3
# Author: Claude Sonnet 5.5
# Date: 01-Dec-2026
# PURPOSE: Print classifier label rows (image path, rater id, emoji, Horst label) from the archive as
#          CSV or JSON. Read-only; reads archive_reactions plus image_labels (Arena #farm).
#          Usage: venv/bin/python scripts/reaction-labels-export.py [--db PATH] [--json] [--no-arena]
#          In Python: from tools.pipeline.reaction_labels import export_rows
# SRP/DRY check: Pass — wraps reaction_labels.export_rows.

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
from tools.pipeline.reaction_labels import export_rows  # noqa: E402

FIELDS = ["gem_id", "image_path", "absolute_path", "rater_id", "emoji", "horst_label", "source", "first_seen_at", "posted_at", "camera_id"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(REPO_ROOT / "data" / "guardian.db"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-arena", action="store_true")
    ap.add_argument("--include-removed", action="store_true")
    a = ap.parse_args(argv)
    rows = export_rows(Path(a.db), include_removed=a.include_removed, include_arena=not a.no_arena)
    if a.json:
        json.dump(rows, sys.stdout)
    else:
        w = csv.DictWriter(sys.stdout, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
