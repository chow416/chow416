"""Procedural elevator panels. Each annotation is (label, u, v, radius)."""
from functools import lru_cache
from random import Random

import numpy as np
from PIL import Image, ImageDraw

SIZE = (320, 240)
LABELS = ("up", "down", "1", "2", "3")
DEMO = {
    "hall": [("up", 172, 106, 22), ("down", 172, 168, 22)],
    "cabin": [("3", 144, 132, 22), ("1", 111, 194, 22), ("2", 177, 194, 22)],
}


@lru_cache(maxsize=32)
def background(style):
    rng = np.random.default_rng(style)
    y, x = np.mgrid[:240, :320]
    luminance = 86 + 20 * np.cos(x / 45 + style) - 0.10 * y + rng.normal(0, 2, x.shape)
    pixels = luminance[:, :, None] + np.array([-14, 0, 12])
    return Image.fromarray(pixels.clip(0, 255).astype("uint8"))


@lru_cache(maxsize=256)
def button(label, radius, tone):
    # Hand-drawn paths share a 100-unit coordinate system. No font files.
    paths = {
        "up": [[(31, 49), (50, 30), (69, 49)], [(50, 31), (50, 71)]],
        "down": [[(31, 51), (50, 70), (69, 51)], [(50, 69), (50, 29)]],
        "1": [[(39, 39), (51, 29), (51, 71)], [(39, 71), (63, 71)]],
        "2": [[(36, 39), (39, 33), (45, 29), (56, 29), (63, 34), (64, 43),
               (60, 49), (37, 69), (37, 71), (65, 71)]],
        "3": [[(36, 34), (43, 29), (56, 29), (63, 34), (63, 43), (55, 50),
               (45, 50), (55, 50), (64, 56), (64, 65), (57, 71), (43, 71), (36, 66)]],
    }
    im = Image.new("RGBA", (100, 100))
    draw = ImageDraw.Draw(im)
    draw.ellipse((0, 0, 99, 99), fill="#142331")
    draw.ellipse((3, 3, 96, 96), fill="#e6edf1")
    draw.ellipse((8, 8, 91, 91), fill=(tone, tone + 12, tone + 23))
    draw.ellipse((12, 12, 87, 87), outline="#7e9aa8", width=2)
    for path in paths[label]:
        draw.line(path, fill="#f4fcff", width=8, joint="curve")
    return im.resize((2 * radius, 2 * radius), Image.Resampling.LANCZOS)


def render(annotations, cx, style, tone):
    im = background(style).copy()
    pen = ImageDraw.Draw(im)
    shade = 155 + style % 8 * 8
    pen.rounded_rectangle((cx-86, 7, cx+86, 233), 15, fill="#1b2d3b")
    pen.rounded_rectangle((cx-84, 8, cx+84, 230), 14,
                          fill=(shade-12, shade, shade+8), outline="#eaf4fc", width=2)
    for x in (cx-73, cx+73):
        for y in (21, 217):
            pen.ellipse((x-2, y-2, x+2, y+2), fill="#505e69")
    if all(v-r > 77 for _, _, v, r in annotations):
        pen.rounded_rectangle((cx-58, 25, cx+58, 68), 6, fill="#182c39")
        # Three indicator bars on the display.
        for dx in (-14, 0, 14):
            pen.rounded_rectangle((cx+dx-4, 44, cx+dx+4, 48), 2, fill="#83e3de")
    for label, u, v, radius in annotations:
        badge = button(label, radius, tone)
        im.paste(badge, (u-radius, v-radius), badge)
    return im


def sample(seed):
    rng = Random(seed)
    cx = rng.randint(91, 229)
    cy = rng.randint(78, 163)
    labels = rng.sample(LABELS, rng.randint(1, 4))
    sites = rng.sample([(x, y) for x in (-32, 32) for y in (-32, 32)], len(labels))
    if len(labels) < 3 and rng.random() < 0.55:
        sites = [(0, -32), (0, 32)]
    objects = [(label, cx+x+rng.randint(-6, 6), cy+y+rng.randint(-6, 6), rng.randint(19, 24))
               for label, (x, y) in zip(labels, sites)]
    return render(objects, cx, rng.randrange(32), rng.choice([19, 33, 47, 61])), objects
