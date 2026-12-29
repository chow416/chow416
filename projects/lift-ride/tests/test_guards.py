"""Failure paths must leave usable diagnostics and preserve the example traces."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lift_ride.perception import ROOT, plan
from lift_ride.ride import run


class Guards(unittest.TestCase):
    def test_invalid_detection_stops(self):
        sample = json.loads((ROOT/'vision/detections.json').read_text())
        with TemporaryDirectory() as folder:
            src = Path(folder) / "input.json"
            self.assertEqual(run(detections=src)['result'], 'STOP')
            for data in (None, [], {}, {'hall': None}, {'hall': dict(sample['hall'], confidence=None)},
                         {'hall': dict(sample['hall'], confidence=True)}, {'hall': dict(sample['hall'], u='x')}):
                src.write_text(json.dumps(data))
                log = run(detections=src)
                self.assertEqual(log['result'], 'STOP')
                self.assertTrue(log['reason'])
                self.assertFalse(log['presses'])

    def test_planner_failures_stop(self):
        with patch.dict(os.environ, LIFT_PLANNER='/missing/lift_plan'):
            self.assertEqual(run(live=True)['result'], 'STOP')
        with patch('lift_ride.perception.subprocess.run', side_effect=subprocess.TimeoutExpired('lift_plan', 15)):
            self.assertEqual(run(live=True)['result'], 'STOP')

    def test_stroke_cannot_reenter_press(self):
        detection = json.loads((ROOT/'vision/detections.json').read_text())['hall']
        lines = (ROOT/'data/hall.csv').read_text().splitlines()
        i = next(i for i, row in enumerate(lines) if row.startswith('STOW,'))
        lines.insert(i, next(row for row in lines if row.startswith('PRESS,')))
        with patch.object(Path, 'read_text', return_value='\n'.join(lines)):
            with self.assertRaisesRegex(RuntimeError, "incomplete stroke"):
                plan('hall', detection)

    @unittest.skipUnless(Path(os.getenv("LIFT_PLANNER", ROOT/"build/lift_plan")).is_file(),
                         "build arm/ to run the end-to-end offset test")
    def test_image_offset_can_turn_contact_into_a_miss(self):
        with TemporaryDirectory() as folder:
            src = Path(folder)/"shifted.json"
            for pixels in (7, 21):
                detection = json.loads((ROOT/"vision/detections.json").read_text())
                hall = detection["hall"]
                hall["u"] += pixels
                for side in (0, 2):
                    hall["bbox"][side] += pixels
                src.write_text(json.dumps(detection))
                log = run(detections=src, live=True)
                if pixels == 7:
                    self.assertEqual(log["result"], "DONE")
                    self.assertAlmostEqual(log["presses"][0]["target"][1], -.006827, places=5)
                else:
                    self.assertEqual(log["result"], "STOP")
                    self.assertIn("bezel", log["reason"])
                    self.assertNotIn("BOARD", {f["phase"] for f in log["frames"]})

    def test_failed_run_cannot_export(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)/'plans'
            out.mkdir()
            for name in ("hall", "cabin"):
                (out/f'{name}.csv').write_text('original')
            def use_recording(name, *args):
                return (ROOT/'data'/f'{name}.csv').read_text()
            with patch('lift_ride.perception.call_planner', side_effect=use_recording):
                log = run(live=True, fault="wrong-floor", plans_out=out)
            self.assertEqual(log['result'], 'STOP')
            self.assertEqual(len(log['presses']), 2)
            for name in ("hall", "cabin"):
                self.assertEqual((out/f'{name}.csv').read_text(), 'original')
