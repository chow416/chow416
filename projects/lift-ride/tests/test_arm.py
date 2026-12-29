import csv
from itertools import groupby
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLANNER = Path(os.getenv("LIFT_PLANNER", ROOT / "build/lift_plan"))


def invoke(*args):
    result = subprocess.run([PLANNER, ROOT / "arm/model", *map(str, args)],
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return list(csv.DictReader(result.stdout.splitlines()))


@unittest.skipUnless(PLANNER.is_file(), "build arm/ to run MoveIt tests")
class TestPlanner(unittest.TestCase):
    def test_cartesian_stroke_and_home(self):
        for z in (1.12, 1.04):
            rows = invoke(0.012, z, 0.53, -0.001, z)
            stages = [s for s, _ in groupby(row['stage'] for row in rows)]
            self.assertEqual(stages, ['OBSERVE', 'FREE', 'APPROACH', 'PRESS', 'RETREAT', 'STOW'])
            for row in rows:
                self.assertGreater(float(row['dt']), 0)
                if row['stage'] in ('APPROACH', 'PRESS', 'RETREAT'):
                    self.assertAlmostEqual(float(row['tip_y']), -0.001, delta=0.0002)
                    self.assertAlmostEqual(float(row['tip_z']), z, delta=0.0002)
            self.assertAlmostEqual(max(float(r['tip_x']) for r in rows), .536, delta=.0002)
            self.assertLess(float(rows[-1]['tip_x']), .28)

    def test_refuse_bad_targets(self):
        for x in (1.5, float('nan'), -0.3):
            with self.assertRaisesRegex(RuntimeError, 'Planning rejected: bad depth'):
                invoke(0.012, 1.12, x, 0., 1.12)
