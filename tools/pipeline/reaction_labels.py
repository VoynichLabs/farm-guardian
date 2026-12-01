# Author: Claude Sonnet 5.5
# Date: 01-Dec-2026
# PURPOSE: Per-rater Discord reaction storage for image_archive rows. image_archive only keeps a
#          count (discord_reactions); this module owns the archive_reactions table (who reacted,
#          with which emoji, first/last seen, removed), the writer used by
#          scripts/discord-reaction-sync.py and scripts/reaction-labels-backfill.py, the Horst
#          emoji -> label mapping, and the export that gives classifier code
#          (image path, rater id, emoji) rows without scraping Discord. The schema SQL lives here and
#          is applied by tools/pipeline/store.ensure_schema (the repo's migration pattern).
#          Read-only against Discord: nothing here talks to Discord.
# SRP/DRY check: Pass — checked store.py and scripts/arena-label-sync.py (image_labels covers Arena
#                #farm only, with a different vocabulary); this table covers every channel, and the
#                export unions image_labels instead of duplicating it.

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

ARCHIVE_REACTIONS_SQL = """
CREATE TABLE IF NOT EXISTS archive_reactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gem_id INTEGER NOT NULL,
    discord_message_id TEXT NOT NULL,
    channel_id TEXT,
    user_id TEXT NOT NULL,
    username TEXT,
    emoji TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    removed_at TEXT,
    UNIQUE (discord_message_id, user_id, emoji)
);
CREATE INDEX IF NOT EXISTS idx_archive_reactions_gem ON archive_reactions(gem_id);
CREATE INDEX IF NOT EXISTS idx_archive_reactions_user ON archive_reactions(user_id);
"""

# Horst's mapping (Boss relayed): approve / reject / unsure. Keys have U+FE0F stripped.
HORST_LABEL_BY_EMOJI = {
    "👍": "approve", "💯": "approve", "✅": "approve", "✔": "approve", "☑": "approve",
    **{e: "approve" for e in ("❤", "🧡", "💛", "💚", "💙", "💜", "🤎", "🖤", "🤍", "💗", "💖", "♥")},
    "❌": "reject", "✖": "reject", "❎": "reject", "👎": "reject",
    "🤔": "unsure", "❓": "unsure", "❔": "unsure",
}


def norm_emoji(name: str) -> str:
    """Strip the variation selector so heart variants compare equal. Custom emoji keep their name."""
    return (name or "").replace("️", "")


def horst_label(emoji: str) -> Optional[str]:
    """approve / reject / unsure, or None for an emoji outside the mapping."""
    return HORST_LABEL_BY_EMOJI.get(norm_emoji(emoji))


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.executescript(ARCHIVE_REACTIONS_SQL)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_reactions(
    conn: sqlite3.Connection,
    gem_id: int,
    message_id: str,
    channel_id: Optional[str],
    seen: Iterable[tuple[str, Optional[str], str]],
    complete: bool = True,
    now_iso: Optional[str] = None,
) -> int:
    """Upsert (user_id, username, emoji) rows seen on one message. When `complete` is True the caller
    fetched every emoji's user list successfully, so rows previously recorded for this message and not
    seen now get removed_at set (never deleted); when False (some fetch failed) removals are skipped so
    an API hiccup is not read as 'everyone removed it'. Returns rows upserted. Caller commits."""
    now_iso = now_iso or _now()
    ensure_table(conn)
    keys = set()
    n = 0
    for uid, username, emoji in seen:
        emoji = norm_emoji(emoji)
        keys.add((str(uid), emoji))
        conn.execute(
            """
            INSERT INTO archive_reactions
                (gem_id, discord_message_id, channel_id, user_id, username, emoji,
                 first_seen_at, last_seen_at, removed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT (discord_message_id, user_id, emoji)
            DO UPDATE SET last_seen_at = excluded.last_seen_at, removed_at = NULL,
                          username = COALESCE(excluded.username, archive_reactions.username),
                          gem_id = excluded.gem_id,
                          channel_id = COALESCE(excluded.channel_id, archive_reactions.channel_id)
            """,
            (gem_id, str(message_id), channel_id, str(uid), username, emoji, now_iso, now_iso),
        )
        n += 1
    if complete:
        for rid, uid, emoji in conn.execute(
            "SELECT id, user_id, emoji FROM archive_reactions "
            "WHERE discord_message_id = ? AND removed_at IS NULL", (str(message_id),),
        ).fetchall():
            if (uid, emoji) not in keys:
                conn.execute("UPDATE archive_reactions SET removed_at = ? WHERE id = ?", (now_iso, rid))
    return n


def export_rows(db_path: Path, include_removed: bool = False, include_arena: bool = True) -> list[dict]:
    """Rows a classifier can read: image_path (relative to the db's folder, as stored), absolute_path,
    gem_id, rater_id, emoji, horst_label, source ('archive_reactions' or 'image_labels'), first_seen_at,
    posted_at (image_archive.ts, when the photo was posted/captured) and camera_id.
    Opened read-only. image_labels (Arena #farm) is unioned in when present; the silence pseudo-rater is
    left out because it is not a person."""
    uri = f"file:{db_path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=30)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        out: list[dict] = []

        def _add(sql: str, source: str) -> None:
            for gid, path, uid, emoji, first, posted, cam in conn.execute(sql).fetchall():
                if not path:
                    continue
                out.append({
                    "gem_id": gid, "image_path": path,
                    "absolute_path": str((db_path.parent / path)),
                    "rater_id": uid, "emoji": emoji, "horst_label": horst_label(emoji),
                    "source": source, "first_seen_at": first,
                    "posted_at": posted, "camera_id": cam,
                })

        removed = "" if include_removed else "AND r.removed_at IS NULL"
        if "archive_reactions" in tables:
            _add(
                "SELECT a.id, a.image_path, r.user_id, r.emoji, r.first_seen_at, a.ts, a.camera_id "
                "FROM archive_reactions r JOIN image_archive a ON a.id = r.gem_id "
                f"WHERE 1=1 {removed} ORDER BY r.id", "archive_reactions")
        if include_arena and "image_labels" in tables:
            _add(
                "SELECT a.id, a.image_path, r.user_id, r.emoji, r.first_seen_at, a.ts, a.camera_id "
                "FROM image_labels r JOIN image_archive a ON a.id = r.gem_id "
                f"WHERE r.user_id != '(silence)' {removed} ORDER BY r.id", "image_labels")
        return out
    finally:
        conn.close()
