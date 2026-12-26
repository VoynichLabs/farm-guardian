<!--
Author: Claude Sonnet 5.5 (original text: Horst)
Date: 01-Dec-2026
PURPOSE: How to build the dataset from the farm-guardian archive and run the CLIP head comparison.
SRP/DRY check: Pass — collector docs replaced; modeling text kept as Horst wrote it. 02-Dec-2026 (Claude Opus 5.5, Bubba): "Deployed: the S7 gem emoji" section added.
-->
# Farm Guardian reaction classifier

The model uses normalized 512-dimensional image embeddings from OpenAI CLIP ViT-B/32. The baseline uses one linear layer. The optional two-layer MLP uses a 32-unit hidden layer and GELU. Both heads use L2-regularized cross-entropy and share the same frozen CLIP encoder. The input is the image alone.

The collector no longer talks to Discord. `collect.py` reads who reacted with which emoji from the farm-guardian archive (`archive_reactions`, plus Arena #farm `image_labels`) through `tools/pipeline/reaction_labels.export_rows`, copies each labeled image, and writes `labels.json` in the layout `classifier.py` reads. It needs no Discord token and makes no network call. `--rater USER_ID` filters to one person, `--no-arena` leaves out the Arena labels. The archive is filled by the reaction sync and by `scripts/reaction-labels-backfill.py`; until that backfill finishes, the dataset is smaller than the full history. Do not pad it.

The classifier interprets ❌ and 👎 as reject, 🤔 and ❓ as unsure, and 👍, ❤️, ✅ and 💯 as approve. Unmapped emojis and conflicting ratings from the same person on an image contribute no vote. Each person contributes at most one vote per unique image. Each image gets equal weight, and the layer learns the fraction of ratings in each class. Images without usable votes remain unlabeled. Class eligibility requires at least two unique images.

The evaluation reserves recent UTC posting dates. Exact duplicate images count once and training images within five difference-hash bits of any holdout image are removed from the evaluation fit. The report compares mean agreement with human votes and log loss with the training majority and class prior. It also reports accuracy against the most-voted class on images with a clear winner. The exported head is then refit on all eligible images.

## Run locally

Everything big lives on the T4: `/Volumes/Team 4TB/data/farm-guardian-clip/` holds `model/` (weights plus the two config files from this folder's `model/`), `data_all/` and `result_*/`. The scripts default to those paths. Weights never go into git. Run from the repo root, never from an unpacked download folder.

```bash
T="/Volumes/Team 4TB/data/farm-guardian-clip"
mkdir -p "$T/model" && cp tools/reaction_classifier/model/*.json "$T/model/"
curl -fL 'https://huggingface.co/openai/clip-vit-base-patch32/resolve/bfc19449bc6f18c54292b85378cbccc3ad91a24e/model.safetensors' -o "$T/model/model.safetensors"
echo '99d28a652e6ec46629ab7047a0ac82c69b1fe11e0ce672c43af65d3a9a3fc05d  '"$T/model/model.safetensors" | shasum -a 256 -c -
```

The Python environment is `/Volumes/Team 4TB/venvs/farm-guardian-clip` (torch, transformers, pillow, numpy). Collect, then train and compare. Use the same collected dataset and holdout date across runs for a matched comparison; choose a newer date if the data no longer spans the one below.

```bash
PY="/Volumes/Team 4TB/venvs/farm-guardian-clip/bin/python"
"$PY" tools/reaction_classifier/collect.py --db ~/GitHub/farm-guardian/data/guardian.db
OMP_NUM_THREADS=2 "$PY" tools/reaction_classifier/classifier.py train --holdout-from 2026-11-30 --compare-mlp --compare-hopfield --output "$T/result_compare"
"$PY" tools/reaction_classifier/classifier.py predict /path/to/image.jpg --head "$T/result_compare/mlp_head.npz"
```

Both heads use the same normalized final CLIP image projection, reaction labels and temporal split. The comparison reports five MLP initializations. The exported MLP uses seed 0, fixed before evaluation, and is refit on all eligible images. Tests: `venv/bin/python -m unittest tools.reaction_classifier.test_collect`.

## Modern Hopfield comparison

```bash
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py train --data data_all --output result_hopfield --holdout-from 2026-11-30 --compare-hopfield
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py predict /path/to/image.jpg --head result_hopfield/hopfield_leaky_relu_head.npz
```

The comparison reruns both baselines on the same embeddings and split. Each Hopfield head stores the training images' embeddings alongside their vote distributions and reads out a softmax-weighted mixture of those votes. The fixed heads use raw normalized CLIP embeddings and one or three retrieval updates. The learned heads use one update after a shared 16-dimensional linear, two-layer leaky ReLU, or two-block highway projection. The projection is shared by queries and keys. Learned heads use seeds 0–4, leave each training query out of its own retrieval, and use the same L2 coefficient as the baselines. All five variants use inverse temperature 10. The exported heads use seed 0 and are refit on all eligible images. Their files contain image embeddings and vote distributions.

The retrieval uses Eq. 92 of Ramsauer et al., read on 2026-12-01. The choice of linear, leaky ReLU and highway projections also draws on the earlier memory retrieval experiments recorded in provenance (agent:ME seq 1864 and 1870) and the corresponding RLM findings on 2026-11-25. Those prior scores concern text retrieval. [Hopfield Networks Is All You Need](https://openreview.net/pdf?id=tL89RnzIiCd)

Collection reads the local database; training and prediction run offline. The tested environment used Python 3.14, CPU PyTorch 2.12.0, Transformers 5.14.1, Pillow 12.2.0 and NumPy 2.4.4. `result_all/head.npz` contains the weights, bias, class names and expected encoder revision. `result_all/metrics.json` contains the all-human temporal holdout results.

Source consulted on 2026-12-01 was the pinned model file metadata. The downloaded weights matched the published SHA-256 `99d28a652e6ec46629ab7047a0ac82c69b1fe11e0ce672c43af65d3a9a3fc05d`. [OpenAI CLIP checkpoint](https://huggingface.co/openai/clip-vit-base-patch32/blob/bfc19449bc6f18c54292b85378cbccc3ad91a24e/model.safetensors)


## Boosting experiments

`snapshot.py` freezes a dataset, `run_boosting.py` compares boosted and ensemble heads on it (results in `docs/1-Dec-2026-reaction-classifier-boosting-results.md`). Run both with the venv python from the repo root, passing paths as arguments.

## Deployed: the S7 gem emoji (combined classifier, v2.89.0, 02-Dec-2026)

S7 gem posts in Arena #farm carry an emoji from the combined classifier instead of the old "⭐ N/100" line.
The old VLM score is still computed and still drives `should_post` and the Boss's BIRD SELFIE ping.

1. ❌ filter: open_clip ViT-L-14 (OpenAI weights), prompts "animal showing back" vs "chicken", softmax at
   logit scale 100 on L2-normalized features. P("animal showing back") >= 0.4349 means ❌ (threshold picked on
   train days only; `experiments/clip-wrong-filter/cascade.py`, RESULTS.md round 3: 0.67 vs 0.61 holdout accuracy).
2. Otherwise the AdaBoost MLP 4 head on normalized CLIP ViT-B/32 embeddings: approve ❤️, reject ❌, unsure 🧐.

Rule: `cascade_rule.py`. Head: `export_ada_head.py` refits ada_mlp4 (10 rounds, width 4, max_iter 50, seed 0) on all
358 eligible images of `snapshot_20261201` (retrained 25-Dec-2026 on 485: `docs/25-Dec-2026-reaction-classifier-retrain.md`) and writes `result_compare/ada_mlp4_head.npz` (+ `.json`) on the T4.
Service: `serve_cascade.py`, 127.0.0.1:8791, `POST /score` (JPEG body) and `GET /health`, run by LaunchAgent
`com.farmguardian.reaction-scorer` (`deploy/reaction-scorer/`), log `~/Library/Logs/farm-reaction-scorer.log`.
The pipeline daemon only calls it (`tools/pipeline/classifier_emoji.py`, 3 s timeout); if it is down the post keeps
the old ⭐ line and logs a warning. Results are stored in `image_archive.classifier_json`.

Environment (one, for the service): `/Volumes/Team 4TB/venvs/farm-guardian-clip` (Python 3.15, torch 2.15,
transformers 5.24, plus open_clip_torch 3.2.0 (`--no-deps`), timm, torchvision 0.29.2, ftfy, wcwidth added
02-Dec-2026; open_clip 4.x dropped the OpenAI TorchScript loader). CLIP-L weights:
`/Volumes/Team 4TB/data/farm-guardian-clip/model-vit-l-14/ViT-L-14.pt` (copy of the farm NAS
`models/clip-cache/ViT-L-14.pt`, sha256 b8cca3fd…a03836). Never put a venv or uv cache on the NAS.

```bash
PY="/Volumes/Team 4TB/venvs/farm-guardian-clip/bin/python"
"$PY" tools/reaction_classifier/export_ada_head.py --snapshot "/Volumes/Team 4TB/data/farm-guardian-clip/snapshot_20261201"
curl -s http://127.0.0.1:8791/health
curl -s --data-binary @some.jpg http://127.0.0.1:8791/score
launchctl kickstart -k gui/$(id -u)/com.farmguardian.reaction-scorer   # after changing the head or code
```
Turn it off without a deploy: `"classifier_emoji": {"enabled": false}` in tools/pipeline/config.json (read at daemon start).
