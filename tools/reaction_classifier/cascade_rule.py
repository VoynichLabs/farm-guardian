"""The combined S7 gem classifier's decision rule: CLIP-L ❌ filter first, trained head second.

Author: Claude Opus 5.5 (Bubba)
Date: 02-Dec-2026
PURPOSE: Pure, dependency-free decision rule shared by serve_cascade.py (the localhost scorer) and
         its tests. Step 1: x_score = softmax P("animal showing back") vs "chicken" from open_clip
         ViT-L-14 (OpenAI weights, logit scale 100, L2-normalized features); x_score >= X_THRESHOLD
         means ❌. Step 2 otherwise: argmax of the AdaBoost MLP 4 head's class probabilities,
         approve -> ❤️, reject -> ❌, unsure -> 🧐 (the vocabulary scripts/arena-label-sync.py reads).
         The threshold 0.4349 is the one cascade.py picked on train days only
         (experiments/clip-wrong-filter on branch clip-wrong-filter-test, RESULTS.md round 3:
         holdout accuracy 0.67 vs 0.61 for the head alone).
SRP/DRY check: Pass — the rule exists once here; the service and tests import it.
"""

X_PROMPTS = ("animal showing back", "chicken")
X_LOGIT_SCALE = 100.0
X_THRESHOLD = 0.4349
EMOJI_BY_LABEL = {"approve": "❤️", "reject": "❌", "unsure": "🧐"}


def decide(x_score, head_probs):
    """x_score: float in [0, 1]. head_probs: {class name: probability}.

    Returns (emoji, label, source) where source is "x_filter" or "head"."""
    if x_score >= X_THRESHOLD:
        return EMOJI_BY_LABEL["reject"], "reject", "x_filter"
    label = max(head_probs, key=head_probs.get)
    if label not in EMOJI_BY_LABEL:
        raise ValueError(f"head returned unknown class {label!r}")
    return EMOJI_BY_LABEL[label], label, "head"
