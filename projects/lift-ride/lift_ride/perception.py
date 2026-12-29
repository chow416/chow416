"""Connect a measured image point to an offline MoveIt trajectory."""
import csv
from io import StringIO
from itertools import groupby
from math import dist, isfinite
import os
from pathlib import Path
from statistics import median
import subprocess

ROOT = Path(__file__).resolve().parents[1]
# Calibrated observation poses for the two synthetic views (y, z, label).
VIEWS = {"hall": (.012, 1.106, "up"), "cabin": (-.016, 1.052, "3")}
STAGES = ["OBSERVE", "FREE", "APPROACH", "PRESS", "RETREAT", "STOW"]


def point(row, link):
    return [float(row[f"{link}_{k}"]) for k in "xyz"]


def joints(row):
    return [float(row[f"q{k}"]) for k in range(6)]


def links(row):
    return [point(row, k) for k in ("shoulder", "elbow", "wrist", "rod", "tip")]


def call_planner(name, target=()):
    executable = Path(os.environ.get("LIFT_PLANNER", ROOT / "build/lift_plan")).resolve()
    args = [executable, ROOT / "arm/model", *map(str, VIEWS[name][:2]), *map(str, target)]
    p = subprocess.run(args, capture_output=True, text=True, timeout=15,
                       env={**os.environ, 'RCUTILS_LOGGING_USE_STDOUT': '0'})
    if p.returncode:
        raise RuntimeError(p.stderr.strip().splitlines()[-1] if p.stderr else "planner failed")
    return p.stdout


def rows(text):
    parsed = list(csv.DictReader(StringIO(text)))
    if not parsed or any(float(r['dt']) <= 0 or not all(isfinite(float(v)) for k, v in r.items()
                                                        if k != 'stage') for r in parsed):
        raise ValueError("invalid trajectory")
    return parsed


def observe(name, live=False):
    data = call_planner(name) if live else (ROOT/'data'/f'{name}.csv').read_text()
    poses = [p for p in rows(data) if p['stage'] == 'OBSERVE']
    if not poses:
        raise ValueError('missing observation')
    return poses[-1]


def locate(name, d, observation, depths=(.300, .301, .300, .299, .300)):
    """Aligned synthetic depth patch in metres. Optical +Z forward, +X right, +Y down."""
    if not isinstance(d, dict) or not isinstance(d.get("bbox"), list) or len(d["bbox"]) != 4:
        raise ValueError("missing detection or box")
    values = (d["u"], d["v"], d["confidence"], *d["bbox"])
    if any(type(v) not in (int, float) or not isfinite(v) for v in values):
        raise ValueError("invalid coordinates or confidence")
    if (d["label"] != VIEWS[name][2] or not .75 <= d["confidence"] <= 1.
            or (d["width"], d["height"]) != (320, 240)):
        raise ValueError("untrusted class, score or image shape")
    u, v = d["u"], d["v"]
    x0, y0, x1, y1 = d["bbox"]
    if not (0 <= x0 <= u <= x1 < 320 and 0 <= y0 <= v <= y1 < 240):
        raise ValueError("bad image point")
    valid = [d for d in depths if isfinite(d) and .15 < d < .5]
    if len(valid) < 3 or max(valid) - min(valid) > .010:
        raise ValueError("insufficient or discontinuous depth")
    z = median(valid)
    ray = ((u-160)*z/300, (v-120)*z/300, z)
    offset = point(observation, 'camera')
    return [offset[i] + sum(float(observation[f'r{3*i+j}'])*ray[j] for j in range(3))
            for i in range(3)]


def plan(name, detection, live=False, recordings=None):
    obs = observe(name, live)
    xyz = locate(name, detection, obs)
    path = ROOT / 'data' / f'{name}.csv'
    text = call_planner(name, xyz) if live else path.read_text()
    samples = rows(text)
    if [s for s, _ in groupby(r['stage'] for r in samples)] != STAGES:
        raise RuntimeError("incomplete stroke")
    actual_obs = [s for s in samples if s['stage'] == 'OBSERVE'][-1]
    if dist(joints(actual_obs), joints(obs)) > 1e-5:
        raise RuntimeError("observation pose changed")
    last = [s for s in samples if s['stage'] == 'PRESS'][-1]
    rod, tip = point(last, 'rod'), point(last, 'tip')
    goal = [x+.006*(t-b)/dist(rod, tip) for x, t, b in zip(xyz, tip, rod)]
    if dist(goal, tip) > .0002:
        raise RuntimeError("plan does not match observation; replan with --live")
    if live and recordings is not None:
        recordings[name] = text
    return xyz, samples
