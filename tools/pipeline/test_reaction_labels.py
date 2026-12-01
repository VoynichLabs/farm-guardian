# Author: Claude Sonnet 5.5
# Date: 01-Dec-2026
# PURPOSE: Regression cover for archive_reactions (v2.85.0): ensure_schema creates the table and keeps
#          the integer column working, record_reactions upserts and marks removals, the backfill counts
#          requests and stops on the FIRST 429, and export_rows unions image_labels. Fake HTTP layer,
#          temp SQLite file; never touches Discord or the live DB.
#          Run: venv/bin/python tools/pipeline/test_reaction_labels.py
# SRP/DRY check: Pass — follows the package's plain-script test convention.

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.pipeline.reaction_backfill import run_backfill
from tools.pipeline.reaction_labels import export_rows, horst_label, record_reactions
from tools.pipeline.store import ensure_schema

results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


def main() -> int:
    tmp = Path(tempfile.mkdtemp()) / "guardian.db"
    ensure_schema(tmp)
    ensure_schema(tmp)  # idempotent
    c = sqlite3.connect(tmp)
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    check("ensure_schema creates archive_reactions", "archive_reactions" in tables)
    cols = {r[1] for r in c.execute("PRAGMA table_info(image_archive)")}
    check("integer column still present", {"discord_reactions", "discord_message_id"} <= cols)

    for i, mid in enumerate(["m1", "m2", "m3"], 1):
        c.execute("INSERT INTO image_archive (camera_id, ts, image_path, image_tier, sha256, vlm_json, discord_message_id, discord_reactions) "
                  "VALUES ('s7-cam','2026-05-01T00:00:00+00:00',?, 'strong', ?, '{}', ?, 1)", (f"archive/p{i}.jpg", f"s{i}", mid))
    c.commit()

    record_reactions(c, 1, "m1", "c", [("u1", "a", "👍"), ("u2", "b", "❤️")], now_iso="t1")
    record_reactions(c, 1, "m1", "c", [("u1", "a", "👍")], now_iso="t2")
    rows = c.execute("SELECT user_id, emoji, removed_at, first_seen_at, last_seen_at FROM archive_reactions ORDER BY user_id").fetchall()
    check("upsert keeps first_seen, advances last_seen", rows[0] == ("u1", "👍", None, "t1", "t2"), str(rows))
    check("vanished reaction marked removed, heart normalised", rows[1] == ("u2", "❤", "t2", "t1", "t1"), str(rows))
    record_reactions(c, 1, "m1", "c", [], complete=False, now_iso="t3")
    check("incomplete fetch never infers removals",
          c.execute("SELECT removed_at FROM archive_reactions WHERE user_id='u1'").fetchone()[0] is None)
    c.commit()

    check("horst mapping", [horst_label(e) for e in ("👍", "❤️", "✅", "💯", "❌", "👎", "🤔", "❓", "🐦")]
          == ["approve", "approve", "approve", "approve", "reject", "reject", "unsure", "unsure", None])

    # backfill: m1 already done; m2 and m3 pending on channel C
    page = [{"id": "m3", "reactions": [{"emoji": {"name": "👍"}}]}, {"id": "m2", "reactions": [{"emoji": {"name": "❌"}}]}]
    calls: list[str] = []

    def make_get(fail_on_user_call=None):
        def get(url):
            calls.append(url)
            if "/reactions/" in url:
                if fail_on_user_call is not None and len([u for u in calls if "/reactions/" in u]) >= fail_on_user_call:
                    return 429, {"retry_after": 7.5}, {}
                return 200, [{"id": "u9", "username": "z"}, {"id": "bot1", "bot": True}], {}
            return 200, page, {}
        return get

    st = run_backfill(c, ["C"], make_get(), set(), max_requests=50, pace_seconds=0, sleep=lambda s: None)
    n = c.execute("SELECT COUNT(*) FROM archive_reactions WHERE discord_message_id IN ('m2','m3')").fetchone()[0]
    check("backfill writes human rows only", n == 2 and st.rows_written == 2, f"n={n} {st}")
    check("backfill counts requests (1 page + 2 emoji)", st.requests == 3, str(st.requests))

    calls.clear()
    c.execute("DELETE FROM archive_reactions WHERE discord_message_id IN ('m2','m3')")
    c.commit()
    st = run_backfill(c, ["C", "D"], make_get(fail_on_user_call=1), set(), max_requests=50, pace_seconds=0, sleep=lambda s: None)
    check("stops on first 429 with Retry-After, no retry, no other channel",
          st.stopped_on_429 and st.retry_after == 7.5 and st.requests == 2 and len(calls) == 2, f"{st} calls={len(calls)}")

    st = run_backfill(c, ["C"], make_get(), set(), max_requests=1, pace_seconds=0, sleep=lambda s: None)
    check("request budget enforced", st.requests == 1 and "budget" in st.stop_reason, st.stop_reason)

    c.execute("CREATE TABLE image_labels (id INTEGER PRIMARY KEY, gem_id INT, discord_message_id TEXT, user_id TEXT, "
              "emoji TEXT, first_seen_at TEXT, removed_at TEXT)")
    c.execute("INSERT INTO image_labels (gem_id, discord_message_id, user_id, emoji, first_seen_at) VALUES (3,'m3','u7','🧐','t')")
    c.execute("INSERT INTO image_labels (gem_id, discord_message_id, user_id, emoji, first_seen_at) VALUES (3,'m3','(silence)','silence','t')")
    c.commit()
    c.close()
    out = export_rows(tmp)
    srcs = sorted((r["source"], r["rater_id"]) for r in out)
    check("export unions both tables, drops silence pseudo-rater",
          srcs == [("archive_reactions", "u1"), ("image_labels", "u7")], str(srcs))
    check("export row shape", out[0]["image_path"] == "archive/p1.jpg" and out[0]["horst_label"] == "approve", str(out[0]))

    failures = len(results) - sum(results)
    print(f"\nreaction_labels: {sum(results)} passed, {failures} failed")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
