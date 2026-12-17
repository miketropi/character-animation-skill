"""Star Girl: the showcase character, with her own drawn face, three hairstyles and three outfits.

Character design (c) Bina, used with permission. It is NOT covered by this repository's MIT licence:
see the licence section of the README. To start your own character, copy example_character.py instead.
"""
import math
from pathlib import Path

import numpy as np

from charkit import Character, Vector       # charkit loads bpy, which provides mathutils
from svgpng import svg2png

WARDROBE = {
    "hair": ["pigtails", "loose", "ponytail"],
    "top": ["star", "bear", "stripes"],
    "bottom": ["jeans", "culottes", "shorts"],
    "bag": ["backpack"],
}
SKIN, INK, LIP = "#f8dcc4", "#0a0a0a", "#8f3a2c"


# ------------------------------------------------------------------ 2D drawings

def _png(body, path):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">{body}</svg>'
    svg2png(bytestring=svg.encode(), write_to=str(path), output_width=1000, output_height=1000)
    return path


def _stroke(width, color=INK):
    return f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" fill="none"'


def _eye(x, side, white, pupil, shift, pixel, lid=True):
    (rx, ry), (px, py) = white, pupil
    s = (f'<ellipse cx="{x}" cy="655" rx="{rx}" ry="{ry}" fill="#fff"/>'
         f'<ellipse cx="{x + shift}" cy="{662 if pixel else 655}" rx="{px}" ry="{py}" fill="{INK}"/>')
    if pixel:
        return s + (f'<path d="M{x - rx + 12} 592Q{x} {655 - ry * 1.42} {x + rx - 12} 592" {_stroke(24)}/>' if lid else "")
    if lid:
        s += f'<path d="M{x - rx} 640A{rx} {ry} 0 0 1 {x + rx} 640M{x + side * rx} 637l{side * 34} -16" {_stroke(11)}/>'
        for a, b in ((-.55, -.86), (0, -1), (.55, -.86)):
            s += f'<path d="M{x + a * rx} {655 + b * ry}l{a * 26} {b * 26}" {_stroke(8)}/>'
    return s + "".join(f'<circle cx="{x + a * rx}" cy="{671 + ry * .87}" r="5" fill="{INK}"/>' for a in (-.5, .5))


def make_faces(folder, pixel=False):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    left, right = (330, 670) if pixel else (335, 665)
    pair = ((left, -1), (right, 1))
    w = 34 if pixel else 15

    def eyes(white, pupil, shift, lid=True):
        return "".join(_eye(x, s, white, pupil, shift(s), pixel, lid) for x, s in pair)

    def brows(y):
        return "".join(f'<ellipse cx="{x - s * 15}" cy="{y}" rx="22" ry="11" fill="{INK}"/>' for x, s in pair)

    def scowl():
        return "".join(f'<path d="M{x + s * 135} 500H{x - s * 135}V650L{x + s * 135} 570Z" fill="{SKIN}"/>'
                       f'<path d="M{x - s * 92} 632L{x + s * 92} 572" {_stroke(44 if pixel else 15)}/>'
                       + ("" if pixel else f'<path d="M{x - s * 68} 592L{x + s * 60} 532" {_stroke(24)}/>') for x, s in pair)

    lip = LIP if pixel else "#c9764f"
    small = f'<path d="M470 808H530" {_stroke(30, LIP)}/>' if pixel else f'<path d="M478 795Q500 778 522 795" {_stroke(9, lip)}/>'
    base = eyes((94, 100) if pixel else (92, 90), (52, 74) if pixel else (46, 74), lambda s: 32)
    parts = {
        "idle": base + brows(515) * (not pixel) + small,
        "blink": "".join(f'<path d="M{x - 82} 665Q{x} {680 if pixel else 728} {x + 82} 665" {_stroke(w)}/>' for x, _ in pair)
                 + brows(530) * (not pixel) + small,
        "happy": "".join(f'<path d="M{x - 80} 690Q{x} 590 {x + 80} 690" {_stroke(w)}/>' for x, _ in pair) + brows(500) * (not pixel)
                 + f'<path d="M440 782H560Q550 850 500 850Q450 850 440 782Z" fill="{LIP}"/>',
        "surprised": eyes((112, 122) if pixel else (104, 112), (36, 42) if pixel else (26, 32), lambda s: 0, lid=not pixel)
                     + (f'<path d="M{left - 45} 478H{left + 45}M{right - 45} 478H{right + 45}" {_stroke(32)}/>' if pixel else brows(478))
                     + '<ellipse cx="500" cy="815" rx="32" ry="42" fill="#7c2323"/>',
        # the skin-coloured wedge cuts the top of the eyes, then the thick brow sits on its edge
        "angry": eyes((94, 100) if pixel else (92, 90), (50, 66) if pixel else (42, 66), lambda s: -s * 15, lid=False) + scowl()
                 + f'<path d="M458 815Q500 775 542 815" {_stroke(32 if pixel else 13, LIP)}/>',
        "curious": eyes((106, 112) if pixel else (102, 106), (50, 66) if pixel else (40, 58), lambda s: 34, lid=not pixel)
                   + (f'<path d="M{left - 45} 515H{left + 45}M{right - 45} 470H{right + 45}" {_stroke(32)}/>' if pixel else
                      f'<ellipse cx="{left + 15}" cy="508" rx="22" ry="11" fill="{INK}"/><ellipse cx="{right - 15}" cy="462" rx="24" ry="11" fill="{INK}"/>')
                   + '<ellipse cx="500" cy="806" rx="20" ry="22" fill="#7c2323"/>',
        "skeptical": eyes((94, 92) if pixel else (92, 84), (48, 60) if pixel else (42, 60), lambda s: 34, lid=False)
                     + "".join(f'<rect x="{x - 125}" y="535" width="250" height="108" fill="{SKIN}"/><path d="M{x - 96} 643H{x + 96}" {_stroke(32 if pixel else 13)}/>'
                               for x, _ in pair)
                     + f'<path d="M{left - 45} 582L{left + 50} 602M{right - 50} 512L{right + 45} 502" {_stroke(32 if pixel else 17)}/>'
                     + f'<path d="M452 812Q505 812 552 784" {_stroke(30 if pixel else 11, LIP)}/>',
        "wink": f'<path d="M{left - 80} 690Q{left} 590 {left + 80} 690" {_stroke(w)}/>'
                + _eye(right, 1, (94, 100) if pixel else (92, 92), (52, 74) if pixel else (46, 72), 0, pixel)
                + (brows(500) * (not pixel)) + f'<path d="M428 772H572Q562 862 500 862Q438 862 428 772Z" fill="{LIP}"/>'
                + '<path d="M428 772H572L567 800H433Z" fill="#fff"/>',
        "oof": "".join(f'<path d="M{x + s * 65} 600L{x - s * 52} 660L{x + s * 65} 720" {_stroke(w + 2)}/>' for x, s in pair)
               + brows(540) * (not pixel) + f'<path d="M462 808Q482 790 500 808T538 808" {_stroke(w, LIP)}/>',
    }
    blush = "".join(f'<ellipse cx="{x}" cy="{782 if pixel else 765}" rx="{62 if pixel else 120}" ry="{24 if pixel else 62}" '
                    f'fill="{"#e9a183" if pixel else "url(#g)"}"/>' for x in ((235, 765) if pixel else (255, 745)))
    glow = ('<defs><radialGradient id="g"><stop offset="0" stop-color="#ee9a78" stop-opacity=".6"/>'
            '<stop offset="1" stop-color="#ee9a78" stop-opacity="0"/></radialGradient></defs>')
    nose = "" if pixel else '<ellipse cx="500" cy="722" rx="17" ry="12" fill="#dd8a60"/>'
    back = f'{glow}<rect width="1000" height="1000" fill="{SKIN}"/>{blush}'
    out = {k: _png(back + v + nose, folder / f"star_{'px_' if pixel else ''}{k}.png") for k, v in parts.items()}
    build.mask = _png(_hairline(), folder / "star_hairline.png")
    return out


def _hairline():
    """Opaque where there is hair. The hole is the face opening, with a side parting and swept fringe."""
    def p(y, z):
        return f"{(y + .15) / .3 * 1000:.0f} {(1 - (z - .7) / .3) * 1000:.0f}"
    hole = (f"M{p(-.04, .908)}C{p(-.02, .885)} {p(.02, .868)} {p(.05, .866)}L{p(.046, .872)}Q{p(.08, .862)} {p(.098, .846)}"
            f"C{p(.104, .8)} {p(.1, .76)} {p(.075, .735)}L{p(.06, .69)}L{p(-.06, .69)}L{p(-.075, .735)}"
            f"C{p(-.102, .76)} {p(-.106, .8)} {p(-.098, .84)}C{p(-.075, .86)} {p(-.05, .885)} {p(-.04, .908)}Z")
    return f'<path fill-rule="evenodd" d="M0 0H1000V1000H0Z{hole}" fill="#fff"/>'


# ------------------------------------------------------------------ 3D model

PROFILE = [(1.0, .012), (.994, .04), (.98, .074), (.955, .105), (.92, .129), (.88, .142), (.84, .148), (.79, .15),
           (.755, .148), (.735, .147), (.718, .155)]          # bob silhouette: height, radius


def _radius(z):
    return float(np.interp(-z, [-p[0] for p in PROFILE], [p[1] for p in PROFILE]))


def _uv(v):
    return (v.y + .15) / .3, (v.z - .7) / .3


def _bob(c, name, keep=lambda p: True, n=120):
    """Hair shell. The front half uses the hairline mask, the back half is plain."""
    zs = np.linspace(PROFILE[0][0], PROFILE[-1][0], 60)
    rs = np.array([_radius(z) for z in zs])
    k = np.hanning(9) / np.hanning(9).sum()
    rs[6:] = np.convolve(np.pad(rs, 4, mode="edge"), k, "valid")[6:]
    rings = []
    for z, r in zip(zs, rs):
        tip = max(0, (.76 - z) / .042)                        # zigzag the lower edge
        rings.append([Vector((-.01 + .84 * r * math.cos(q), r * math.sin(q),
                              z + tip * (.026 * abs((i * 9 / n) % 1 - .5) - .004)))
                      for i, q in enumerate(np.linspace(0, 2 * math.pi, n, endpoint=False))])
    verts, faces = c._rings(rings, caps=False)
    faces = [f for f in faces + [tuple(range(n))[::-1]] if all(keep(verts[i]) for i in f)]
    front = [f for f in faces if all(verts[i].x > .012 for i in f)]
    rest = set(front)
    c.mesh(f"{name}_front", verts, front, "hair_front", "Head", uv=_uv)
    c.mesh(f"{name}_back", verts, [f for f in faces if f not in rest], "hair", "Head")


def _on_bob(y, z):
    """Point and normal on the front of the hair, for clips."""
    x = .84 * math.sqrt(max(_radius(z) ** 2 - y * y, 0))
    return Vector((x - .01, y, z)), Vector((x / .84 ** 2, y, (z - .83) * .55)).normalized()


def _star_points(radius, tilt, inner=.53):
    return [(math.cos(a) * r, math.sin(a) * r) for i in range(10)
            for a, r in [(math.pi / 2 + i * math.pi / 5 + tilt, radius * (1 if i % 2 == 0 else inner))]]


def _flat_star(c, name, at, normal, radius):
    up = (Vector((0, 0, 1)) - normal * normal.z).normalized()
    side = up.cross(normal)
    ring = [side * a + up * b for a, b in _star_points(radius, .15)]
    verts = [at + p - normal * .012 for p in ring] + [at + p + normal * .004 for p in ring] + [at + normal * .004]
    faces = [(i, (i + 1) % 10, (i + 1) % 10 + 10, i + 10) for i in range(10)] + [(i + 10, (i + 1) % 10 + 10, 20) for i in range(10)]
    c.mesh(name, verts, faces, "star", "Head", smooth_shade=False)


def _ring(c, name, at, normal, size, thick, mat):
    n = Vector(normal).normalized()
    up = Vector((0, 0, 1)) - n * n.z
    up = up.normalized() if up.length > .05 else Vector((1, 0, 0))
    side = up.cross(n)
    rings = []
    for q in np.linspace(0, 2 * math.pi, 25):
        d = side * math.cos(q) * size[0] + up * math.sin(q) * size[1]
        e = d.normalized()
        rings.append([at + d + (e * math.cos(s) + n * math.sin(s)) * thick for s in np.linspace(0, 2 * math.pi, 10, endpoint=False)])
    c.mesh(name, *c._rings(rings, caps=False), mat, "Head")


def _print_on(c, shirt, name, outline, center, mat, weights, lift=.0035, steps=10):
    """Lay a flat outline on the shirt by projecting it from the front, so no part sinks in."""
    def at(u, v):
        hit, loc, _, _ = shirt.ray_cast(Vector((1, center[0] + u, center[1] + v)), Vector((-1, 0, 0)), distance=2)
        if not hit:
            raise ValueError(f"{name}: the outline leaves the shirt")
        return Vector((loc.x + lift, center[0] + u, center[1] + v))
    edge = [(a[0] * (1 - t) + b[0] * t, a[1] * (1 - t) + b[1] * t)
            for a, b in zip(outline, outline[1:] + outline[:1]) for t in np.linspace(0, 1, 6, endpoint=False)]
    m = len(edge)
    verts = [at(0, 0)] + [at(u * k / steps, v * k / steps) for k in range(1, steps + 1) for u, v in edge]
    faces = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)]
    faces += [(1 + k * m + i, 1 + (k + 1) * m + i, 1 + (k + 1) * m + (i + 1) % m, 1 + k * m + (i + 1) % m)
              for k in range(steps - 1) for i in range(m)]
    c.mesh(name, verts, faces, mat, weights)


def _oval(rx, ry, n=10):
    return [(rx * math.cos(a), ry * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def build(faces, pixel=False):
    c = Character(extra_bones=[("L_Tail", "Head", (-.012, .088, .965), (-.012, .12, 1.04)),
                               ("R_Tail", "Head", (-.012, -.088, .965), (-.012, -.12, 1.04))])
    edge = .82 if pixel else .75
    for name, color, shade, rim in (
            ("skin", SKIN, "#eebf9d", None), ("hair", INK, None, None), ("black", "#1d1d1f", None, "#38383c"),
            ("cuff", "#2e2e31", None, None), ("star", "#f8dc6e", None, None), ("jean", "#96a8b6", "#6f8594", "#8497a5"),
            ("jean_far", "#8799a8", "#6f8594", "#788b9a"), ("hem", "#b2c0ca", "#94a6b3", None), ("red", "#9b3334", "#7d2629", None),
            ("white", "#ffffff", "#dfe3e8", None), ("sole", "#a8302f", None, None), ("sage", "#7fa58a", None, "#6b9077"),
            ("cream", "#f3e6cf", None, "#dfcfb4"), ("mustard", "#e0a93f", "#b98529", "#c8922f"),
            ("mustard_far", "#cf9934", "#b98529", "#b98529"), ("rust", "#c65f46", None, None),
            ("navy", "#3d4f74", "#2d3b59", "#33435f"), ("navy_far", "#354666", "#2d3b59", "#2d3b59")):
        c.material(name, color, shade, rim, rim_at=edge)
    c.material("hair_front", INK, mask=build.mask)
    c.load_faces(faces)
    sides = (("L", 1), ("R", -1))

    # --- body, always worn
    c.part("base", "body")
    c.ball("face", (0, 0, .846), (.107, .114, .108), "face", "Head", uv=_uv, n=64)
    c.tube("neck", [(0, 0, .67), (-.022, 0, .765)], [.024, .021], "skin", c.by_height((.73, "Head"), (.69, "Neck")))
    for s, k in sides:
        c.ball(f"{s}_ear", (.018, k * .149, .803), (.018, .02, .028), "skin", "Head")
        c.ball(f"{s}_earring", (.03, k * .156, .773), .0085, "sole", "Head")
        wrist = c.joint(f"{s}_Hand")
        along = (wrist - c.joint(f"{s}_Forearm")).normalized()
        c.ball(f"{s}_palm", wrist + along * .02, (.014, .018, .022), "skin", f"{s}_Hand")
        for j, off in enumerate((-.011, -.0035, .004, .0115)):
            p = wrist + along * .032 + Vector((off, 0, 0))
            c.tube(f"{s}_finger{j}", [p, p + along * .012, p + along * .024], [.0075, .0078, .004], "skin", f"{s}_Hand", n=12, sub=3)
        p = wrist + along * .012 + Vector((.014, 0, 0))
        c.tube(f"{s}_thumb", [p, p + Vector((.008, 0, -.012)), p + Vector((.009, 0, -.022))], [.0085, .0085, .004], "skin", f"{s}_Hand", n=12, sub=3)
        leg = c.by_height((.46, "Hip"), (.40, f"{s}_Thigh"), (.275, f"{s}_Thigh"), (.21, f"{s}_Calf"), (0, f"{s}_Calf"))
        c.tube(f"{s}_leg", [(0, k * .04, .43), (0, k * .046, .24), (0, k * .05, .05)], [.035, .03, .024], "skin", leg)
        c.tube(f"{s}_sock", [(0, k * .048, .13), (0, k * .05, .09), (0, k * .05, .045)], [.035, .033, .032], "white", f"{s}_Calf")
        c.ball(f"{s}_shoe", (.036, k * .054, .028), (.08, .043, .034), "white", f"{s}_Foot")
        c.ball(f"{s}_sole", (.036, k * .054, .006), (.083, .046, .014), "sole", f"{s}_Foot")
        c.ball(f"{s}_strap", (.056, k * .054, .031), (.016, .0445, .034), "sole", f"{s}_Foot")

    # --- hair
    for style in WARDROBE["hair"]:
        c.part("hair", style)
        if style == "ponytail":                               # hair pulled up: lose the bob, keep the side locks
            def keep(p):
                if p.x > .012:
                    return p.z > .768 + .05 * min(max((abs(p.y) - .098) / .04, 0), 1)
                return p.z > .818 - .03 * min(1, max(0, -p.x / .1))
            _bob(c, style, keep)
            c.ball("ponytail_nape", (-.035, 0, .825), (.078, .112, .085), "hair", "Head")
        else:
            _bob(c, style)
            c.ball(f"{style}_nape", (-.04, 0, .8), (.075, .125, .09), "hair", "Head")
        at, n = _on_bob(.078, .897)
        _flat_star(c, f"{style}_clip", at, n, .024)
        at, n = _on_bob(-.084, .868)
        _ring(c, f"{style}_oval", at + n * .002, n, (.009, .013), .0045, "red")
    c.part("hair", "pigtails")
    for s, k in sides:
        root, up = Vector((-.012, k * .088, .965)), Vector((0, k * .55, .83)).normalized()
        for j in (0, 1):
            _ring(c, f"{s}_tie{j}", root + up * j * .009, up, (.017, .017), .0055, "sole")
        for j, (a, length, w) in enumerate(((.25, .1, .021), (-.45, .066, .015), (1.05, .07, .014))):
            d, q = Vector((0, math.sin(a) * k, math.cos(a))), root + up * .006
            ts = np.linspace(0, 1, 11)
            c.tube(f"{s}_tuft{j}", [q + d * length * t for t in ts],
                   [max(.001, .35 * w * (1 - t) ** 2 + 1.18 * w * math.sin(math.pi * t ** .85) ** .8) for t in ts],
                   "hair", f"{s}_Tail", n=20)
    c.part("hair", "ponytail")
    root, d = Vector((-.03, .086, .957)), Vector((-.25, .55, .8)).normalized()
    for j in (0, 1):
        _ring(c, f"scrunchie{j}", root + d * j * .011, d, (.026, .026), .0095, "sole")
    c.tube("ponytail_tail", [root, root + d * .04] + [root + Vector(v) for v in
           ((-.035, .085, .055), (-.045, .112, -.01), (-.04, .112, -.09), (-.03, .135, -.15))],
           [.02, .036, .042, .04, .028, .001], "hair", "L_Tail")

    # --- tops: one cut, three looks
    spine = c.by_height((.64, "Spine2"), (.58, "Spine2"), (.51, "Spine1"), (.45, "Hip"))
    for style, mat, cuff in (("star", "black", "cuff"), ("bear", "sage", "sage"), ("stripes", "cream", "cream")):
        c.part("top", style)
        shirt = c.tube(f"{style}_torso", [(0, 0, .477), (0, 0, .53), (-.002, 0, .6), (-.004, 0, .65), (-.004, 0, .685)],
                       [(.074, .097), (.075, .095), (.063, .08), (.048, .062), (.026, .032)], mat, spine, n=40)
        c.tube(f"{style}_tee", [(0, 0, .495), (0, 0, .463)], [(.069, .092), (.07, .093)], "white", spine, sub=4)
        for s, k in sides:
            sh, h = c.joint(f"{s}_Upperarm"), c.joint(f"{s}_Hand")
            sh = sh - Vector((0, k * .014, .004))
            w = c.arm_weights(s)
            c.tube(f"{style}_{s}_sleeve", [sh, sh.lerp(h, .3), sh.lerp(h, .62), sh.lerp(h, .86), sh.lerp(h, .97)],
                   [.036, .038, .043, .041, .026], mat, w)
            c.ball(f"{style}_{s}_shoulder", sh, .037, mat, f"{s}_Clavicle")
            c.tube(f"{style}_{s}_cuff", [sh.lerp(h, .94), sh.lerp(h, 1.02)], [.026, .024], cuff, f"{s}_Forearm", sub=3)
            if style == "stripes":
                for j, t in enumerate((.5, .74)):
                    p, a = sh.lerp(h, t), (h - sh).normalized()
                    c.tube(f"stripe_{s}{j}", [p - a * .008, p + a * .008], [.0442, .0442], "rust", w, sub=3)
        if style == "star":
            _print_on(c, shirt, "chest_star", _star_points(.04, .15), (-.008, .59), "star", spine)
        elif style == "bear":
            big = 1.35 if pixel else 1.1
            for nm, y, z, rx, ry, m, lift in (("ear1", -.022, .026, .011, .011, "cream", .003), ("ear2", .022, .026, .011, .011, "cream", .003),
                                              ("head", 0, 0, .03, .0255, "cream", .0035), ("eye1", -.011, .004, .0045, .0055, "hair", .005),
                                              ("eye2", .011, .004, .0045, .0055, "hair", .005), ("nose", 0, -.008, .006, .0045, "hair", .005)):
                _print_on(c, shirt, f"bear_{nm}", _oval(rx * big, ry * big), (-.008 + y * big, .588 + z * big), m, spine, lift, 4)
        else:
            for j, (z, r) in enumerate(((.51, (.0752, .0975)), (.552, (.0742, .0935)), (.594, (.067, .084)))):
                c.tube(f"stripe_{j}", [(-.001, 0, z - .0075), (-.001, 0, z + .0075)], [r, r], "rust", spine, n=48, sub=3)

    # --- bottoms: far leg one tone darker in pixel art, where the line between the legs would vanish
    for style, mat, knee, hem, z in (("jeans", "jean", .054, .061, .075), ("culottes", "mustard", .055, .066, .175),
                                     ("shorts", "navy", .056, .059, .3)):
        c.part("bottom", style)
        c.ball(f"{style}_hips", (0, 0, .437), (.058, .082, .04), mat, "Hip")
        for s, k in sides:
            w = c.by_height((.465, "Hip"), (.395, f"{s}_Thigh"), (.285, f"{s}_Thigh"), (.2, f"{s}_Calf"), (0, f"{s}_Calf"))
            c.tube(f"{style}_{s}", [(0, k * .042, .47), (0, k * .048, (.47 + z) / 2), (0, k * .053, z)],
                   [(.058, .047), (knee, knee - .003), (hem, hem - .003)], f"{mat}_far" if s == "L" and pixel else mat, w)
            if style == "jeans":
                c.tube(f"turnup_{s}", [(0, k * .054, .125), (0, k * .054, .09), (0, k * .054, .05)], [.067, .069, .07], "hem", f"{s}_Calf")

    c.part("bag", "backpack")
    c.ball("bag", (-.1, 0, .565), (.052, .082, .098), "red", "Spine1")
    c.ball("bag_pocket", (-.13, 0, .53), (.04, .058, .05), "red", "Spine1")
    c.tube("bag_strap", [(.07, .058, .53), (.066, .055, .59), (.044, .05, .65), (.002, .046, .69), (-.05, .05, .66), (-.085, .05, .6)],
           [(.005, .011)] * 6, "red", spine)

    if pixel:
        c.scale_head(1.2)
    c.wear()
    return c
