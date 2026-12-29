"""Independent route acceptance tests. Lengths in metres, angles in radians."""
import math
from math import pi
import unittest


from lift_ride.base import Pose, clearance, route


class BaseTests(unittest.TestCase):
    def test_complete_trip_stops_and_respects_drive_limits(self):
        start = Pose(0.91, -2, pi/2)
        legs = [
            (0, [Pose(0.91, -0.53, pi/2)]),
            (1, [Pose(0.91, -0.92, pi/2), Pose(0, -0.92, pi/2),
                 Pose(0, 1.05, 0), Pose(0.67, 1.05, 0)]),
            (1, [Pose(0, 1.05, -pi/2), Pose(0, -1.5, -pi/2)]),
        ]
        for door, goals in legs:
            v = w = 0
            next_goal = 0
            for frame in route(start, goals, door):
                self.assertGreater(clearance(frame, door), 0)
                dx, dy = frame.x-start.x, frame.y-start.y
                self.assertAlmostEqual(dx*math.sin(start.yaw)-dy*math.cos(start.yaw), 0)
                new_v = (dx*math.cos(start.yaw)+dy*math.sin(start.yaw))/0.05
                new_w = math.remainder(frame.yaw-start.yaw, 2*pi)/0.05
                self.assertLessEqual(abs(new_v), 0.450001)
                self.assertLessEqual(abs(new_w), 1.300001)
                self.assertLessEqual(abs(new_v-v), 0.8*0.05+1e-8)
                self.assertLessEqual(abs(new_w-w), 2.4*0.05+1e-8)
                self.assertAlmostEqual(new_v*new_w, 0)
                if frame == start and next_goal < len(goals):
                    target = goals[next_goal]
                    if math.hypot(frame.x-target.x, frame.y-target.y) < 0.0005:
                        if abs(math.remainder(frame.yaw-target.yaw, 2*pi)) < 0.0005:
                            next_goal += 1
                start, v, w = frame, new_v, new_w
            self.assertEqual(next_goal, len(goals))
            self.assertEqual((v, w), (0, 0))

    def test_opening_and_corner_clearance(self):
        self.assertAlmostEqual(clearance(Pose(0, 0, 0), 1), 0.35)
        self.assertAlmostEqual(clearance(Pose(0, 0, 0), 0), -0.30)
        self.assertAlmostEqual(clearance(Pose(0.45, -0.20, 0), 1), math.sqrt(0.08)-0.30)
        self.assertAlmostEqual(clearance(Pose(0.8, 1, 0), 0), 0.1)
        self.assertAlmostEqual(clearance(Pose(0, 1.9, 0), 1), -0.1)
        self.assertGreater(clearance(Pose(8, -4, 0), 0), 0)

    def test_closed_narrow_and_corner_crossings_fail(self):
        for x, door in ((0, 0), (0, 0.45), (0.36, 1), (0.350001, 1)):
            with self.subTest(x=x, door=door), self.assertRaises(RuntimeError):
                list(route(Pose(x, -0.815, pi/2), [Pose(x, 1, pi/2)], door))

    def test_angle_wrap_and_reverse_do_not_spin(self):
        poses = list(route(Pose(0, -1, pi-0.01), [Pose(0.4, -1, -pi+0.01)], 0, dt=0.02))
        self.assertTrue(all(abs(p.yaw) > 3.12 for p in poses))
        self.assertAlmostEqual(poses[-1].x, 0.4, places=5)
        self.assertAlmostEqual(poses[-1].yaw, -pi+0.01, places=5)

    def test_subnanometre_lateral_error_does_not_cause_overshoot(self):
        target = Pose(6, -1-4e-10, 0)
        poses = list(route(Pose(0, -1, 0), [target], 0))
        self.assertLess(math.hypot(poses[-1].x-target.x, poses[-1].y-target.y), 1e-8)

    def test_invalid_inputs_and_timeout_fail(self):
        for start, goal, door, dt in (
            (Pose(0, 0, 0), Pose(0, -1, 0), 0, 0.05),
            (Pose(0, -1, 0), Pose(0, -1, math.nan), 1, 0.05),
            (Pose(0, -1, 0), Pose(0, -1, 0), 1.1, 0.05),
            (Pose(0, -1, 0), Pose(0, -1, 0), 1, 0),
            (Pose(0, -1, -pi/2), Pose(0, -100, -pi/2), 1, 0.05),
        ):
            with self.subTest(goal=goal, door=door, dt=dt), self.assertRaises(RuntimeError):
                list(route(start, [goal], door, dt))
