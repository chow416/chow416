#!/usr/bin/env python3
"""Render a recorded journey as a cutaway and a synchronized arm elevation."""

import argparse
import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT, AA = 1200, 720, 2
BG, INK, PALE, MUTED = "#081321", "#f1f7ff", "#bed2e4", "#90abc0"
TEAL, AMBER, EDGE = "#3ee6ce", "#ffb553", "#2d495e"
DIM, VOID = "#162c41", "#030d19"
PHASES = ("DOCK", "CALL", "WAIT", "BOARD", "SELECT", "RIDE", "EXIT", "DONE")


@lru_cache(None)
def font(size, bold, mono):
    name = "DejaVuSans" + ("Mono" if mono else "") + ("-Bold" if bold else "")
    return ImageFont.truetype(name + ".ttf", round(size * AA))


def project(x, y, z=0):
    """Fixed axonometric camera. World axes and arm coordinates are in metres."""
    return 371 + 125 * x - 80 * y, 431 - 29 * x - 54 * y - 134 * z


def scale(pt):
    return tuple(round(t * AA) for t in pt)


class Canvas:
    def __init__(self):
        self.image = Image.new("RGB", (WIDTH * AA, HEIGHT * AA), BG)
        self.pen = ImageDraw.Draw(self.image)

    def line(self, pts, color, width=1):
        self.pen.line([scale(p) for p in pts], color, round(width * AA), joint="curve")

    def poly(self, pts, color, border=None, width=1):
        self.pen.polygon([scale(p) for p in pts], color)
        if border:
            self.line([*pts, pts[0]], border, width)

    def rect(self, x, y, w, h, color, r=0, border=None, width=1):
        self.pen.rounded_rectangle([scale((x, y)), scale((x + w, y + h))],
                                   round(AA * r), color, border, round(AA * width))

    def dot(self, xy, radius, color, ry=None):
        x, y = xy
        ry = radius if ry is None else ry
        self.pen.ellipse([scale((x - radius, y - ry)), scale((x + radius, y + ry))], color)

    def text(self, x, y, text, size=16, color=INK, anchor="lm", bold=True, mono=True):
        self.pen.text(scale((x, y)), text, fill=color, font=font(size, bold, mono), anchor=anchor)

    def path(self, pts, color, width=1):
        self.line([project(*p) for p in pts], color, width)

    def face(self, pts, color, border=None, width=1):
        self.poly([project(*p) for p in pts], color, border, width)


def header(c, f, total):
    def clock(t):
        tenths = round(t * 10)
        return f"{tenths // 600:02}:{tenths // 10 % 60:02}.{tenths % 10}"

    for x, y, d in ((53, 32, 1), (72, 62, -1)):
        c.line([(x, y), (x, y + d * 29)], TEAL, 4)
        c.line([(x - 8, y + d * 9), (x, y), (x + 8, y + d * 9)], TEAL, 4)
    c.text(101, 47, "LIFT", 37, mono=False)
    c.text(202, 47, "/", 36, TEAL, mono=False)
    c.text(230, 47, "RIDE", 37, mono=False)
    c.line([(365, 31), (365, 64)], EDGE)
    c.text(393, 48, "MOBILE MANIPULATION", 16, MUTED)
    c.text(1010, 47, clock(f["t"]), 28, anchor="rm")
    c.text(1157, 48, "/ " + clock(total), 21, MUTED, "rm")


def steel(c, a, b, z0, z1, base, steps=36):
    """Satin metal finish on a vertical face of the cutaway."""
    rgb = ImageColor.getrgb(base)
    def point(t, z):
        return a[0] * (1-t) + b[0] * t, a[1] * (1-t) + b[1] * t, z

    for i in range(steps):
        t, u = i / steps, (i + 1) / steps
        value = .88 + .23 * math.sin(t * 3.5) + .10 * math.exp(-100 * (t-.26)**2)
        color = tuple(round(v * value) for v in rgb)
        c.face([point(t, z0), point(u, z0), point(u, z1), point(t, z1)], color)


def platform(c):
    # The cabin and both landings share a local coordinate frame at the sill.
    a, b, d, e = (-1.2, 2.1), (1.2, 2.1), (1.2, 0), (-1.2, 0)
    hull = [a, b, d, (1.3, 0), (1.3, -2.40), (-1.77, -2.40), (-1.77, 0), e]
    for p, q in zip(hull[4:], hull[5:] + [hull[0]]):
        c.face([p, q, (*q, -.085), (*p, -.085)], "#172f45", "#345166")
    c.face(hull, "#102337", "#4c6b80", 1.3)
    for i in range(-4, 4):
        x = i * .4
        c.path([(x, 0), (x, -2.40)], "#1f394e")
    for i in range(1, 6):
        y = -i * .4
        c.path([(-1.77, y), (1.3, y)], "#1f394e")
    c.face([a, b, d, e], "#1c374d", "#507087")
    for i in (-.6, 0, .6):
        c.path([(i, 0), (i, 2.1)], "#2c4b61")
    for i in (.525, 1.05, 1.575):
        c.path([(-1.2, i), (1.2, i)], "#2c4b61")
    for i in range(-3, 4):
        for j in range(1, 6):
            c.dot(project(i * .4, -j * .4), 1.2, "#3a5b71")
    # Rear and right walls are cut down to keep the cabin floor in view.
    for p, q, fill in ((a, b, "#1c354c"), (b, d, "#132a40")):
        c.face([p, q, (*q, 1.45), (*p, 1.45)], fill, "#53758d")
        steel(c, p, q, .06, 1.4, fill)
        for z, color, width in ((.06, "#0d1c2d", 7), (.11, "#516e83", 1.5),
                                (1.40, "#102437", 5), (1.45, "#90afc4", 2)):
            c.path([(*p, z), (*q, z)], color, width)
    for x in (-.6, 0, .6):
        c.path([(x, 2.1, .13), (x, 2.1, 1.4)], "#102438", 2)
        c.path([(x + .012, 2.1, .13), (x + .012, 2.1, 1.4)], "#335065")
    for y in (.52, 1.58):
        c.path([(1.2, y, .13), (1.2, y, 1.4)], "#325065")
    for x in (-.95, .95):
        c.path([(x, 2.1, .84), (x, 2, .84)], "#6b8a9f", 4)
    for x in (-.9, -.3, .3, .9):
        c.path([(x-.22, 2.1, 1.37), (x+.22, 2.1, 1.37)], "#437386", 4)
        c.path([(x-.22, 2.1, 1.37), (x+.22, 2.1, 1.37)], "#88bac8", 1.5)
    for z, color, width in ((.81, "#0e2031", 6), (.84, "#819fb3", 5), (.85, "#c3d6e1", 1.5)):
        c.path([(-1.04, 2, z), (1.04, 2, z)], color, width)
    # Bright sill helps keep the doorway legible when the doors turn transparent.
    for y, color, width in ((0, "#071422", 9), (-.02, "#87a1b6", 3), (.025, "#4b687f", 2)):
        c.path([(-.65, y), (.65, y)], color, width)


def button(c, center, active, n=None, down=False):
    x, y = center
    color = TEAL if active else AMBER
    c.dot(center, 10, VOID)
    c.dot(center, 8, color)
    c.dot(center, 6.4, "#173044")
    if n:
        c.text(x, y, n, 9, color, "mm")
    else:
        direction = -1 if down else 1
        c.line([(x - 3.5, y + 1.5 * direction), (x, y - 2 * direction),
                (x + 3.5, y + 1.5 * direction)], color, 1.5)


def cabin_panel(c, f):
    c.face([(1.2, y, z) for y, z in ((.88, .56), (1.22, .56), (1.22, 1.32), (.88, 1.32))],
           "#081625", "#62859d", 1.5)
    for i in range(3):
        p = project(1.2, 1.05, .68 + i * .18)
        if i == 2:
            button(c, p, f["cabin"], "3")
        else:
            c.dot(p, 7, "#3e5d73")
            c.dot(p, 5.5, "#142a3b")
            c.text(*p, str(i + 1), 8, PALE, "mm")
    x, y = project(1.2, 1.05, 1.21)
    c.text(x, y, str(round(f["floor"])), 14, TEAL, "mm")


def doors(c, f):
    """Show the outer panels as a cutaway once the base crosses the threshold."""
    old = c.image.copy() if f["y"] > -.2 else None
    for side in (-1, 1):
        x = side * .65
        if f["door"] < .997:
            u = x * f["door"]
            c.face([(u, 0), (x, 0), (x, 0, 1.65), (u, 0, 1.65)],
                   "#405f76" if side > 0 else "#39576e", "#0c2032", 2)
            steel(c, (u, 0), (x, 0), .01, 1.64, "#44637a" if side > 0 else "#395970")
            c.path([(u, 0), (u, 0, 1.65)], "#a0bed0", 1.5)
            for k in (.14, .82):
                v = x * k + u * (1 - k)
                c.path([(v, 0, .03), (v, 0, 1.61)], "#4a6981", 1)
        v = side * 1.2
        c.face([(x, 0), (v, 0), (v, 0, 1.76), (x, 0, 1.76)], "#243e54", "#65859c", 1.5)
        steel(c, (x, 0), (v, 0), .012, 1.75, "#233e53")
        c.face([(v, 0), (v, .085), (v, .085, 1.76), (v, 0, 1.76)], "#132a3e", "#628095")
        c.path([(x, 0), (x, 0, 1.65)], "#0b1928", 8)
        c.path([(x, 0), (x, 0, 1.65)], "#a9c3d1", 2)
        if f["door"] > .01:
            c.path([(x, 0, .05), (x, 0, 1.61)], TEAL, 2)
    c.face([(-1.2, 0, 1.76), (1.2, 0, 1.76), (1.2, .085, 1.76), (-1.2, .085, 1.76)],
           "#4c6e85", "#9db5c4")
    c.face([(-.65, 0, 1.65), (.65, 0, 1.65), (.65, 0, 1.76), (-.65, 0, 1.76)],
           "#1b354a", "#69899f")
    c.path([(-.35, 0, 1.705), (.35, 0, 1.705)], TEAL if f["door"] > .95 else PALE, 3)
    c.face([(x, 0, z) for x, z in ((.79, .91), (1.03, .91), (1.03, 1.36), (.79, 1.36))],
           "#0b1929", "#68879d", 1.5)
    button(c, project(.91, 0, 1.12), f["hall"] and f["floor"] == 1, down=f["floor"] == 3)
    # Floor numeral printed on the left jamb.
    x, y = project(-.925, 0, 1.16)
    c.text(x, y, f"{round(f['floor']):02}", 32, "#b3cbdc", "mm", mono=False)
    alpha = min(1., max(.12, .62 - f["y"] * 1.9))
    if alpha < 1 and old is not None:
        c.image.paste(Image.blend(old, c.image, alpha))


def linkage(c, joints, zoom):
    """Use the same logged link endpoints for both cameras."""
    a, b, w, rod, tip = joints

    def bar(p, q, width, color):
        c.line([p, q], color, width * zoom)
        for end in (p, q):
            c.dot(end, width * zoom / 2, color)

    for p, q, width in ((a, b, 23), (b, w, 20)):
        bar(p, q, width + 7, VOID)
        bar(p, q, width + 2, "#7998af")
        bar(p, q, width - 4, "#e2eef9")
        bar(p, q, 4, INK)
    # The plotted TCP is the leading edge of the pad, not its centre.
    length = max(.001, math.dist(rod, tip))
    v = min(.4, 6 * zoom / length)
    pad = tuple(t + (r - t) * v for t, r in zip(tip, rod))
    bar(rod, pad, 10, VOID)
    bar(rod, pad, 6, PALE)
    bar(w, rod, 22, VOID)
    bar(w, rod, 17, "#52738b")
    bar(w, rod, 8, "#a4bac9")
    bar(rod, rod, 18, AMBER)
    c.dot(pad, 6 * zoom, "#ff9b30")
    for p, rad in ((a, 20), (b, 17), (w, 14)):
        for factor, color in ((1.08, VOID), (.94, INK), (.80, "#203b51"),
                              (.54, AMBER), (.27, "#3b4e60")):
            c.dot(p, rad * factor * zoom, color)


def robot(c, f):
    x, y, yaw = f["x"], f["y"], f["yaw"]
    co, si = math.cos(yaw), math.sin(yaw)

    def local(u, v, z):
        return project(x + u * co - v * si, y + u * si + v * co, z)

    def drum(bottom, top, r, side, lid):
        # Short stacked cylinders form the bumper, body, sensor band and arm plate.
        u, v = project(x, y, bottom)
        t = project(x, y, top)[1]
        rx, ry = 148 * r, 61 * r
        c.dot((u, v), rx, side, ry)
        c.rect(u - rx, t, 2 * rx, v - t, side)
        # Cylindrical side shading follows the foreshortened lower rim.
        rgb = ImageColor.getrgb(side)
        for i in range(-24, 24):
            a, b = math.asin(i / 24), math.asin((i+1) / 24)
            power = .80 + .29 * math.cos(a + .45) + .08 * math.exp(-25 * (a+.56)**2)
            tint = tuple(min(255, round(k * power)) for k in rgb)
            p, q = u + rx * math.sin(a), u + rx * math.sin(b)
            h, j = ry * math.cos(a), ry * math.cos(b)
            c.poly([(p, t), (q, t), (q, v+j), (p, v+h)], tint)
        c.dot((u, t), rx, lid, ry)

    c.dot(project(x, y, -.018), 50, "#06131e", 21)
    drum(.018, .09, .268, VOID, "#475e73")
    drum(.07, .125, .303, "#416277", "#7894a5")
    drum(.125, .20, .3, "#0c1d2c", "#3f6177")
    drum(.19, .236, .295, TEAL, "#aefff4")
    drum(.222, .465, .29, "#b1c8db", INK)
    drum(.456, .56, .289, "#19354c", "#637d94")
    drum(.55, .63, .286, "#ccdeed", INK)
    drum(.63, .679, .253, "#8caac1", "#e1edf5")
    for j in range(8):
        a = yaw + math.pi / 4 * j
        if .55 * math.cos(a) + .835 * math.sin(a) < -.28:
            p = project(x + .29 * math.cos(a), y + .29 * math.sin(a), .51)
            c.dot(p, 4, "#041323")
            c.dot(p, 1.8, TEAL if j == 0 else "#6690a9")
    c.poly([local(.253, 0, .69), local(.15, .072, .69), local(.15, -.072, .69)], "#007a79")
    drum(.68, .716, .126, VOID, "#395a72")
    drum(.71, .839, .084, "#6d8ea4", INK)
    linkage(c, [local(*p) for p in f["arm"]], .49)


def target(f):
    """Project a button only when it lies in the arm's local XZ plane."""
    co, si = math.cos(f["yaw"]), math.sin(f["yaw"])
    for x, y, z, key in ((.91, 0, 1.12, "hall"), (1.2, 1.05, 1.04, "cabin")):
        dx, dy = x - f["x"], y - f["y"]
        ahead, cross = dx * co + dy * si, -dx * si + dy * co
        if abs(cross) < .035 and .46 < ahead < .585:
            return ahead, z, key


def detail(c, f):
    origin, top, mag = 883, 490, 380

    def side(x, y, z):
        return origin + mag * x, top - mag * (z - .70)

    c.line([(749, 115), (749, 593)], EDGE)
    c.text(789, 132, "FLOOR", 15, MUTED)
    for i in range(3):
        x = 814 + 92 * i
        if i < 2:
            c.line([(x+30, 180), (x+61, 180)], EDGE, 3)
            c.line([(x+55, 174), (x+61, 180), (x+55, 186)], EDGE, 2)
        color = TEAL if round(f["floor"]) == i + 1 else "#69869f"
        c.text(x, 178, f"{i+1:02}", 32, color, "mm", mono=False)
    c.dot((814 + 92 * (f["floor"] - 1), 207), 3.5, TEAL)
    c.text(1156, 132, "DOOR", 15, MUTED, "rm")
    state = "OPEN" if f["door"] >= .999 else "CLOSED" if f["door"] <= .001 else f"{f['door']:.0%}"
    c.text(1156, 180, state, 25, PALE, "rm")
    c.line([(789, 229), (1156, 229)], EDGE)
    c.text(789, 265, "ARM  /  SIDE VIEW", 15, MUTED)
    c.text(1156, 265, f["stage"], 19, AMBER, "rm")
    for x in range(0, 10):
        for z in range(6):
            c.dot((origin + (x - 2) * 38, top - z * 38), 1.25, "#365469")
    # Base cap, arm pedestal and drive.
    c.rect(origin - 91, top, 182, 23, "#7997ae", 8)
    c.rect(origin - 77, top - 6, 154, 13, "#dbeaf6", 5)
    c.rect(origin - 45, top - 14, 90, 14, "#345169", 3)
    c.rect(origin - 29, top - 20, 58, 11, TEAL, 3)
    c.rect(origin - 23, top - 56, 46, 39, "#7694ad", 6)
    c.rect(origin - 15, top - 56, 30, 39, "#c5d7e4", 4)
    panel = target(f)
    if panel:
        reach, height, key = panel
        x, y = side(reach, 0, height)
        color = TEAL if f[key] else AMBER
        c.rect(x + 13, 299, 39, 215, "#183449", 3, "#58788e")
        travel = min(.006, max(0, f["arm"][-1][0] - reach)) * mag
        c.rect(x + travel, y - 15, 15 - travel, 30, color, 3)
        if f["stage"] == "PRESS" and f[key]:
            for d in (-1, 1):
                c.line([(x-5, y+17*d), (x-11, y+27*d)], TEAL, 3)
                c.line([(x+6, y+21*d), (x+6, y+32*d)], TEAL, 3)
        c.dot((x + 32, y), 15, "#0d1c2c")
        c.dot((x + 32, y), 13, color)
        c.dot((x + 32, y), 11.5, "#153044")
        if key == "hall":
            c.line([(x + 26, y + 3), (x + 32, y - 3), (x + 38, y + 3)], color, 2.5)
        else:
            c.text(x + 32, y, "3", 16, color, "mm")
    linkage(c, [side(*p) for p in f["arm"]], 1)
    for x, label, value in ((789, "TIP X", f["arm"][-1][0]), (991, "TIP Z", f["arm"][-1][2])):
        c.text(x, 555, label, 15, MUTED)
        c.text(x, 588, f"{value:.3f} m", 23)


def progress(c, f):
    # Milestones are evenly spaced; the clock above shows simulation time.
    phase = PHASES.index(f["phase"])
    xs = [74 + i * 150 for i in range(len(PHASES))]
    c.line([(xs[0], 650), (xs[-1], 650)], EDGE, 3)
    c.line([(xs[0], 650), (xs[phase], 650)], TEAL, 3)
    for i, (x, name) in enumerate(zip(xs, PHASES)):
        active = i == phase
        if active:
            c.dot((x, 650), 11, TEAL)
            c.dot((x, 650), 8.5, BG)
        c.dot((x, 650), 5, TEAL if i <= phase else "#456177")
        c.text(x, 684, name, 17, TEAL if active else PALE if i < phase else MUTED, "mm")


def render(frames, index):
    f, c = frames[index], Canvas()
    header(c, f, frames[-1]["t"])
    platform(c)
    cabin_panel(c, f)
    # Only plot a landing's track while the car is at that landing.
    points = [(p["x"], p["y"]) for p in frames[:index + 1]
              if p["y"] >= 0 or p["floor"] == f["floor"]]
    if len(points) > 1:
        # Collapse repeated poses and collinear samples before rasterizing lines.
        track = []
        for p in points:
            if track and math.dist(track[-1], p) < 1e-8:
                continue
            if len(track) > 1:
                a, b = track[-2:]
                if math.dist(a, b) + math.dist(b, p) - math.dist(a, p) < 1e-8:
                    track.pop()
            track.append(p)
        points = track
        c.path(points, "#073637", 8)
        c.path(points, TEAL, 3.5)
        c.dot(project(*points[0]), 6, TEAL)
        c.dot(project(*points[0]), 3, BG)
    if f["y"] > 0:
        robot(c, f)
        doors(c, f)
    else:
        doors(c, f)
        robot(c, f)
    detail(c, f)
    progress(c, f)
    return c.image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def samples(frames, count=192):
    """Thin the log while retaining stage transitions and both button events."""
    n = len(frames)
    count = min(n, count)
    indices = {round(i * (n-1) / max(1, count-1)) for i in range(count)}
    for i in range(1, n):
        if any(frames[i][k] != frames[i-1][k] for k in ("stage", "phase", "hall", "cabin")):
            indices.add(i)
    return sorted(indices)


def export(frames, output):
    output.mkdir(exist_ok=True, parents=True)
    indices = samples(frames)
    events = [i for i in indices if i and any(
        frames[i][k] and not frames[i-1][k] for k in ("hall", "cabin")
    )]
    cover = events[0] if events else indices[len(indices) // 2]
    render(frames, cover).save(output / "ride.png")

    # Use a shared palette for stable colors. Leave a spare entry for GIF deltas.
    refs = [0, cover, events[-1] if events else cover, len(frames) - 1]
    swatches = Image.new("RGB", (WIDTH, HEIGHT))
    for n, i in enumerate(refs):
        swatches.paste(render(frames, i).reduce(2), (n % 2 * WIDTH // 2, n // 2 * HEIGHT // 2))
    palette = swatches.quantize(colors=245)
    anchors = (TEAL, AMBER, INK, BG, MUTED, PALE, "#ff9b30", VOID, EDGE)
    palette.putpalette(palette.getpalette()[:735] + [v for k in anchors for v in ImageColor.getrgb(k)])
    # This is an accelerated preview. Keep pauses at button activation so that
    # contact remains readable; the on-screen clock always reports trace time.
    images = []
    durations = []
    for i in indices:
        images.append(render(frames, i).quantize(palette=palette, dither=Image.Dither.NONE))
        durations.append(400 if i in events else 70)
    durations[0], durations[-1] = 350, 1100
    images[0].save(output / "ride.gif", save_all=True, append_images=images[1:],
                   optimize=True, duration=durations, disposal=1, loop=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, default=ROOT / "assets" / "ride.json")
    parser.add_argument("--output", type=Path, default=ROOT / "assets")
    args = parser.parse_args()
    frames = json.loads(args.trace.read_text(encoding="utf-8"))["frames"]
    if not frames:
        parser.error("trace has no frames")
    export(frames, args.output)


if __name__ == "__main__":
    main()
