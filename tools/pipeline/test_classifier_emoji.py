# Author: Claude Opus 5.5 (Bubba)
# Date: 02-Dec-2026
# PURPOSE: Unit tests for the S7 classifier-emoji caption (v2.89.0):
#          the cascade decision rule's emoji mapping (tools/reaction_classifier/
#          cascade_rule.py), the caption composition with and without a
#          classifier result (ping still on the old score, 💯 dropped only with
#          a classifier result), the fallback path (scorer down, timeout, bad
#          reply -> None -> old ⭐ line), the config guard, and record_result
#          writing image_archive.classifier_json. No network, no models.
#          Run from the repo root: venv/bin/python -m unittest tools.pipeline.test_classifier_emoji
# SRP/DRY check: Pass — exercises the real modules; fakes only the HTTP opener.

import io
import json
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
from contextlib import closing
from pathlib import Path

from tools.pipeline import classifier_emoji as ce
from tools.pipeline.store import ensure_schema

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reaction_classifier"))
import cascade_rule  # noqa: E402

PING = 87


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def opener_returning(payload):
    def opener(req, timeout):
        return _Resp(json.dumps(payload).encode())
    return opener


def opener_raising(exc):
    def opener(req, timeout):
        raise exc
    return opener


class DecisionRule(unittest.TestCase):
    def test_emoji_vocabulary_matches_client_and_label_sync(self):
        self.assertEqual(cascade_rule.EMOJI_BY_LABEL, {"approve": "❤️", "reject": "❌", "unsure": "🧐"})
        self.assertEqual(set(cascade_rule.EMOJI_BY_LABEL.values()), ce.VALID_EMOJI)

    def test_x_filter_wins_at_and_above_threshold(self):
        probs = {"approve": 0.9, "reject": 0.05, "unsure": 0.05}
        self.assertEqual(cascade_rule.decide(0.4349, probs), ("❌", "reject", "x_filter"))
        self.assertEqual(cascade_rule.decide(0.99, probs), ("❌", "reject", "x_filter"))

    def test_head_argmax_below_threshold(self):
        self.assertEqual(cascade_rule.decide(0.4348, {"approve": 0.5, "reject": 0.3, "unsure": 0.2})[:2],
                         ("❤️", "approve"))
        self.assertEqual(cascade_rule.decide(0.1, {"approve": 0.2, "reject": 0.5, "unsure": 0.3}),
                         ("❌", "reject", "head"))
        self.assertEqual(cascade_rule.decide(0.0, {"approve": 0.2, "reject": 0.3, "unsure": 0.5})[0], "🧐")

    def test_unknown_class_raises(self):
        with self.assertRaises(ValueError):
            cascade_rule.decide(0.0, {"maybe": 1.0})


class Caption(unittest.TestCase):
    def test_classifier_emoji_sits_beside_star_line(self):
        out = ce.compose_gem_caption("Hen at the waterer.", 82, "s7-cam", {"emoji": "🧐"}, PING)
        self.assertEqual(out, "Hen at the waterer.\n🧐 ⭐ 82/100")
        self.assertEqual(ce.compose_gem_caption("c", None, "s7-cam", {"emoji": "❌"}, PING), "c\n❌")

    def test_ping_kept_on_old_score_without_100_emoji(self):
        out = ce.compose_gem_caption("Big face.", 91, "s7-cam", {"emoji": "❤️"}, PING)
        self.assertEqual(out, "<@293569238386606080> BIRD SELFIE\nBig face.\n❤️ ⭐ 91/100")
        self.assertNotIn("💯", out)

    def test_no_ping_below_threshold_even_if_classifier_loves_it(self):
        out = ce.compose_gem_caption("x", 86, "s7-cam", {"emoji": "❤️"}, PING)
        self.assertNotIn("BIRD SELFIE", out)

    def test_fallback_is_exactly_the_old_caption(self):
        self.assertEqual(ce.compose_gem_caption("c", 80, "s7-cam", None, PING), "c\n⭐ 80/100")
        self.assertEqual(ce.compose_gem_caption("c", 90, "s7-cam", None, PING),
                         "<@293569238386606080> BIRD SELFIE 💯\nc\n⭐ 90/100")
        self.assertEqual(ce.compose_gem_caption("c", None, "s7-cam", None, PING), "c")

    def test_other_cameras_unchanged_even_with_a_result(self):
        self.assertEqual(ce.compose_gem_caption("c", 88, "gwtc", {"emoji": "❌"}, PING),
                         "<@293569238386606080> BIRD SELFIE 💯\nc\n⭐ 88/100")


class Fallback(unittest.TestCase):
    def test_success(self):
        payload = {"emoji": "❌", "label": "reject", "source": "x_filter", "x_score": 0.7}
        self.assertEqual(ce.score_jpeg(b"jpg", opener=opener_returning(payload)), payload)

    def test_scorer_down_timeout_and_bad_replies_return_none(self):
        for opener in (opener_raising(urllib.error.URLError("refused")),
                       opener_raising(TimeoutError("timed out")),
                       opener_returning({"error": "boom"}),
                       opener_returning({"emoji": "⭐"}),
                       opener_returning(["not", "a", "dict"])):
            with self.assertLogs("pipeline.classifier_emoji", level="WARNING"):
                self.assertIsNone(ce.score_jpeg(b"jpg", opener=opener))

    def test_real_closed_port_returns_none_quickly(self):
        with self.assertLogs("pipeline.classifier_emoji", level="WARNING"):
            self.assertIsNone(ce.score_jpeg(b"jpg", url="http://127.0.0.1:9/score", timeout=1))

    def test_settings_defaults_and_bad_config(self):
        self.assertEqual(ce.settings({})["cameras"], ("s7-cam",))
        self.assertEqual(ce.settings(None)["timeout"], 15.0)
        with self.assertLogs("pipeline.classifier_emoji", level="WARNING"):
            self.assertEqual(ce.settings({"classifier_emoji": {"timeout_seconds": "soon"}})["timeout"], 15.0)


class Record(unittest.TestCase):
    def test_record_result_writes_column(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "g.db"
            ensure_schema(db)
            with closing(sqlite3.connect(db)) as c, c:
                c.execute("INSERT INTO image_archive (camera_id, ts, image_tier, vlm_json) "
                          "VALUES ('s7-cam', 't', 'strong', '{}')")
            ce.record_result(db, 1, {"emoji": "🧐", "label": "unsure"})
            with closing(sqlite3.connect(db)) as c:
                stored, rating = c.execute(
                    "SELECT classifier_json, classifier_rating FROM image_archive WHERE id = 1").fetchone()
            self.assertEqual(json.loads(stored)["emoji"], "🧐")
            self.assertEqual(rating, "unsure")

    def test_record_failure_is_only_a_warning(self):
        with self.assertLogs("pipeline.classifier_emoji", level="WARNING"):
            ce.record_result(Path("/nonexistent/dir/g.db"), 1, {"emoji": "❤️"})


if __name__ == "__main__":
    unittest.main()
