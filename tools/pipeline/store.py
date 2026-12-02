# Author: Claude Opus 4.6 (1M context), Claude Opus 4.7 (1M context) — IG columns 20-Apr-2026, story columns 20-Apr-2026 (Phase 2); Claude Sonnet 4.6 (edits 27-April-2026 — store_raw() for vlm_bypass cameras, v2.37.13; 04-May-2026 — sqlite timeout=30 to fix DB lock errors, v2.40.2); Claude Fable 5 (edits 16-July-2026 — reel_permalink/reel_posted_at columns + ig_posted_captions ledger table, v2.47.0); Claude Sonnet 5 Extra (edits 03-Aug-2026 — store_raw refactored onto shared _store_bypass_frame; new store_keyframe() for the permanent multi-day time-lapse tier, v2.60.0); Claude Opus 5 (edits 21-Sep-2026 — standout_bird stored in the any_special_chick column, apparent_age_days written NULL, v2.74.0); Claude Opus 5.5 (edits 29-Nov-2026 — every SQLite connection is now closed explicitly via contextlib.closing; `with sqlite3.connect() as c` only commits, it never closes, and the leaked handles hit the daemon's 256-fd limit, v2.81.0)
# Date: 13-April-2026 (last touched 02-Dec-2026; Claude Opus 5.5 (Bubba) added the classifier_json late column, v2.89.0, and classifier_rating, v2.89.1; 01-Dec-2026 Claude Sonnet 5.5 added the archive_reactions table via ensure_schema, v2.85.0)
# PURPOSE: Persist a captured + enriched image. Writes JPEG to disk per tier
#          (full-res for share_worth=strong, downscaled for decent, discard
#          for skip), writes a sidecar .json next to the JPEG, and inserts a
#          row into Guardian's SQLite image_archive table. Runs the table
#          migration idempotently on first use so this tool doesn't require
#          changes to database.py — the pipeline is strictly additive.
#
#          As of 20-Apr-2026 provides two families of IG metadata columns
#          on image_archive (both added via ALTER-IF-MISSING for existing
#          DBs; both live in the CREATE TABLE for fresh DBs):
#            - Feed-post columns: ig_permalink, ig_posted_at, ig_skip_reason
#              (written by ig_poster.post_gem_to_ig after a successful post).
#            - Story columns (Phase 2): ig_story_id, ig_story_posted_at,
#              ig_story_skip_reason (written by ig_poster.post_gem_to_story
#              after a successful story post). Stories live separately so a
#              gem can be both a story and a feed post without collisions.
#
#          The INSERT path here leaves all IG columns NULL — Instagram
#          metadata is post-hoc and lives outside the capture cycle.
#
#          03-Aug-2026: store_raw() and the new store_keyframe() now share
#          one INSERT body (_store_bypass_frame) parameterized on
#          image_tier. store_keyframe() is the permanent, low-cadence
#          (~3/day) archive that feeds the weekly/monthly time-lapse Reels
#          — see docs/03-Aug-2026-multi-day-timelapse-reels-plan.md. Its
#          rows are retained forever by construction (retained_until left
#          NULL, tier != 'raw'), so neither existing retention sweep
#          touches them — no new retention code was needed.
# SRP/DRY check: Pass — single responsibility is durable storage of one
#                enriched image. No capture, no VLM, no scheduling, no
#                Instagram network I/O (that lives in ig_poster.py). The
#                IG / story columns are schema only; the writes happen
#                elsewhere. store_raw/store_keyframe reuse one INSERT body
#                rather than duplicating the 20-column statement twice.

from __future__ import annotations

import hashlib
import io
import json
import logging
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from tools.pipeline.reaction_labels import ARCHIVE_REACTIONS_SQL

log = logging.getLogger("pipeline.store")

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS image_archive (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    image_path TEXT,
    image_tier TEXT NOT NULL,
    sha256 TEXT,
    width INT, height INT, bytes INT,
    std_dev REAL, laplacian_var REAL, exposure_p50 REAL,
    vlm_model TEXT, vlm_inference_ms INT, vlm_prompt_hash TEXT,
    vlm_json TEXT NOT NULL,
    scene TEXT, bird_count INT, activity TEXT, lighting TEXT,
    composition TEXT, image_quality TEXT, share_worth TEXT,
    any_special_chick INT, apparent_age_days INT, has_concerns INT,
    individuals_visible_csv TEXT,
    retained_until TEXT,
    ig_permalink TEXT,
    ig_posted_at TEXT,
    ig_skip_reason TEXT,
    ig_story_id TEXT,
    ig_story_posted_at TEXT,
    ig_story_skip_reason TEXT,
    discord_message_id TEXT,
    discord_reactions INT DEFAULT 0,
    discord_reactions_checked_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_archive_camera_ts ON image_archive(camera_id, ts);
CREATE INDEX IF NOT EXISTS idx_archive_share    ON image_archive(share_worth, image_quality);
CREATE INDEX IF NOT EXISTS idx_archive_concerns ON image_archive(has_concerns);
CREATE INDEX IF NOT EXISTS idx_archive_retain   ON image_archive(retained_until);
"""

# Indexes that depend on late columns must run AFTER the ALTER TABLE step,
# otherwise executescript fails on pre-existing DBs where the column hasn't
# been added yet. Kept separate from _SCHEMA_SQL for that reason.
_LATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_archive_ig_posted ON image_archive(ig_posted_at);
CREATE INDEX IF NOT EXISTS idx_archive_ig_story_posted ON image_archive(ig_story_posted_at);
CREATE INDEX IF NOT EXISTS idx_archive_discord_reactions ON image_archive(discord_reactions);
CREATE INDEX IF NOT EXISTS idx_archive_discord_message ON image_archive(discord_message_id);
"""

# Columns added post-initial-schema. Kept as a list so ensure_schema() can
# idempotently add them to DBs whose image_archive table pre-dates them.
# Pair each entry with the SQLite ALTER TABLE clause to apply if missing.
_LATE_COLUMNS = [
    # (column_name, full_column_def_for_ALTER)
    ("ig_permalink",                  "ig_permalink TEXT"),
    ("ig_posted_at",                  "ig_posted_at TEXT"),
    ("ig_skip_reason",                "ig_skip_reason TEXT"),
    ("ig_story_id",                   "ig_story_id TEXT"),
    ("ig_story_posted_at",            "ig_story_posted_at TEXT"),
    ("ig_story_skip_reason",          "ig_story_skip_reason TEXT"),
    ("discord_message_id",            "discord_message_id TEXT"),
    ("discord_reactions",             "discord_reactions INT DEFAULT 0"),
    ("discord_reactions_checked_at",  "discord_reactions_checked_at TEXT"),
    # v2.47.0 (16-Jul-2026): reels used to stamp their permalink into
    # ig_permalink on every source frame, which starved the carousel lane
    # (its selector requires ig_permalink IS NULL). Reel usage now has its
    # own ledger so the photo/carousel and reel lanes are independent.
    ("reel_permalink",                "reel_permalink TEXT"),
    ("reel_posted_at",                "reel_posted_at TEXT"),
    # v2.89.0 (02-Dec-2026): JSON result of the combined S7 gem classifier
    # (emoji, label, source, x_score, head_probs), written after scoring by
    # classifier_emoji.record_result. NULL for every frame it did not score.
    ("classifier_json",               "classifier_json TEXT"),
    # v2.89.1 (02-Dec-2026, OpenMind): plain classifier-rating label for data
    # generation — 'approve' / 'reject' / 'unsure' — so exports need no JSON
    # parsing. Written alongside classifier_json; NULL when not scored.
    ("classifier_rating",             "classifier_rating TEXT"),
]

# v2.47.0 (16-Jul-2026): every caption actually published to IG is persisted
# here — previously captions were only recoverable from ephemeral /tmp logs.
# This is both the audit trail and the dedup source (recent captions are fed
# back into caption synthesis; recent tags into pick_hashtags rotation).
_POSTED_CAPTIONS_SQL = """
CREATE TABLE IF NOT EXISTS ig_posted_captions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    posted_at TEXT NOT NULL,
    surface TEXT NOT NULL,
    media_id TEXT,
    permalink TEXT,
    caption TEXT NOT NULL,
    tags_csv TEXT
);
CREATE INDEX IF NOT EXISTS idx_posted_captions_posted_at
    ON ig_posted_captions(posted_at);
"""

_DB_LOCK = threading.Lock()  # WAL mode still wants serialized writes from this process


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column_name: str, column_def: str) -> None:
    """SQLite lacks ALTER TABLE ... ADD COLUMN IF NOT EXISTS. Emulate it
    by reading PRAGMA table_info and only running the ALTER when needed.
    No-op on any error (fresh DBs where the column is already in the
    CREATE TABLE will have it; nothing to add). Idempotent."""
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column_name in cols:
        return
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column_def}")


def resolve_gem_image_path(gem_row: dict, db_path: Path) -> Path:
    """Resolve the on-disk full-res JPEG for a gem.

    store() writes image_path relative to the archive root's parent
    directory — e.g. "archive/2026-04/s7-cam/…-strong.jpg". Since db_path
    typically sits alongside the archive tree (e.g. data/guardian.db with
    data/archive/…), we reconstruct the absolute path by combining
    db_path.parent with gem_row["image_path"].

    Fallback: strong-tier gems are hardlinked into a sibling gems/ tree
    by the store() INSERT path. If the archive path is missing (e.g.
    the retention sweep pruned it), we retry the same filename under
    data/gems/YYYY-MM/camera_id/.

    Raises FileNotFoundError if neither path exists. The gem_row may
    come from a SQLite row_factory=Row (use dict(row) first) or any
    mapping with at least "image_path" and "id".

    This function is intentionally pure path arithmetic with no DB
    I/O so callers can share a single query result across multiple
    lookups without re-querying.
    """
    image_path = gem_row.get("image_path")
    if not image_path:
        raise FileNotFoundError(
            f"gem {gem_row.get('id')} has no image_path on disk (skip tier?)"
        )

    candidate = (db_path.parent / image_path).resolve()
    if candidate.exists():
        return candidate

    fname = Path(image_path).name
    parts = Path(image_path).parts
    ym = parts[-3] if len(parts) >= 3 else ""
    cam = parts[-2] if len(parts) >= 2 else ""
    if ym and cam:
        alt = (db_path.parent / "gems" / ym / cam / fname).resolve()
        if alt.exists():
            return alt

    raise FileNotFoundError(
        f"gem {gem_row.get('id')}: image not found at {candidate} or gems/ fallback"
    )


def ensure_schema(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(db_path), timeout=30)) as _db, _db as c:
        # Step 1: base schema. CREATE TABLE IF NOT EXISTS is idempotent; on a
        # pre-existing DB the table already exists and this is a no-op. Note
        # the CREATE TABLE definition includes the late columns — fresh DBs
        # get them from day one.
        c.executescript(_SCHEMA_SQL)
        # Step 2: catch up pre-existing DBs that were created before the late
        # columns joined _SCHEMA_SQL. On a fresh DB these are already present
        # and the helper is a no-op.
        for col_name, col_def in _LATE_COLUMNS:
            _add_column_if_missing(c, "image_archive", col_name, col_def)
        # Step 3: indexes that reference late columns must run AFTER the ALTER.
        c.executescript(_LATE_INDEX_SQL)
        # Step 4: side tables (posted-caption ledger, v2.47.0). Idempotent.
        c.executescript(_POSTED_CAPTIONS_SQL)
        # Step 5: per-rater Discord reactions (v2.85.0). Idempotent.
        c.executescript(ARCHIVE_REACTIONS_SQL)


def _downscale_jpeg(jpeg_bytes: bytes, long_edge_px: int, quality: int) -> bytes:
    arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("downscale: source is not a decodable JPEG")
    h, w = img.shape[:2]
    if max(h, w) <= long_edge_px:
        return jpeg_bytes  # already small enough
    if w >= h:
        new_w = long_edge_px
        new_h = int(h * long_edge_px / w)
    else:
        new_h = long_edge_px
        new_w = int(w * long_edge_px / h)
    resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", resized, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("downscale: re-encode failed")
    return bytes(buf)


def _image_dims(jpeg_bytes: bytes) -> tuple[int, int]:
    arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return 0, 0
    return img.shape[1], img.shape[0]


def store(
    db_path: Path,
    archive_root: Path,
    camera_id: str,
    jpeg_bytes: bytes,
    gate_metrics: dict,
    vlm_result: dict,
    vlm_model: str,
    retention_days_strong: int = 90,
    retention_days_decent: int = 90,
    retention_days_concerns: Optional[int] = None,
    downscale_decent_long_edge_px: int = 1920,
    downscale_decent_jpeg_quality: int = 85,
) -> dict:
    """Write JPEG per tier, insert DB row, return a summary dict.
    - share_worth='skip'   → no JPEG written; only metadata row.
    - share_worth='decent' → downscaled JPEG, 90d retention.
    - share_worth='strong' → full-res JPEG, 90d retention (then manual review).
    - concerns non-empty   → retained_until = NULL regardless of tier.
    """
    md = vlm_result["metadata"]
    tier = md["share_worth"]
    has_concerns = 1 if md["concerns"] else 0

    # Compute retained_until
    now = datetime.now(timezone.utc)
    ts_iso = now.isoformat(timespec="seconds")
    if has_concerns and retention_days_concerns is None:
        retained_until = None  # keep forever, flagged row
    elif tier == "strong":
        retained_until = (now + timedelta(days=retention_days_strong)).date().isoformat()
    elif tier == "decent":
        retained_until = (now + timedelta(days=retention_days_decent)).date().isoformat()
    else:
        retained_until = None  # skip rows have no JPEG to expire

    # Image bytes to persist (skip rows store nothing)
    stored_bytes: Optional[bytes] = None
    image_path_rel: Optional[str] = None

    if tier == "strong":
        stored_bytes = jpeg_bytes
    elif tier == "decent":
        stored_bytes = _downscale_jpeg(jpeg_bytes, downscale_decent_long_edge_px, downscale_decent_jpeg_quality)

    # Dimensions come from the bytes we actually store if we store any; else
    # from the source (for skip rows, still useful metadata).
    dims_source = stored_bytes if stored_bytes is not None else jpeg_bytes
    width, height = _image_dims(dims_source)

    sha = hashlib.sha256(stored_bytes or jpeg_bytes).hexdigest()

    if stored_bytes is not None:
        ym = now.strftime("%Y-%m")
        ts_compact = now.strftime("%Y-%m-%dT%H-%M-%S")
        sub = archive_root / ym / camera_id
        sub.mkdir(parents=True, exist_ok=True)
        fname = f"{ts_compact}-{tier}.jpg"
        jpath = sub / fname
        spath = sub / fname.replace(".jpg", ".json")
        jpath.write_bytes(stored_bytes)
        sidecar = {
            "camera_id": camera_id,
            "ts": ts_iso,
            "tier": tier,
            "vlm_model": vlm_model,
            "vlm_inference_ms": vlm_result["inference_ms"],
            "vlm_prompt_hash": vlm_result["prompt_hash"],
            "gate_metrics": gate_metrics,
            "metadata": md,
        }
        spath.write_text(json.dumps(sidecar, indent=2))
        image_path_rel = str(jpath.relative_to(archive_root.parent)) if archive_root.parent in jpath.parents or archive_root.parent == jpath.parent.parent else str(jpath)

        # Curation views: hardlink strong-tier into gems/ and concerns into private/.
        # Hardlinks share the inode with the archive copy — zero extra disk,
        # and they survive the 90-day archive retention sweep because unlinking
        # the archive entry doesn't delete the inode while another link exists.
        # That's the intended behavior: gems are kept indefinitely; archive
        # rotates. Private (concerns) rows are additionally exempt in retention.py.
        gems_root = archive_root.parent / "gems"
        private_root = archive_root.parent / "private"
        try:
            if tier == "strong":
                gsub = gems_root / ym / camera_id
                gsub.mkdir(parents=True, exist_ok=True)
                gpath = gsub / fname
                if not gpath.exists():
                    try:
                        gpath.hardlink_to(jpath)
                    except OSError:
                        # cross-device or filesystem disallows hardlinks → fall back to copy
                        gpath.write_bytes(stored_bytes)
                (gsub / fname.replace(".jpg", ".json")).write_text(spath.read_text())
            if has_concerns:
                psub = private_root / ym / camera_id
                psub.mkdir(parents=True, exist_ok=True)
                ppath = psub / fname
                if not ppath.exists():
                    try:
                        ppath.hardlink_to(jpath)
                    except OSError:
                        ppath.write_bytes(stored_bytes)
                (psub / fname.replace(".jpg", ".json")).write_text(spath.read_text())
        except Exception as e:
            log.warning("curation link failed for %s (archive row still written): %s", fname, e)

    # Insert DB row
    with _DB_LOCK, closing(sqlite3.connect(str(db_path), timeout=30)) as _db, _db as c:
        cursor = c.execute("""
            INSERT INTO image_archive (
                camera_id, ts, image_path, image_tier, sha256,
                width, height, bytes,
                std_dev, laplacian_var, exposure_p50,
                vlm_model, vlm_inference_ms, vlm_prompt_hash, vlm_json,
                scene, bird_count, activity, lighting, composition,
                image_quality, share_worth, any_special_chick, apparent_age_days,
                has_concerns, individuals_visible_csv, retained_until
            ) VALUES (?, ?, ?, ?, ?,
                      ?, ?, ?,
                      ?, ?, ?,
                      ?, ?, ?, ?,
                      ?, ?, ?, ?, ?,
                      ?, ?, ?, ?,
                      ?, ?, ?)
        """, (
            camera_id, ts_iso, image_path_rel, tier, sha,
            width, height, len(stored_bytes) if stored_bytes else None,
            gate_metrics.get("std_dev"), gate_metrics.get("laplacian_var"), gate_metrics.get("exposure_p50"),
            vlm_model, vlm_result["inference_ms"], vlm_result["prompt_hash"], json.dumps(md),
            md["scene"], md["bird_count"], md["activity"], md["lighting"], md["composition"],
            # 21-Sep-2026 (v2.74.0): the VLM field was renamed any_special_chick ->
            # standout_bird and apparent_age_days was dropped (the flock grew up;
            # the model pinned the age near its 365 cap anyway). The DB columns
            # keep their old names — `any_special_chick` now means "standout bird"
            # — and age is written NULL. .get() also accepts a pre-rename sidecar.
            md["image_quality"], md["share_worth"],
            int(bool(md.get("standout_bird", md.get("any_special_chick", False)))), None,
            has_concerns, ",".join(md["individuals_visible"]), retained_until,
        ))
        gem_id = cursor.lastrowid
        c.commit()

    return {
        "gem_id": gem_id,
        "tier": tier,
        "image_path": image_path_rel,
        "retained_until": retained_until,
        "has_concerns": bool(has_concerns),
        "width": width, "height": height,
        "stored_bytes": len(stored_bytes) if stored_bytes else 0,
    }


def _insert_bypass_row(
    conn: sqlite3.Connection,
    camera_id: str,
    ts_iso: str,
    image_path_rel: str,
    tier: str,
    sha256_hex: str,
    width: Optional[int],
    height: Optional[int],
    nbytes: int,
    gate_metrics: Optional[dict] = None,
) -> int:
    """Insert one un-enriched image_archive row (vlm_* columns NULL, no
    sidecar JSON, no gems/ hardlink, no concerns logic, retained_until
    always NULL) and return its row id.

    Pure DB write, no file I/O — deliberately factored out of
    _store_bypass_frame so a caller that already has bytes on disk under
    a path of its own choosing (scripts/backfill-yard-diary-keyframes.py,
    03-Aug-2026 — registers the pre-existing data/yard-diary/*.jpg files
    in place rather than copying them into the standard archive layout)
    can share this exact INSERT instead of restating the 20-column
    statement a third time.
    """
    gate_metrics = gate_metrics or {}
    cursor = conn.execute("""
        INSERT INTO image_archive (
            camera_id, ts, image_path, image_tier, sha256,
            width, height, bytes,
            std_dev, laplacian_var, exposure_p50,
            vlm_model, vlm_inference_ms, vlm_prompt_hash, vlm_json,
            scene, bird_count, activity, lighting, composition,
            image_quality, share_worth, any_special_chick, apparent_age_days,
            has_concerns, individuals_visible_csv, retained_until
        ) VALUES (?, ?, ?, ?, ?,
                  ?, ?, ?,
                  ?, ?, ?,
                  ?, ?, ?, ?,
                  ?, ?, ?, ?, ?,
                  ?, ?, ?, ?,
                  ?, ?, ?)
    """, (
        camera_id, ts_iso, image_path_rel, tier, sha256_hex,
        width, height, nbytes,
        gate_metrics.get("std_dev"), gate_metrics.get("laplacian_var"), gate_metrics.get("exposure_p50"),
        None, None, None, "{}",
        None, None, None, None, None,
        None, None, 0, None,
        0, "", None,
    ))
    return cursor.lastrowid


def _store_bypass_frame(
    db_path: Path,
    archive_root: Path,
    camera_id: str,
    jpeg_bytes: bytes,
    tier: str,
    gate_metrics: Optional[dict] = None,
) -> dict:
    """Shared body for store_raw()/store_keyframe(): persist one
    un-enriched capture to disk under
    archive_root/YYYY-MM/<camera_id>/<tier>/<ts>.jpg and insert the
    matching image_archive row via _insert_bypass_row(). Both public
    wrappers exist so callers pick a tier by name rather than passing a
    bare string around the codebase; retained_until is always left NULL
    here — each tier's retention is governed entirely by image_tier value
    (see each wrapper's docstring for which sweep, if any, applies).
    """
    gate_metrics = gate_metrics or {}
    now = datetime.now(timezone.utc)
    ts_iso = now.isoformat(timespec="seconds")
    ym = now.strftime("%Y-%m")
    ts_compact = now.strftime("%Y-%m-%dT%H-%M-%S")

    sub = archive_root / ym / camera_id / tier
    sub.mkdir(parents=True, exist_ok=True)
    fname = f"{ts_compact}.jpg"
    jpath = sub / fname
    jpath.write_bytes(jpeg_bytes)

    width, height = _image_dims(jpeg_bytes)
    sha = hashlib.sha256(jpeg_bytes).hexdigest()
    image_path_rel = str(jpath.relative_to(archive_root.parent)) if archive_root.parent in jpath.parents else str(jpath)

    with _DB_LOCK, closing(sqlite3.connect(str(db_path), timeout=30)) as _db, _db as c:
        row_id = _insert_bypass_row(
            c, camera_id, ts_iso, image_path_rel, tier, sha,
            width, height, len(jpeg_bytes), gate_metrics,
        )
        c.commit()

    return {
        "row_id": row_id,
        "tier": tier,
        "image_path": image_path_rel,
        "width": width, "height": height,
        "stored_bytes": len(jpeg_bytes),
    }


def store_raw(
    db_path: Path,
    archive_root: Path,
    camera_id: str,
    jpeg_bytes: bytes,
    gate_metrics: Optional[dict] = None,
) -> dict:
    """Persist a raw (VLM-bypassed) capture to disk + DB.

    Writes to archive_root/YYYY-MM/<camera_id>/raw/<ts>.jpg and inserts an
    image_archive row with image_tier='raw', vlm_* columns NULL. No VLM,
    no sidecar JSON, no gems/ hardlink, no concerns logic — this path exists
    so cameras marked vlm_bypass=true (e.g. house-yard) stop contending
    for the single-in-flight VLM lock and stop getting their JPEGs deleted
    by skip-tier logic. Retention is managed separately via
    retention.sweep_raw() on a rolling hour window, not the per-row
    retained_until column, so we leave retained_until NULL here.
    """
    return _store_bypass_frame(
        db_path, archive_root, camera_id, jpeg_bytes, tier="raw",
        gate_metrics=gate_metrics,
    )


def store_keyframe(
    db_path: Path,
    archive_root: Path,
    camera_id: str,
    jpeg_bytes: bytes,
    gate_metrics: Optional[dict] = None,
) -> dict:
    """Persist a permanent multi-day time-lapse keyframe to disk + DB.

    Writes to archive_root/YYYY-MM/<camera_id>/keyframe/<ts>.jpg and
    inserts an image_archive row with image_tier='keyframe'. This is the
    low-cadence (~3/day, see orchestrator.py's keyframe-promotion hook)
    archive that feeds the weekly/monthly time-lapse Reels — see
    docs/03-Aug-2026-multi-day-timelapse-reels-plan.md.

    retained_until is left NULL, same as store_raw — but unlike 'raw'
    rows, 'keyframe' rows are retained FOREVER by construction with zero
    new retention code: retention.sweep() only acts on rows where
    retained_until IS NOT NULL, and retention.sweep_raw() only acts on
    image_tier='raw'. A 'keyframe' row matches neither. Do not add a sweep
    path for this tier without updating both this docstring and the plan
    doc above.
    """
    return _store_bypass_frame(
        db_path, archive_root, camera_id, jpeg_bytes, tier="keyframe",
        gate_metrics=gate_metrics,
    )
