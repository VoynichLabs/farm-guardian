"""Tests for svm_eval.py and source_map.tag on synthetic data.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Checks numpy metrics match boosting.report, AUC handles ties, forward folds never put a
         later day or a shared burst group on the fit side, source-only probabilities follow
         smoothed per-source frequencies, and the SVM separates a toy problem. No images or network.
         Run from the repo root with the clip venv and sklearn on PYTHONPATH:
         python -m unittest tools.reaction_classifier.test_svm
SRP/DRY check: Pass — cross-checks against boosting.report instead of re-deriving it.
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boosting as B  # noqa: E402
import source_map  # noqa: E402
import svm_eval as S  # noqa: E402


class SvmEvalTests(unittest.TestCase):
    def test_metrics_match_boosting_report(self):
        rng = np.random.default_rng(0)
        y = np.eye(3)[rng.integers(0, 3, 40)]
        y[:5] = [0.5, 0.5, 0]  # tied images are excluded from accuracy
        p = rng.dirichlet(np.ones(3), 40)
        ref = B.report(torch.tensor(y, dtype=torch.float32), torch.tensor(p, dtype=torch.float32),
                       torch.tensor(y[5:], dtype=torch.float32), list(S.CLASSES))
        mine = S.metrics_np(y, p)
        for key in ("log_loss", "accuracy", "approve_auc", "reject_auc", "reject_recall", "approve_precision"):
            self.assertAlmostEqual(mine[key], ref[key], places=4, msg=key)

    def test_auc_ties_and_degenerate(self):
        self.assertEqual(S.auc_np(np.array([1, 1, 1, 1.0]), np.array([1, 1, 0, 0])), 0.5)
        self.assertEqual(S.auc_np(np.array([0.9, 0.8, 0.1, 0.2]), np.array([1, 1, 0, 0])), 1.0)
        self.assertIsNone(S.auc_np(np.array([0.1, 0.2]), np.array([1, 1])))

    def test_forward_folds_have_no_leakage(self):
        rows = [{"day": f"2026-11-{d:02d}", "group": i if i % 7 else 0} for i, d in enumerate(list(range(1, 29)) * 2)]
        train = list(range(len(rows)))
        y = np.eye(3)[np.arange(len(rows)) % 2]
        folds = S.forward_folds(rows, train, ("2026-11-10", "2026-11-20"), y, min_fit=5)
        self.assertTrue(folds)
        for fit, val in folds:
            self.assertLess(max(rows[i]["day"] for i in fit), min(rows[i]["day"] for i in val))
            self.assertFalse({rows[i]["group"] for i in fit} & {rows[i]["group"] for i in val})

    def test_source_only_follows_frequencies(self):
        y = np.array([[1, 0, 0]] * 10 + [[1, 0, 0]] * 6 + [[0, 1, 0]] * 4)
        sources = ["archive"] * 10 + ["arena"] * 10
        p, table = S.source_only_probs(sources, y, ["archive", "arena", "new"], alpha=0.1)
        self.assertGreater(p[0, 0], 0.95)
        self.assertGreater(p[1, 1], 0.3)
        np.testing.assert_allclose(p[2], y.mean(0))

    def test_svm_learns_toy_problem(self):
        rng = np.random.default_rng(1)
        x = rng.normal(size=(300, 8))
        x /= np.linalg.norm(x, axis=1, keepdims=True)
        x = x[np.abs(x[:, 0]) > 0.25][:80]
        y = np.eye(3)[(x[:, 0] > 0).astype(int)]
        m = S.fit_svm(x[:60], y[:60], 100, 2.0, False, 0)
        p = S.full_probs(m, x[60:])
        self.assertEqual(p.shape, (20, 3))
        self.assertGreater((p.argmax(1) == y[60:].argmax(1)).mean(), 0.8)

    def test_source_tag(self):
        self.assertEqual(source_map.tag(0, 3), "image_labels")
        self.assertEqual(source_map.tag(2, 0), "archive_reactions")
        self.assertEqual(source_map.tag(1, 1), "both")


if __name__ == "__main__":
    unittest.main()
