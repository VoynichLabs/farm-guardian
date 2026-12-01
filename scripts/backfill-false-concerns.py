#!/usr/bin/env python3
# Author: Claude Opus 5.5 Medium
# Date: 30-November-2026
# PURPOSE: One-off repair for image_archive rows that were flagged
#          has_concerns=1 only because the VLM (Gemma 4 E2B, live since early
#          Nov-2026) wrote a placeholder such as ["none"] or ["none_visible"]
#          into `concerns` instead of an empty list. Those rows were hidden from
#          the public images API, excluded from the Sunday s7 gems reel and
#          every other has_concerns=0 lane, and pinned forever by retention.
#
#          For each flagged row it re-runs vlm_enricher.clean_concerns on the
#          stored vlm_json. Only rows whose cleaned list is EMPTY are changed:
#            - has_concerns -> 0
#            - vlm_json.concerns -> []
#            - strong rows get retained_until = date(ts) + retention_days_strong
#              (the date store.py would have written).
#          Decent and skip rows keep retained_until NULL on purpose: decent
#          frames are normally kept 7 days, so dating them would delete ~13k
#          JPEGs on the next sweep. That deletion is the Boss's call, not this
#          script's. Rows with any surviving real entry are left flagged.
#
#          Dry run by default; pass --apply to write. Idempotent.
# SRP/DRY check: Pass — reuses clean_concerns from tools/pipeline/vlm_enricher.py
#          and retention_days_strong from tools/pipeline/config.json.

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tools.pipeline.vlm_enricher import clean_concerns  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes")
    parser.add_argument("--db", default=str(REPO / "data" / "guardian.db"))
    args = parser.parse_args()

    cfg = json.loads((REPO / "tools" / "pipeline" / "config.json").read_text())
    strong_days = int(cfg.get("retention_days_strong", 365))

    cleared = {"strong": 0, "decent": 0, "skip": 0, "other": 0}
    still_flagged = 0
    with closing(sqlite3.connect(args.db, timeout=30)) as _db, _db as c:
        rows = c.execute(
            "SELECT id, ts, share_worth, vlm_json, retained_until FROM image_archive "
            "WHERE has_concerns = 1"
        ).fetchall()
        for row_id, ts, tier, vlm_json, retained_until in rows:
            try:
                meta = json.loads(vlm_json) if vlm_json else {}
            except json.JSONDecodeError:
                still_flagged += 1
                continue
            if clean_concerns(meta.get("concerns")):
                still_flagged += 1
                continue
            meta["concerns"] = []
            new_retained = retained_until
            if tier == "strong" and retained_until is None:
                taken = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                new_retained = (taken + timedelta(days=strong_days)).date().isoformat()
            cleared[tier if tier in cleared else "other"] += 1
            if args.apply:
                c.execute(
                    "UPDATE image_archive SET has_concerns = 0, vlm_json = ?, "
                    "retained_until = ? WHERE id = ?",
                    (json.dumps(meta), new_retained, row_id),
                )

    mode = "APPLIED" if args.apply else "DRY RUN"
    print(f"{mode}: cleared {sum(cleared.values())} rows {cleared}; "
          f"{still_flagged} rows keep a real (or unreadable) concern")
    return 0


if __name__ == "__main__":
    sys.exit(main())
