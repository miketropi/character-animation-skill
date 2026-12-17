"""Acting for a talking character: a face that blends between feelings, and a body that gestures along with the voice.

The face is a handful of numbers (see FEELINGS), not a set of pictures, so any two feelings blend and the mouth keeps
speaking through all of them. talk.py puts this together; references/talking.md explains how to direct it.
"""
import io
import math
import random

import cairosvg
import numpy as np
from PIL import Image

TAU = 2 * math.pi

# eyes: open 1 normal, squint 0-1 raises the cheeks, arc 0-1 closed happy eyes, look x y -1 to 1
# brows: up, worry (inner ends up) or, when negative, anger, uneven (one brow higher)
# mouth: smile -1 to 1, wide and wider opening as factors, part: how far it hangs open when silent
# body: lean forward, nod, turn, tilt in degrees; lift: chest up or sunk; energy: size of gestures
NEUTRAL = dict(open=1.0, squint=0.0, arc=0.0, look_x=0.0, look_y=0.0, up=0.0, worry=0.0, uneven=0.0, blush=.55,
               smile=.25, wide=1.0, wider=1.0, part=0.0, lean=0.0, nod=0.0, turn=0.0, tilt=0.0, lift=0.0, energy=.6)
FEELINGS = {
    "neutral": {},
    "warm": dict(smile=.75, squint=.15, up=.15, tilt=3, energy=.6),
    "happy": dict(smile=1.15, squint=.35, up=.35, wide=1.1, lift=.3, energy=.85, blush=.8),
    "excited": dict(open=1.12, smile=1.2, up=.8, wide=1.15, wider=1.2, lean=3, lift=.6, energy=1.2, blush=.85),
    "laugh": dict(arc=1, smile=1, up=.5, wide=1.25, part=.62, nod=-5, lift=.3, energy=.9, blush=1),
    "proud": dict(open=.86, smile=.75, squint=.2, up=.45, nod=-7, lean=-4, lift=.8, energy=.9),
    "curious": dict(open=1.1, smile=.2, up=.55, uneven=.8, tilt=8, lean=5, energy=.7),
    "surprised": dict(open=1.28, smile=0, up=1.15, wide=.72, wider=1.15, part=.46, nod=-5, lean=-5, lift=.5, energy=1),
    "sad": dict(open=.78, smile=-.65, worry=.9, look_y=.45, wide=.88, wider=.8, nod=10, tilt=-3, lean=4, lift=-.8, energy=.35, blush=.35),
    "worried": dict(open=1.05, smile=-.4, worry=.8, up=.3, wide=.9, nod=3, lift=-.3, energy=.5),
    "sigh": dict(open=.35, smile=-.3, worry=.6, look_y=.5, wide=.5, part=.20, nod=8, lift=-1, energy=.2),
    "angry": dict(open=.8, smile=-.55, worry=-1, up=-.4, wide=1.05, wider=1.1, nod=5, lean=7, energy=1.1),
    "serious": dict(open=.92, smile=-.05, worry=-.25, up=-.1, energy=.6),
    "skeptical": dict(open=.68, smile=-.1, uneven=1, look_x=.3, tilt=-6, lean=-4, energy=.5),
    "shy": dict(open=.85, smile=.45, worry=.35, look_x=-.35, look_y=.4, nod=7, tilt=7, energy=.35, blush=1),
    "tired": dict(open=.5, smile=-.15, worry=.3, nod=7, lift=-.7, energy=.3),
    "whisper": dict(open=.9, smile=.1, up=.3, wide=.85, wider=.65, lean=9, nod=3, energy=.35),
}
# Words that may appear in an ElevenLabs tag. The first match wins, so sounds come before moods.
TAG_WORDS = [("laugh", "laugh"), ("giggl", "laugh"), ("chuckl", "laugh"), ("sigh", "sigh"), ("exhale", "sigh"), ("gasp", "surprised"),
             ("cry", "sad"), ("whisper", "whisper"), ("excite", "excited"), ("cheer", "happy"), ("happ", "happy"), ("joy", "happy"),
             ("playful", "happy"), ("warm", "warm"), ("gentl", "warm"), ("soft", "warm"), ("grateful", "warm"), ("proud", "proud"), ("confident", "proud"),
             ("curious", "curious"), ("surpris", "surprised"), ("amaz", "surprised"), ("shock", "surprised"), ("sad", "sad"), ("sorrow", "sad"),
             ("worri", "worried"), ("nervous", "worried"), ("cautious", "worried"), ("angr", "angry"), ("shout", "angry"), ("frustrat", "angry"),
             ("serious", "serious"), ("formal", "serious"), ("dramatic", "serious"), ("sarcas", "skeptical"), ("skeptic", "skeptical"),
             ("mischiev", "skeptical"), ("shy", "shy"), ("embarrass", "shy"), ("tired", "tired"), ("neutral", "neutral"), ("calm", "neutral")]
SOUNDS = ("laugh", "sigh")                                   # these last only as long as the sound itself


def feeling_for(tag):
    return next((f for w, f in TAG_WORDS if w in tag), None)


def smooth(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


def blend(a, b, k):
    return {n: a[n] + (b[n] - a[n]) * k for n in a}


class Mood:
    """Feelings over time: [(start, name or dict)]. Each change takes `ease` seconds, starting a little before its cue."""

    def __init__(self, cues, ease=.32):
        self.cues = sorted(((t, {**NEUTRAL, **(FEELINGS[f] if isinstance(f, str) else f)}) for t, f in cues), key=lambda c: c[0])
        self.ease = ease

    def at(self, t):
        now = self.cues[0][1]
        for start, f in self.cues[1:]:
            k = smooth((t - start + self.ease * .4) / self.ease)
            if k <= 0:
                break
            now = blend(now, f, k)
        return dict(now)


def line_moods(line, start, default="neutral"):
    """Cues from the tags the voice performed. A laugh or sigh hands back to the mood before it."""
    cues, mood = [], default
    for k, (tag, a, b) in enumerate(line.tags):
        f = feeling_for(tag)
        if not f:
            continue
        if f in SOUNDS and b - a > .3:
            cues.append((start + a, f))
            following = [x for x in line.tags[k + 1:] if x[1] - b < .35 and feeling_for(x[0]) not in (None, *SOUNDS)]
            if f == "laugh" and mood in ("neutral", "serious"):
                mood = "warm"
            if not following:
                cues.append((start + b, mood))
        else:
            mood = f
            cues.append((start + a, f))
    if not cues or cues[0][0] > start + .25:
        cues.insert(0, (start, default))
    return cues


class Blinks:
    """Blinks every few seconds, never at a steady beat. amount(t): 1 open, 0 shut."""

    def __init__(self, length, seed=0, also=()):
        r, t, self.times = random.Random(seed), 1.2, []
        while t < length:
            self.times.append(t)
            t += r.uniform(1.8, 4.6) if r.random() > .15 else .32          # now and then a double blink
        self.times = sorted([*self.times, *also])

    def amount(self, t):
        for b in self.times:
            x = t - b
            if 0 <= x < .20:
                return 1 - x / .06 if x < .06 else 0 if x < .10 else (x - .10) / .10
        return 1


# ------------------------------------------------------------ drawing the face

def draw_mouth(shape, mood, ink="#2a2030", dark="#7a2530", lip="#8c3a36", silent=1.0, size=1.0, bold=False):
    """SVG around (0, 0), about 130 wide at rest on a 1000 px face. shape: from lipsync. silent: 1 when nothing is said.
    bold: thick lines and no outline, for pixel art."""
    w, h, rnd, teeth, tongue = shape
    part = mood["part"] * silent
    gasp = part > h and mood["wide"] < 1                     # a gasp or a sigh is round
    if gasp:
        w, rnd = .52, 1.0
        teeth = tongue = 0
    w = 62 * w * (1 + (mood["wide"] - 1) * (1 - rnd * .7))
    h = 104 * max(h * mood["wider"], part) * (1 - .25 * rnd * (h < .4))
    c = mood["smile"] * (1 - .55 * rnd)                      # rounded lips cannot smile much
    if part > h / 104 * .9 and part > .4 and not gasp:
        teeth, tongue = 1, .8
    if h < 9:
        dip = c * 26
        press = 2 if h < 1 and silent < .5 else 0            # pressed lips on m b p read a touch heavier
        return (f'<path d="M{-w:.1f} {-dip * .5:.1f}Q0 {dip:.1f} {w:.1f} {-dip * .5:.1f}" fill="none" stroke="{lip}" '
                f'stroke-width="{34 if bold else 13 + press}" stroke-linecap="round" transform="scale({size})"/>')
    a = .62 - .55 * rnd                                      # how far the handles come in from the corners: 0 is an ellipse
    corner = -c * 20
    top, bottom = -h * (.50 - .22 * max(c, 0)) + c * 8, h * (.80 + .12 * max(c, 0)) - max(-c, 0) * h * .25
    x = w * (1 - a)
    over, under = corner + (top - corner) * 1.33, corner + (bottom - corner) * 1.33
    if c < 0:
        over, under = over - h * .05, under - h * .1
    d = f"M{-w:.1f} {corner:.1f}C{-x:.1f} {over:.1f} {x:.1f} {over:.1f} {w:.1f} {corner:.1f}C{x:.1f} {under:.1f} {-x:.1f} {under:.1f} {-w:.1f} {corner:.1f}Z"
    g = f'<clipPath id="mouth"><path d="{d}"/></clipPath><path d="{d}" fill="{dark}"/><g clip-path="url(#mouth)">'
    if tongue > .15 and h > 24:
        g += f'<ellipse cx="0" cy="{bottom + h * (.16 - .2 * tongue):.1f}" rx="{w * .62:.1f}" ry="{h * .34:.1f}" fill="#d9706a"/>'
    if teeth > .15:
        edge = top + min(26, h * .42) * teeth
        g += f'<path d="M{-w:.1f} {min(top, corner) - 30:.1f}H{w:.1f}V{edge + corner * .25:.1f}Q0 {edge + c * 7:.1f} {-w:.1f} {edge + corner * .25:.1f}Z" fill="#fffaf2"/>'
    if bold:
        return f'<g transform="scale({size})">{g}</g></g>'
    return f'<g transform="scale({size})">{g}</g><path d="{d}" fill="none" stroke="{lip}" stroke-width="7" stroke-linejoin="round"/></g>'


class DrawnFace:
    """Big oval eyes on plain skin, to match faces.py: for characters built with charkit."""

    def __init__(self, skin="#f6cfae", blush="#ee9a78", ink="#2a2030", extra="", gap=165, eye=(46, 72), mouth=(500, 782), bold=False):
        self.skin, self.blush, self.ink, self.gap, self.eye, self.where = skin, blush, ink, gap, eye, mouth
        self.bold, self.extra = bold, extra(bold) if callable(extra) else extra

    def svg(self, m, shape, blink=1.0, silent=1.0):
        out = [f'<rect width="1000" height="1000" fill="{self.skin}"/>']
        squint, arc = m["squint"], m["arc"]
        rx, ry = self.eye
        for s in (-1, 1):
            x, y = 500 + s * self.gap + m["look_x"] * 24, 620 + m["look_y"] * 15
            line = f'fill="none" stroke="{self.ink}" stroke-width="{34 if self.bold else 15}" stroke-linecap="round" stroke-linejoin="round"'
            k = m["open"] * blink * (1 - .25 * squint)
            if arc > .5:
                out.append(f'<path d="M{x - 55} {y + 22}Q{x} {y + 22 - 105 * (arc - .3)} {x + 55} {y + 22}" {line}/>')
            elif k * (1 - arc) < .16:
                out.append(f'<path d="M{x - 52} {y + 12}Q{x} {y + 44} {x + 52} {y + 12}" {line}/>')
            else:
                k *= 1 - arc
                big = max(0, k - 1.14)                       # very wide eyes show white, or they only look bigger
                if big:
                    out.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx * 1.75}" ry="{ry * 1.3}" fill="#fff" stroke="{self.ink}" stroke-width="{0 if self.bold else 9}"/>')
                    k, w = .78, rx * .84
                else:
                    w = rx * (1 + .04 * (1 - k))
                h = ry * min(k, 1.12)
                cy = y + ry * (1 - min(k, 1)) * .30
                out.append(f'<ellipse cx="{x}" cy="{cy}" rx="{w}" ry="{h}" fill="{self.ink}"/>')
                if k > .4:
                    out.append(f'<circle cx="{x + 14 + m["look_x"] * 5}" cy="{cy - h * .42}" r="{(21 if self.bold else 15) * min(1, k + .1)}" fill="#fff"/>'
                               f'<circle cx="{x - 13}" cy="{cy + h * .42}" r="{6 * min(1, k)}" fill="#fff" opacity=".85"/>')
                if squint > .18:                             # the cheek pushes up from below, under the blush
                    top = cy + h - 95 * (squint - .16)
                    out.append(f'<path d="M{x - rx - 12} {cy + h + 6}V{top + 12}Q{x} {top - 12} {x + rx + 12} {top + 12}V{cy + h + 6}Z" fill="{self.skin}"/>')
                lid = max(0, m["worry"]) if m["open"] < .95 else 0
                if lid > .3:                                 # a sad upper lid droops at the outer corner
                    out.append(f'<path d="M{x - s * 70} {y - ry - 30}H{x + s * 78}V{y - ry * .25}L{x - s * 60} {cy - h - 4}Z" fill="{self.skin}"/>')
            up = m["up"] * 34 + max(0, m["uneven"]) * (30 if s > 0 else -10)
            slope = m["worry"] * 26                          # + inner end up, - inner end down
            yb = 500 - up - (blink - 1) * 8
            bend = 18 * (1 - min(1, abs(m["worry"]) * .7))
            out.append(f'<path d="M{x - s * 40} {yb - slope:.1f}Q{x} {yb - bend:.1f} {x + s * 40} {yb + slope * .6:.1f}" {line}/>')
        for s in (-1, 1):
            x = 500 + s * self.gap
            out.append(f'<ellipse cx="{x + s * 85}" cy="{735 - 12 * squint}" rx="62" ry="34" fill="{self.blush}" opacity="{1 if self.bold else min(m["blush"], 1):.2f}"/>')
        mx, my = self.where
        out.append(f'<g transform="translate({mx} {my})">{draw_mouth(shape, m, self.ink, silent=silent, size=1.35 if self.bold else 1, bold=self.bold)}</g>')
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" width="1000" height="1000">{"".join(out)}{self.extra}</svg>'

    def image(self, *a, **k):
        return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=self.svg(*a, **k).encode()))).convert("RGBA")


class PlateFace:
    """The same acting on a generated model: facekit's eyes and brows over the cleaned skin."""

    def __init__(self, plate, spec, bold=False):
        from facekit import Face
        self.plate, self.face, self.spec, self.bold = Image.open(plate).convert("RGBA"), Face(spec, bold), spec, bold

    def image(self, m, shape, blink=1.0, silent=1.0):
        f, art = self.face, ""
        look = (float(np.clip(f.rest[0] * .5 + m["look_x"], -1, 1)), float(np.clip(f.rest[1] * .5 + m["look_y"], -1, 1)))
        far = self.spec.get("raised_brow", "right")
        for k in ("left", "right"):
            tilt = max(0, -m["worry"]) * 1.4
            art += f.eye(k, open_=m["open"] * blink, low=m["squint"] * .22, look=look, size=1 + max(0, m["open"] - 1) * .6,
                         smile=m["arc"] > .5, tilt=tilt)
            art += f.brow(k, up=m["up"] * 15 + m["uneven"] * (14 if k == far else -5), turn=-m["worry"] * 15, arch=m["up"] * .8)
        x, y = self.spec["mouth"]
        art += (f'<g transform="translate({x} {y}) scale({f.u * self.spec.get("mouth_size", 1) * 1.05})">'
                f'{draw_mouth(shape, m, f.ink, lip=f.lip, silent=silent, size=1.3 if self.bold else 1, bold=self.bold)}</g>')
        n = self.plate.size[0]
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n}" height="{n}">{art}</svg>'
        top = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode()))).convert("RGBA")
        out = np.array(Image.alpha_composite(self.plate, top))
        clear = out[..., 3] == 0
        out[clear, :3] = np.asarray(self.plate)[clear, :3]
        return Image.fromarray(out)


# ------------------------------------------------------------ body

# Hands are relative to their shoulder (x forward, y to the character's left, z up), written for the left arm.
ARMS = {
    "palm": (.115, .085, -.045), "out": (.05, .150, -.030), "chest": (.088, -.045, -.055), "up": (.045, .105, .095),
    "point_up": (.085, .050, .050), "hip": (.012, .045, -.118), "chin": (.083, -.028, .036), "low": (.085, .010, -.115),
    "clasp": (.092, -.048, -.118), "fist": (.095, .050, -.020), "head": (.030, .075, .120),
}
# what each gesture does: arms for the free hand ("one") or both, and how the body goes with it
GESTURES = {
    "palm": dict(one="palm", lean=2), "both_palms": dict(both="palm", lean=2, nod=-2), "wide": dict(both="out", lift=.5, nod=-4),
    "present": dict(one="out", lean=-1, turn_to=1), "chest": dict(one="chest", nod=4, tilt=3), "cheer": dict(both="up", lift=1, nod=-6),
    "point_up": dict(one="point_up", nod=-3), "hips": dict(both="hip", lean=-4, lift=.5), "think": dict(one="chin", nod=-5, tilt=8, look_y=-.6, look_x=.5),
    "shrug": dict(both="palm", lift=1.1, tilt=9), "shy": dict(both="clasp", nod=6, tilt=6), "fists": dict(both="fist", lift=.5, lean=4),
    "count": dict(one="fist", lean=2), "knead": dict(both="low", lean=9, nod=6, knead=1), "low": dict(both="low"), "scratch": dict(one="head", tilt=10, nod=4),
    "nod": dict(nods=2), "shake": dict(shakes=2), "bow": dict(lean=18, nod=14), "wave": dict(one="head", wave=1),
}


def mirror(v):
    return (v[0], -v[1], v[2])


class Body:
    """pose(t) for charkit. cues: [(start, end, gesture name, gain)]. beats: [(time, strength)] from the stressed words.

    hold: {"hand_r": (x, y, z)} keeps a hand somewhere, such as at a microphone; that hand does not gesture.
    """

    def __init__(self, mood, cues=(), beats=(), hold=None, seed=0, breath=3.4, custom=None):
        self.mood, self.cues, self.beats, self.hold = mood, sorted(cues), list(beats), hold or {}
        r = random.Random(seed)
        self.phase = [r.uniform(0, TAU) for _ in range(6)]
        self.breath, self.custom = breath, custom or {}
        self.free = "hand_l" if "hand_r" in self.hold else "hand_r" if "hand_l" in self.hold else ("hand_l", "hand_r")[seed % 2]
        self.hold_at = None                                  # optional function(t) -> extra offset for the held hand

    def spec(self, name):
        return self.custom.get(name) or GESTURES[name]

    def pose(self, t, rest, mood=None):
        m, p = mood or self.mood.at(t), {k: v for k, v in rest.items()}
        a, b, c, d, e, g = self.phase
        breath = math.sin(TAU * t / self.breath + a)
        sway = math.sin(TAU * t / 7.3 + b)
        hands = {k: np.array(rest[k], float) for k in ("hand_l", "hand_r")}
        lean, curl = m["lean"] + .6 * math.sin(TAU * t / 5.1 + c), -3 * m["lift"] + 1.1 * breath
        nod = m["nod"] + 1.2 * math.sin(TAU * t / 4.3 + d)
        turn, tilt = m["turn"] + 2.2 * math.sin(TAU * t / 6.1 + e), m["tilt"] + 1.4 * math.sin(TAU * t / 5.7 + g)
        hip, lift, elbows = np.array([0, .007 * sway, -.004 + .0015 * breath]), m["lift"], 1.0
        hands["hand_l"][2] += .004 * breath + .010 * m["lift"]
        hands["hand_r"][2] += .004 * breath + .010 * m["lift"]
        for k, v in self.hold.items():
            hands[k] = np.array(v, float) + (self.hold_at(t) if self.hold_at else 0)
        energy = m["energy"]
        busy = 0
        for start, end, name, gain in self.cues:
            rise = .30
            w = smooth((t - start + rise * .7) / rise) * smooth((end + .38 - t) / .42)
            if w <= 0:
                continue
            s = self.spec(name)
            over = 1 + .10 * math.sin(math.pi * min(1, max(0, (t - start + .08) / .30)))     # go slightly past, then settle
            for k, sign in (("hand_l", 1), ("hand_r", -1)):
                arm = s.get("both") or (s.get("one") if k == self.free else None)
                if k in s:                                   # a gesture from the character file may give the wrist itself
                    target = np.array(s[k], float)
                elif arm and k not in self.hold:
                    target = np.array(ARMS[arm], float)
                    target = target if sign > 0 else np.array(mirror(target))
                    home = np.array(rest[k], float)
                    target = home + (target - home) * (gain if arm not in ("chin", "hip", "clasp", "head", "chest") else 1)
                else:
                    continue
                if s.get("wave"):
                    target = target + np.array([0, .05 * math.sin(TAU * 2.1 * (t - start)), 0])
                if s.get("knead"):
                    target = target + np.array([.018, 0, -.016]) * math.sin(TAU * 1.5 * (t - start) + (0 if sign > 0 else math.pi))
                hands[k] = hands[k] + (target * 1.0 - hands[k]) * min(1, w * over)
                busy = max(busy, w)
                if not self.hold:                            # elbows move as a pair, and a held microphone must not tilt
                    elbows = min(elbows, 1 - .35 * w)
            lean, curl, nod = lean + s.get("lean", 0) * w, curl - 3 * s.get("lift", 0) * w + s.get("curl", 0) * w, nod + s.get("nod", 0) * w
            tilt, turn = tilt + s.get("tilt", 0) * w, turn + s.get("turn", 0) * w
            m["look_x"], m["look_y"] = m["look_x"] + s.get("look_x", 0) * w, m["look_y"] + s.get("look_y", 0) * w
            x = min(1, max(0, (t - start) / max(end - start, .1)))
            nod += 8 * s.get("nods", 0) / 2 * math.sin(TAU * s.get("nods", 0) * x) ** 2 * (0 < x < 1)
            turn += 11 * math.sin(TAU * s.get("shakes", 0) * x) * (s.get("shakes", 0) > 0)
        for at, strength in self.beats:                      # head and hands mark the stressed words
            x = t - at
            if -.12 < x < .42:
                pulse = math.sin(math.pi * (x + .12) / .54) ** 2 * strength * energy
                nod += 5.5 * pulse
                lean += 1.2 * pulse
                for k in ("hand_l", "hand_r"):
                    if k not in self.hold:
                        hands[k][2] -= .020 * pulse * max(busy, .15)
                        hands[k][0] += .012 * pulse * max(busy, .15)
        if m["arc"] > .5 and m["part"] > .3:                 # laughing shakes the shoulders
            j = math.sin(TAU * 4.6 * t) * (m["arc"] - .5) * 2
            curl, nod = curl + 2.0 * j, nod + 1.5 * j
            hip[2] += .003 * j
        p.update(hip=tuple(hip), lean=lean, curl=curl, head=(nod, turn, tilt), elbows=elbows,
                 hand_l=tuple(hands["hand_l"]), hand_r=tuple(hands["hand_r"]))
        return p


if __name__ == "__main__":                                   # python perform.py sheet.png : every feeling, every mouth shape
    import sys

    from lipsync import VISEMES
    face, tiles = DrawnFace(), []
    tiles += [(n, face.image({**NEUTRAL, **f}, VISEMES["rest"])) for n, f in FEELINGS.items()]
    tiles += [(f"mouth {v}", face.image({**NEUTRAL, "smile": .4}, s, silent=0)) for v, s in VISEMES.items()]
    from PIL import ImageDraw
    sheet = Image.new("RGB", (8 * 240, math.ceil(len(tiles) / 8) * 240), "white")
    for i, (n, im) in enumerate(tiles):
        im = im.convert("RGB").crop((130, 360, 870, 960)).resize((240, 195), Image.LANCZOS)
        sheet.paste(im, (i % 8 * 240, i // 8 * 240 + 22))
        ImageDraw.Draw(sheet).text((i % 8 * 240 + 6, i // 8 * 240 + 5), n, fill="#333")
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "feelings.png")
