"""Check the shipped observation contract even without the optional ML stack."""
import importlib.util
import json
import math
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "vision"
HAS_VISION = all(importlib.util.find_spec(m) for m in ("torch", "numpy", "PIL"))


class VisionTests(unittest.TestCase):
    def test_demo_contract(self):
        self.assertTrue((ROOT / "detections.json").is_file())
        results = json.loads((ROOT / "detections.json").read_text())
        for name, label, u, v in (("hall", "up", 172, 106), ("cabin", "3", 144, 132)):
            d = results[name]
            self.assertEqual((d["width"], d["height"], d["label"]), (320, 240, label))
            self.assertLess(math.hypot(d["u"] - u, d["v"] - v), 4)
            self.assertTrue(0.5 <= d["confidence"] <= 1)
            x1, y1, x2, y2 = d["bbox"]
            self.assertTrue(0 <= x1 < u < x2 <= 320)
            self.assertTrue(0 <= y1 < v < y2 <= 240)
            self.assertAlmostEqual(d["u"], (x1 + x2) / 2, places=2)
            self.assertAlmostEqual(d["v"], (y1 + y2) / 2, places=2)

    @unittest.skipUnless(HAS_VISION, "requires optional vision dependencies")
    def test_fresh_cpu_inference_tracks_image_translation(self):
        self.assertTrue((ROOT / "detector.py").is_file())
        from PIL import Image
        from vision.detector import detect, load_model
        model = load_model()
        for name, label, u, v in (("hall", "up", 172, 106), ("cabin", "3", 144, 132)):
            with Image.open(ROOT / f"{name}.png") as frame:
                shifted = Image.new("RGB", frame.size, (110, 110, 110))
                shifted.paste(frame, (32, -16))
                found = [d for d in detect(model, shifted) if d["label"] == label]
                self.assertTrue(found)
                self.assertLess(math.hypot(found[0]["u"] - (u+32), found[0]["v"] - (v-16)), 4)
        self.assertEqual(detect(model, Image.new("RGB", (320, 240), "gray")), [])
