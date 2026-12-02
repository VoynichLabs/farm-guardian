"""Boosting and ensemble heads over frozen CLIP embeddings, plus the shared metric report.

Author: Claude Sonnet 5.5
Date: 01-Dec-2026
PURPOSE: Weak learners (linear, small MLP, Hopfield) that return class probabilities, and four ways to
         combine them: AdaBoost/SAMME with small MLPs, stagewise gradient boosting on residuals,
         a SAMME ensemble that picks the best head family each round, and a plain soft-vote average
         (non-boosted control). Also `report`, the metric set used for every model (accuracy,
         log loss, per-class recall/precision, one-vs-rest ROC AUC, training-majority baseline).
         Heads come from classifier.fit / hopfield.fit (weights argument added for boosting).
         02-Dec-2026 (Claude Opus 5.5, Bubba): save_samme/load_samme export a fitted SAMME-MLP head so
         the deployed AdaBoost MLP 4 (serve_cascade.py) can be loaded without refitting.
SRP/DRY check: Pass — no new head implementations except the residual (MSE) stage fit, which
         classifier.fit (cross-entropy) cannot express.
"""
import math

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

import classifier
import hopfield

L2 = classifier.L2


# ---------------------------------------------------------------- weak learners
class Learner:
    """Fitted head with predict(x) -> probabilities (n, K) and train_predict() for in-sample error."""

    def __init__(self, predict, train_predict, head=None):
        self.predict, self.train_predict = predict, train_predict
        self.head = head  # the underlying nn.Module when there is one (needed by save_samme)


def _softmax_head(head):
    def predict(x):
        with torch.no_grad():
            return head(x).softmax(-1)
    return predict


def fit_linear(x, y, seed, weights=None, **_):
    head = classifier.fit(x, y, y.shape[1], None, weights)
    return Learner(_softmax_head(head), lambda: _softmax_head(head)(x))


def fit_mlp(x, y, seed, weights=None, width=classifier.MLP_WIDTH, max_iter=150):
    head = classifier.fit(x, y, y.shape[1], seed, weights, width, max_iter)
    return Learner(_softmax_head(head), lambda: _softmax_head(head)(x), head)


def fit_hopfield(variant):
    def fit_it(x, y, seed, weights=None, **_):
        head = hopfield.fit(variant, x, y, seed, L2, weights)

        def train_predict():
            with torch.no_grad():  # leave-one-out retrieval, otherwise each image finds itself
                return head(x, exclude_self=True)

        def predict(q):
            with torch.no_grad():
                return head(q)
        return Learner(predict, train_predict)
    return fit_it


def _hard(y):
    return y.argmax(dim=1)


# ---------------------------------------------------------------- combiners (all return predict(x) -> probs)
def samme(x, y, seed, learner_fits, rounds):
    """SAMME with example weights on hard (plurality) labels.

    learner_fits: dict name -> fit function. Each round every candidate is fit on the weighted data and
    the one with the lowest weighted error is kept (a single candidate = plain AdaBoost-SAMME).
    Returned probabilities are the alpha-weighted average of the kept learners' probabilities."""
    n, k = y.shape
    truth = _hard(y)
    w = torch.full((n,), 1.0 / n)
    kept, alphas, names = [], [], []
    for r in range(rounds):
        best = None
        for name, fit_fn in learner_fits.items():
            learner = fit_fn(x, y, seed * 1000 + r, weights=w)
            err = float((w * (learner.train_predict().argmax(1) != truth)).sum() / w.sum())
            if best is None or err < best[0]:
                best = (err, name, learner)
        err, name, learner = best
        if err >= 1 - 1 / k:  # worse than chance: stop, nothing useful to add
            break
        err = max(err, 1e-6)
        alpha = math.log((1 - err) / err) + math.log(k - 1)
        wrong = learner.train_predict().argmax(1) != truth
        w = w * torch.exp(alpha * wrong.float())
        w = w / w.sum()
        kept.append(learner); alphas.append(alpha); names.append(name)
        if err <= 1e-6:
            break
    if not kept:  # degenerate: fall back to one unweighted learner
        first = next(iter(learner_fits.values()))(x, y, seed)
        kept, alphas, names = [first], [1.0], ["fallback"]
    a = torch.tensor(alphas) / sum(alphas)

    def predict(q):
        return sum(ai * m.predict(q) for ai, m in zip(a, kept))
    predict.rounds_used = len(kept)
    predict.names = names
    predict.learners = kept
    predict.alphas = a
    return predict


# ---------------------------------------------------------------- export / load of a fitted SAMME-MLP head
def save_samme(path, predict, classes, revision):
    """Write a fitted samme() predictor whose learners are all two-layer MLPs (fit_mlp) to one .npz.

    Layout: kind="samme_mlp", alphas (normalized, sum 1), for each learner i hidden_weight_i,
    hidden_bias_i, weight_i, bias_i; plus classes and the CLIP revision the embeddings came from."""
    arrays = {"kind": np.array("samme_mlp"), "classes": np.array(classes), "revision": np.array(revision),
              "alphas": np.asarray(predict.alphas, dtype=np.float32)}
    for i, learner in enumerate(predict.learners):
        layers = [m for m in learner.head.modules() if isinstance(m, nn.Linear)] if learner.head is not None else []
        if len(layers) != 2:
            raise ValueError("save_samme only exports SAMME heads built from two-layer MLP learners")
        arrays[f"hidden_weight_{i}"] = layers[0].weight.detach().numpy()
        arrays[f"hidden_bias_{i}"] = layers[0].bias.detach().numpy()
        arrays[f"weight_{i}"] = layers[1].weight.detach().numpy()
        arrays[f"bias_{i}"] = layers[1].bias.detach().numpy()
    np.savez(path, **arrays)


def load_samme(path):
    """Read a save_samme file. Returns (predict(x) -> probabilities, classes list, revision str).

    predict reproduces samme()'s output: the alpha-weighted average of each MLP's softmax."""
    with np.load(path, allow_pickle=False) as f:
        if f["kind"].item() != "samme_mlp":
            raise ValueError(f"{path} is not a samme_mlp head")
        alphas = torch.from_numpy(f["alphas"])
        layers = [tuple(torch.from_numpy(f[f"{k}_{i}"]) for k in ("hidden_weight", "hidden_bias", "weight", "bias"))
                  for i in range(len(alphas))]
        classes, revision = f["classes"].tolist(), f["revision"].item()

    def predict(x):
        with torch.no_grad():
            return sum(a * F.linear(F.gelu(F.linear(x, hw, hb)), w, b).softmax(-1)
                       for a, (hw, hb, w, b) in zip(alphas, layers))
    return predict, classes, revision


def _fit_residual(x, target, seed, kind, width=classifier.MLP_WIDTH):
    """Least-squares head on residuals (outputs are logit increments), same L2 as the classifiers."""
    k = target.shape[1]
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        head = nn.Linear(x.shape[1], k) if kind == "linear" else nn.Sequential(
            nn.Linear(x.shape[1], width), nn.GELU(), nn.Linear(width, k))
    decay = [m.weight for m in head.modules() if isinstance(m, nn.Linear)]
    solver = torch.optim.LBFGS(head.parameters(), lr=1, max_iter=100, line_search_fn="strong_wolfe")

    def closure():
        solver.zero_grad()
        loss = F.mse_loss(head(x), target) * k + L2 * sum(w.square().sum() for w in decay) / 2
        loss.backward()
        return loss
    solver.step(closure)
    head.eval()
    return head


def gradient_boost(x, y, seed, kinds, rounds, nu=0.5):
    """Stagewise multiclass logistic boosting. Stage m fits residuals y - softmax(F) with kinds[m % len(kinds)].
    Returns staged(x, m): probabilities after m stages (m = 0 is the training prior)."""
    prior = y.mean(0).clamp_min(1e-6)
    base = prior.log()
    f = base.expand(len(x), -1).clone()
    stages = []
    for m in range(rounds):
        residual = y - f.softmax(-1)
        head = _fit_residual(x, residual, seed * 1000 + m, kinds[m % len(kinds)])
        with torch.no_grad():
            f = f + nu * head(x)
        stages.append(head)

    def staged(q, m=None):
        m = len(stages) if m is None else m
        logits = base.expand(len(q), -1).clone()
        with torch.no_grad():
            for head in stages[:m]:
                logits = logits + nu * head(q)
        return logits.softmax(-1)
    return staged


def gradient_boost_early_stop(x, y, val_x, val_y, seed, kinds, max_rounds, nu=0.5):
    """Pick the stage count on a validation day (never the test day), then refit on x plus validation."""
    staged = gradient_boost(x, y, seed, kinds, max_rounds, nu)
    losses = [log_loss(val_y, staged(val_x, m)) for m in range(max_rounds + 1)]
    best = int(np.argmin(losses))
    return best, losses


def soft_vote(x, y, seed, learner_fits):
    kept = [fit_fn(x, y, seed) for fit_fn in learner_fits.values()]

    def predict(q):
        return sum(m.predict(q) for m in kept) / len(kept)
    return predict


# ---------------------------------------------------------------- metrics
def log_loss(y, p):
    return float(-(y * p.clamp_min(1e-12).log()).sum(1).mean())


def auc(scores, positive):
    pos, neg = scores[positive], scores[~positive]
    if not len(pos) or not len(neg):
        return None
    d = pos[:, None] - neg[None, :]
    return float(((d > 0).float() + 0.5 * (d == 0).float()).mean())


def report(y_test, p, y_train, classes):
    """Metrics for one model. y_* are vote-share rows. Hard truth = plurality vote on clear images."""
    prior = y_train.mean(0)
    majority = int(prior.argmax())
    top, truth = y_test.max(1)
    clear = (y_test == top[:, None]).sum(1) == 1
    pc, tc = p[clear], truth[clear]
    pred = pc.argmax(1)
    out = {"n_test": len(y_test), "n_clear": int(clear.sum()),
           "log_loss": log_loss(y_test, p), "prior_log_loss": float(-(y_test * prior.log()).sum(1).mean()),
           "accuracy": float((pred == tc).float().mean()),
           "majority_accuracy": float((tc == majority).float().mean())}
    for i, name in enumerate(classes):
        support = int((tc == i).sum()); predicted = int((pred == i).sum())
        out[f"{name}_recall"] = float((pred[tc == i] == i).float().mean()) if support else None
        out[f"{name}_precision"] = float((tc[pred == i] == i).float().mean()) if predicted else None
        out[f"{name}_auc"] = auc(pc[:, i], tc == i) if name in ("approve", "reject") else None
    return out
