"""Stop-to-stop differential drive in a hallway and an elevator, SI units."""
from dataclasses import dataclass
from math import atan2, ceil, cos, hypot, isfinite, pi, remainder, sin, sqrt
from typing import Iterator

RADIUS = 0.30
V_MAX, A_MAX = 0.45, 0.80
W_MAX, ALPHA_MAX = 1.30, 2.40
TIMEOUT = 60.0  # seconds per waypoint
EPS = 1e-10


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    yaw: float


def clearance(pose: Pose, door: float) -> float:
    """Signed free distance for a circular base. Contact counts as collision."""
    if not 0 <= door <= 1 or not all(map(isfinite, (pose.x, pose.y, pose.yaw))):
        raise RuntimeError("invalid door fraction or non-finite base pose")
    x, y = abs(pose.x), pose.y
    # The two wall/door segments are rays ending at ±0.65*door on y=0.
    front = hypot(max(0.0, 0.65*door-x), y)
    if y < 0:
        return front - RADIUS
    return min(front, 1.2-x, 2.1-y) - RADIUS


def _check_motion(a: Pose, b: Pose, door: float) -> None:
    """Check a swept disk, including grazing a door tip between samples."""
    if clearance(b, door) <= EPS:
        raise RuntimeError(f"base collision at {b}")
    dx, dy = b.x-a.x, b.y-a.y
    length2 = dx*dx + dy*dy
    if not length2:
        return
    # Side and back distances are affine in the cabin. Their minimum is
    # attained at an endpoint or where the segment crosses the front wall.
    gap = 0.65*door
    if dy and a.y*b.y <= 0 and abs(a.x-a.y*dx/dy) >= gap:
        raise RuntimeError("base crossed a closed door or wall")
    for tip in (-gap, gap):
        t = max(0.0, min(1.0, ((tip-a.x)*dx-a.y*dy)/length2))
        if hypot(a.x+t*dx-tip, a.y+t*dy) <= RADIUS + EPS:
            raise RuntimeError("base clipped a door corner")


def _speed(remaining: float, previous: float, limit: float, accel: float, dt: float) -> float:
    # With n intervals to stop, the discrete braking distance at speed v is
    # dt * (n*v - accel*dt*n*(n-1)/2). Invert it to avoid overshoot or a snap.
    n = max(1, ceil((sqrt(1+8*remaining/(accel*dt*dt))-1)/2))
    brake_limit = remaining/(dt*n) + accel*dt*(n-1)/2
    return min(limit, previous+accel*dt, brake_limit)


def route(start: Pose, goals: list[Pose], door: float, dt: float = 0.05) -> Iterator[Pose]:
    """Yield integrated poses after each control tick, with a stop between phases.

    Door opening is fixed for a route. Call again after the door changes.
    Each waypoint uses a shortest turn, a signed translation and a final turn.
    """
    if not 0.02 <= dt <= 0.05:
        raise RuntimeError("base controller requires 20 to 50 Hz")
    if clearance(start, door) <= EPS:
        raise RuntimeError(f"invalid base start {start}")
    pose = start
    for goal in goals:
        if clearance(goal, door) <= EPS:
            raise RuntimeError(f"base goal in collision {goal}")
        dx, dy = goal.x-pose.x, goal.y-pose.y
        heading = atan2(dy, dx) if hypot(dx, dy) > EPS else pose.yaw
        reverse = abs(remainder(heading-pose.yaw, 2*pi)) > pi/2 + EPS
        if reverse:
            heading = remainder(heading+pi, 2*pi)
        ticks = 0
        for turning, angle in ((True, heading), (False, None), (True, goal.yaw)):
            speed = 0.0
            while True:
                if turning:
                    error = remainder(angle-pose.yaw, 2*pi)
                    limit, accel = W_MAX, ALPHA_MAX
                else:
                    # A tiny lateral residual cannot be reduced by driving straight.
                    dx, dy = goal.x-pose.x, goal.y-pose.y
                    error = dx*cos(pose.yaw) + dy*sin(pose.yaw)
                    limit, accel = V_MAX, A_MAX
                if abs(error) <= EPS:
                    if speed:
                        ticks += 1
                        yield pose  # one full tick at v = w = 0
                    break
                ticks += 1
                if ticks*dt > TIMEOUT:
                    raise RuntimeError(f"base timeout approaching {goal}")
                speed = _speed(abs(error), speed, limit, accel, dt)
                step = speed*dt if error > 0 else -speed*dt
                if turning:
                    nxt = Pose(pose.x, pose.y, remainder(pose.yaw+step, 2*pi))
                else:
                    nxt = Pose(pose.x+step*cos(pose.yaw), pose.y+step*sin(pose.yaw), pose.yaw)
                _check_motion(pose, nxt, door)
                pose = nxt
                yield pose
