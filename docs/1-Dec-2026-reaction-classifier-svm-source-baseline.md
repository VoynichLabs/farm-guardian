<!--
Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Results of the RBF-SVM head and the source-only baseline on the Farm Guardian reaction classifier (OpenMind's request in #experiment-messing, following Horst's proposal), on the same frozen snapshot and holdout as the boosting results.
SRP/DRY check: Pass — numbers come from run_svm.py (svm_metrics.json); the boosting doc covers the other heads.
-->
# RBF-SVM and source-only baseline — 1-Dec-2026

**Same data as the boosting doc:** snapshot_20261201 (358 images), holdout = UTC day ≥ 2026-11-30 (49 images: 17 approve, 26 reject, 6 unsure), 309 train, burst-grouped, same normalized CLIP ViT-B/32 embeddings. Existing heads are scored from the saved test probabilities of that run (five-seed means). Results: `/Volumes/Team 4TB/data/farm-guardian-clip/svm_results/` (svm_metrics.json, per-model test probabilities, source_map.json). scikit-learn lives in `.../pydeps` on the T4, used with the clip venv via PYTHONPATH.

**Source of each label.** Camera is `s7-cam` for every image, so the only source signal is the pipeline: Arena #farm labels (`image_labels`) versus reactions on #farm-2026 archive posts (`archive_reactions`). The two never overlap (212 and 146 eligible images; map built from guardian.db read-only).

| Source | Train approve / reject / unsure | Test approve / reject / unsure |
|---|---|---|
| archive_reactions | 146 / 0 / 0 | none |
| image_labels (Arena) | 110 / 49 / 4 | 17 / 26 / 6 |

Horst's worry is confirmed in the data: the archive slice is 100% approve and the whole holdout is Arena-only. So per-source results for the holdout equal the overall results; there is no archive test slice to score, and "archive vs Arena" cannot be tested on held-out data. The only place a source shortcut can act is the training side: a model can learn "archive-looking picture → approve".

**SVM tuning.** RBF SVC, Platt probabilities, 5 seeds. C ∈ {0.1…100} × gamma ∈ {0.25…8}×(1/(d·var)), chosen by pooled log loss on forward-chaining validation folds inside train (validation days 11-17..11-24 and 11-25..11-28 fit on earlier days; 11-29 fold too, fit on earlier days; burst-overlapping fit images dropped; folds with too few fit images or one class were skipped, leaving two folds). Never the holdout. Chosen: unweighted C=0.3, gamma≈8.0; balanced C=0.1, gamma≈8.0. The grid is flat (validation log loss 1.47–1.54 throughout), so the choice is weak.

**Source-only baseline.** Smoothed label frequencies per source from the training set. Archive → ~100% approve, Arena → about 69% approve / 30% reject. Every test image is Arena, so it predicts one distribution for all 49 images: it ranks nothing (AUC 0.50) and always says approve.

**Holdout results, seed means [bootstrap 95% over burst groups]**

| Model | Log loss | Accuracy | Approve R/P | Reject R/P | AUC approve | AUC reject |
|---|---|---|---|---|---|---|
| majority (training prior) | 1.575 [1.24, 1.90] | 0.35 | 1.00/0.35 | 0.00/– | 0.50 | 0.50 |
| **source-only** | **1.232** [0.99, 1.50] | 0.35 [0.22, 0.48] | 1.00/0.35 | 0.00/– | 0.50 | 0.50 |
| SVM unweighted | 1.426 [0.98, 1.91] | 0.51 [0.37, 0.65] | 1.00/0.41 | 0.31/1.00 | 0.93 [0.82, 0.99] | 0.91 [0.82, 0.98] |
| SVM balanced | 1.576 [1.16, 2.02] | 0.35 | 1.00/0.35 | 0.00/– | 0.91 | 0.87 |
| Hopfield-linear | 4.783 [3.2, 6.4] | 0.55 [0.43, 0.67] | 0.93/0.45 | 0.43/0.83 | 0.85 | 0.81 |
| MLP 32 | 1.322 [0.99, 1.67] | 0.41 [0.27, 0.54] | 1.00/0.37 | 0.12/1.00 | 0.92 [0.80, 0.99] | 0.91 [0.81, 0.98] |
| AdaBoost MLP 4 | 0.975 [0.73, 1.25] | 0.59 [0.47, 0.71] | 0.94/0.48 | 0.50/0.86 | 0.90 | 0.87 |
| Gradient-boost MLP | 1.213 [0.90, 1.56] | 0.42 [0.30, 0.56] | 1.00/0.38 | 0.15/1.00 | 0.92 | 0.90 |

Unsure: recall 0 and precision undefined for every model (4 train, 6 test).

**Did the SVM beat the best existing head?** No. The best head by log loss and accuracy is AdaBoost MLP 4. SVM unweighted minus AdaBoost: log loss +0.45 [+0.20, +0.71] (worse, real), accuracy −0.08 [−0.20, +0.02] (inside noise), reject recall −0.19 [−0.38, −0.03] (worse). AUC differences: approve +0.03 [−0.01, +0.08], reject +0.04 [−0.02, +0.11], inside noise. So the SVM ranks about as well as the MLP (AUC 0.93/0.91) but, like the plain MLP, predicts reject too seldom on a reject-heavy holdout. Class balancing hurt log loss and accuracy (the balanced SVM predicts approve for everything) while the AUC stayed similar. Over the plain MLP 32 (log loss 1.32), the SVM's differences are within noise.

**Does the source explain the score?** Partly, and only the calibration part. Source-only improves log loss over the prior from 1.575 to 1.232 with no ranking at all, because it learns that Arena images are not all approvals. Lift over source-only, paired bootstrap:
- AdaBoost MLP 4: log loss −0.26 [−0.34, −0.17], accuracy +0.24 [+0.12, +0.37], reject recall +0.50. Real.
- SVM unweighted: log loss +0.20 [−0.05, +0.46] (not better; no evidence it is), accuracy +0.16 [+0.07, +0.27] (real), AUC +0.43/+0.41 (real; the source model has none).
- MLP 32: log loss +0.09 [−0.05, +0.23] and gradient-boost MLP −0.02 [−0.13, +0.09]: no log-loss lift over source-only. Accuracy lift is small (+0.06 [0.00, +0.13], +0.08 [+0.02, +0.16]).
- Hopfield-linear: accuracy +0.20 [+0.09, +0.33], log loss +3.5 worse (overconfidence).

**Reading it honestly**
- Pictures carry real ranking signal beyond the source: every CLIP head has AUC 0.81–0.93 against 0.50 for source-only, and the intervals do not touch 0.5. Within the holdout the source is constant, so this AUC cannot come from source.
- Log-loss differences among MLP 32, gradient boost, SVM and the prior are inside noise or small; only AdaBoost clearly beats the source-only log loss.
- A good part of the log-loss gains reported in the boosting doc over the prior (1.575) is reproduced by source-only (1.232): "learned that archive photos are all approve" explains the shift in the base rate, not picture understanding. Accuracy is a threshold effect on a 53% reject holdout.
- Bootstrap intervals cover only resampling of 49 test images (one image ≈ 2 points). They do not cover the shift between train and test days or the fact that models were compared on one split. The SVM grid is flat, and the SVM result is not sensitive to a better grid.
- Not done: a control that trains every head on Arena-only images, which would remove the training-side shortcut directly. 159 Arena train images (49 reject) is thin, but it is the clean test of Horst's concern. Say the word and it is a short extension.

Reproduce: `source_map.py` then `run_svm.py --snapshot DIR --boosting DIR --source-map FILE --output DIR` (clip venv, scikit-learn via PYTHONPATH). Tests: `python -m unittest tools.reaction_classifier.test_svm`.
