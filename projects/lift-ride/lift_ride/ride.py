"""Deterministic closed-loop simulation of a cleaning robot riding from 1F to 3F."""
import json
from subprocess import TimeoutExpired
from math import cos, dist, hypot, pi, sin

from .base import Pose, clearance, route
from .perception import ROOT, joints, links, plan

DT = .05
HOME = [0., -1.95, 2.45, .75, 0., 0.]
BUTTONS = {"hall": (.91, 0., 1.12), "cabin": (1.20, 1.05, 1.04)}
FAULTS = ("missing-key", "miss", "no-lamp", "stuck-door", "bad-stow",
          "wrong-floor", "unknown-floor", "blocked-exit")


class Lift:
    """Virtual switches and a door drive. No knowledge of planner goals or joint angles."""
    def __init__(self, fault):
        self.fault = fault
        self.pressed = dict(hall=False, cabin=False)
        self.door, self.floor = 0., 1.
        self.clock, self.mode = 0., "rest"

    def contact(self, name, tip):
        x, y, z = tip
        bx, by, bz = BUTTONS[name]
        # A deeper-than-expected panel tests a missed press, independently of IK.
        normal, tangent = (y-by, x-bx) if name == "hall" else (x-bx, y-by)
        normal -= .015 if self.fault == "miss" else 0
        offset = hypot(tangent, z-bz)
        if normal > .009 or (normal > 0 and offset > .018):
            raise RuntimeError("probe hit bezel or exceeded switch travel")
        if normal >= .003 and offset <= .018 and self.fault != "no-lamp":
            self.pressed[name] = True
        return normal, offset

    def request(self, action):
        if action == "call" and self.pressed["hall"]:
            self.mode = "open"
        elif action == "travel" and self.pressed["cabin"]:
            self.mode = "close"
        else:
            raise RuntimeError("no switch acknowledgement")
        self.clock = 0.

    def step(self):
        self.clock += DT
        if self.mode == "open" and self.clock >= 1.2 and self.fault != "stuck-door":
            self.door = min(1., self.door + DT/1.2)
        elif self.mode == "close":
            self.door = max(0., self.door - DT/1.2)
            if self.door == 0.:
                self.mode, self.clock = "move", 0.
        elif self.mode == "move":
            dest = 2 if self.fault == "wrong-floor" else 3
            u = min(1., self.clock/5.5)
            self.floor = 1 + (dest-1) * (3*u*u-2*u*u*u)
            if u == 1.:
                self.mode, self.clock = "arrived", 0.
        elif self.mode == "arrived" and self.fault != "blocked-exit":
            self.door = min(1., self.door + DT/1.2)

    def at_landing(self, floor):
        if self.fault == "unknown-floor" and self.mode == "arrived":
            return False
        return self.mode in ("open", "arrived") and self.floor == floor and self.door == 1.


class Ride:
    def __init__(self, fault, live):
        if fault and fault not in FAULTS:
            raise ValueError("unknown fault")
        self.lift = Lift(fault)
        self.base = Pose(.91, -2., pi/2)
        self.q = HOME.copy()
        # Forward kinematics of the folded arm, prior to the first observation.
        self.arm = [[0., 0., .85]]
        theta = 0.
        for angle, length in zip(HOME[1:4]+[0.], [.265, .245, .055, .095]):
            theta += angle
            x, y, z = self.arm[-1]
            self.arm.append([x + length*cos(theta), y, z - length*sin(theta)])
        self.t, self.distance, self.frames, self.presses = 0., 0., [], []
        self.live = live
        self.recordings, self.detections = {}, {}
        self.phase = "DOCK"
        self.frame(0.)

    def parked(self):
        return dist(self.q, HOME) < .001 and all(hypot(x,y) < .30 for x,y,_ in self.arm)

    def frame(self, dt, stage="IDLE"):
        self.t += dt
        pose = self.base
        gap = clearance(pose, self.lift.door)
        if gap <= 0:
            raise RuntimeError("base lost clearance")
        self.frames.append(dict(
            t=round(self.t, 6), phase=self.phase, stage=stage, x=round(pose.x, 6),
            y=round(pose.y, 6), yaw=round(pose.yaw, 7), door=round(self.lift.door, 5),
            floor=round(self.lift.floor, 5), arm=[[round(v, 7) for v in p] for p in self.arm],
            q=[round(v, 7) for v in self.q], stowed=self.parked(),
            clearance=round(gap, 6), **self.lift.pressed))

    def drive(self, goals, floor=None):
        for nxt in route(self.base, goals, self.lift.door, DT):
            if not self.parked():
                raise RuntimeError("arm not stowed")
            if floor is not None and not self.lift.at_landing(floor):
                raise RuntimeError("door or floor interlock")
            self.distance += hypot(nxt.x-self.base.x, nxt.y-self.base.y)
            self.base = nxt
            self.frame(DT)

    def wait_for(self, floor, timeout):
        for _ in range(round(timeout/DT)):
            self.lift.step()
            self.frame(DT)
            if self.lift.at_landing(floor):
                return
        raise RuntimeError(f"timeout waiting for open door at floor {floor}")

    def press(self, name):
        d = self.detections[name]
        if self.lift.fault == "missing-key":
            d = dict(d, confidence=0.)
        goal, samples = plan(name, d, self.live, self.recordings)
        peak, offset = -float("inf"), None
        for row in samples:
            stage = row["stage"]
            self.q, self.arm = joints(row), links(row)
            if self.lift.fault == "bad-stow" and stage == "STOW":
                break
            x,y,z = self.arm[-1]
            c,s = cos(self.base.yaw), sin(self.base.yaw)
            world = (self.base.x+c*x-s*y, self.base.y+s*x+c*y, z)
            travel, error = self.lift.contact(name, world)
            if travel > peak:
                peak, offset = travel, error
            self.frame(float(row['dt']), stage)
        self.presses.append(dict(panel=name, target=[round(g, 7) for g in goal],
                                 max_travel_mm=round(peak*1000, 3),
                                 radial_error_mm=round(offset*1000, 3),
                                 lamp=self.lift.pressed[name]))
        if not self.parked():
            raise RuntimeError("no stow confirmation")
        if not self.lift.pressed[name]:
            raise RuntimeError(f"{name}: no lamp confirmation after retraction")

    def execute(self):
        self.drive([Pose(.91, -.53, pi/2)])
        self.phase = "CALL"
        self.press("hall")
        self.phase = "WAIT"
        self.lift.request("call")
        self.wait_for(1, 6.)
        self.phase = "BOARD"
        self.drive([Pose(.91,-.92,pi/2), Pose(0.,-.92,pi/2),
                    Pose(0.,1.05,0.), Pose(.67,1.05,0.)], floor=1)
        self.phase = "SELECT"
        self.press("cabin")
        self.phase = "RIDE"
        if not self.parked() or self.base.y < .35:
            raise RuntimeError("cabin not clear")
        self.lift.request("travel")
        self.wait_for(3, 12.)
        self.phase = "EXIT"
        self.drive([Pose(0.,1.05,-pi/2), Pose(0.,-1.50,-pi/2)], floor=3)
        self.phase = "DONE"
        self.frame(.5)


def run(fault=None, live=False, plans_out=None, detections=None):
    """Run the supervisor. A failed guard returns an inspectable STOP trace."""
    path = detections or ROOT / "vision/detections.json"
    ride = Ride(fault, live)
    try:
        if plans_out is not None and (not live or plans_out.resolve() == ROOT / 'data'):
            raise ValueError("use --live and a separate output directory for plans")
        ride.detections = json.loads(path.read_text())
        if not isinstance(ride.detections, dict):
            raise ValueError("expected a detection object")
        ride.execute()
        if plans_out is not None:
            plans_out.mkdir(parents=True, exist_ok=True)
            for name, text in ride.recordings.items():
                (plans_out / f"{name}.csv").write_text(text)
        result, reason = "DONE", ""
    except (RuntimeError, ValueError, KeyError, TypeError, ArithmeticError, OSError, TimeoutExpired) as exc:
        result, reason = "STOP", str(exc)
    return dict(result=result, reason=reason, fault=fault,
                planner="MoveIt 2 / KDL" if live else "recorded MoveIt 2 samples",
                duration_s=round(ride.t, 3), distance_m=round(ride.distance, 3),
                min_clearance_m=min(f['clearance'] for f in ride.frames),
                presses=ride.presses, frames=ride.frames)
