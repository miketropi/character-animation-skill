"""Draw a full set of expressions onto a generated model's face from a few measured points.

python facekit.py grid face.png                          # face_grid.png: read the coordinates off this
python facekit.py draw face.png face.json expressions    # every expression, normal and pixel, plus preview.png
python facekit.py adopt face.png face.json ai/ expressions --view out/face_view.json
                                                         # expressions painted by an image model, cleaned and fitted to the decal

face.json, in pixels of face.png ("left" and "right" are as seen in the picture):
{
  "eye_left":  {"outer": [196, 424], "inner": [380, 476], "top": 352, "bottom": 552},
  "eye_right": {"outer": [782, 382], "inner": [596, 474], "top": 316, "bottom": 534},
  "brow_left":  [[244, 296], [310, 270], [378, 322]],     outer end, highest point, inner end
  "brow_right": [[786, 276], [680, 246], [584, 308]],
  "mouth": [492, 664],
  "outline": [[168, 380], ...]                            optional: edge of the skin, found by colour if left out
}
Optional keys: "style" ("open": whites and pupils, "dot": solid oval eyes), "lashes" (true), "ink", "white",
"iris" (a colour; default a deep brown, false for black eyes), "shine" (false: one plain highlight), "rest" (0 to 1, warmth of the
idle face: a soft smile and lower lids lifted a little; default .5), "blush" (a colour for the cheeks, off by default), "mouth_color", "look" ([x, y], where the eyes rest, -1 to 1),
"keep_idle" (true: idle keeps the model's own painted face), "holes" (extra polygons to erase), "dark" (see faceplate),
"hair_over" (default true: hair that hangs over an eye or brow in the snapshot stays in front of the drawn features).
"""
import argparse
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import faceplate
from svgpng import svg2png

UNIT = 195                                                   # the shapes below are drawn for an eye this wide
NAMES = ("idle", "blink", "happy", "surprised", "angry", "oof", "curious", "curious_up", "skeptical", "eyeroll", "wink", "pout", "laugh", "sad")


def _path(points):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)


def _bezier(a, b, c, d, n=30):
    t = np.linspace(0, 1, n)[:, None]
    a, b, c, d = (np.array(p, float) for p in (a, b, c, d))
    return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d


class Face:
    def __init__(self, spec, pixel=False):
        self.s, self.pixel = spec, pixel
        self.ink, self.white = spec.get("ink", "#15181a"), spec.get("white", "#f1eadd")
        self.lip = spec.get("mouth_color", "#6d3f2b")
        self.dot = spec.get("style", "open") == "dot"
        self.eyes = {}
        for k in ("left", "right"):
            e = spec[f"eye_{k}"]
            o, i = np.array(e["outer"], float), np.array(e["inner"], float)
            if (i[0] - o[0]) * (1 if k == "left" else -1) <= 0:
                raise ValueError(f"eye_{k}: 'outer' must be the corner nearer the edge of the picture")
            self.eyes[k] = (o, i, float(e["top"]), float(e["bottom"]))
        self.u = np.mean([np.linalg.norm(i - o) for o, i, *_ in self.eyes.values()]) / UNIT
        if self.dot:                                         # a dot eye is narrower than the space it lives in
            self.u *= 1.9
        self.rest = np.array(spec.get("look", (0, 0)), float)
        self.iris = spec.get("iris", "#5a3a28")
        self.shine, self.warm = spec.get("shine", True), float(spec.get("rest", .5))

    # look is -1..1 across the eye. open and low: upper lid (1 as measured, 0 shut) and lower lid (0 as measured).
    def eye(self, k, open_=1.0, low=0.0, look=None, size=1.0, smile=False, tilt=0.0):
        o, i, top_y, bottom_y = self.eyes[k]
        u, s, ink = self.u, (-1 if k == "left" else 1), self.ink
        look = self.rest if look is None else np.array(look, float)
        mid, wide = (o + i) / 2, np.linalg.norm(i - o)
        tall = bottom_y - top_y
        if self.dot:
            return self._dot(mid[0], (top_y + bottom_y) / 2, wide / 2, tall / 2, s, open_ * (1 - low), look, size, smile, tilt)
        o, i = o + (0, -12 * u * tilt), i + (0, 14 * u * tilt)
        if smile or open_ < .08:
            lift = 74 * u if smile else -34 * u
            c = _bezier(o + (0, 18 * u), (o[0] - s * .2 * wide, mid[1] - lift), (i[0] + s * .2 * wide, mid[1] - lift), i + (0, 6 * u))
            n = len(c)
            th = (np.sin(np.linspace(.12, math.pi - .05, n)) * (20 if self.pixel else 9) + (8 if self.pixel else 3)) * u
            th = np.c_[np.zeros(n), th]
            return f'<path d="{_path(np.r_[c - th, (c + th)[::-1]])}Z" fill="{ink}"/>' + self._lash(c[0], s)
        ty = mid[1] + (top_y - mid[1]) * 1.33 * open_ * size + (1 - open_) * 34 * u     # 1.33: a curve stops short of its handles
        by = mid[1] + (bottom_y - mid[1]) * 1.33 * size * (1 - low)
        upper = _bezier(o, (o[0] - s * .17 * wide, ty), (i[0] + s * .22 * wide, ty), i)
        lower = _bezier(i, (i[0] + s * .10 * wide, by), (o[0] - s * .30 * wide, by), o)
        shape = _path(np.r_[upper, lower]) + "Z"
        clip = f"clip_{k}"
        rx, ry = (.30 if self.pixel else .24) * wide * size ** .5, (.36 if self.pixel else .29) * tall * size ** .5
        cx = mid[0] + look[0] * (wide / 2 - rx * .8)
        cy = (top_y + bottom_y) / 2 + look[1] * (tall / 2 - ry * .6)
        g = [f'<clipPath id="{clip}"><path d="{shape}"/></clipPath><path d="{shape}" fill="{self.white}"/><g clip-path="url(#{clip})">',
             f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{ink}"/>']
        if self.iris:
            g.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx * .84}" ry="{ry * .86}" fill="{self.iris}"/>')
            if self.shine and not self.pixel:                # light gathers in the lower half of the iris
                g.append(f'<ellipse cx="{cx}" cy="{cy + ry * .38}" rx="{rx * .62}" ry="{ry * .36}" fill="#fff" opacity=".22"/>')
            g.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx * .48}" ry="{ry * .5}" fill="{ink}"/>')
        hx, hy, hr = cx + rx * .3, cy - ry * .43, (.3 if self.pixel else .24) * rx
        g.append(f'<ellipse cx="{hx}" cy="{hy}" rx="{hr}" ry="{hr * (1 if self.pixel else 1.1)}" fill="#fdfaf2"/>')
        if self.shine:                                       # a second, smaller catch light keeps the eye from looking flat
            g.append(f'<ellipse cx="{cx - rx * .34}" cy="{cy + ry * .34}" rx="{hr * .5}" ry="{hr * .5}" fill="#fdfaf2" opacity="{1 if self.pixel else .85}"/>')
        if not self.pixel:
            g.append(f'<path d="{_path(upper + (0, 9 * u))}" stroke="{ink}" stroke-width="{13 * u}" fill="none" opacity=".18"/>')
        g.append(f'</g><path d="{_path(lower)}" stroke="{ink}" stroke-width="{4.5 * u}" fill="none" stroke-linecap="round"/>')
        n = len(upper)
        th = ((26 if self.pixel else 10) + (6 if self.pixel else 9) * np.sin(np.linspace(.6, math.pi, n))) * u
        g.append(f'<path d="{_path(np.r_[upper - np.c_[np.zeros(n), th], upper[::-1] + (0, 3 * u)])}Z" fill="{ink}"/>')
        return "".join(g) + self._lash(upper[0], s)

    def _lash(self, p, s):
        if not self.s.get("lashes", True):
            return ""
        x, y, u = *p, self.u
        return (f'<path d="M{x - s * 26 * u} {y - 22 * u}Q{x} {y - 18 * u} {x + s * 34 * u} {y - 32 * u}'
                f'Q{x + s * 16 * u} {y - 2 * u} {x - s * 8 * u} {y + 6 * u}Z" fill="{self.ink}"/>')

    def _dot(self, x, y, rx, ry, s, open_, look, size, smile, tilt):
        u, w = self.u, (34 if self.pixel else 15) * self.u
        line = f'fill="none" stroke="{self.ink}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"'
        if smile:
            return f'<path d="M{x - rx * 1.5} {y + ry * .4}Q{x} {y - ry * 1.1} {x + rx * 1.5} {y + ry * .4}" {line}/>'
        if open_ < .08:
            return f'<path d="M{x - rx * 1.5} {y + ry * .2}Q{x} {y + ry * .7} {x + rx * 1.5} {y + ry * .2}" {line}/>'
        if size > 1.1:                                       # wide eyes need a white, or the dot just looks bigger
            return (f'<ellipse cx="{x}" cy="{y}" rx="{rx * 1.9}" ry="{ry * 1.45}" fill="{self.white}" stroke="{self.ink}" stroke-width="{w * .6}"/>'
                    f'<ellipse cx="{x + look[0] * rx * .8}" cy="{y + look[1] * ry * .55}" rx="{rx * .85}" ry="{ry * .75}" fill="{self.ink}"/>')
        x, y, k = x + look[0] * rx * .7, y + look[1] * ry * .35, max(.35, open_)
        g = f'<ellipse cx="{x}" cy="{y + ry * (1 - k) * .5}" rx="{rx}" ry="{ry * k}" fill="{self.ink}"/>'
        if open_ > .8:
            g += f'<circle cx="{x + rx * .3}" cy="{y - ry * .4}" r="{rx * .28}" fill="#fff"/>'
        else:                                                # lowered lid, slanting inward when angry
            y0 = y + ry * (1 - k) * .5 - ry * k
            g += f'<path d="M{x + s * rx * 1.6} {y0 - 16 * u * tilt}L{x - s * rx * 1.6} {y0 + 16 * u * tilt}" {line}/>'
        return g

    def brow(self, k, up=0.0, turn=0.0, arch=0.0):
        """up: raise, in hundredths of an eye width. turn: degrees, + pushes the inner end down. arch: extra curve."""
        pts = self.s.get(f"brow_{k}")
        if not pts:
            return ""
        a, peak, b = (np.array(p, float) for p in pts)
        top = peak + (0, (peak[1] - (a[1] + b[1]) / 2) / 3)        # a curve stops short of its handles
        c = _bezier(a, top + (a - peak) * .35, top + (b - peak) * .35, b)
        u, n = self.u, len(c)
        c[:, 1] -= (up * 1.95 + arch * 20 * np.sin(np.linspace(0, math.pi, n))) * u
        t, m = math.radians(turn if k == "left" else -turn), c.mean(0)
        c = (c - m) @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]) + m
        th = (3 + self.s.get("brow_width", 21) * np.sin(np.linspace(0, math.pi * .86, n)) ** .8 * (1.9 if self.pixel else 1)) * u
        th = np.c_[np.zeros(n), th]
        color = self.s.get("brow_color", self.ink)
        return f'<path d="{_path(np.r_[c - th * .6, (c + th * .7)[::-1]])}Z" fill="{color}" stroke="{color}" stroke-width="{5 * u}" stroke-linejoin="round"/>'

    def mouth(self, name):
        u, (x, y), px = self.u * self.s.get("mouth_size", 1), self.s["mouth"], self.pixel
        line = f'fill="none" stroke="{self.ink if px else self.lip}" stroke-width="{34 if px else 9}" stroke-linecap="round" stroke-linejoin="round"'
        grin = "M-84 -42C-46 -22 44 -24 88 -58C100 -4 60 52 2 54C-50 56 -82 12 -84 -42Z"
        art = {
            "line": f'<path d="M-36 3Q0 -5 38 3" {line}/>',
            "rest": f'<path d="M-42 {2 - 10 * self.warm:.1f}Q2 {-4 + 36 * self.warm:.1f} 44 {2 - 12 * self.warm:.1f}" {line}/>',
            "smile": f'<path d="M-58 -12Q0 42 60 -14" {line}/>',
            "small_smile": f'<path d="M-30 -2Q4 18 36 -6" {line}/>',
            "smirk": f'<path d="M-48 10Q8 12 54 -18" {line}/>',
            "wavy": f'<path d="M-40 10Q6 -6 46 8" {line}/>',
            "frown": f'<path d="M-40 18Q2 -18 46 16" {line}/>',
            "pout": f'<path d="M-26 14Q2 -20 30 14" {line}/><path d="M-13 34Q2 41 17 34" {line} opacity="{0 if px else .45}"/>',
            "sad": f'<path d="M-38 16Q2 -10 42 14" {line}/>',
            "laugh": ('<path d="M-96 -50H100C100 44 56 84 0 84C-56 84 -96 44 -96 -50Z" fill="#8a2a22"/><path d="M-96 -50H100V-20H-96Z" fill="#f6efe2"/>'
                      '<path d="M-48 46H52V76H-48Z" fill="#d8705f"/>' if px else
                      '<path d="M-94 -46C-50 -28 50 -28 96 -50C100 34 58 84 0 84C-58 84 -96 34 -94 -46Z" fill="#4d1714"/>'
                      '<path d="M-80 -36C-40 -22 44 -22 86 -40C86 -26 82 -16 76 -10C34 4 -36 4 -70 -8Z" fill="#f6efe2"/>'
                      '<path d="M-50 50C-26 22 30 20 54 46C38 70 20 82 0 82C-20 82 -38 70 -50 50Z" fill="#d8705f"/>'
                      f'<path d="M-94 -46C-50 -28 50 -28 96 -50C100 34 58 84 0 84C-58 84 -96 34 -94 -46Z" fill="none" stroke="{self.ink}" stroke-width="7"/>'),
            "grit": f'<path d="M-50 10Q-24 -16 0 8T52 6" {line}/>',
            "o": f'<ellipse rx="{30 if px else 22}" ry="{36 if px else 28}" cy="8" fill="#6b2a24"/>',
            "small_o": f'<ellipse rx="{26 if px else 20}" ry="{26 if px else 18}" cy="4" fill="#6b2a24"/>',
            "grin": ('<path d="M-92 -48H96C96 26 54 64 -2 64C-56 64 -92 26 -92 -48Z" fill="#8a2a22"/><path d="M-92 -48H96V-12H-92Z" fill="#f6efe2"/>'
                     if px else f'<path d="{grin}" fill="#4d1714"/><path d="M-76 -37C-40 -20 44 -24 84 -52C84 -36 80 -24 74 -16C34 0 -36 0 -68 -14Z" fill="#f6efe2"/>'
                     f'<path d="M-44 28C-24 6 34 2 52 20C38 42 20 53 2 54C-18 54 -34 44 -44 28Z" fill="#d8705f"/><path d="{grin}" fill="none" stroke="{self.ink}" stroke-width="7"/>'),
        }[name]
        return f'<g transform="translate({x} {y}) scale({u})">{art}</g>'

    def draw(self, name):
        e, b, r = self.eye, self.brow, self.rest
        both = lambda **k: e("left", **k) + e("right", **k)  # noqa: E731
        # "far" gets the raised brow. Put it on the side of the parting, where hair does not cover it.
        far = self.s.get("raised_brow", "right")
        near = "left" if far == "right" else "right"
        px = self.pixel
        return {
            "idle": lambda: both(low=.08 * self.warm) + b("left", 2 * self.warm, 0, .3 * self.warm) + b("right", 2 * self.warm, 0, .3 * self.warm)
            + self.mouth("rest") + self.cheeks(),
            "blink": lambda: both(open_=0) + b("left", -4) + b("right", -4) + self.mouth("line"),
            "happy": lambda: both(smile=True) + b("left", 6, 0, .8) + b("right", 6, 0, .8) + self.mouth("smile") + self.cheeks(1.4),
            "laugh": lambda: both(smile=True, tilt=-.3) + b("left", 14, -4, 1) + b("right", 14, -4, 1) + self.mouth("laugh") + self.cheeks(1.8),
            "sad": lambda: both(open_=.78, low=.06, look=(r[0] * .3, .55), tilt=-1.2) + b("left", 10, -24, -.3) + b("right", 10, -24, -.3)
            + self.mouth("sad") + self.tear(),
            "surprised": lambda: both(open_=1.2, look=(0, 0), size=1.15) + b("left", 16, 0, .8) + b("right", 16, 0, .8) + self.mouth("o"),
            "angry": lambda: both(open_=.64, low=.12, look=(r[0] * .4, 0), tilt=1.4) + b("left", -20, 20, -1) + b("right", -20, 20, -1) + self.mouth("frown"),
            "pout": lambda: both(open_=.78, low=.04, look=(.55, .15)) + b("left", -8, 10, -.7) + b("right", -8, 10, -.7) + self.mouth("pout"),
            "oof": lambda: self._squeeze() + b("left", -12, 8) + b("right", -12, 8) + self.mouth("grit"),
            "curious": lambda: both(open_=1.12, look=(.6, -.35), size=1.12) + b(near, 6, 0, .6) + b(far, 20, -4, 1) + self.mouth("small_o"),
            "curious_up": lambda: both(open_=1.12, look=(-.1, -.6), size=1.12) + b(near, 8, 0, .6) + b(far, 22, -4, 1) + self.mouth("small_smile"),
            "skeptical": lambda: e(near, open_=.55 if px else .45, low=.08, look=(.75, .1), tilt=1) + e(far, open_=.72 if px else .62, low=.08, look=(.75, 0))
            + b(near, -20, 9, -.9) + b(far, 16, -7, .8) + self.mouth("smirk"),
            "eyeroll": lambda: both(open_=.7, low=.05, look=(.3, -.9)) + b(near, -2, 2, .4) + b(far, 18, -5, 1) + self.mouth("wavy"),
            "wink": lambda: e(near, smile=True) + e(far, 1.02, low=.1, look=(0, 0), size=1.04) + b(near, -6, 0, .6) + b(far, 18, -4, 1) + self.mouth("grin"),
        }[name]()

    def tear(self):
        """One tear under the eye on the raised-brow side; none in pixel art, where it reads as a stray pixel."""
        if self.pixel or not self.s.get("tears", True):
            return ""
        o, i, t, b = self.eyes[self.s.get("raised_brow", "right")]
        x, y, u = o[0] * .35 + i[0] * .65, b + 10 * self.u, self.u
        return (f'<path d="M{x} {y}Q{x + 16 * u} {y + 36 * u} {x + 5 * u} {y + 52 * u}Q{x - 11 * u} {y + 62 * u} {x - 15 * u} {y + 44 * u}'
                f'Q{x - 15 * u} {y + 26 * u} {x} {y}Z" fill="#a8d8f0" stroke="#4f8fb8" stroke-width="{4 * u}"/>')

    def cheeks(self, more=1.0):
        """Soft blush under the eyes, when the face file asks for it."""
        color = self.s.get("blush")
        if not color:
            return ""
        g = ""
        for o, i, t, b in self.eyes.values():
            x, y = (o[0] + i[0]) / 2, b + (b - t) * .55
            w, h = abs(i[0] - o[0]) * .42 * more ** .3, (b - t) * .2
            g += f'<ellipse cx="{x}" cy="{y}" rx="{w}" ry="{h}" fill="{color}" opacity="{.9 if self.pixel else .32 * more}"/>'
        return g

    def _squeeze(self):
        g, w = "", (36 if self.pixel else 15) * self.u
        for k, (o, i, t, b) in self.eyes.items():
            m, h = (o[1] + i[1]) / 2, (b - t) * .22
            g += (f'<path d="M{o[0] * .85 + i[0] * .15} {m - h}L{i[0] * .85 + o[0] * .15} {m}L{o[0] * .85 + i[0] * .15} {m + h}" '
                  f'fill="none" stroke="{self.ink}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')
        return g

    def holes(self):
        """Generous polygons around the measured features, so no old lash or brow survives."""
        out, u = [list(map(tuple, p)) for p in self.s.get("holes", [])], self.u
        for k, (o, i, t, b) in self.eyes.items():
            s = -1 if k == "left" else 1
            x0, x1, p = o[0] + s * 42 * u, i[0] - s * 24 * u, 30 * u
            mx = (o[0] + i[0]) / 2
            out.append([(x0, o[1] + p), (x0, o[1] - 52 * u), (o[0] * .7 + i[0] * .3, t - p), (mx, t - p * 1.2), (i[0] * .7 + o[0] * .3, t - p),
                        (x1, i[1] - p), (x1, i[1] + p), (i[0] * .7 + o[0] * .3, b + p * .7), (mx, b + p), (o[0] * .7 + i[0] * .3, b + p * .7)])
            brow = self.s.get(f"brow_{k}")
            if brow:
                (ax, ay), (px_, py), (bx, by) = brow
                w = (self.s.get("brow_width", 21) + 10) * u
                out.append([(ax + s * w, ay + w * .6), (ax + s * w * .6, ay - w), (px_, py - w), (bx - s * w * .6, by - w), (bx - s * w, by + w), (px_, py + w * 1.6)])
        x, y = self.s["mouth"]
        w, h = self.s.get("mouth_hole", (90 * u, 34 * u))
        out.append([(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)])
        return out


def _skin(raw, holes, seed):
    """Skin area by colour, flooded from a spot between the eyes, with the features filled in."""
    a = np.asarray(raw.convert("RGB")).astype(float)
    x, y = (int(v) for v in seed)
    ref = np.median(a[max(0, y - 12):y + 13, max(0, x - 12):x + 13].reshape(-1, 3), 0)
    tone, light = a / (a.sum(2, keepdims=True) + 1), a.sum(2) / ref.sum()
    near = (np.abs(tone - ref / ref.sum()).sum(2) < .16) & (light > .62) & (light < 1.35)
    near |= faceplate._mask(raw.size, holes)
    im = Image.fromarray((near * 255).astype(np.uint8)).copy()
    im.putpixel((x, y), 255)
    ImageDraw.floodfill(im, (x, y), 128)
    return np.asarray(im) == 128


def to_snapshot(view, width, size, picture_size):
    """2 x 3 matrix from pixels of a picture taken with render.py --face (or edited from one) to pixels of the face snapshot.

    view: face_view.json, {"center": [y, z], "scale": camera width, "size": pixels}. width and size: FACE_WIDTH and the
    snapshot's pixels. Both cameras look straight at the face (azimuth 0, elevation 0), so the map is a scale and a shift:
    snapshot = k * close + shift, k = (scale / picture) / (width / size). For scale .36 at 800 px and width .2 at 1000 px,
    k = 2.25 and shift = -400 when both centres are the same.
    """
    k = (view["scale"] / picture_size) / (width / size)
    (cy, cz), (sy, sz) = view["center"], view.get("snapshot_center", view["center"])
    # image x grows to the character's right (-y seen from the front), image y grows downward (-z)
    dx = size / 2 - k * picture_size / 2 + (sy - cy) / width * size * -1
    dy = size / 2 - k * picture_size / 2 + (cz - sz) / width * size
    return np.array([[k, 0, dx], [0, k, dy]], float)


def _fit(picture, raw, guess, stable):
    """Refine the map with an image match on the parts that should not change (outline of face and hair). Falls back to guess."""
    import cv2
    n = raw.size[0]
    src = np.asarray(picture.convert("L"), np.float32)
    dst = np.asarray(raw.convert("L"), np.float32)
    first = cv2.warpAffine(src, guess, (n, n), flags=cv2.INTER_LINEAR)
    small = 400 / n
    a, b = (cv2.GaussianBlur(cv2.resize(x, None, fx=small, fy=small, interpolation=cv2.INTER_AREA), (0, 0), 1.5) for x in (first, dst))
    mask = cv2.resize(stable.astype(np.uint8) * 255, a.shape[::-1], interpolation=cv2.INTER_NEAREST)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        _, warp = cv2.findTransformECC(b, a, warp, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), mask, 5)
    except cv2.error:
        return guess, "image match failed, used the camera map"
    warp[:, 2] /= small
    lin, shift = warp[:, :2], np.hypot(*warp[:, 2])
    if abs(np.linalg.det(lin) - 1) > .12 or shift > .08 * n or abs(lin[0, 1]) > .1:
        return guess, "image match disagreed with the camera map, used the camera map"
    full = np.vstack([warp, (0, 0, 1)])
    return (np.linalg.inv(full) @ np.vstack([guess, (0, 0, 1)]))[:2], f"matched, moved {shift:.1f} px"


def face_region(snapshot, seed, steep=3.0):
    """The face itself, from the depth map render.py --snapshot writes beside the snapshot: the surface reached from a point between
    the eyes without crossing a step in depth. Hair in front of the forehead and the neck behind the chin lie past such steps.
    None when there is no depth map."""
    import cv2
    path = Path(snapshot).with_name(Path(snapshot).stem + "_depth.png")
    if not path.exists():
        return None
    info = json.loads(path.with_suffix(".json").read_text())
    raw = np.asarray(Image.open(path)).astype(np.float32)
    cells, n = raw.shape[0], Image.open(snapshot).size[0]
    depth = np.where(raw > 0, (raw - 1) / 65000 * (info["far"] - info["near"]), 99).astype(np.float32)
    step = steep * info["width"] / cells                    # a few cells' worth of slope; more is a step
    mask = np.zeros((cells + 2, cells + 2), np.uint8)
    at = (min(cells - 1, int(seed[0] * cells / n)), min(cells - 1, int(seed[1] * cells / n)))
    cv2.floodFill(depth.copy(), mask, at, 0, step, step, 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    face = mask[1:-1, 1:-1] > 0
    face = cv2.morphologyEx(face.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    return cv2.resize(face * 255, (n, n), interpolation=cv2.INTER_LINEAR) > 127


def adopt(snapshot, spec, pictures, out, view=None, width=None, region="features", grow=1.0):
    """Turn face pictures from an image model into decals that cover the baked face completely.

    pictures: {expression: path}, either in the snapshot's own framing or taken with render.py --face (then give view, the
    face_view.json written next to them, and width, FACE_WIDTH). The masks come from face.json and the snapshot, never from the
    picture's colours, so dark eyes, open mouths, hair and background in the picture cannot open holes or leak in.

    region "features": eyes, brows and mouth, with a margin, plus whatever the picture changed near them.
    "skin": the whole face, for pictures that add blush or reshape the cheeks.
    """
    import cv2
    spec = json.loads(Path(spec).read_text()) if not isinstance(spec, dict) else spec
    out = Path(out)
    (out / "work").mkdir(parents=True, exist_ok=True)
    raw, face = Image.open(snapshot).convert("RGB"), Face(spec)
    n = raw.size[0]
    holes = face.holes()
    seed = spec.get("skin_at", ((face.eyes["left"][1][0] + face.eyes["right"][1][0]) / 2, (face.eyes["left"][1][1] + face.eyes["right"][1][1]) / 2))
    skin = faceplate._mask(raw.size, [spec["outline"]]) if spec.get("outline") else _skin(raw, holes, seed)
    shape = face_region(snapshot, seed)
    if shape is None:
        print("WARNING no depth map beside the snapshot, so the face is told apart by colour only; hair or neck may take paint."
              " Take the snapshot again with render.py --snapshot")
    plate = np.asarray(Image.open(faceplate.clean(snapshot, out / "work" / "plate.png", holes, skin, spec.get("dark", 440))))[..., :3].astype(float)
    eye = np.mean([np.linalg.norm(i - o) for o, i, *_ in face.eyes.values()])
    disk = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(r) + 1,) * 2)  # noqa: E731
    feat = faceplate._mask(raw.size, holes).astype(np.uint8)
    near = cv2.dilate(feat, disk(.55 * eye * grow)) > 0
    inside = cv2.erode(skin.astype(np.uint8), disk(.03 * eye)) > 0
    stable = (cv2.dilate(skin.astype(np.uint8), disk(.25 * eye)) > 0) & ~(cv2.dilate(feat, disk(.25 * eye)) > 0)
    rawf, report = np.asarray(raw).astype(float), []
    for name, path in pictures.items():
        pic = Image.open(path).convert("RGB")
        guess = to_snapshot(view, width, n, pic.size[0]) if view else np.array([[n / pic.size[0], 0, 0], [0, n / pic.size[1], 0]])
        m, how = _fit(pic, raw, guess, stable)
        art = cv2.warpAffine(np.asarray(pic), m, (n, n), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(float)
        ring = inside & (cv2.dilate(near.astype(np.uint8), disk(.12 * eye)) > 0) & ~near
        gain = np.median(plate[ring], 0) / np.maximum(np.median(art[ring], 0), 1) if ring.sum() > 200 else np.ones(3)
        art = np.clip(art * gain, 0, 255)                    # the picture's skin tone drifts; match it to the model's
        if region == "skin":
            keep = inside
        else:                                                # where the picture differs from clean skin, near the features
            changed = (np.abs(art - plate).sum(2) > 60) & inside & (cv2.dilate(feat, disk(1.1 * eye * grow)) > 0)
            changed = cv2.morphologyEx(changed.astype(np.uint8), cv2.MORPH_OPEN, disk(.02 * eye))
            keep = (near | (cv2.dilate(changed, disk(.06 * eye)) > 0)) & inside
        soft = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), .04 * eye)
        alpha = np.maximum(soft, cv2.erode(keep.astype(np.uint8), disk(.06 * eye)).astype(np.float32))
        alpha[feat > 0] = 1                                  # every old feature is covered, whatever the picture does there
        alpha *= skin
        if shape is not None:                                # only the face surface: nothing on hair in front of it or the neck behind
            alpha *= cv2.GaussianBlur(shape.astype(np.float32), (0, 0), .015 * eye)
        color = np.where(alpha[..., None] > 0, art, plate)
        result = Image.fromarray(np.dstack([color, alpha * 255]).clip(0, 255).astype(np.uint8), "RGBA")
        for prefix in ("", "px_"):                           # a painted face has no bolder variant; pixel art uses the same
            result.save(out / f"{prefix}{name}.png")
        seen = Image.fromarray(rawf.astype(np.uint8)).convert("RGBA")
        seen.alpha_composite(result)
        report.append((name, how, seen))
    tile = 360
    show = Image.new("RGB", (min(6, len(report)) * tile, math.ceil(len(report) / 6) * tile), "#888")
    for i, (name, how, seen) in enumerate(report):
        im = seen.convert("RGB").resize((tile, tile), Image.LANCZOS)
        ImageDraw.Draw(im).text((6, 6), name, fill="#fff", stroke_width=2, stroke_fill="#000")
        show.paste(im, (i % 6 * tile, i // 6 * tile))
        print(f"{name}: {how}")
    show.save(out / "work" / "preview.png")
    return out / "work" / "preview.png"


def grid(path):
    im = Image.open(path).convert("RGB")
    d, n = ImageDraw.Draw(im), im.size[0]
    for v in range(0, n, 50):
        big = v % 100 == 0
        for p in (((v, 0), (v, n)), ((0, v), (n, v))):
            d.line(p, fill="#00d0ff" if big else "#3f7f90", width=2 if big else 1)
        if big and v:
            for p in ((v + 3, 2), (v + 3, n // 2 + 2), (3, v + 2), (n // 2 + 3, v + 2)):
                d.text(p, str(v), fill="#ffee00", stroke_width=2, stroke_fill="#000")
    out = Path(path).with_name(Path(path).stem + "_grid.png")
    im.save(out)
    return out


def hair_in_front(raw, holes, face, dark=440):
    """Hair from the snapshot that crosses into the areas being redrawn, as a mask: dark, joined to dark hair outside them, and thick.

    Old brows and lashes are dark too, but thin, and the eye openings themselves are left out, so they are still replaced.
    """
    import cv2
    a = np.asarray(raw).astype(int)
    black = (a.sum(2) < dark).astype(np.uint8)
    inside = faceplate._mask(raw.size, holes).astype(np.uint8)
    eye_w = np.mean([np.linalg.norm(np.subtract(i, o)) for o, i, *_ in face.eyes.values()])
    r = max(2, int(eye_w * .085))                            # brows and lashes are thinner than this, a lock of hair is not
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    thick = cv2.morphologyEx(black, cv2.MORPH_OPEN, disk)
    reach = cv2.dilate(inside, disk, iterations=2)
    count, label = cv2.connectedComponents(thick * reach)
    outside = (reach > 0) & (inside == 0) & (thick > 0)
    keep = np.isin(label, np.unique(label[outside])) & (label > 0) & (inside > 0)
    keep = cv2.dilate(keep.astype(np.uint8), disk) & black & inside   # thick parts back to their own edges
    for o, i, t, b in face.eyes.values():                    # the old eyes, lashes included, are always redrawn
        cx, cy = (o[0] + i[0]) / 2, (t + b) / 2
        cv2.ellipse(keep, (int(cx), int(cy)), (int(abs(i[0] - o[0]) * .66), int((b - t) * .78)), 0, 0, 360, 0, -1)
    return keep > 0


def make(snapshot, spec, out, names=NAMES):
    """Write name.png and px_name.png for every expression. Returns the preview sheet to look at."""
    spec = json.loads(Path(spec).read_text()) if not isinstance(spec, dict) else spec
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw, face = Image.open(snapshot).convert("RGB"), Face(spec)
    if raw.size[0] != raw.size[1]:
        raise ValueError("the snapshot must be square")
    holes = face.holes()
    seed = spec.get("skin_at", ((face.eyes["left"][1][0] + face.eyes["right"][1][0]) / 2, (face.eyes["left"][1][1] + face.eyes["right"][1][1]) / 2))
    area = spec.get("outline") or _skin(raw, holes, seed)
    work = out / "work"                                      # not read as expressions
    work.mkdir(exist_ok=True)
    plate = Image.open(faceplate.clean(snapshot, work / "plate.png", holes, area, spec.get("dark", 440)))
    front = None
    if spec.get("hair_over", True):
        mask = hair_in_front(raw, holes, face, spec.get("dark", 440))
        if mask.any():
            front = np.dstack([np.asarray(raw), mask * 255]).astype(np.uint8)
            Image.fromarray(front, "RGBA").save(work / "hair_in_front.png")
    n, tile = raw.size[0], 360
    total = len(names) + 1
    show = Image.new("RGB", (6 * tile, 2 * math.ceil(total / 6) * tile), "#888")
    for r, pixel in enumerate((False, True)):
        face = Face(spec, pixel)
        for i, name in enumerate(("clean",) + tuple(names)):
            art = "" if name == "clean" else face.draw(name)
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n}" height="{n}">{art}</svg>'
            top = Image.open(io.BytesIO(svg2png(bytestring=svg.encode()))).convert("RGBA")
            full = np.array(Image.alpha_composite(plate, top))
            if front is not None:                            # bangs stay over eyes and brows, as in the picture
                full = np.array(Image.alpha_composite(Image.fromarray(full), Image.fromarray(front, "RGBA")))
            if name == "idle" and spec.get("keep_idle") and not pixel:
                full[..., 3] = 0
            hidden = full[..., 3] == 0                       # keep skin colour under clear pixels, or edges turn dark
            full[hidden, :3] = np.asarray(plate)[hidden, :3]
            full = Image.fromarray(full)
            if name != "clean":
                full.save(out / f"{'px_' if pixel else ''}{name}.png")
            seen = raw.convert("RGBA")
            seen.alpha_composite(full)
            seen = seen.convert("RGB").resize((tile, tile), Image.LANCZOS)
            ImageDraw.Draw(seen).text((6, 6), name, fill="#fff", stroke_width=2, stroke_fill="#000")
            show.paste(seen, (i % 6 * tile, (i // 6 + r * math.ceil(total / 6)) * tile))
    show.save(work / "preview.png")
    return work / "preview.png"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("grid", "draw", "adopt"))
    ap.add_argument("snapshot")
    ap.add_argument("spec", nargs="?")
    ap.add_argument("pictures", nargs="?", help="adopt: folder of expression pictures named idle.png, happy.png, ...")
    ap.add_argument("out", nargs="?", default="expressions")
    ap.add_argument("--view", help="adopt: face_view.json from render.py --face, when the pictures were edited from those close-ups")
    ap.add_argument("--width", type=float, help="adopt: FACE_WIDTH; read from face_view.json when left out")
    ap.add_argument("--region", choices=("features", "skin"), default="features")
    ap.add_argument("--grow", type=float, default=1.0, help="adopt: widen the area taken from the pictures, for much larger new eyes")
    a = ap.parse_args()
    if a.mode != "grid" and not a.spec:
        ap.error(f"{a.mode} needs face.json")
    if a.mode == "adopt":
        if not a.pictures:
            ap.error("adopt needs a folder of pictures")
        if a.pictures and a.out == "expressions" and Path(a.pictures).resolve() == Path(a.out).resolve():
            ap.error("write to another folder than the pictures")
        view = json.loads(Path(a.view).read_text()) if a.view else None
        width = a.width or (view or {}).get("snapshot_width")
        if view and not width:
            ap.error("give --width, the character's FACE_WIDTH")
        pics = {p.stem: p for p in sorted(Path(a.pictures).glob("*.png")) if not p.stem.startswith(("px_", "face_view"))}
        pics = {k[5:] if k.startswith("face_") else k: p for k, p in pics.items()}
        print("wrote", adopt(a.snapshot, a.spec, pics, a.out, view, width, a.region, a.grow))
    else:
        print("wrote", grid(a.snapshot) if a.mode == "grid" else make(a.snapshot, a.spec, a.pictures or a.out))   # draw: the third name is the output
