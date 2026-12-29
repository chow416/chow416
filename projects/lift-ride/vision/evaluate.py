"""Measure fixed-threshold detection quality on held-out procedural samples."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np
import torch

from .detector import ROOT, WEIGHTS, detect, iou, load_model
from .panels import LABELS, sample


def evaluate(weights):
    torch.set_num_threads(2)
    model = load_model(weights)
    counts = {name: {"tp": 0, "fp": 0, "fn": 0} for name in LABELS}
    errors = []
    seeds = range(10000, 10512)
    for seed in seeds:
        image, pending = sample(seed)
        # Predictions are already sorted by confidence. Match each GT at most once.
        for d in detect(model, image):
            overlaps = [(iou(d["bbox"], [x-r, y-r, x+r, y+r]), k)
                        for k, (label, x, y, r) in enumerate(pending) if label == d["label"]]
            overlap, match = max(overlaps, default=(0, None))
            if overlap < 0.5:
                counts[d["label"]]["fp"] += 1
                continue
            _, u, v, _ = pending.pop(match)
            counts[d["label"]]["tp"] += 1
            errors.append(math.hypot(d["u"]-u, d["v"]-v))
        for label, *_ in pending:
            counts[label]["fn"] += 1
    tp, fp, fn = (sum(c[k] for c in counts.values()) for k in ("tp", "fp", "fn"))
    return {
        "weights_sha256": sha256(weights.read_bytes()).hexdigest(),
        "parameters": sum(p.numel() for p in model.parameters()),
        "split": "synthetic validation", "seed_first": seeds.start, "seed_last": seeds.stop-1,
        "images": len(seeds), "ground_truth_boxes": tp+fn, "score_min": 0.5, "iou_min": 0.5,
        "tp": tp, "fp": fp, "fn": fn, "per_class": counts,
        "precision": round(tp/max(tp+fp, 1), 6), "recall": round(tp/max(tp+fn, 1), 6),
        "matched_center_mean_px": round(float(np.mean(errors)), 4) if errors else None,
        "matched_center_p95_px": round(float(np.percentile(errors, 95)), 4) if errors else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=WEIGHTS)
    parser.add_argument("--output", type=Path, default=ROOT / "metrics.json")
    args = parser.parse_args()
    payload = json.dumps(evaluate(args.weights), indent=2) + "\n"
    args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
