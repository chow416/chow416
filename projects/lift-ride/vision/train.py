"""Train from scratch on a fixed, procedurally generated split."""
import argparse
from pathlib import Path

import torch
from torch.nn import functional as F

from .detector import GridYOLO, STRIDE, WEIGHTS, grayscale
from .panels import LABELS, SIZE, sample


def targets(objects):
    t = torch.zeros(SIZE[1] // STRIDE, SIZE[0] // STRIDE, 6)
    for name, u, v, r in objects:
        i, j = (u + STRIDE//2) // STRIDE, v // STRIDE
        scale = (2*r-44) / STRIDE
        t[j, i] = torch.tensor([1, u/STRIDE-i, v/STRIDE-j-0.5, scale, scale, LABELS.index(name)])
    return t


def loss(pred, target):
    obj = target[..., 0]
    n = obj.sum().clamp_min(1)
    p = pred[..., 0].sigmoid()
    bce = F.binary_cross_entropy_with_logits(pred[..., 0], obj, reduction="none")
    focal = (bce * (p-obj).square()).sum() / n
    coords = (pred[..., 1:5]-target[..., 1:5]).square().sum(-1)
    cls = F.cross_entropy(pred.permute(0, 3, 1, 2)[:, 5:], target[..., 5].long(), reduction="none")
    return focal + ((6*coords + cls) * obj).sum() / n


def train(device, output):
    torch.manual_seed(130)
    torch.set_num_threads(4)
    model = GridYOLO().to(device, memory_format=torch.channels_last)
    frames, truth = [], []
    for seed in range(2048):
        image, objects = sample(seed)
        frames.append(grayscale(image))
        truth.append(targets(objects))
    frames = torch.stack(frames).to(device)
    truth = torch.stack(truth).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=24, eta_min=0.0001)
    for epoch in range(24):
        total = 0.
        for ids in torch.randperm(len(frames), device=device).split(64):
            optimizer.zero_grad(set_to_none=True)
            value = loss(model(frames[ids]), truth[ids])
            value.backward()
            optimizer.step()
            total += value.detach()
        scheduler.step()
        print(f"epoch {epoch+1:2d}   mean loss {total.item()/32:.5f}", flush=True)
    torch.save(model.cpu().state_dict(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--output", type=Path, default=WEIGHTS)
    args = parser.parse_args()
    train(args.device, args.output)
