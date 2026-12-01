"""Modern Hopfield retrieval heads for frozen image embeddings

Author: Claude Sonnet 5.5 (original code: Horst)
Date: 01-Dec-2026
PURPOSE: Modern Hopfield retrieval heads (fixed and learned projections) used by classifier.py --compare-hopfield.
SRP/DRY check: Pass — Horst's file unchanged apart from this header; no other Hopfield implementation in the repo.
"""

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


VARIANTS = ("fixed_one", "fixed_three", "linear", "leaky_relu", "highway")
BETA = 10.0
WIDTH = 16


class Highway(nn.Module):
    def __init__(self):
        super().__init__()
        self.transform = nn.Linear(WIDTH, WIDTH)
        self.gate = nn.Linear(WIDTH, WIDTH)
        nn.init.constant_(self.gate.bias, -1.0)

    def forward(self, x):
        gate = self.gate(x).sigmoid()
        return torch.lerp(x, F.leaky_relu(self.transform(x)), gate)


class HopfieldHead(nn.Module):
    def __init__(self, variant, memory_x, memory_y):
        super().__init__()
        self.variant = variant
        self.register_buffer("memory_x", memory_x)
        self.register_buffer("memory_y", memory_y)
        if variant == "linear":
            self.projection = nn.Linear(memory_x.shape[1], WIDTH)
        elif variant == "leaky_relu":
            self.projection = nn.Sequential(
                nn.Linear(memory_x.shape[1], WIDTH), nn.LeakyReLU(), nn.Linear(WIDTH, WIDTH),
            )
        elif variant == "highway":
            self.projection = nn.Sequential(
                nn.Linear(memory_x.shape[1], WIDTH), Highway(), Highway(),
            )
        else:
            self.projection = nn.Identity()

    def forward(self, x, *, exclude_self=False):
        keys = F.normalize(self.projection(self.memory_x), dim=-1)
        state = keys if exclude_self else F.normalize(self.projection(x), dim=-1)
        self_mask = torch.eye(len(keys), device=keys.device, dtype=torch.bool) if exclude_self else None
        for _ in range(3 if self.variant == "fixed_three" else 1):
            scores = BETA * (state @ keys.T)
            if self_mask is not None:
                scores = scores.masked_fill(self_mask, -torch.inf)
            weights = scores.softmax(dim=-1)
            state = weights @ keys
        # Read votes using the same weights that retrieved the training patterns.
        return weights @ self.memory_y


def fit(variant, x, y, seed, l2, weights=None):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        head = HopfieldHead(variant, x, y)
    if variant.startswith("fixed_"):
        return head.eval()

    decay = [layer.weight for layer in head.modules() if isinstance(layer, nn.Linear)]
    solver = torch.optim.LBFGS(head.parameters(), lr=1, max_iter=150, line_search_fn="strong_wolfe")

    def closure():
        solver.zero_grad()
        probabilities = head(x, exclude_self=True)
        penalty = sum(weight.square().sum() for weight in decay)
        per_example = -(y * probabilities.clamp_min(1e-12).log()).sum(dim=-1)
        data_loss = per_example.mean() if weights is None else (per_example * weights / weights.sum()).sum()
        loss = data_loss + l2 * penalty / 2
        loss.backward()
        return loss

    solver.step(closure)
    return head.eval()


def save(path, head, classes, revision):
    state = {name: tensor.detach().numpy() for name, tensor in head.state_dict().items()}
    np.savez(path, **state, hopfield_variant=np.array(head.variant),
             classes=np.array(classes), revision=np.array(revision))


def load(artifact):
    variant = artifact["hopfield_variant"].item()
    if variant not in VARIANTS:
        raise ValueError(f"Unknown Hopfield variant: {variant}")
    head = HopfieldHead(variant, torch.from_numpy(artifact["memory_x"]),
                        torch.from_numpy(artifact["memory_y"]))
    head.load_state_dict({name: torch.from_numpy(artifact[name]) for name in head.state_dict()})
    return head.eval()
