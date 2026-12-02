"""Tests for boosting.py, snapshot.burst_groups and run_boosting.split on synthetic data.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Checks save_samme/load_samme round-trips a SAMME-MLP head (02-Dec-2026, Claude Opus 5.5), weighted fits reduce to the unweighted fit with uniform weights, SAMME and gradient
         boosting learn a separable toy problem, report() metrics are correct on a hand case, and
         burst-grouped splitting keeps a burst on one side. No weights, images or network.
         Run from the repo root: python -m unittest tools.reaction_classifier.test_boosting
SRP/DRY check: Pass — exercises the shared modules rather than re-implementing them.
"""
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boosting as B  # noqa: E402
import classifier  # noqa: E402
import run_boosting  # noqa: E402
import snapshot  # noqa: E402


def toy(n=60, seed=0):
    g = torch.Generator().manual_seed(seed)
    x = torch.nn.functional.normalize(torch.randn(n, 16, generator=g), dim=-1)
    label = (x[:, 0] > 0).long() + (x[:, 1] > 0.3).long()
    return x, torch.nn.functional.one_hot(label, 3).float()


class SammeExport(unittest.TestCase):
    def test_save_load_round_trip(self):
        import tempfile
        x, y = toy()
        predict = B.samme(x, y, 0, {"mlp": lambda *a, **k: B.fit_mlp(*a, width=4, max_iter=50, **k)}, 3)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "head.npz"
            B.save_samme(path, predict, ["approve", "reject", "unsure"], "rev")
            loaded, classes, revision = B.load_samme(path)
        self.assertEqual((classes, revision), (["approve", "reject", "unsure"], "rev"))
        self.assertTrue(torch.allclose(loaded(x), predict(x), atol=1e-6))


class Boosting(unittest.TestCase):
    def test_uniform_weights_match_unweighted(self):
        x, y = toy()
        a = classifier.fit(x, y, 3, 0)
        b = classifier.fit(x, y, 3, 0, weights=torch.ones(len(x)))
        # LBFGS rounding differences are amplified in logits, so compare probabilities loosely.
        self.assertTrue(torch.allclose(a(x).softmax(-1), b(x).softmax(-1), atol=0.02))

    def test_samme_and_gb_beat_prior(self):
        x, y = toy()
        prior = float(-(y * y.mean(0).log()[None]).sum(1).mean())
        p = B.samme(x, y, 0, {"mlp": lambda *a, **k: B.fit_mlp(*a, width=4, max_iter=40, **k)}, 5)(x)
        self.assertLess(B.log_loss(y, p), prior)
        staged = B.gradient_boost(x, y, 0, ["linear", "mlp"], 5)
        self.assertLess(B.log_loss(y, staged(x)), B.log_loss(y, staged(x, 0)))
        self.assertAlmostEqual(float(staged(x, 0)[0].sum()), 1.0, places=5)

    def test_report_hand_case(self):
        y = torch.tensor([[1., 0, 0], [0, 1., 0], [0, 1., 0], [0, 0, 1.]])
        p = torch.tensor([[.8, .1, .1], [.2, .7, .1], [.9, .05, .05], [.1, .1, .8]])
        r = B.report(y, p, y, ["approve", "reject", "unsure"])
        self.assertAlmostEqual(r["accuracy"], 0.75)
        self.assertAlmostEqual(r["reject_recall"], 0.5)
        self.assertAlmostEqual(r["approve_precision"], 0.5)

    def test_burst_groups_and_split(self):
        rows = [{"timestamp": "2026-11-29T10:00:00+00:00", "camera": "c", "dhash": 0b0, "day": "2026-11-29"},
                {"timestamp": "2026-11-30T10:00:30+00:00", "camera": "c", "dhash": (1 << 60) - 1, "day": "2026-11-30"},
                {"timestamp": "2026-11-30T10:01:00+00:00", "camera": "c", "dhash": 1 << 63, "day": "2026-11-30"},
                {"timestamp": "2026-11-29T10:01:30+00:00", "camera": "c", "dhash": (1 << 60) - 1, "day": "2026-11-29"}]
        g = snapshot.burst_groups(rows)
        for r, grp in zip(rows, g):
            r["group"] = grp
        self.assertEqual(g[1], g[3])  # same image, different days: one burst group
        train, test, *_ = run_boosting.split(rows, "2026-11-30", "2026-11-29")
        self.assertNotIn(3, train)  # shares a group with a test image
        self.assertEqual(sorted(test), [1, 2])


if __name__ == "__main__":
    unittest.main()
