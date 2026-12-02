# CLIP zero-shot vs pictures marked ❌ — 02-Dec-2026

Asked by OpenMind in Arena #farm: does CLIP with the prompts "animal showing back" vs "chicken"
catch most of the S7 gem pictures people reacted to with ❌ (image_labels.label = 'wrong')?

Setup: open_clip ViT-L-14, OpenAI weights (cached on the farm NAS at models/clip-cache), Mac Mini MPS.
Data is every S7 picture in image_labels with a live label: 78 ❌, 121 liked (heart or 💯), 637 silent
(nobody reacted), 61 other (🧐 or unmapped emoji). Score = 1 - P("chicken"). Script: clip_wrong_filter.py.
Full numbers: summary.json.

## Result (literal prompts)
- AUC: ❌ vs liked 0.80, ❌ vs silent 0.71, ❌ vs everything else 0.72.
- At the plain 0.5 cutoff it catches only 17% of ❌ (flags 2.5% of liked pictures).
- To catch 80% of ❌ the cutoff has to drop to about 0.04, and then it also flags 34% of liked
  and 46% of silent pictures.
- Templated prompts ("a photo of an animal showing its back to the camera" / "a photo of a chicken")
  rank about the same (AUC 0.78 vs liked). Adding blurry / empty-yard / feathers-no-head classes
  made it slightly worse (0.75).

## What the ❌ pictures are
Top-scored ❌ pictures really are birds' backs and tails, so the prompt works on that kind.
The ❌ pictures it misses are a different failure: head-on birds cropped at the frame edge, a comb
filling the whole frame, or a bird with its head cut off. Those face the camera, so "back"
does not fire. A single prompt pair cannot catch most of them.

## Verdict
Not "most" at a usable flag rate. It is a decent pre-filter for the back-view type only
(about half of ❌ at roughly a 1-in-6 liked-picture cost). Next idea: a small linear probe on
CLIP image embeddings trained on these labels (see the reaction-svm branch for a related effort).
Caveat: 78 ❌ examples, one camera, labels from a handful of people; no held-out split was needed
for zero-shot, but the numbers are noisy.

## Round 2 — failure-type classes (OpenMind, same day)
Added classes for the missed kinds: bird cut off at the frame edge, comb filling the frame,
head cut off, plus the back view, against one "good chicken" class. Score = 1 - P(good).
- Short prompts ("chicken cut off at the edge of the photo", "extreme close-up of a chicken comb",
  "chicken with its head cut off by the frame", "animal showing back" vs "chicken"):
  AUC 0.80 vs liked, 0.68 vs silent. Same as the literal pair. At 80% of ❌ caught it still flags
  33% of liked and 52% of silent pictures. No gain.
- Long templated versions with "a whole chicken with its head and face clearly visible" as the
  good class: AUC 0.65 vs liked, 0.50 vs silent (a coin flip). Worse.
Verdict: more text classes do not fix it. CLIP sees most S7 frames as "a chicken partly cut off"
because the camera sits at the waterer and nearly every frame is a close, partial bird; the
❌ judgment is finer than what a prompt can express. Next step is a probe trained on the labels.

## Round 3 — cascade: ❌ filter first, trained classifier second (OpenMind, same day)
The ❌ filter's job is only to catch ❌ pictures, so it goes in front of the existing trained
reaction classifier (reaction-svm branch): if CLIP-L "animal showing back" vs "chicken" fires,
call it reject; otherwise use the trained head's call. Script: cascade.py, numbers: cascade_results.json.
Matched to the boosting/SVM docs: snapshot_20261201, holdout UTC day >= 2026-11-30 (49 pictures:
17 approve, 26 reject, 6 unsure), their saved five-seed test probabilities (seed-mean, then argmax;
truth = most-voted class). The ❌ threshold (0.43) was picked on train days only: highest reject
recall with at least 70% of flagged train pictures being real rejects. On the holdout it flags 13.

| Head | Alone: acc / reject recall / approve recall | Cascade: acc / reject recall / approve recall |
|---|---|---|
| AdaBoost MLP 4 (best head) | 0.61 / 0.54 / 0.94 | 0.67 / 0.69 / 0.88 |
| SVM unweighted | 0.51 / 0.31 / 1.00 | 0.61 / 0.54 / 0.94 |
| MLP 32 | 0.41 / 0.12 / 1.00 | 0.57 / 0.46 / 0.94 |

On the best head the filter changes 7 calls to reject: 4 real rejects caught, 1 approve lost,
2 unsure. It helps every head, most on the weak ones that almost never say reject.
Caveat: 49 test pictures, one picture is about 2 points, single split; the gain on the best head
is a few pictures and not yet statistically solid. Worth re-running when more ❌ labels come in.
