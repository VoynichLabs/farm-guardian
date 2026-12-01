"""Fit and compare classifier heads on frozen OpenAI CLIP image embeddings

Author: Claude Sonnet 5.5 (original code: Horst)
Date: 01-Dec-2026
PURPOSE: Fits and compares linear, MLP and Hopfield heads on frozen OpenAI CLIP ViT-B/32 embeddings, using the dataset (labels.json + images/) that collect.py builds from the farm-guardian archive. Commands: train, predict. Weights, data and results live under /Volumes/Team 4TB/data/farm-guardian-clip/.
SRP/DRY check: Pass — Horst's logic unchanged apart from default paths; label mapping stays here, collection stays in collect.py.
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
import torch
from torch import nn
from torch.nn import functional as F
from transformers import CLIPImageProcessor, CLIPVisionModelWithProjection
import hopfield

DATA_ROOT = Path("/Volumes/Team 4TB/data/farm-guardian-clip")

REVISION = "bfc19449bc6f18c54292b85378cbccc3ad91a24e"
L2 = 0.01
MLP_WIDTH = 32
MLP_SEEDS = (0, 1, 2, 3, 4)
# Only reactions with an interpretable rating enter the target distribution.
REACTIONS = {"❌": "reject", "👎": "reject", "🤔": "unsure", "❓": "unsure",
             "👍": "approve", "❤️": "approve", "✅": "approve", "💯": "approve"}


class Encoder:
    def __init__(self, path):
        self.processor = CLIPImageProcessor.from_pretrained(path, local_files_only=True)
        self.model = CLIPVisionModelWithProjection.from_pretrained(
            path, local_files_only=True, use_safetensors=True,
        ).eval().requires_grad_(False)

    @torch.inference_mode()
    def embed(self, images):
        inputs = self.processor(images=images, return_tensors="pt")
        return F.normalize(self.model(**inputs).image_embeds, dim=-1).clone()


def read_image(path):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def difference_hash(image):
    small = np.asarray(image.convert("L").resize((9, 8), Image.Resampling.LANCZOS))
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int.from_bytes(np.packbits(bits).tobytes(), "big")


def labeled_images(data, manifest):
    rows_by_image = defaultdict(list)
    exclusions = Counter()
    for row in sorted(manifest["rows"], key=lambda row: row["timestamp"]):
        if "image" not in row:
            exclusions["download_failed"] += 1
        else:
            rows_by_image[row["image"]].append(row)
    rows = []
    for copies in rows_by_image.values():
        votes_by_rater = defaultdict(set)
        for copy in copies:
            votes = copy["votes"] if "votes" in copy else {"single": copy["reactions"]}
            for rater, emojis in votes.items():
                votes_by_rater[rater].update(
                    REACTIONS[emoji] for emoji in emojis if emoji in REACTIONS
                )
        votes = {rater: next(iter(labels)) for rater, labels in votes_by_rater.items()
                 if len(labels) == 1}
        exclusions["unmapped_rater_image_pairs"] += sum(
            not labels for labels in votes_by_rater.values()
        )
        exclusions["conflicting_rater_image_pairs"] += sum(
            len(labels) > 1 for labels in votes_by_rater.values()
        )
        if not votes:
            exclusions["images_without_usable_votes"] += 1
            continue
        exclusions["identical_image"] += len(copies) - 1
        row = {**copies[-1], "labels": Counter(votes.values()), "mapped_votes": votes}
        try:
            row["dhash"] = difference_hash(read_image(data / "images" / row["image"]))
        except (OSError, UnidentifiedImageError):
            exclusions["unreadable_image"] += 1
            continue
        row["day"] = datetime.fromisoformat(row["timestamp"]).astimezone(timezone.utc).date().isoformat()
        rows.append(row)
    rows.sort(key=lambda row: row["timestamp"])
    return rows, exclusions


def fit(x, y, class_count, mlp_seed=None, weights=None, width=MLP_WIDTH, max_iter=150):
    if mlp_seed is None:
        head = nn.Linear(x.shape[1], class_count)
        with torch.no_grad():
            head.weight.zero_()
            head.bias.zero_()
    else:
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(mlp_seed)
            head = nn.Sequential(
                nn.Linear(x.shape[1], width), nn.GELU(),
                nn.Linear(width, class_count),
            )
    decay = [layer.weight for layer in head.modules() if isinstance(layer, nn.Linear)]
    # Optional per-example weights (boosting); None keeps the original unweighted mean.
    sample = None if weights is None else weights / weights.sum()
    solver = torch.optim.LBFGS(head.parameters(), lr=1, max_iter=max_iter,
                              line_search_fn="strong_wolfe")

    def closure():
        solver.zero_grad()
        penalty = sum(weight.square().sum() for weight in decay)
        if sample is None:
            data_loss = F.cross_entropy(head(x), y)
        else:
            data_loss = (F.cross_entropy(head(x), y, reduction='none') * sample).sum()
        loss = data_loss + L2 * penalty / 2
        loss.backward()
        return loss

    solver.step(closure)
    return head.eval()


def evaluate(train, test, x, labels, classes, mlp_seed=None, hopfield_variant=None):
    train_counts = (labels[train] > 0).sum(dim=0).tolist()
    test_counts = (labels[test] > 0).sum(dim=0).tolist()
    result = {
        "train": {name: train_counts[i] for i, name in enumerate(classes)},
        "test": {name: test_counts[i] for i, name in enumerate(classes)},
    }
    if not all(train_counts) or not test:
        result["status"] = "insufficient holdout coverage in training or test"
        return result

    if hopfield_variant is None:
        head = fit(x[train], labels[train], len(classes), mlp_seed)
        with torch.no_grad():
            probabilities = head(x[test]).softmax(dim=-1)
    else:
        head = hopfield.fit(hopfield_variant, x[train], labels[train], mlp_seed, L2)
        with torch.no_grad():
            probabilities = head(x[test])
    targets = labels[test]
    prior = labels[train].mean(dim=0)
    majority = int(prior.argmax())
    predictions = probabilities.argmax(dim=-1)
    result.update(
        status="evaluated",
        mean_vote_agreement=targets.gather(1, predictions[:, None]).mean().item(),
        majority_mean_vote_agreement=targets[:, majority].mean().item(),
        log_loss=-(targets * probabilities.clamp_min(1e-12).log()).sum(dim=1).mean().item(),
        prior_log_loss=-(targets * prior.log()).sum(dim=1).mean().item(),
    )
    max_vote_share, truth = targets.max(dim=-1)
    clear = (targets == max_vote_share[:, None]).sum(dim=-1) == 1
    result["tied_holdout_images"] = int((~clear).sum())
    probabilities, predictions, truth = probabilities[clear], predictions[clear], truth[clear]
    if not len(truth):
        return result
    plurality_counts = Counter(truth.tolist())
    result["test_plurality"] = {name: plurality_counts[i] for i, name in enumerate(classes)}
    class_recall = {
        classes[i]: (predictions[truth == i] == i).float().mean().item()
        for i in range(len(classes)) if plurality_counts[i]
    }
    result.update(
        accuracy=(predictions == truth).float().mean().item(),
        majority_accuracy=(truth == majority).float().mean().item(),
        per_class_recall=class_recall,
        confusion_matrix=torch.bincount(
            truth * len(classes) + predictions, minlength=len(classes) ** 2,
        ).reshape(len(classes), len(classes)).tolist(),
    )
    auc = {}
    for i, name in enumerate(classes):
        positives = probabilities[truth == i, i]
        negatives = probabilities[truth != i, i]
        if len(positives) and len(negatives):
            differences = positives[:, None] - negatives[None, :]
            auc[name] = ((differences > 0).float() + 0.5 * (differences == 0)).mean().item()
    result["one_vs_rest_roc_auc"] = auc
    if len(plurality_counts) == len(classes):
        result["balanced_accuracy"] = sum(class_recall.values()) / len(classes)
    return result


def save_head(path, head, classes):
    layers = [layer for layer in head.modules() if isinstance(layer, nn.Linear)]
    output = layers[-1]
    weights = {"weight": output.weight.detach().numpy(), "bias": output.bias.detach().numpy()}
    if len(layers) == 2:
        hidden = layers[0]
        weights.update(hidden_weight=hidden.weight.detach().numpy(),
                       hidden_bias=hidden.bias.detach().numpy())
    np.savez(path, **weights, classes=np.array(classes), revision=np.array(REVISION))


def train(args):
    manifest_bytes = (args.data / "labels.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    rows, exclusions = labeled_images(args.data, manifest)
    counts = Counter(label for row in rows for label in row["labels"])
    # A singleton class cannot provide evidence for repeated behavior.
    classes = sorted(label for label, count in counts.items() if count >= 2)
    if len(classes) < 2:
        raise SystemExit(f"Need at least two classes with two images each. Found {dict(counts)}")
    if len(classes) != len(counts):
        exclusions["singleton_class"] = sum(counts[label] for label in counts if label not in classes)
    rows = [row for row in rows if any(label in row["labels"] for label in classes)]
    days = sorted({row["day"] for row in rows})
    # Two test dates reduce dependence on a single posting session.
    cutoff_index = max(0, min(len(days) - 2, int(0.8 * len(days))))
    if len(days) == 2:
        cutoff_index = 1
    cutoff = args.holdout_from or days[cutoff_index]
    test = [i for i, row in enumerate(rows) if row["day"] >= cutoff]
    train = [i for i, row in enumerate(rows) if row["day"] < cutoff]
    retained_train = [
        i for i in train
        if all((rows[i]["dhash"] ^ rows[j]["dhash"]).bit_count() > 5 for j in test)
    ]

    encoder = Encoder(args.model)
    batches = []
    for start in range(0, len(rows), 8):
        batch = rows[start:start + 8]
        images = [read_image(args.data / "images" / row["image"]) for row in batch]
        batches.append(encoder.embed(images))
        if start % 32 == 0:
            print(f"Encoded {min(start + 8, len(rows))}/{len(rows)}", flush=True)
    # Concatenation outside inference mode yields an ordinary tensor for head fitting.
    x = torch.cat(batches)
    votes = torch.tensor([[row["labels"][label] for label in classes] for row in rows],
                         dtype=torch.float32)
    y = votes / votes.sum(dim=1, keepdim=True)
    evaluation = evaluate(retained_train, test, x, y, classes)
    ratings_per_rater = Counter(
        rater for row in rows for rater, label in row["mapped_votes"].items()
        if label in classes
    )

    head = fit(x, y, len(classes))
    args.output.mkdir(parents=True, exist_ok=True)
    save_head(args.output / "head.npz", head, classes)
    result = {
        "encoder": "openai/clip-vit-base-patch32", "encoder_revision": REVISION,
        "embedding_dimension": x.shape[1], "l2": L2, "class_order": classes,
        "data": {"rater_id": manifest["rater_id"], **manifest["counts"],
                 "human_raters_seen": manifest.get("human_raters", 1),
                 "mapped_human_raters": len(ratings_per_rater),
                 "rated_images": len(manifest["rows"]), "oldest": manifest["oldest"],
                 "newest": manifest["newest"],
                 "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest()},
        "reaction_mapping": REACTIONS, "label_counts": dict(counts),
        "mapped_vote_counts": {label: int(votes[:, i].sum()) for i, label in enumerate(classes)},
        "mapped_votes_per_rater": sorted(ratings_per_rater.values(), reverse=True),
        "multi_rater_images": int((votes.sum(dim=1) > 1).sum()),
        "disagreement_images": int(((votes > 0).sum(dim=1) > 1).sum()),
        "images_per_camera": dict(Counter(row["camera"] for row in rows)),
        "excluded": dict(exclusions),
        "final_fit_images": len(rows), "utc_holdout_from": cutoff,
        "near_duplicate_train_exclusions": len(train) - len(retained_train),
        "holdout": evaluation,
    }
    if args.compare_mlp or args.compare_hopfield:
        def vote_counts(indices):
            return dict(Counter(rater for i in indices for rater, label in
                                rows[i]["mapped_votes"].items() if label in classes))

        result["comparison"] = {
            "train_images": len(retained_train),
            "holdout_images": len(test),
            "train_votes_by_anonymous_rater": vote_counts(retained_train),
            "holdout_votes_by_anonymous_rater": vote_counts(test),
            "linear_parameters": sum(parameter.numel() for parameter in head.parameters()),
            "mlp": {
                "architecture": [x.shape[1], MLP_WIDTH, len(classes)],
                "activation": "GELU",
                "export_seed": MLP_SEEDS[0],
                "holdout_by_seed": {
                    seed: evaluate(retained_train, test, x, y, classes, seed)
                    for seed in MLP_SEEDS
                },
            },
        }
        mlp = fit(x, y, len(classes), MLP_SEEDS[0])
        result["comparison"]["mlp"]["parameters"] = sum(p.numel() for p in mlp.parameters())
        save_head(args.output / "mlp_head.npz", mlp, classes)
    if args.compare_hopfield:
        results = {}
        for variant in hopfield.VARIANTS:
            seeds = MLP_SEEDS[:1] if variant.startswith("fixed_") else MLP_SEEDS
            holdout = {
                seed: evaluate(retained_train, test, x, y, classes, seed, variant)
                for seed in seeds
            }
            final_head = hopfield.fit(variant, x, y, seeds[0], L2)
            hopfield.save(args.output / f"hopfield_{variant}_head.npz", final_head, classes, REVISION)
            results[variant] = {
                "holdout_by_seed": holdout,
                "export_seed": seeds[0],
                "parameters": sum(p.numel() for p in final_head.parameters()),
            }
        result["comparison"]["hopfield"] = {
            "beta": hopfield.BETA, "projection_width": hopfield.WIDTH,
            "variants": results,
        }
    (args.output / "metrics.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))


def predict(args):
    embedding = Encoder(args.model).embed([read_image(args.image)])
    with np.load(args.head, allow_pickle=False) as artifact:
        if artifact["revision"].item() != REVISION:
            raise ValueError("Head expects a different CLIP revision")
        classes = artifact["classes"]
        if "hopfield_variant" in artifact:
            with torch.no_grad():
                probabilities = hopfield.load(artifact)(embedding)
            print(json.dumps(dict(zip(classes.tolist(), probabilities[0].tolist())), indent=2))
            return
        weight, bias = artifact["weight"], artifact["bias"]
        if "hidden_weight" in artifact:
            embedding = F.gelu(F.linear(embedding, torch.from_numpy(artifact["hidden_weight"]),
                                       torch.from_numpy(artifact["hidden_bias"])))
    probabilities = (embedding @ torch.from_numpy(weight).T + torch.from_numpy(bias)).softmax(-1)
    print(json.dumps(dict(zip(classes.tolist(), probabilities[0].tolist())), indent=2))


if __name__ == "__main__":
    torch.set_num_threads(2)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=DATA_ROOT / "model")
    commands = parser.add_subparsers(dest="command", required=True)
    fit_command = commands.add_parser("train")
    fit_command.add_argument("--data", type=Path, default=DATA_ROOT / "data_all")
    fit_command.add_argument("--output", type=Path, default=DATA_ROOT / "result_all")
    fit_command.add_argument("--holdout-from", help="First holdout day, YYYY-MM-DD UTC")
    fit_command.add_argument("--compare-mlp", action="store_true",
                             help="Evaluate a two-layer MLP on the same frozen embeddings and split")
    fit_command.add_argument("--compare-hopfield", action="store_true",
                             help="Evaluate modern Hopfield heads alongside the linear and MLP heads")
    predict_command = commands.add_parser("predict")
    predict_command.add_argument("image", type=Path)
    predict_command.add_argument("--head", type=Path, default=DATA_ROOT / "result_all" / "head.npz")
    args = parser.parse_args()
    {"train": train, "predict": predict}[args.command](args)
