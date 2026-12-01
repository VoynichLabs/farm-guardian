# Author: Claude Sonnet 5.5
# Date: 01-Dec-2026
# PURPOSE: Read-only backfill of archive_reactions for image_archive rows that already have a
#          discord_message_id. Pages each channel's history (100 messages per request, GET only),
#          and for each archived message that still carries reactions fetches the per-emoji user
#          list, writing rows through reaction_labels.record_reactions. Every HTTP request is
#          counted against a budget. The FIRST 429 stops the whole run (Retry-After is reported,
#          never slept through or retried). Resumable: messages already in archive_reactions or in
#          image_labels (Arena sync) are skipped. The HTTP layer is injected (`get`) so tests never
#          touch Discord.
# SRP/DRY check: Pass — reuses reaction_labels.record_reactions for storage; the Discord URL shapes
#                match scripts/discord-reaction-sync.py and arena-label-sync.py.

from __future__ import annotations

import sqlite3
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable, Optional

from tools.pipeline.reaction_labels import ensure_table, record_reactions

DISCORD_API = "https://discord.com/api/v10"


@dataclass
class BackfillStats:
    requests: int = 0
    pages: int = 0
    messages_seen: int = 0
    messages_done: int = 0
    rows_written: int = 0
    stopped_on_429: bool = False
    retry_after: Optional[float] = None
    stop_reason: str = "finished"
    per_channel_requests: dict = field(default_factory=dict)


class _Stop(Exception):
    pass


def pending_targets(conn: sqlite3.Connection) -> dict[str, int]:
    """discord_message_id -> gem_id for archived rows not yet covered by either table."""
    ensure_table(conn)
    has_labels = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='image_labels'").fetchone()
    skip = "AND discord_message_id NOT IN (SELECT discord_message_id FROM image_labels)" if has_labels else ""
    rows = conn.execute(
        f"""SELECT discord_message_id, id FROM image_archive
             WHERE discord_message_id IS NOT NULL AND discord_message_id != ''
               AND COALESCE(discord_reactions, 0) > 0
               AND discord_message_id NOT IN (SELECT discord_message_id FROM archive_reactions)
               {skip}"""
    ).fetchall()
    return {str(m): int(g) for m, g in rows}


def run_backfill(
    conn: sqlite3.Connection,
    channel_ids: list[str],
    get: Callable[[str], tuple[int, object, dict]],
    bot_user_ids: set[str],
    max_requests: int = 1500,
    pace_seconds: float = 0.6,
    sleep: Callable[[float], None] = time.sleep,
) -> BackfillStats:
    """`get(url)` -> (status_code, parsed_json, headers). Stops on first 429 or when the budget is spent."""
    st = BackfillStats()
    targets = pending_targets(conn)

    def call(url: str, channel: str):
        if st.requests >= max_requests:
            st.stop_reason = f"request budget {max_requests} reached"
            raise _Stop()
        if st.requests:
            sleep(pace_seconds)
        st.requests += 1
        st.per_channel_requests[channel] = st.per_channel_requests.get(channel, 0) + 1
        status, body, headers = get(url)
        if status == 429:
            st.stopped_on_429 = True
            try:
                st.retry_after = float((body or {}).get("retry_after") or headers.get("Retry-After"))
            except (TypeError, ValueError, AttributeError):
                st.retry_after = None
            st.stop_reason = "first 429: stopped, no retry"
            raise _Stop()
        return status, body

    try:
        for channel in channel_ids:
            before = None
            while targets:
                url = f"{DISCORD_API}/channels/{channel}/messages?limit=100" + (f"&before={before}" if before else "")
                status, page = call(url, channel)
                if status != 200 or not page:
                    break
                st.pages += 1
                for msg in page:
                    st.messages_seen += 1
                    mid = str(msg["id"])
                    if mid not in targets or not msg.get("reactions"):
                        continue
                    seen, complete = [], True
                    for reaction in msg["reactions"]:
                        emoji = reaction.get("emoji") or {}
                        name, eid = emoji.get("name", ""), emoji.get("id")
                        param = urllib.parse.quote(f"{name}:{eid}" if eid else name)
                        status_u, users = call(
                            f"{DISCORD_API}/channels/{channel}/messages/{mid}/reactions/{param}?limit=100", channel)
                        if status_u != 200 or not isinstance(users, list):
                            complete = False
                            continue
                        for u in users:
                            uid = str(u.get("id", ""))
                            if u.get("bot") or uid in bot_user_ids:
                                continue
                            seen.append((uid, u.get("username"), name))
                    if seen:
                        st.rows_written += record_reactions(conn, targets[mid], mid, channel, seen, complete=False)
                        st.messages_done += 1
                        conn.commit()
                    targets.pop(mid, None)
                before = page[-1]["id"]
                if len(page) < 100:
                    break
    except _Stop:
        conn.commit()
    return st
