#!/usr/bin/env python3
# Author: Claude Sonnet 5.5
# Date: 01-Dec-2026
# PURPOSE: CLI for tools/pipeline/reaction_backfill.run_backfill. Fills archive_reactions for archived
#          posts that already have a discord_message_id. Read-only against Discord (GET only), counts
#          requests, stops on the first 429 and prints Retry-After. Run it again later to resume.
#          Usage: venv/bin/python scripts/reaction-labels-backfill.py [--db PATH] [--max-requests N]
#                 [--pace S] [--channel ID ...]
#          Default channels: old #farm-2026 and Arena #farm. Exit 0 finished, 2 stopped on 429/budget.
# SRP/DRY check: Pass — thin wrapper; token and bot-id list come from tools/discord_harvester.py.

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

ARENA_FARM_CHANNEL_ID = "1572675202096173146"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Backfill archive_reactions (read-only against Discord).")
    ap.add_argument("--db", default=str(REPO_ROOT / "data" / "guardian.db"))
    ap.add_argument("--max-requests", type=int, default=1500)
    ap.add_argument("--pace", type=float, default=0.6)
    ap.add_argument("--channel", action="append", help="channel id (repeatable); default old #farm-2026 + Arena #farm")
    args = ap.parse_args(argv)

    import requests
    from tools import discord_harvester as dh
    from tools.pipeline.reaction_backfill import run_backfill

    token = dh.load_bot_token()
    headers = dh.discord_headers(token)

    def get(url: str):
        r = requests.get(url, headers=headers, timeout=20)
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body, dict(r.headers)

    channels = args.channel or [dh.CHANNEL_ID, ARENA_FARM_CHANNEL_ID]
    conn = sqlite3.connect(args.db, timeout=30)
    try:
        st = run_backfill(conn, channels, get, dh.BOT_USER_IDS, args.max_requests, args.pace)
    finally:
        conn.close()
    print(f"requests={st.requests} (per channel {st.per_channel_requests}) pages={st.pages} "
          f"messages_seen={st.messages_seen} messages_done={st.messages_done} rows_written={st.rows_written}")
    print(f"stop: {st.stop_reason}" + (f" retry_after={st.retry_after}" if st.stopped_on_429 else ""))
    return 2 if st.stopped_on_429 or st.stop_reason != "finished" else 0


if __name__ == "__main__":
    sys.exit(main())
