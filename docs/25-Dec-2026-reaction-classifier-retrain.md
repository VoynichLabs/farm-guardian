<!--
Author: Claude Opus 5.6 (Bubba)
Date: 25-Dec-2026
PURPOSE: Record of the 25-Dec-2026 retrain of the S7 gem classifier heads (OpenMind's request in #farm-2026): data, tests, what was deployed, how to go back.
SRP/DRY check: Pass — the recipe is documented in tools/reaction_classifier/README.md; only this run is recorded here.
-->
# Reaction classifier retrain, 25-Dec-2026

**Result:** retrained and deployed. No measurable accuracy gain over the 2-Dec head.

**Data:** 485 eligible pictures posted since 2026-10-27 (341 approve, 126 reject, 18 unsure). The old head had 358
(273 / 75 / 10). Same start day, recipe (ada_mlp4, seed 0) and label mapping as before.

**Why not the whole archive:** the backfill has 2,438 eligible pictures, but no reject label exists before 2026-11-18,
so older pictures are all approve. Training on everything scored lower (rolling accuracy 0.758).

**Rolling test** (`retrain_rolling.py`): each day from 2026-12-02 predicted by a head fitted only on earlier days, five
seeds, CLIP-L reject filter (0.4349) on for every model. 90 pictures the deployed head never saw: 37 approve, 47 reject, 6 unsure.

| Head | Accuracy | Difference vs deployed, 95% interval |
|---|---|---|
| Deployed 2-Dec head | 0.800 | |
| Retrained, since 2026-10-27 (chosen) | 0.800 | -0.052 to +0.049 |
| Retrained, since 2026-11-18 | 0.776 | -0.084 to +0.034 |
| Retrained, everything | 0.758 | -0.107 to +0.023 |

- With the chosen window, reject recall is 0.83-0.94 by seed (deployed 0.81) and approve recall 0.76-0.87 (deployed 0.92):
  the new head is stricter.
- `retrain_eval.py` (all of December held out) preferred the 2026-11-18 window on its validation days. The original
  window was kept because it is the existing recipe and did best in the rolling test. That choice used the test pictures,
  so its 0.800 is slightly optimistic.
- No model ever gets an "unsure" picture right. The final exported file was refit on all 485 pictures, so it has no
  held-out score of its own.
- The 🧐 reaction (98 in the archive) is not in the label mapping and is ignored, as before.
- The CLIP-L filter is zero-shot (nothing to train). Its threshold was left alone. The comparison heads (linear, MLP,
  Hopfield) were refit on the same data; they are not used live.

**Files:** run folder `/Volumes/Team 4TB/data/farm-guardian-clip/retrain_20261225/`; results also on the farm NAS in
`results/farm-guardian-clip-20261225/`. Old models: NAS `models/farm-guardian-clip-backup-20261225/` (checksums in
`SHA256SUMS`) and, for a quick switch back, `result_compare_old_20261202/` next to the live folder.

**Go back:**
```bash
T="/Volumes/Team 4TB/data/farm-guardian-clip"
cp "$T/result_compare_old_20261202/"* "$T/result_compare/"
launchctl kickstart -k gui/$(id -u)/com.farmguardian.reaction-scorer
```
