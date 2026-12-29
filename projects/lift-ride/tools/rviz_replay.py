#!/usr/bin/env python3
"""Play a lift-ride trace as RViz markers. No robot or TF connection is needed."""

import argparse
from bisect import bisect_right
import json
import math
from pathlib import Path
import time

import rclpy
from geometry_msgs.msg import Point
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.qos import DurabilityPolicy, QoSProfile
from visualization_msgs.msg import Marker, MarkerArray

TOPIC = "/lift_demo/markers"
FRAME = "lift_map"
DEFAULT_TRACE = Path(__file__).resolve().parents[1] / "assets" / "ride.json"
ICE = (0.82, 0.92, 0.99)
TEAL = (0.02, 0.83, 0.76)
NAVY = (0.08, 0.16, 0.23)
GOLD = (1.0, 0.63, 0.12)
STEEL = (0.29, 0.42, 0.54)


def load_trace(path):
    frames = json.loads(path.read_text(encoding="utf-8"))["frames"]
    if not isinstance(frames, list) or not frames:
        raise ValueError("expected a nonempty frames array")
    last = -math.inf
    for idx, f in enumerate(frames):
        xyz = f["arm"]
        if len(xyz) != 5 or any(len(p) != 3 for p in xyz):
            raise ValueError(f"frame {idx}: expected five local XYZ points")
        numbers = [f[k] for k in ("t", "x", "y", "yaw", "door", "floor")]
        numbers.extend(v for p in xyz for v in p)
        if not all(math.isfinite(v) for v in numbers) or f["t"] <= last:
            raise ValueError(f"frame {idx}: nonfinite data or non-increasing time")
        if not (0 <= f["door"] <= 1 and 1 <= f["floor"] <= 3):
            raise ValueError(f"frame {idx}: door or floor out of range")
        if not all(isinstance(f[k], str) for k in ("phase", "stage")) or not all(
            isinstance(f[k], bool) for k in ("hall", "cabin")
        ):
            raise ValueError(f"frame {idx}: invalid phase, stage or button state")
        last = f["t"]
    return frames


def world(f, p):
    """Transform one base-local point into the fixed display frame."""
    c, s = math.cos(f["yaw"]), math.sin(f["yaw"])
    x, y, z = p
    return (f["x"] + c * x - s * y, f["y"] + s * x + c * y, z)


def route(frames):
    """Thin only the displayed ground track, preserving stationary arm samples."""
    points = []
    for f in frames:
        p = (f["x"], f["y"], 0.014)
        if not points or math.dist(p, points[-1]) > 0.025:
            points.append(p)
    points.append(p)
    return points


def scene(f, track, stamp):
    array = MarkerArray()

    def add(ns, shape, xyz, size, color, yaw=0.0, alpha=1.0):
        m = Marker()
        m.header.frame_id, m.header.stamp = FRAME, stamp
        m.ns, m.id, m.type = ns, len(array.markers), shape
        m.pose.position = Point(x=float(xyz[0]), y=float(xyz[1]), z=float(xyz[2]))
        m.pose.orientation.z, m.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        m.scale.x, m.scale.y, m.scale.z = size
        m.color.r, m.color.g, m.color.b = color
        m.color.a = alpha
        array.markers.append(m)
        return m

    def line(ns, pts, width, color):
        m = add(ns, Marker.LINE_STRIP, (0, 0, 0), (width, 1.0, 1.0), color)
        m.points = [Point(x=float(x), y=float(y), z=float(z)) for x, y, z in pts]

    def label(ns, xyz, text, height, color):
        add(ns, Marker.TEXT_VIEW_FACING, xyz, (1.0, 1.0, height), color).text = text

    # Single cutaway floor, with the changing floor number shown above the car.
    add("lobby", Marker.CUBE, (0, -1.5, -0.035), (4.8, 3.0, 0.07), NAVY)
    add("car", Marker.CUBE, (0, 1.05, -0.035), (2.4, 2.1, 0.07), (0.14, 0.25, 0.33))
    add("car", Marker.CUBE, (0, 2.13, 0.7), (2.52, 0.06, 1.4), STEEL, alpha=0.50)
    for side in (-1, 1):
        add("car", Marker.CUBE, (side * 1.23, 1.05, 0.7), (0.06, 2.1, 1.4), STEEL, alpha=0.32)
        add("jamb", Marker.CUBE, (side * 0.925, 0, 0.7), (0.55, 0.06, 1.4), STEEL, alpha=0.45)
        # Each leaf slides into a pocket behind the fixed front panel.
        displacement = 0.325 + 0.65 * f["door"]
        add("door", Marker.CUBE, (side * displacement, 0.054, 0.70),
            (0.65, 0.034, 1.4), ICE, alpha=0.55)
        add("edge", Marker.CUBE, (side * (displacement - 0.316), 0.054, 0.70),
            (0.018, 0.04, 1.4), TEAL)
    line("route", track, 0.025, TEAL)
    for name, pos, title in (("hall", (0.91, 0, 1.12), "UP"), ("cabin", (1.2, 1.05, 1.04), "3F")):
        color = TEAL if f[name] else GOLD
        add(name, Marker.SPHERE, pos, (0.095, 0.095, 0.095), color)
        label(name, (pos[0], pos[1], pos[2] + 0.18), title, 0.10, color)

    # Stacked circular body, bumper, wheels, heading stripe and shoulder pedestal.
    def body(shape, offset, size, color):
        add("base", shape, world(f, offset), size, color, f["yaw"])

    body(Marker.CYLINDER, (0, 0, 0.10), (0.60, 0.60, 0.10), NAVY)
    body(Marker.CYLINDER, (0, 0, 0.40), (0.56, 0.56, 0.50), ICE)
    body(Marker.CYLINDER, (0, 0, 0.675), (0.58, 0.58, 0.05), TEAL)
    for side in (-1, 1):
        body(Marker.CUBE, (0, side * 0.24, 0.07), (0.19, 0.06, 0.14), NAVY)
    body(Marker.CUBE, (0.18, 0, 0.705), (0.17, 0.045, 0.012), NAVY)
    body(Marker.CYLINDER, (0, 0, 0.775), (0.15, 0.15, 0.15), STEEL)
    arm = [world(f, p) for p in f["arm"]]
    line("arm", arm[:3], 0.058, GOLD)
    line("tool", arm[2:], 0.029, ICE)
    for i, p in enumerate(arm):
        radius = (0.056, 0.05, 0.04, 0.029, 0.018)[i]
        add("joint", Marker.SPHERE, p, (2 * radius,) * 3, GOLD if i == 4 else STEEL)

    label("floor", (0, 2.13, 1.86), f'F {f["floor"]:.2f}   /   {f["phase"]}', 0.18, ICE)
    label("stage", (0, 2.13, 1.59), f'{f["stage"]}    {f["t"]:.1f} s', 0.135, GOLD)
    return array


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, default=DEFAULT_TRACE)
    parser.add_argument("--speed", type=float, default=1.0, help="positive playback multiplier")
    parser.add_argument("--once", action="store_true", help="stop after the last frame")
    args = parser.parse_args()
    if not math.isfinite(args.speed) or args.speed <= 0:
        parser.error("--speed must be positive and finite")
    try:
        frames = load_trace(args.trace)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"invalid trace {args.trace}: {exc}")
    times = [f["t"] for f in frames]
    track = route(frames)
    rclpy.init(args=["--ros-args", "--disable-external-lib-logs"])
    node = rclpy.create_node("lift_replay", enable_rosout=False, start_parameter_services=False)
    # Jazzy creates this publisher even with parameter services disabled.
    # The player does not set parameters after initialization.
    for publisher in list(node.publishers):
        if publisher.topic_name == "/parameter_events":
            node.destroy_publisher(publisher)
    pub = node.create_publisher(MarkerArray, TOPIC, QoSProfile(
        depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    try:
        # Allow brief discovery time for one-shot clients, including short traces.
        deadline = time.monotonic() + 1.0
        while args.once and not pub.get_subscription_count() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
        start = time.monotonic()
        index = 0
        while rclpy.ok():
            pub.publish(scene(frames[index], track, node.get_clock().now().to_msg()))
            if index == len(frames) - 1:
                if args.once:
                    pub.wait_for_all_acked(Duration(seconds=0.5))
                    break
                rclpy.spin_once(node, timeout_sec=0.8)
                start = time.monotonic()
                index = 0
                continue
            due = start + (times[index + 1] - times[0]) / args.speed
            while rclpy.ok() and (remaining := due - time.monotonic()) > 0:
                rclpy.spin_once(node, timeout_sec=min(remaining, 0.1))
            elapsed = times[0] + (time.monotonic() - start) * args.speed
            index = max(index + 1, bisect_right(times, elapsed) - 1)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
