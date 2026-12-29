"""Render two fixtures and export detections obtained from the actual PNGs."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw
import torch

from .detector import ROOT, WEIGHTS, detect, load_model
from .panels import DEMO, render


def run(output=ROOT, weights=WEIGHTS):
    torch.set_num_threads(2)
    model = load_model(weights)
    results = {}
    output.mkdir(parents=True, exist_ok=True)
    for name, requested in (("hall", "up"), ("cabin", "3")):
        path = output / f"{name}.png"
        panel_center_x = DEMO[name][0][1]
        render(DEMO[name], panel_center_x, 3, 33).save(path)
        with Image.open(path) as image:
            found = detect(model, image)
            annotated = image.copy()
        targets = [d for d in found if d["label"] == requested]
        if len(targets) != 1:
            raise ValueError(f"{name}: expected a unique {requested} detection, got {found}")
        results[name] = targets[0]
        draw = ImageDraw.Draw(annotated)
        for d in found:
            color = "#39ffad" if d["label"] == requested else "#f4fbff"
            draw.rectangle(d["bbox"], outline=color, width=2)
            if d["label"] == requested:
                x, y = d["bbox"][:2]
                draw.rectangle((x, y-16, x+65, y), fill="#102336")
                draw.text((x+3, y-15), f"{requested} {d['confidence']:.1%}", fill=color)
        annotated.save(output / f"{name}_detected.png")
    payload = json.dumps(results, indent=2) + "\n"
    (output / "detections.json").write_text(payload, encoding="utf-8")
    print(payload, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--weights", type=Path, default=WEIGHTS)
    args = parser.parse_args()
    run(args.output, args.weights)
