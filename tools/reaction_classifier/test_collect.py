"""Tests for collect.py: row reshaping, rater filter, emoji spelling, missing images.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Checks build_manifest and a real round trip through the archive export on a throwaway
         SQLite file (no Discord, no weights). Run: python -m unittest tools.reaction_classifier.test_collect
SRP/DRY check: Pass — uses reaction_labels.record_reactions to build fixtures instead of raw SQL inserts.
"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tools.pipeline.reaction_labels import ensure_table, export_rows, record_reactions
from tools.reaction_classifier import collect


def row(gem, rater, emoji, path="a.jpg"):
    return {"gem_id": gem, "rater_id": rater, "emoji": emoji, "absolute_path": path,
            "posted_at": "2026-11-30T12:00:00+00:00", "camera_id": "s7-cam"}


class BuildManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.img = Path(self.tmp.name) / "a.jpg"
        self.img.write_bytes(b"x")
        self.rows = [row(1, "u1", "❤", str(self.img)), row(1, "u2", "👎", str(self.img)),
                     row(2, "u1", "❌", str(self.img)), row(3, "u1", "👍", "/nope.jpg")]

    def tearDown(self):
        self.tmp.cleanup()

    def test_one_entry_per_image_and_numbered_raters(self):
        out, counts = collect.build_manifest(self.rows)
        self.assertEqual([r["message_id"] for r in out], ["1", "2"])
        self.assertEqual(out[0]["votes"], {"1": ["❤️"], "2": ["👎"]})
        self.assertEqual(counts["human_raters"], 2)
        self.assertEqual(counts["image_missing"], 1)

    def test_rater_filter(self):
        out, counts = collect.build_manifest(self.rows, rater="u2")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["votes"], {"1": ["👎"]})

    def test_conflicting_votes_are_kept_for_classifier_to_drop(self):
        rows = [row(1, "u1", "👍", str(self.img)), row(1, "u1", "❌", str(self.img))]
        out, _ = collect.build_manifest(rows)
        self.assertEqual(out[0]["votes"], {"1": ["❌", "👍"]})


class ArchiveRoundTrip(unittest.TestCase):
    def test_export_to_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a.jpg").write_bytes(b"jpg")
            db = d / "g.db"
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE image_archive (id INTEGER PRIMARY KEY, image_path TEXT, ts TEXT, camera_id TEXT)")
            conn.execute("INSERT INTO image_archive VALUES (1, 'a.jpg', '2026-11-30T01:00:00+00:00', 'cam')")
            ensure_table(conn)
            record_reactions(conn, 1, "m1", "c", [("u1", "x", "❤️"), ("u1", "x", "🐦")])
            conn.commit()
            conn.close()
            out, _ = collect.build_manifest(export_rows(db))
            self.assertEqual(out[0]["timestamp"], "2026-11-30T01:00:00+00:00")
            self.assertEqual(out[0]["camera"], "cam")
            self.assertEqual(out[0]["votes"], {"1": ["❤️", "🐦"]})


if __name__ == "__main__":
    unittest.main()
