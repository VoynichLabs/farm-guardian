# Author: Claude Opus 5.5 (Bubba)
# Date: 02-Dec-2026 (03-Dec-2026: VLM ⭐ score shown beside the emoji, scorer timeout 3 s -> 15 s, v2.89.2)
# PURPOSE: Client side of the combined S7 gem classifier (v2.89.0). The capture
#          daemon (orchestrator.run_cycle) never loads the CLIP models; it POSTs
#          the gem JPEG to the localhost scorer tools/reaction_classifier/
#          serve_cascade.py (launchd com.farmguardian.reaction-scorer) with a
#          ~15 s timeout and gets back {emoji, label, source, x_score, head_probs}.
#          compose_gem_caption() builds the Discord caption: for cameras in the
#          classifier set (default s7-cam) a successful result puts the classifier
#          emoji in front of the old "⭐ N/100" line, and the BIRD SELFIE ping
#          (still gated on the old VLM score threshold) loses its 💯. Any scorer
#          failure (down, timeout, bad JSON, unknown emoji) returns None and the
#          caption falls back to exactly the old ⭐ form, so posting never breaks.
#          record_result() stores the result JSON in image_archive.classifier_json
#          and the plain label in image_archive.classifier_rating (v2.89.1).
#          Stdlib only (urllib, json, sqlite3).
# SRP/DRY check: Pass — the decision rule lives in tools/reaction_classifier/
#                cascade_rule.py (the service); this module only calls it and
#                formats the caption. The old score computation and should_post
#                are untouched.

from __future__ import annotations

import json
import logging
import sqlite3
import urllib.request
from contextlib import closing
from pathlib import Path

log = logging.getLogger("pipeline.classifier_emoji")

DEFAULT_URL = "http://127.0.0.1:8791/score"
DEFAULT_TIMEOUT_S = 15.0  # v2.89.2: scorer took ~8 s on the first live post; 3 s dropped it
DEFAULT_CAMERAS = ("s7-cam",)
VALID_EMOJI = {"❤️", "❌", "🧐"}  # must match cascade_rule.EMOJI_BY_LABEL
BOSS_MENTION = "<@293569238386606080>"


def settings(cfg: dict | None) -> dict:
    """Optional config.json block "classifier_emoji": {enabled, url, timeout_seconds, cameras}."""
    defaults = {"enabled": True, "url": DEFAULT_URL, "timeout": DEFAULT_TIMEOUT_S, "cameras": DEFAULT_CAMERAS}
    try:  # a malformed block must not take the gem post down with it
        block = (cfg or {}).get("classifier_emoji") or {}
        return {
            "enabled": bool(block.get("enabled", True)),
            "url": str(block.get("url", DEFAULT_URL)),
            "timeout": float(block.get("timeout_seconds", DEFAULT_TIMEOUT_S)),
            "cameras": tuple(block.get("cameras", DEFAULT_CAMERAS)),
        }
    except Exception as e:  # noqa: BLE001
        log.warning("bad classifier_emoji config (%s); using defaults", e)
        return defaults


def score_jpeg(jpeg_bytes: bytes, url: str = DEFAULT_URL, timeout: float = DEFAULT_TIMEOUT_S,
               opener=urllib.request.urlopen) -> dict | None:
    """POST the JPEG to the scorer. Returns the result dict, or None on ANY failure (logged)."""
    try:
        req = urllib.request.Request(url, data=jpeg_bytes, method="POST",
                                     headers={"Content-Type": "image/jpeg"})
        with opener(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        if not isinstance(result, dict) or result.get("emoji") not in VALID_EMOJI:
            raise ValueError(f"unexpected scorer reply: {result!r:.200}")
        return result
    except Exception as e:  # noqa: BLE001 — posting must never break on the scorer
        log.warning("classifier scorer unavailable (%s: %s); falling back to the ⭐ score line",
                    type(e).__name__, e)
        return None


def compose_gem_caption(caption: str, score, camera_name: str, classifier_result: dict | None,
                        ping_score: int, classifier_cameras=DEFAULT_CAMERAS) -> str:
    """Discord gem caption. `score` is the old VLM overall_score (still drives the ping)."""
    use_classifier = camera_name in classifier_cameras and classifier_result is not None
    if use_classifier:
        # v2.89.2 (OpenMind): keep the old VLM "⭐ N/100" next to the emoji.
        line = classifier_result['emoji'] if score is None else f"{classifier_result['emoji']} ⭐ {score}/100"
        caption = f"{caption}\n{line}"
    elif score is not None:
        caption = f"{caption}\n⭐ {score}/100"
    if isinstance(score, int) and not isinstance(score, bool) and score >= ping_score:
        caption = f"{BOSS_MENTION} BIRD SELFIE{'' if use_classifier else ' 💯'}\n{caption}"
    return caption


def record_result(db_path: Path, gem_id, result: dict) -> None:
    """Best-effort write of the scorer result to image_archive.classifier_json
    and its label (approve/reject/unsure) to image_archive.classifier_rating."""
    if gem_id is None or result is None:
        return
    try:
        with closing(sqlite3.connect(str(db_path), timeout=10)) as db, db:
            db.execute("UPDATE image_archive SET classifier_json = ?, classifier_rating = ? WHERE id = ?",
                       (json.dumps(result, ensure_ascii=False), result.get("label"), gem_id))
    except Exception as e:  # noqa: BLE001
        log.warning("could not record classifier result for gem %s: %s", gem_id, e)
