import json
from itertools import groupby
from pathlib import Path
import unittest

from lift_ride.ride import run
from lift_ride.perception import locate, observe

ROOT = Path(__file__).resolve().parents[1]


class RideTest(unittest.TestCase):
    def test_two_presses_before_arrival(self):
        log = run()
        frames = log["frames"]
        self.assertEqual(log["result"], "DONE")
        self.assertEqual([s for s, _ in groupby(f["phase"] for f in frames)],
                         "DOCK CALL WAIT BOARD SELECT RIDE EXIT DONE".split())
        for name in ("hall", "cabin"):
            clicked = next(f for f in frames if f[name])
            self.assertEqual(clicked["stage"], "PRESS")
            self.assertGreater(clicked["arm"][-1][0], .532)
        for a, b in zip(frames, frames[1:]):
            self.assertLess(a["t"], b["t"])
            if a["x"] != b["x"] or a["y"] != b["y"]:
                self.assertTrue(b['stowed'])
            if b['phase'] in ('BOARD', 'EXIT'):
                self.assertEqual(b['door'], 1.)
                self.assertEqual(b['floor'], 1 if b['phase'] == 'BOARD' else 3)
            if a["floor"] != b["floor"]:
                self.assertEqual(b["door"], 0)
                self.assertTrue(b["cabin"])
        self.assertLess(frames[-1]['y'], -1.4)
        self.assertEqual(len(log['presses']), 2)

    def test_no_blind_entry_or_exit(self):
        for fault, forbidden in (("stuck-door", "BOARD"), ("no-lamp", "BOARD"),
                                 ("bad-stow", "BOARD"), ("miss", "BOARD"),
                                 ("wrong-floor", "EXIT"), ("blocked-exit", "EXIT"),
                                 ("unknown-floor", "EXIT"), ("missing-key", "BOARD")):
            with self.subTest(fault=fault):
                log = run(fault=fault)
                self.assertEqual(log['result'], 'STOP')
                self.assertNotIn(forbidden, {f['phase'] for f in log['frames']})
                self.assertLess(log['frames'][-1]['t'], 90)

    def test_vision_is_not_ground_truth(self):
        det = json.loads((ROOT/'vision/detections.json').read_text())['hall']
        observation = observe('hall')
        p = locate('hall', det, observation)
        self.assertLess(abs(p[1]), .002)
        self.assertLess(abs(p[2]-1.12), .002)
        moved = dict(det, u=det['u'] + 7)
        self.assertAlmostEqual(locate('hall', moved, observation)[1] - p[1], -.007, places=5)
        for override in [dict(label='down'), dict(confidence=.01), dict(v=float('nan'))]:
            with self.assertRaises(ValueError):
                locate('hall', dict(det, **override), observation)
