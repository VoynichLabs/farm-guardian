"""Localhost HTTP scorer for S7 gem pictures: the combined (cascade) reaction classifier.

Author: Claude Opus 5.5 (Bubba)
Date: 02-Dec-2026
PURPOSE: Loads both models ONCE and answers POST /score (body = raw JPEG bytes) with
         {"emoji", "label", "source", "x_score", "x_threshold", "head_probs", "ms"}.
           1. ❌ filter: open_clip ViT-L-14 OpenAI weights (TorchScript file, open_clip_torch==3.2.0
              load_openai_model(...).float(), image_transform(image_size, is_train=False)),
              zero-shot prompts cascade_rule.X_PROMPTS, softmax at logit scale 100 on L2-normalized
              features; x_score = P("animal showing back").
           2. Otherwise the AdaBoost MLP 4 head (boosting.load_samme, exported by export_ada_head.py)
              on normalized CLIP ViT-B/32 image embeddings (classifier.Encoder, pinned weights).
         The decision itself is cascade_rule.decide. GET /health returns {"ok": true, ...}.
         Binds 127.0.0.1 only. Run by launchd (deploy/reaction-scorer/) with the T4 venv
         /Volumes/Team 4TB/venvs/farm-guardian-clip; the farm-guardian capture daemon never loads
         these models, it calls this service (tools/pipeline/classifier_emoji.py) with a short timeout.
         Usage: python tools/reaction_classifier/serve_cascade.py [--port 8791] [--device auto|cpu|mps]
SRP/DRY check: Pass — encoders/heads come from classifier.py and boosting.py, the rule from
               cascade_rule.py; preprocessing matches experiments/clip-wrong-filter/cascade.py
               (CLIP-L: PIL convert RGB, no EXIF transpose) and snapshot.py (ViT-B/32: read_image).
"""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import logging
from pathlib import Path
import sys
import threading
import time

import torch
from PIL import Image, ImageOps
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boosting  # noqa: E402
import cascade_rule  # noqa: E402
import classifier  # noqa: E402

log = logging.getLogger("reaction-scorer")
MAX_BODY = 40 * 1024 * 1024
DEFAULT_CLIP_L = classifier.DATA_ROOT / "model-vit-l-14" / "ViT-L-14.pt"
DEFAULT_HEAD = classifier.DATA_ROOT / "result_compare" / "ada_mlp4_head.npz"


class Cascade:
    def __init__(self, clip_l_path, b32_dir, head_path, device):
        from open_clip.openai import load_openai_model
        from open_clip.tokenizer import tokenize
        from open_clip.transform import image_transform

        self.device = device
        self.clip_l = load_openai_model(str(clip_l_path), device=device).float().eval()
        self.pre_l = image_transform(self.clip_l.visual.image_size, is_train=False)
        with torch.no_grad():
            t = self.clip_l.encode_text(tokenize(list(cascade_rule.X_PROMPTS)).to(device)).float()
            self.text = t / t.norm(dim=-1, keepdim=True)
        self.encoder = classifier.Encoder(b32_dir)
        self.head, self.classes, revision = boosting.load_samme(head_path)
        if revision != classifier.REVISION:
            raise SystemExit(f"head expects CLIP revision {revision}, encoder is {classifier.REVISION}")
        self.lock = threading.Lock()

    def score(self, jpeg_bytes):
        t0 = time.perf_counter()
        with Image.open(io.BytesIO(jpeg_bytes)) as im:
            im.load()
            rgb_raw = im.convert("RGB")  # CLIP-L path: same as cascade.py (no EXIF transpose)
            rgb_b32 = ImageOps.exif_transpose(im).convert("RGB")  # = classifier.read_image
        with self.lock, torch.no_grad():
            f = self.clip_l.encode_image(self.pre_l(rgb_raw).unsqueeze(0).to(self.device)).float()
            f = f / f.norm(dim=-1, keepdim=True)
            x_score = float((cascade_rule.X_LOGIT_SCALE * f @ self.text.T).softmax(-1)[0, 0])
            emb = self.encoder.embed([rgb_b32])
            probs = self.head(emb)[0].tolist()
        head_probs = {c: round(p, 4) for c, p in zip(self.classes, probs)}
        emoji, label, source = cascade_rule.decide(x_score, head_probs)
        return {"emoji": emoji, "label": label, "source": source, "x_score": round(x_score, 4),
                "x_threshold": cascade_rule.X_THRESHOLD, "head": "ada_mlp4", "head_probs": head_probs,
                "ms": round((time.perf_counter() - t0) * 1000)}


def make_handler(model):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, payload):
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"ok": True, "device": model.device, "classes": model.classes,
                                 "x_threshold": cascade_rule.X_THRESHOLD})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/score":
                return self._send(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(400, {"error": f"body must be 1..{MAX_BODY} bytes of JPEG"})
            data = self.rfile.read(n)
            try:
                result = model.score(data)
            except Exception as e:  # bad image or model error: report, keep serving
                log.exception("score failed")
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})
            log.info("scored %d bytes: %s %s x=%.4f probs=%s %d ms", n, result["emoji"], result["source"],
                     result["x_score"], result["head_probs"], result["ms"])
            self._send(200, result)

        def log_message(self, fmt, *args):  # route http.server's access log through logging
            log.debug(fmt, *args)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "mps"])
    parser.add_argument("--clip-l", type=Path, default=DEFAULT_CLIP_L)
    parser.add_argument("--b32", type=Path, default=classifier.DATA_ROOT / "model")
    parser.add_argument("--head", type=Path, default=DEFAULT_HEAD)
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("serve_cascade is localhost-only")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    torch.set_num_threads(4)
    device = args.device
    if device == "auto":
        device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.perf_counter()
    model = Cascade(args.clip_l, args.b32, args.head, device)
    # Warm-up so the first real gem does not pay kernel compilation inside the caller's timeout.
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), (120, 110, 90)).save(buf, "JPEG")
    model.score(buf.getvalue())
    log.info("models loaded on %s in %.1f s; listening on %s:%d", device, time.perf_counter() - t0,
             args.host, args.port)
    HTTPServer((args.host, args.port), make_handler(model)).serve_forever()


if __name__ == "__main__":
    main()
