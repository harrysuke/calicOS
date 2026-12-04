#!/usr/bin/env python3
"""Generate every calicOS raster asset from code.

Rationale: branding assets are design *source*, so they belong in git as
generators, not as opaque binaries that nobody can re-derive. Running this
script reproduces every PNG byte-for-byte on any machine with numpy + Pillow.

    python3 tools/gen-assets.py            # regenerate everything
    python3 tools/gen-assets.py --check    # verify outputs are current

Outputs (all paths relative to the repo root):

    branding/wallpaper/calicos-aegean-{light,dark}.png   3840x2160
    branding/logo/calicos-logo.png                       1024  badge
    branding/logo/calicos-mark.png                       1024  transparent
    branding/logo/calicos-logo.svg                       scalable badge
    branding/icons/calicos-{16,24,32,48,64,128,256}.png
    branding/plymouth/{calicos-bg,calicos-water,calicos-logo}.png
    branding/grub/{background,select_*}.png
    branding/gdm/{calicos-gdm-background,calicos-gdm-logo}.png
    branding/calamares/{productLogo,productIcon,watermark,welcome}.png
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "branding"

# --- palette -----------------------------------------------------------------
# "Aegean" = deep water + white marble + low sun. Keep this list authoritative;
# the dconf defaults and the GRUB/plymouth themes reference these hex values.
NIGHT = (6, 18, 31)
DEEP = (8, 34, 52)
SEA = (18, 92, 118)
SHORE = (86, 170, 186)
FOAM = (226, 241, 245)
MARBLE = (247, 250, 251)
SUN = (242, 183, 92)

STOPS = {
    "light": [
        (0.00, MARBLE),
        (0.26, (214, 233, 238)),
        (0.48, (150, 200, 213)),
        (0.66, (54, 133, 158)),
        (0.84, (16, 74, 98)),
        (1.00, DEEP),
    ],
    "dark": [
        (0.00, (4, 11, 20)),
        (0.30, (7, 26, 41)),
        (0.55, (11, 54, 74)),
        (0.74, (14, 80, 103)),
        (0.90, (7, 33, 48)),
        (1.00, (3, 9, 16)),
    ],
}

# wave bands: (offset, amplitude, wavelength, phase, colour, alpha, edge softness)
BANDS = {
    "light": [
        (0.470, 0.020, 0.85, 0.0, (120, 186, 202), 0.55, 0.010),
        (0.560, 0.026, 1.35, 1.9, (74, 152, 176), 0.50, 0.009),
        (0.650, 0.022, 0.70, 3.4, (38, 116, 143), 0.55, 0.008),
        (0.760, 0.030, 1.05, 5.1, (18, 74, 96), 0.62, 0.007),
        (0.880, 0.018, 0.62, 2.2, (10, 45, 62), 0.70, 0.006),
    ],
    "dark": [
        (0.430, 0.022, 0.95, 0.4, (16, 68, 90), 0.55, 0.010),
        (0.540, 0.028, 1.45, 2.3, (20, 88, 112), 0.45, 0.009),
        (0.660, 0.024, 0.78, 4.0, (12, 58, 78), 0.60, 0.008),
        (0.790, 0.032, 1.15, 1.2, (6, 30, 44), 0.72, 0.007),
        (0.900, 0.020, 0.68, 3.7, (3, 14, 24), 0.80, 0.006),
    ],
}

SEED = 20261204  # calicOS 1.0 "Aegean" decision date


def _smoothstep(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _vertical_gradient(w: int, h: int, stops) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, h)
    pos = np.array([s[0] for s in stops])
    cols = np.array([s[1] for s in stops], dtype=float)
    out = np.empty((h, 3), dtype=float)
    for c in range(3):
        out[:, c] = np.interp(ys, pos, cols[:, c])
    return np.repeat(out[:, None, :], w, axis=1)


def wallpaper(w: int, h: int, variant: str) -> Image.Image:
    """Sea-and-sky gradient with translucent wave bands, sun glow, grain."""
    img = _vertical_gradient(w, h, STOPS[variant])

    ys, xs = np.mgrid[0:h, 0:w]
    xx = xs / w
    yy = ys / h

    # sun low on the horizon, right of centre
    cx, cy, sigma = 0.74, 0.20 if variant == "light" else 0.26, 0.16
    glow = np.exp(-(((xx - cx) ** 2) * (w / h) ** 2 + (yy - cy) ** 2) / (2 * sigma**2))
    sun = np.array(SUN, dtype=float)
    img = img + glow[..., None] * (sun - img) * (0.34 if variant == "light" else 0.22)

    for off, amp, wl, ph, col, alpha, soft in BANDS[variant]:
        crest = (
            off
            + amp * np.sin(2 * math.pi * xx / wl + ph)
            + amp * 0.35 * np.sin(2 * math.pi * xx / (wl * 0.37) + ph * 1.7)
        )
        a = _smoothstep((yy - crest) / soft) * alpha
        img = img * (1 - a[..., None]) + np.array(col, dtype=float) * a[..., None]

    # vignette: corners fall away, keeps the centre readable for desktop icons
    r2 = ((xx - 0.5) * 1.06) ** 2 + ((yy - 0.5) * 0.86) ** 2
    img *= (1.0 - 0.22 * r2)[..., None]

    # film grain, deterministic
    rng = np.random.default_rng(SEED + (0 if variant == "light" else 1))
    img += rng.normal(0.0, 1.4, (h, w, 1))

    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")


# --- the mark ----------------------------------------------------------------
# calicOS is an odd-eyed calico cat, drawn in a soft kawaii / "moe" key: a big
# round face, oversized sparkling eyes, tiny nose and mouth, pink inner ears and
# blush cheeks. The heterochromia (blue + amber) and the ginger/black/white coat
# are preserved - they are the identity, the styling is what changes.
#
# The mark is authored once as vector paths in a 256-unit design space and
# emitted twice - flattened polygons for the PNGs, path data for the SVG - so
# the raster icons and the scalable logo can never drift apart.
#
# Coat colours stay tied to the Aegean palette: MARBLE fur, a softened SUN
# ginger, NIGHT black, and the two irises use the two brand accents (Aegean blue
# / sun amber). The mascot therefore reads as calicOS rather than as clip art.
GINGER = (230, 148, 76)
ROSE = (216, 146, 144)
INNER_EAR = (232, 158, 156)
BLUSH = (240, 166, 164)
# Cel-shaded irises: a deep rim tone with a bright lower crescent. The light
# amber is the brand SUN warmed up; the light blue echoes SHORE.
BLUE_DARK, BLUE_LIGHT = (26, 108, 158), (98, 206, 236)
AMBER_DARK, AMBER_LIGHT = (180, 106, 22), (255, 206, 112)

MARK = 256.0  # design-space edge
FUR_RIM = 5.0  # white fur kept between a patch and the silhouette

# Optical fit. Drawn at 1:1 the head floats inside the badge and turns to mush in
# a 16px dock icon, so the whole mark is scaled about the badge centre on its way
# out. Both emitters apply it, so the SVG and the PNGs stay identical.
FIT = 1.04
CX = CY = 128.0


def _fx(x: float) -> float:
    return CX + (x - CX) * FIT


def _fy(y: float) -> float:
    return CY + (y - CY) * FIT

# Head + ears as one closed silhouette. Round cheeks, a wide jaw and short ears
# set on the corners give the head the top-heavy proportion kawaii faces need.
HEAD = [
    ("M", 62, 46),
    ("C", 50, 64, 36, 92, 34, 122),
    ("C", 30, 142, 30, 160, 40, 176),
    ("C", 58, 202, 92, 212, 128, 212),
    ("C", 164, 212, 198, 202, 216, 176),
    ("C", 226, 160, 226, 142, 222, 122),
    ("C", 220, 92, 206, 64, 194, 46),
    ("C", 188, 62, 178, 78, 166, 88),
    ("C", 154, 96, 141, 100, 128, 100),
    ("C", 115, 100, 102, 96, 90, 88),
    ("C", 78, 78, 68, 62, 62, 46),
    ("Z",),
]

# Pink ear linings, inset far enough to survive the white fur rim.
EAR_INNER_L = [
    ("M", 68, 62),
    ("C", 62, 78, 57, 92, 54, 104),
    ("C", 66, 102, 76, 98, 82, 93),
    ("C", 76, 83, 72, 71, 68, 62),
    ("Z",),
]
EAR_INNER_R = [
    ("M", 188, 62),
    ("C", 194, 78, 199, 92, 202, 104),
    ("C", 190, 102, 180, 98, 174, 93),
    ("C", 180, 83, 184, 71, 188, 62),
    ("Z",),
]

# The patches meet at the brow (128, 100) and flare outside the eye line,
# leaving a white blaze down the middle. Clipped to the head at render time.
PATCH_GINGER = [
    ("M", 128, 100),
    ("C", 114, 110, 86, 118, 68, 134),
    ("C", 56, 145, 50, 162, 46, 184),
    ("C", 44, 200, 44, 208, 46, 218),
    ("L", 18, 240),
    ("L", 18, 0),
    ("L", 128, 0),
    ("Z",),
]
PATCH_NIGHT = [
    ("M", 128, 100),
    ("C", 142, 110, 170, 118, 188, 134),
    ("C", 200, 145, 206, 162, 210, 184),
    ("C", 212, 200, 212, 208, 210, 218),
    ("L", 238, 240),
    ("L", 238, 0),
    ("L", 128, 0),
    ("Z",),
]

# Oversized anime eyes. The bright lower crescent and the two specular dots are
# what turn a flat oval into a "moe" eye; blue stays left, amber stays right.
EYE_L = (98.0, 142.0, 22.0, 26.0)  # cx, cy, rx, ry
EYE_R = (158.0, 142.0, 22.0, 26.0)
EYE_RIM = 4.0
IRIS_L = (BLUE_DARK, BLUE_LIGHT)
IRIS_R = (AMBER_DARK, AMBER_LIGHT)
BRIGHT_IRIS = (0.0, 0.55, 1.05, 0.65)  # wide low glow, clipped to the eye ellipse
PUPIL_RX, PUPIL_RY = 6.5, 13.5
GLINT_BIG = (-8.5, -11.5, 7.5, 8.5)  # dx, dy, rx, ry
GLINT_SMALL = (9.0, 9.0, 3.4, 3.4)
BLUSH_L = (66.0, 181.0, 10.0, 4.5)
BLUSH_R = (190.0, 181.0, 10.0, 4.5)

# Tiny kawaii muzzle. Shared by both emitters so SVG and PNG cannot drift.
NOSE = [(122.0, 175.0), (134.0, 175.0), (128.0, 182.0)]
PHILTRUM = ((128.0, 182.0), (128.0, 187.0))
MOUTH_L = ((128.0, 187.0), (121.0, 195.0), (113.0, 190.0))  # start, ctrl, end
MOUTH_R = ((128.0, 187.0), (135.0, 195.0), (143.0, 190.0))
MOUTH_LW = 2.8


def _cubic(p0, p1, p2, p3, steps):
    for i in range(1, steps + 1):
        t = i / steps
        u = 1.0 - t
        yield (
            u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
            u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1],
        )


def _quad(p0, p1, p2, steps=12):
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        yield (
            u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
        )


def flatten(cmds, scale: float, steps: int = 16) -> list[tuple[float, float]]:
    """Sample a path into a closed polygon, scaled into device pixels."""
    pts: list[tuple[float, float]] = []
    cur = (0.0, 0.0)
    for c in cmds:
        op = c[0]
        if op in ("M", "L"):
            cur = (c[1], c[2])
            pts.append(cur)
        elif op == "C":
            p1, p2, p3 = (c[1], c[2]), (c[3], c[4]), (c[5], c[6])
            pts.extend(_cubic(cur, p1, p2, p3, steps))
            cur = p3
    return [(_fx(x) * scale, _fy(y) * scale) for x, y in pts]


def svg_d(cmds) -> str:
    """Same path data, as an SVG `d` attribute."""
    out = []
    for c in cmds:
        if c[0] == "Z":
            out.append("Z")
            continue
        vals = [f"{(_fx(v) if i % 2 == 0 else _fy(v)):g}" for i, v in enumerate(c[1:])]
        out.append(c[0] + " " + " ".join(vals))
    return " ".join(out)


def _stroke_closed(d: ImageDraw.ImageDraw, pts, width: float, fill) -> None:
    """Stroke a closed polyline as a band of constant width.

    PIL's `joint="curve"` builds one offset polygon for the whole path, which
    floods the interior of a closed loop, so the band is laid down segment by
    segment with a disc at every vertex instead.
    """
    w = max(1, round(width))
    hw = w / 2.0
    ring = list(pts) + [pts[0]]
    for a, b in zip(ring, ring[1:]):
        d.line([a, b], fill=fill, width=w)
    for x, y in pts:
        d.ellipse([x - hw, y - hw, x + hw, y + hw], fill=fill)


def _eye(img: Image.Image, cx, cy, rx, ry, tones, k: float,
         simple: bool = False) -> Image.Image:
    """Cel-shaded anime eye: dark iris, bright lower glow, pupil, two glints.

    At dock-minimum sizes the glints and the two-tone iris collapse into noise,
    so `simple` keeps just a bright iris, a dark rim and a pupil.
    """
    ink = NIGHT + (255,)
    dark, light = tones
    cx, cy, rx, ry = _fx(cx) * k, _fy(cy) * k, rx * FIT * k, ry * FIT * k
    box = [cx - rx, cy - ry, cx + rx, cy + ry]
    d = ImageDraw.Draw(img)
    fill = light if simple else dark
    d.ellipse(box, fill=fill + (255,), outline=ink, width=max(1, round(EYE_RIM * FIT * k)))
    if not simple:
        # The glow is intentionally wider than the eye; it must be clipped or it
        # spills past the iris outline at the narrow bottom of the ellipse.
        bx = cx + BRIGHT_IRIS[0] * rx
        by = cy + BRIGHT_IRIS[1] * ry
        brx, bry = BRIGHT_IRIS[2] * rx, BRIGHT_IRIS[3] * ry
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([bx - brx, by - bry, bx + brx, by + bry],
                                     fill=light + (255,))
        clip = Image.new("L", img.size, 0)
        ImageDraw.Draw(clip).ellipse(box, fill=255)
        img = Image.alpha_composite(img, _clipped(glow, clip))

    d = ImageDraw.Draw(img)
    prx = PUPIL_RX * (0.8 if simple else 1.0)
    d.ellipse(
        [cx - prx * FIT * k, cy - PUPIL_RY * FIT * k,
         cx + prx * FIT * k, cy + PUPIL_RY * FIT * k], fill=ink
    )
    if simple:
        return img
    for dx, dy, grx, gry in (GLINT_BIG, GLINT_SMALL):
        gx, gy = cx + dx * FIT * k, cy + dy * FIT * k
        d.ellipse(
            [gx - grx * FIT * k, gy - gry * FIT * k,
             gx + grx * FIT * k, gy + gry * FIT * k],
            fill=(255, 255, 255, 255),
        )
    return img


def _clipped(layer: Image.Image, mask: Image.Image) -> Image.Image:
    """Restrict a layer's alpha to `mask`, ready for alpha_composite.

    NB: `Image.paste(src, box, mask)` interpolates the alpha channel too, so a
    masked paste of a mostly-transparent layer punches holes in the backdrop.
    Compositing a masked copy is the operation that actually means "clip".
    """
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    return layer


def _draw_mark(base: Image.Image, simple: bool = False) -> Image.Image:
    """Paint the cat over `base` (square RGBA, canvas pixels) and return it."""
    s = base.width
    k = s / MARK
    img = base

    head = flatten(HEAD, k, steps=24)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).polygon(head, fill=255)

    # fur
    fur = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(fur).polygon(head, fill=MARBLE + (255,))
    img = Image.alpha_composite(img, fur)

    # coat patches, clipped to the head
    patch = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch)
    pd.polygon(flatten(PATCH_GINGER, k), fill=GINGER + (255,))
    pd.polygon(flatten(PATCH_NIGHT, k), fill=NIGHT + (255,))
    img = Image.alpha_composite(img, _clipped(patch, mask))

    # white rim: re-stroke the silhouette, clipped inside, so every patch keeps a
    # margin of fur and the black ear never merges with a dark background
    rim = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    _stroke_closed(ImageDraw.Draw(rim), head, 2 * FUR_RIM * FIT * k, MARBLE + (255,))
    img = Image.alpha_composite(img, _clipped(rim, mask))

    if not simple:
        # pink ear linings, clipped to the head like the coat patches
        ears = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        ed = ImageDraw.Draw(ears)
        ed.polygon(flatten(EAR_INNER_L, k, steps=12), fill=INNER_EAR + (255,))
        ed.polygon(flatten(EAR_INNER_R, k, steps=12), fill=INNER_EAR + (255,))
        img = Image.alpha_composite(img, _clipped(ears, mask))

    d = ImageDraw.Draw(img)
    if not simple:
        # blush cheeks; at dock-minimum size they are just pink noise
        for cx, cy, rx, ry in (BLUSH_L, BLUSH_R):
            d.ellipse(
                [_fx(cx - rx) * k, _fy(cy - ry) * k, _fx(cx + rx) * k, _fy(cy + ry) * k],
                fill=BLUSH + (255,),
            )
    for (cx, cy, rx, ry), tones in ((EYE_L, IRIS_L), (EYE_R, IRIS_R)):
        img = _eye(img, cx, cy, rx, ry, tones, k, simple=simple)

    d = ImageDraw.Draw(img)
    # nose
    d.polygon([(_fx(x) * k, _fy(y) * k) for x, y in NOSE], fill=ROSE + (255,))
    # philtrum + mouth, the little "w" that makes a cat read as a cat
    lw = max(1, round(MOUTH_LW * FIT * k))
    d.line([(_fx(x) * k, _fy(y) * k) for x, y in PHILTRUM], fill=NIGHT + (255,), width=lw)
    for start, ctrl, end in (MOUTH_L, MOUTH_R):
        pts = [(_fx(x) * k, _fy(y) * k) for x, y in _quad(start, ctrl, end)]
        d.line(pts, fill=NIGHT + (255,), width=lw, joint="curve")

    return img


def mark(size: int, badge: bool) -> Image.Image:
    """The calicOS mark: an odd-eyed calico cat."""
    ss = 4
    s = size * ss
    canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    if badge:
        # vertical gradient inside a squircle: teal at the ears, night at the chin
        grad = Image.new("RGBA", (s, s))
        gd = ImageDraw.Draw(grad)
        top, bot = (42, 160, 184), (6, 26, 40)
        for y in range(s):
            t = y / max(s - 1, 1)
            gd.line(
                [(0, y), (s, y)],
                fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,),
            )
        mask = Image.new("L", (s, s), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, s - 1, s - 1], radius=int(s * 0.235), fill=255
        )
        canvas.paste(grad, (0, 0), mask)

    return _draw_mark(canvas, simple=size <= 20).resize((size, size), Image.Resampling.LANCZOS)


def logo_svg() -> str:
    """The badge lockup as SVG, generated from the same constants as the PNGs."""
    hexf = lambda c: "#%02x%02x%02x" % c  # noqa: E731

    def eye(cx, cy, rx, ry, tones, ident):
        cx, cy, rx, ry = _fx(cx), _fy(cy), rx * FIT, ry * FIT
        dark, light = tones
        bx = cx + BRIGHT_IRIS[0] * rx
        by = cy + BRIGHT_IRIS[1] * ry
        clip = (
            f'    <clipPath id="{ident}">'
            f'<ellipse cx="{cx:g}" cy="{cy:g}" rx="{rx:g}" ry="{ry:g}"/></clipPath>'
        )
        parts = [
            clip,
            f'    <ellipse cx="{cx:g}" cy="{cy:g}" rx="{rx:g}" ry="{ry:g}" '
            f'fill="{hexf(dark)}" stroke="{hexf(NIGHT)}" stroke-width="{EYE_RIM * FIT:g}"/>',
            f'    <g clip-path="url(#{ident})">'
            f'<ellipse cx="{bx:g}" cy="{by:g}" rx="{BRIGHT_IRIS[2] * rx:g}" '
            f'ry="{BRIGHT_IRIS[3] * ry:g}" fill="{hexf(light)}"/></g>',
            f'    <ellipse cx="{cx:g}" cy="{cy:g}" rx="{PUPIL_RX * FIT:g}" '
            f'ry="{PUPIL_RY * FIT:g}" fill="{hexf(NIGHT)}"/>',
        ]
        for dx, dy, grx, gry in (GLINT_BIG, GLINT_SMALL):
            parts.append(
                f'    <ellipse cx="{cx + dx * FIT:g}" cy="{cy + dy * FIT:g}" '
                f'rx="{grx * FIT:g}" ry="{gry * FIT:g}" fill="#ffffff"/>'
            )
        return "  <g>\n" + "\n".join(parts) + "\n  </g>"

    def blush(cx, cy, rx, ry):
        return (
            f'  <ellipse cx="{_fx(cx):g}" cy="{_fy(cy):g}" rx="{rx * FIT:g}" '
            f'ry="{ry * FIT:g}" fill="{hexf(BLUSH)}"/>'
        )

    nose = " ".join(
        f"{'M' if i == 0 else 'L'}{_fx(x):g} {_fy(y):g}" for i, (x, y) in enumerate(NOSE)
    )
    mouth = " ".join(
        f"M{_fx(start[0]):g} {_fy(start[1]):g} "
        f"Q{_fx(ctrl[0]):g} {_fy(ctrl[1]):g} {_fx(end[0]):g} {_fy(end[1]):g}"
        for start, ctrl, end in (MOUTH_L, MOUTH_R)
    )
    philtrum = "M%g %g L%g %g" % (_fx(PHILTRUM[0][0]), _fy(PHILTRUM[0][1]),
                                  _fx(PHILTRUM[1][0]), _fy(PHILTRUM[1][1]))

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256" role="img" aria-label="calicOS">
  <title>calicOS</title>
  <desc>A cute kawaii odd-eyed calico cat: ginger and black patches on white fur with pink ear linings and blush cheeks, one sparkling blue eye and one sparkling amber eye.</desc>
  <defs>
    <linearGradient id="calicos-badge" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2aa0b8"/>
      <stop offset="1" stop-color="#061a28"/>
    </linearGradient>
    <clipPath id="calicos-head"><path d="{svg_d(HEAD)}"/></clipPath>
  </defs>
  <rect width="256" height="256" rx="60" fill="url(#calicos-badge)"/>
  <g clip-path="url(#calicos-head)">
    <path d="{svg_d(HEAD)}" fill="{hexf(MARBLE)}"/>
    <path d="{svg_d(PATCH_GINGER)}" fill="{hexf(GINGER)}"/>
    <path d="{svg_d(PATCH_NIGHT)}" fill="{hexf(NIGHT)}"/>
    <path d="{svg_d(HEAD)}" fill="none" stroke="{hexf(MARBLE)}" stroke-width="{2 * FUR_RIM * FIT:g}"
          stroke-linejoin="round" stroke-linecap="round"/>
    <path d="{svg_d(EAR_INNER_L)}" fill="{hexf(INNER_EAR)}"/>
    <path d="{svg_d(EAR_INNER_R)}" fill="{hexf(INNER_EAR)}"/>
  </g>
{blush(*BLUSH_L)}
{blush(*BLUSH_R)}
{eye(*EYE_L, IRIS_L, 'calicos-iris-l')}
{eye(*EYE_R, IRIS_R, 'calicos-iris-r')}
  <path d="{nose} Z" fill="{hexf(ROSE)}"/>
  <path d="{philtrum} {mouth}" fill="none" stroke="{hexf(NIGHT)}" stroke-width="{MOUTH_LW * FIT:g}"
        stroke-linecap="round"/>
</svg>
"""


# --- GRUB 9-slice ------------------------------------------------------------
def grub_slices() -> dict[str, Image.Image]:
    """A 12px panel sliced into the 9 pieces GRUB's theme engine expects.

    Corners come from the quadrants of one rounded rectangle so the radii line
    up; edges and centre are flat fills, which is exactly what a stretched
    slice wants.
    """
    S, R = 12, 6
    fill = (12, 40, 56, 205)
    edge = (86, 170, 186, 235)

    rounded = Image.new("RGBA", (S * 2, S * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(rounded)
    d.rounded_rectangle([0, 0, S * 2 - 1, S * 2 - 1], radius=R, fill=fill, outline=edge, width=1)

    out = {
        "nw": rounded.crop((0, 0, S, S)),
        "ne": rounded.crop((S, 0, S * 2, S)),
        "sw": rounded.crop((0, S, S, S * 2)),
        "se": rounded.crop((S, S, S * 2, S * 2)),
    }

    flat = Image.new("RGBA", (S, S), fill)
    for name in ("c", "n", "s", "e", "w"):
        out[name] = flat.copy()
    for name, box in {"n": (0, 0, S, 1), "s": (0, S - 1, S, S)}.items():
        ImageDraw.Draw(out[name]).rectangle(box, fill=edge)
    for name, box in {"w": (0, 0, 1, S), "e": (S - 1, 0, S, S)}.items():
        ImageDraw.Draw(out[name]).rectangle(box, fill=edge)

    return {f"select_{k}": v for k, v in out.items()}


def water_strip(w: int = 1920, h: int = 260) -> Image.Image:
    """Translucent wave band used by the Plymouth theme as a rising tide."""
    ys, xs = np.mgrid[0:h, 0:w]
    xx, yy = xs / w, ys / h
    top = 0.34 + 0.13 * np.sin(2 * math.pi * xx / 0.9 + 0.6) + 0.05 * np.sin(
        2 * math.pi * xx / 0.31 + 2.1
    )
    a = _smoothstep((yy - top) / 0.06)
    rgba = np.zeros((h, w, 4), dtype=float)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = SHORE[0] * 0.45, SHORE[1] * 0.55, SHORE[2] * 0.62
    rgba[..., 3] = a * 205
    # bright foam line on the crest
    foam = np.exp(-(((yy - top) / 0.018) ** 2))
    rgba[..., 0] += foam * 150
    rgba[..., 1] += foam * 150
    rgba[..., 2] += foam * 150
    rgba[..., 3] = np.clip(rgba[..., 3] + foam * 60, 0, 255)
    return Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")


def splash_bg(w: int, h: int) -> Image.Image:
    """Plymouth/GDM background: darker and calmer than the wallpaper."""
    base = wallpaper(w, h, "dark")
    return Image.eval(base, lambda v: int(v * 0.92))


# --- emission ----------------------------------------------------------------
def emit(path: Path, img: Image.Image) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".png":
        img.save(path, "PNG", optimize=True)
    else:
        img.save(path)
    print(f"  {path.relative_to(ROOT)}  {path.stat().st_size // 1024} KiB")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only verify outputs exist")
    args = ap.parse_args()

    print("calicOS asset generation")

    emit(BRAND / "wallpaper/calicos-aegean-light.png", wallpaper(3840, 2160, "light"))
    emit(BRAND / "wallpaper/calicos-aegean-dark.png", wallpaper(3840, 2160, "dark"))

    emit(BRAND / "logo/calicos-logo.png", mark(1024, badge=True))
    emit(BRAND / "logo/calicos-mark.png", mark(1024, badge=False))
    (BRAND / "logo/calicos-logo.svg").write_text(logo_svg(), encoding="utf-8")
    print(f"  {(BRAND / 'logo/calicos-logo.svg').relative_to(ROOT)}  "
          f"{(BRAND / 'logo/calicos-logo.svg').stat().st_size // 1024} KiB")
    for px in (16, 24, 32, 48, 64, 128, 256):
        emit(BRAND / f"icons/calicos-{px}.png", mark(px, badge=True))

    emit(BRAND / "plymouth/calicos-bg.png", splash_bg(1920, 1080))
    emit(BRAND / "plymouth/calicos-water.png", water_strip())
    emit(BRAND / "plymouth/calicos-logo.png", mark(320, badge=False))

    emit(BRAND / "grub/background.png", splash_bg(1920, 1080))
    for name, img in grub_slices().items():
        emit(BRAND / f"grub/{name}.png", img)

    emit(BRAND / "gdm/calicos-gdm-background.png", splash_bg(2560, 1440))
    emit(BRAND / "gdm/calicos-gdm-logo.png", mark(200, badge=False))

    emit(BRAND / "calamares/productLogo.png", mark(256, badge=False))
    emit(BRAND / "calamares/productIcon.png", mark(128, badge=True))
    watermark = Image.new("RGBA", (400, 120), (0, 0, 0, 0))
    wm = mark(96, badge=False).filter(ImageFilter.SMOOTH)
    watermark.paste(wm, (16, 12), wm)
    emit(BRAND / "calamares/watermark.png", watermark)
    welcome = Image.new("RGBA", (640, 360), (0, 0, 0, 0))
    bg = wallpaper(640, 360, "dark").convert("RGBA")
    welcome.paste(bg, (0, 0))
    lg = mark(150, badge=False)
    welcome.paste(lg, ((640 - 150) // 2, (360 - 150) // 2 - 10), lg)
    emit(BRAND / "calamares/welcome.png", welcome)

    if args.check:
        missing = [p for p in BRAND.rglob("*.png") if not p.is_file()]
        if missing:
            print("missing:", *missing, sep="\n  ", file=sys.stderr)
            return 1
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
