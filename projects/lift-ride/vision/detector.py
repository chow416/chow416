"""Small, single-stage YOLO-style detector trained only on synthetic panels."""
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .panels import LABELS, SIZE

ROOT = Path(__file__).resolve().parent
STRIDE = 16
WEIGHTS = ROOT / "buttons.pt"


def conv(a, b, stride=1):
    return nn.Sequential(nn.Conv2d(a, b, 3, stride, 1, bias=False),
                         nn.BatchNorm2d(b), nn.SiLU())


class GridYOLO(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.PixelUnshuffle(4), conv(16, 32), conv(32, 48, 2),
            conv(48, 64), conv(64, 80, 2), conv(80, 96), conv(96, 80),
            nn.Conv2d(80, 5 + len(LABELS), 1),
        )

    def forward(self, images):
        # Pad half a cell at left, so the optical axis lies at a grid center.
        x = nn.functional.pad(images.float() / 127.5 - 1, (8, 0, 0, 0), mode="replicate")
        return self.net(x[:, :, :, :SIZE[0]]).permute(0, 2, 3, 1)


def grayscale(image):
    if image.size != SIZE:
        raise ValueError(f"expected {SIZE}, got {image.size}")
    return torch.from_numpy(np.array(image.convert("L"))).unsqueeze(0)


def load_model(path=WEIGHTS):
    model = GridYOLO()
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return model.eval()


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return w*h / max(1e-6, area_a + area_b - w*h)


def decode(raw, threshold=0.5):
    cls_score, cls = raw[:, :, 5:].softmax(-1).max(-1)
    scores = raw[:, :, 0].sigmoid() * cls_score
    candidates = []
    for j, i in (scores >= threshold).nonzero().tolist():
        dx, dy, dw, dh = raw[j, i, 1:5].tolist()
        u, v = (i+dx)*STRIDE, (j+0.5+dy)*STRIDE
        w, h = 44 + dw*STRIDE, 44 + dh*STRIDE
        box = [u-w/2, v-h/2, u+w/2, v+h/2]
        if w <= 0 or h <= 0 or not (0 <= box[0] < box[2] <= SIZE[0]
                                   and 0 <= box[1] < box[3] <= SIZE[1]):
            continue
        candidates.append(dict(width=SIZE[0], height=SIZE[1], label=LABELS[int(cls[j, i])],
                               u=round(u, 3), v=round(v, 3), confidence=round(float(scores[j, i]), 6),
                               bbox=[round(t, 3) for t in box]))
    kept = []
    for d in sorted(candidates, key=lambda c: -c["confidence"]):
        if all(iou(d["bbox"], prev["bbox"]) < 0.5 for prev in kept):
            kept.append(d)
    return kept


@torch.inference_mode()
def detect(model, image):
    device = next(model.parameters()).device
    return decode(model(grayscale(image)[None].to(device))[0].cpu())
