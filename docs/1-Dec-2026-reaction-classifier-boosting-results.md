<!--
Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Results of boosting small neural-net heads on the Farm Guardian reaction classifier (OpenMind's request in #experiment-messing), against the existing linear, MLP and Hopfield heads on one frozen snapshot.
SRP/DRY check: Pass — numbers come from run_boosting.py output; no other results doc covers boosting.
-->
# Boosting heads on the reaction classifier — 1-Dec-2026

**Frozen snapshot:** `/Volumes/Team 4TB/data/farm-guardian-clip/snapshot_20261201/` (frozen 2026-12-01 16:04 UTC from the `data_all` export; labels.json sha256 99cdf954…). 385 rated images, 358 eligible (273 approve, 75 reject, 10 unsure; the 27 others had no mappable vote). Embeddings: frozen CLIP ViT-B/32, normalized. 269 burst groups (dhash within 5 bits, or same camera within 120 s).
**Split:** temporal holdout, UTC day ≥ 2026-11-30 → **49 test images** (17 approve, 26 reject, 6 unsure), all clear plurality. Train 309 images (256 approve, 49 reject, **4 unsure**). No training image shared a burst group with a test image (0 dropped). Validation day 2026-11-29 (76 images) was used only to choose gradient-boosting stage counts, never the test day. Five seeds per model; metrics below are seed means.
**Results:** `/Volumes/Team 4TB/data/farm-guardian-clip/boosting_results/` (metrics.json, per-seed test probabilities). Code: `boosting.py`, `snapshot.py`, `run_boosting.py`.

**Imbalance and shift:** training is 83% approve, the test days are 53% reject. The training-majority baseline (always approve) scores accuracy 0.347 and log loss 1.575 (training prior). Unsure has 6 test images and 4 train images, so no model predicts it (recall 0 everywhere). I did not tune thresholds: the validation day cannot fix the shift to a reject-heavy test day, and AUC is reported as the threshold-free number.

| Model | Log loss | Acc | Approve R/P | Reject R/P | AUC appr | AUC rej |
|---|---|---|---|---|---|---|
| majority baseline | 1.575 | 0.347 | 1.00/0.35 | 0/– | – | – |
| linear | 1.495 | 0.347 | 1.00/0.35 | 0.00/– | 0.901 | 0.873 |
| MLP 32 (best single by log loss) | 1.322 | 0.408 | 1.00/0.37 | 0.12/1.00 | 0.917 | 0.906 |
| Hopfield fixed 1 / fixed 3 | 1.596 / 1.649 | 0.347 | 1.00/0.35 | 0.00/– | 0.890 / 0.857 | 0.865 / 0.818 |
| Hopfield linear | 4.783 | 0.551 | 0.93/0.45 | 0.43/0.83 | 0.850 | 0.814 |
| Hopfield leaky ReLU | 5.570 | 0.531 | 0.95/0.43 | 0.38/0.86 | 0.869 | 0.824 |
| Hopfield highway | 5.333 | 0.486 | 0.93/0.41 | 0.31/0.78 | 0.841 | 0.797 |
| (a) AdaBoost-SAMME, MLP width 4, 10 rounds | **0.975** | **0.592** | 0.94/0.48 | 0.50/0.86 | 0.902 | 0.875 |
| (a) AdaBoost-SAMME, MLP width 8, 10 rounds | 0.978 | 0.592 | 0.93/0.47 | 0.51/0.86 | 0.900 | 0.869 |
| (b) gradient boost, linear stages | 1.264 | 0.408 | 1.00/0.37 | 0.12/1.00 | 0.919 | 0.905 |
| (b) gradient boost, MLP stages | 1.213 | 0.424 | 1.00/0.38 | 0.15/1.00 | 0.922 | 0.902 |
| (b) gradient boost, alternating | 1.232 | 0.388 | 1.00/0.36 | 0.08/1.00 | 0.919 | 0.899 |
| (c) SAMME, best of linear/MLP8/Hopfield×2 each round | 4.704 | 0.547 | 0.88/0.45 | 0.45/0.78 | 0.855 | 0.822 |
| (d) soft vote, same four heads (control) | 1.457 | 0.502 | 0.99/0.42 | 0.30/0.92 | 0.904 | 0.867 |
| (d) soft vote, five heads incl. MLP 32 | 1.526 | 0.482 | 0.99/0.41 | 0.26/0.91 | 0.901 | 0.860 |

Unsure recall is 0.00 for every model (precision undefined, nothing predicted).

**Paired bootstrap vs the best single head by log loss (MLP 32), resampling burst groups, 95% interval:**
- AdaBoost (MLP 4): log loss −0.35 [−0.50, −0.19], accuracy +0.20 [+0.08, +0.33].
- Gradient boosting (MLP stages): log loss −0.11 [−0.17, −0.05], accuracy +0.02 [−0.04, +0.09].
- Soft vote (control): log loss +0.12 [0.00, +0.24]. Mixed SAMME: log loss +2.84 (worse).

**Reading it honestly**
- AdaBoost with small MLPs beat the best single head: log loss 0.975 vs 1.322, accuracy 0.59 vs 0.41. The interval excludes zero, and its seed spread is small (sd 0.01 log loss, 0.04 accuracy). It is the only clear win. It mostly wins by predicting reject at all (recall 0.50 vs 0.12) on a reject-heavy test period. Its AUCs match the plain MLP (0.90/0.88), so it ranks images no better; it moves the decision point.
- Against Hopfield-linear, the accuracy edge of AdaBoost (0.59 vs 0.55) is inside noise. 49 images means one image is 2 points, and the intervals above only cover test-image sampling, not the training-to-test shift.
- Gradient boosting gives a small log-loss gain (−0.11) with no accuracy or AUC change: a calibration effect, not new signal.
- Mixed boosting (c) is no better than the Hopfield heads it picks, and inherits their overconfidence: Hopfield heads return near-hard vote mixtures, so a wrong image costs a lot of log loss. The soft-vote control does not beat the MLP on log loss either.
- Hopfield heads win on accuracy but lose badly on log loss for the same overconfidence reason; they are weaker on AUC than linear/MLP.
- AUCs for every model sit at 0.80–0.92 with 17 approve and 26 reject test images; differences of a few hundredths are noise.
- Caveats: one holdout split; the "best single" was picked on test log loss (this favors the baseline slightly); AdaBoost's error is computed on hard plurality labels; SAMME probabilities are alpha-weighted averages of learner probabilities.

Reproduce: `snapshot.py --data DATA --output SNAPSHOT`, then `run_boosting.py --snapshot SNAPSHOT --output OUT`. Tests: `python tools/reaction_classifier/test_boosting.py` (venv python).
