"""Reusable body language: idle, wave, walk, run, jump, surprised, angry, curious, skeptical, wink, sit_down, sit_loop.
See references/animation.md. walk and run stay in place: the game moves the sprite.

Each entry: keys, length (frames at 24 fps), loop, optional layer, and a face track {from_frame: expression}.
Optional: wear={"prop": "loaf"} shows a piece in this action only; speed, in character heights per second; step, how many of the
24 frames a second pass between two pictures (2 is 12 a second, also in pixel art, where 3 is usual).
A character file can add its own in a dict of the same shape, also called ACTIONS.
"""
import math

TAU = 2 * math.pi
SIT = dict(hip=(-.165, 0, -.358), curl=5, head=(2, 0, 0),
           foot_l=(.185, .085, .062, 72), foot_r=(.185, -.085, .062, 72),
           hand_l=(.12, .035, -.115), hand_r=(.12, -.035, -.115))

CHIN = dict(hip=(.022, -.012, -.01), lean=11, curl=6, head=(-7, 4, 12),
            hand_r="chin", hand_l=(-.03, .08, -.14))
HIPS = dict(hip=(0, .024, -.008), lean=-5, curl=-2, head=(3, -16, -8), foot_r=(.035, -.07, .06, 0),
            hand_l=(.012, .045, -.118), hand_r=(.012, -.045, -.118))
SALUTE = dict(hip=(.005, -.02, 0), lean=-3, curl=-3, head=(-4, 5, 12), foot_l=(-.055, .062, .115, -38),
              hand_l=(.055, .1, .1), hand_r=(-.02, -.085, -.135))

def breathe(length, cycles=2, depth=1.2, sway=0.0):
    def layer(f, p):
        b = math.sin(TAU * cycles * f / length)
        p["curl"] += depth * b
        n, t, r = p["head"]
        p["head"] = (n - depth * .6 * b, t + sway * math.sin(TAU * f / length), r + sway * .5 * math.sin(TAU * f / length))
        for k in ("hand_l", "hand_r"):
            x, y, z = p[k]
            p[k] = (x, y, z + .004 * b)
        return p
    return layer


def sit_layer(f, p):
    p = breathe(72, 2, 1.3, 9)(f, p)
    w = math.sin(TAU * 3 * f / 72)
    for k, s in (("foot_l", 1), ("foot_r", -1)):
        x, y, z, up = p[k]
        p[k] = (x, y, z, up + 6 * w * s)           # feet wiggle in opposite directions
    return p


def angry_layer(f, p):
    if 26 <= f <= 62:                              # fists tremble while she holds the glare
        j = .004 * math.sin(f * 2.6)
        for k in ("hand_l", "hand_r"):
            x, y, z = p[k]
            p[k] = (x + j, y, z + j)
    return p


LEG = .36                                          # hip joint to ankle of the built-in skeleton


def gait(length, stride, lift, stance, knee=8, lean=3, push=26, bounce=0.0,
         width=.043, sway=.007, roll=1.5, twist=3, chest=4, tilt=1.5,
         arm=(-20, 18), out=15, bend=(8, 24), inward=0, shoulder=5, drop=0, wrist=8, palm=0, grip=.35):
    """One full cycle, two steps, on the spot.

    stance: share of the cycle each foot spends on the ground. Above .5 it is a walk, below it is a run with a flight phase.
    knee: bend of the leg that carries the weight, in degrees. The height of the hips follows from it, so the legs are never
    crouched by accident. push: how far the heel lifts behind. bounce: height of the flight in a run.
    width: each foot's distance from the middle line. sway, roll, twist: hips to the side (heights), up and round (degrees) over the
    standing leg. chest: shoulders turning against the hips. tilt: head.

    The arms swing from the shoulder, and each part follows a little after the one above it: upper arm, forearm, hand. All in degrees, pairs are
    (at the back, at the front) of the swing. arm: upper arm. out: upper arm away from the body; bulky sleeves need more. bend: elbow.
    inward: forearm toward the middle, negative lets it flare out. shoulder: collar bone going along, drop: collar bones lowered.
    wrist: how far the hand trails. palm: turned to the back. grip: 0 open hand, .35 relaxed, 1 fist.

    The grounded foot slides back at a steady speed, so in a game it does not skate when the sprite moves
    2 * stride / stance per cycle (in character heights). make_gait() works that speed out.
    """
    def foot(u):                                        # x, height above the floor, toe-up degrees
        if u < stance:                                  # heel lands in front, sole rolls, toe pushes off behind
            k = u / stance
            x, z = stride * (1 - 2 * k), 0
            pitch = 16 * max(0, 1 - k / .2) - push * smooth01((k - .66) / .34)
        else:                                           # swing: fold the knee, then reach
            k = (u - stance) / (1 - stance)
            x, z = -stride * math.cos(math.pi * k), lift * math.sin(math.pi * k) ** 1.2
            pitch = -push * (1 - smooth01(k / .6)) + 16 * smooth01((k - .55) / .45)
        return x, z + (.075 * math.sin(math.radians(-pitch)) if pitch < 0 else .02 * math.sin(math.radians(pitch))), pitch

    def carried(t):
        """Highest place of the hips at which every leg on the ground keeps its bend."""
        best = None
        for phase in (0, .5):
            u = (t + phase) % 1
            if u < stance:
                k = u / stance
                bend = knee * (1 if stance > .5 else 1 + 1.1 * math.sin(math.pi * k))       # a runner's leg gives way and springs back
                x, z, _ = foot(u)
                top = z + math.sqrt((LEG * math.cos(math.radians(bend / 2))) ** 2 - x * x) - LEG
                best = top if best is None else min(best, top)
        return best

    count, rise = 96, []
    for i in range(count):
        t = i / count
        h = carried(t)
        if h is None:                                   # in the air: an arc between taking off and landing
            into = ((t % .5) - stance) / (.5 - stance)
            a, b = carried((t // .5) * .5 + stance - 1e-6), carried(((t // .5) * .5 + .5) % 1)
            h = a + (b - a) * into + 4 * bounce * into * (1 - into)
        rise.append(h)
    for _ in range(4):                                  # round off the change from leg to leg
        rise = [min(rise[k], (rise[k - 3] + 2 * rise[k] + rise[(k + 3) % count]) / 4) if stance > .5
                else (rise[k - 2] + 2 * rise[k] + rise[(k + 2) % count]) / 4 for k in range(count)]

    def layer(f, p):
        t = (f / length) % 1
        for key, side, phase in (("foot_l", 1, 0.0), ("foot_r", -1, .5)):
            x, z, pitch = foot((t + phase) % 1)
            p[key] = (x, side * width, .06 + z, pitch)
        swing = math.cos(TAU * t)                       # +1 when the left foot is in front
        over = math.sin(TAU * (t - stance / 2 + .25))   # +1 when the left leg carries the weight
        step = TAU * 2 * (t - stance / 2)               # two a cycle, 0 as a foot passes under the body
        at = t * count
        k = int(at) % count
        p["hip"] = (0, sway * over * (1 if stance > .5 else .5), rise[k] + (rise[(k + 1) % count] - rise[k]) * (at % 1))
        p["hips"], p["chest"] = (roll * over, -twist * swing), (-.5 * roll * over, chest * swing)
        p["knees"], p["under"], p["grip"] = min(1, width / .043) ** 2, 1, grip
        p["lean"], p["curl"] = lean, 2 + 1.2 * math.cos(step)
        p["head"] = (-lean * .3 + 1.2 * math.cos(step + .6), 0, -tilt * over)
        for side, phase in (("l", .5), ("r", 0)):       # each arm goes forward with the other leg
            def wave(late):
                return math.cos(TAU * (t + phase - late))
            upper, lower = wave(.03), .5 + .5 * wave(.09)
            p[f"swing_{side}"] = ((arm[0] + arm[1]) / 2 + (arm[1] - arm[0]) / 2 * upper, out - 3.5 * upper,
                                  bend[0] + (bend[1] - bend[0]) * lower, inward * lower if inward > 0 else inward, 1)
            p[f"shoulder_{side}"] = (shoulder * wave(.0), -drop + .2 * shoulder * math.cos(step))
            p[f"wrist_{side}"] = (wrist * math.sin(TAU * (t + phase - .12)), palm)      # it lags most where the arm moves fastest
        return p
    return layer


def make_gait(length, stride, stance, face="idle", step=2, **how):
    """An entry for ACTIONS: the movement, its ground speed, and 12 pictures a second in every style."""
    return dict(length=length, loop=True, speed=round(2 * stride / stance * 24 / length, 3), step=step, keys={0: {}, length: {}},
                face={0: face}, layer=gait(length, stride, stance=stance, **how))


def smooth01(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


def wave_layer(f, p):
    if 10 <= f <= 50:                                   # the hand swings from the elbow, easing in and out
        a = smooth01((f - 10) / 6) * smooth01((50 - f) / 6)
        x, y, z = p["hand_l"]
        s = math.sin(TAU * (f - 12) / 12)
        p["hand_l"] = (x, y + .045 * a * s, z - .022 * a * s)
    return p


def tap_layer(f, p):
    if 22 <= f <= 50:                              # impatient toe taps, heel stays down
        x, y, z, up = p["foot_r"]
        p["foot_r"] = (x, y, z, up + 16 * max(0, math.sin(TAU * (f - 22) / 9.34)))
    return p

ACTIONS = {
    "idle": dict(
        length=72, loop=True, keys={0: {}, 72: {}}, layer=breathe(72, 2, 1.4, 5),
        face={0: "idle", 40: "blink", 44: "idle"}),
    "wave": dict(                                  # hand up beside the head, four swings, a small bounce
        length=66, loop=False, layer=wave_layer,
        keys={0: {},
              5: dict(hip=(0, 0, -.014), lean=3, head=(5, 0, 0), hand_l=(.03, .08, -.15)),
              13: dict(hip=(0, -.012, .004), lean=-3, curl=-2, head=(-5, 5, -9), hand_l=(.03, .15, .10), hand_r=(0, -.08, -.155)),
              18: dict(hip=(0, -.012, -.006), lean=-2, curl=-1, head=(-2, 5, -7), hand_l=(.03, .145, .09), hand_r=(0, -.08, -.155)),
              34: dict(hip=(0, -.01, -.002), lean=-2, curl=-1, head=(-3, 4, -10), hand_l=(.03, .145, .093), hand_r=(0, -.08, -.155)),
              50: dict(hip=(0, -.01, -.005), lean=-2, curl=-1, head=(-2, 5, -7), hand_l=(.03, .145, .09), hand_r=(0, -.08, -.155)),
              66: {}},
        face={0: "idle", 8: "happy", 54: "idle"}),
    "walk": make_gait(24, .082, .58, lift=.035),
    "run": make_gait(18, .125, .36, lift=.095, knee=24, lean=13, push=48, bounce=.018, sway=.005, roll=2, twist=5, chest=7, tilt=1,
                     arm=(-42, 22), out=14, bend=(78, 98), inward=14, shoulder=9, wrist=10, palm=25, grip=.6),
    "jump": dict(                                  # crouch, spring up, tuck, reach for the ground, absorb, recover
        length=42, loop=False,
        keys={0: {},
              7: dict(hip=(-.025, 0, -.105), lean=22, curl=8, head=(-8, 0, 0), hand_l=(-.09, .075, -.11), hand_r=(-.09, -.075, -.11)),
              9: dict(hip=(-.025, 0, -.11), lean=23, curl=8, head=(-9, 0, 0), hand_l=(-.095, .075, -.105), hand_r=(-.095, -.075, -.105)),
              14: dict(hip=(.01, 0, .05), lean=3, curl=-4, head=(-12, 0, 0), foot_l=(-.01, .05, .105, -42), foot_r=(-.01, -.05, .105, -42),
                       hand_l=(.06, .105, -.02), hand_r=(.06, -.105, -.02)),
              19: dict(hip=(0, 0, .17), lean=7, curl=4, head=(-5, 0, 0), foot_l=(.02, .052, .30, -18), foot_r=(-.05, -.052, .27, -34),
                       hand_l=(.07, .12, .07), hand_r=(.07, -.12, .07)),
              24: dict(hip=(0, 0, .05), lean=5, curl=1, head=(5, 0, 0), foot_l=(.02, .055, .12, 4), foot_r=(.0, -.055, .115, 0),
                       hand_l=(.05, .13, -.02), hand_r=(.05, -.13, -.02)),
              26: dict(hip=(0, 0, -.02), lean=8, curl=3, head=(8, 0, 0), foot_l=(.01, .055, .06, 0), foot_r=(0, -.055, .06, 0),
                       hand_l=(.05, .12, -.04), hand_r=(.05, -.12, -.04)),
              29: dict(hip=(-.025, 0, -.10), lean=20, curl=8, head=(6, 0, 0), foot_l=(.01, .055, .06, 0), foot_r=(0, -.055, .06, 0),
                       hand_l=(.04, .11, -.11), hand_r=(.04, -.11, -.11)),
              36: dict(hip=(0, 0, .004), lean=-2, curl=-1, head=(-3, 0, 0), foot_l=(.005, .052, .06, 0), foot_r=(0, -.052, .06, 0)),
              42: {}},
        face={0: "idle", 10: "happy", 28: "blink", 33: "idle"}),
    "surprised": dict(                             # squash, hop back with arms up, land, hold
        length=60, loop=False,
        keys={0: {},
              5: dict(hip=(0, 0, -.05), lean=8, head=(10, 0, 0), hand_l=(.03, .07, -.15), hand_r=(.03, -.07, -.15)),
              11: dict(hip=(-.03, 0, .075), lean=-9, curl=-6, head=(-10, 0, 0),
                       foot_l=(-.03, .062, .13, -14), foot_r=(-.03, -.062, .13, -14),
                       hand_l=(.06, .125, .05), hand_r=(.06, -.125, .05)),
              17: dict(hip=(-.06, 0, -.045), lean=4, curl=-2, head=(2, 0, 0),
                       foot_l=(-.06, .062, .06, 0), foot_r=(-.06, -.062, .06, 0),
                       hand_l=(.075, .115, -.01), hand_r=(.075, -.115, -.01)),
              23: dict(hip=(-.06, 0, 0), lean=-5, curl=-3, head=(-4, 0, 0),
                       foot_l=(-.06, .062, .06, 0), foot_r=(-.06, -.062, .06, 0),
                       hand_l=(.08, .11, .02), hand_r=(.08, -.11, .02)),
              46: dict(hip=(-.06, 0, -.002), lean=-4, curl=-2, head=(-3, 0, 4),
                       foot_l=(-.06, .062, .06, 0), foot_r=(-.06, -.062, .06, 0),
                       hand_l=(.08, .108, .012), hand_r=(.08, -.108, .012)),
              60: {}},
        face={0: "idle", 5: "surprised", 54: "blink", 57: "idle"}),
    "angry": dict(                                 # inhale, stomp, hold a forward glare with fists down
        length=72, loop=False, layer=angry_layer,
        keys={0: {},
              10: dict(hip=(-.01, -.012, .004), lean=-5, curl=-4, head=(-6, 0, 0), foot_l=(.03, .052, .15, 12),
                       hand_l=(-.03, .1, -.12), hand_r=(-.03, -.1, -.12)),
              15: dict(hip=(.02, .006, -.03), lean=14, curl=6, head=(8, 0, 0), foot_l=(.05, .056, .06, 0),
                       hand_l=(-.05, .105, -.125), hand_r=(-.05, -.105, -.125)),
              21: dict(hip=(.02, .004, -.012), lean=10, curl=4, head=(3, 0, 0), foot_l=(.05, .056, .06, 0),
                       hand_l=(-.045, .1, -.13), hand_r=(-.045, -.1, -.13)),
              60: dict(hip=(.02, .004, -.014), lean=11, curl=4, head=(4, 0, -4), foot_l=(.05, .056, .06, 0),
                       hand_l=(-.045, .1, -.13), hand_r=(-.045, -.1, -.13)),
              72: {}},
        face={0: "idle", 8: "angry", 66: "blink", 69: "idle"}),
    "curious": dict(                               # lean in, hand to chin, look one way, then the other
        length=84, loop=False,
        keys={0: {},
              7: dict(hip=(-.012, 0, -.018), lean=-5, curl=-3, head=(5, 0, -3)),
              16: dict(hip=(.025, -.012, -.006), lean=13, curl=7, head=(-9, 5, 13),
                       hand_r="chin", hand_l=(-.03, .08, -.14)),
              22: CHIN, 36: {**CHIN, "head": (-5, 5, 13)},
              44: {**CHIN, "hip": (.02, .014, -.008), "head": (-11, -14, -9)},
              62: {**CHIN, "hip": (.02, .014, -.008), "head": (-8, -13, -11)},
              84: {}},
        face={0: "idle", 5: "blink", 9: "curious", 38: "blink", 42: "curious_up", 68: "blink", 72: "idle"}),
    "skeptical": dict(                             # hands on hips, side-eye, eye roll with a sigh, foot tapping
        length=96, loop=False, layer=tap_layer,
        keys={0: {},
              8: dict(hip=(0, .006, -.012), lean=3, curl=3, head=(7, 0, 0)),
              18: {**HIPS, "lean": -7, "head": (3, -18, -9)},
              24: HIPS, 48: {**HIPS, "head": (4, -15, -8)},
              56: {**HIPS, "curl": -5, "head": (-13, -2, 6)},
              64: {**HIPS, "curl": -2, "head": (-9, 12, 9)},
              72: {**HIPS, "hip": (-.004, .022, -.02), "curl": 7, "head": (9, 6, 2)},
              80: {**HIPS, "curl": 4, "head": (6, -4, -2)}, 96: {}},
        face={0: "idle", 6: "blink", 10: "skeptical", 50: "eyeroll", 69: "blink", 76: "skeptical", 88: "blink", 91: "idle"}),
    "wink": dict(                                  # dip, pop up with a hand by the temple and one heel kicked back
        length=60, loop=False,
        keys={0: {},
              7: dict(hip=(0, 0, -.045), lean=9, curl=5, head=(9, 0, 0), hand_l=(.03, .08, -.14), hand_r=(-.02, -.08, -.14)),
              14: {**SALUTE, "hip": (.005, -.022, .012), "head": (-9, 6, 15)},
              19: {**SALUTE, "hip": (.005, -.02, -.014)},
              25: SALUTE, 34: {**SALUTE, "hip": (.005, -.02, -.012), "head": (-1, 4, 8)},
              42: {**SALUTE, "head": (-5, 4, 13)}, 60: {}},
        face={0: "idle", 5: "blink", 9: "wink", 48: "happy", 55: "idle"}),
    "sit_down": dict(                              # crouch with arms out for balance, plop, kick legs out, settle
        length=60, loop=False,
        keys={0: {}, 8: dict(hip=(.006, 0, .003), lean=-2, curl=-2, head=(-4, 0, 0)),
              14: dict(hip=(-.01, 0, -.02), lean=8, curl=6, head=(14, 0, 0)),
              24: dict(hip=(-.085, 0, -.17), lean=30, curl=8, head=(4, 0, 0),
                       foot_l=(0, .062, .06, 0), foot_r=(0, -.062, .06, 0), hand_l=(.125, .085, .015), hand_r=(.125, -.085, .015)),
              31: dict(hip=(-.145, 0, -.305), lean=24, curl=6, head=(-8, 0, 0),
                       foot_l=(0, .07, .06, 0), foot_r=(0, -.07, .06, 0), hand_l=(.125, .085, .015), hand_r=(.125, -.085, .015)),
              34: dict(hip=(-.165, 0, -.368), lean=6, curl=16, head=(16, 0, 0),
                       foot_l=(.004, .075, .06, 4), foot_r=(.004, -.075, .06, 4), hand_l=(.12, .09, -.01), hand_r=(.12, -.09, -.01)),
              38: dict(hip=(-.168, 0, -.336), lean=-13, curl=2, head=(-10, 0, 0),
                       foot_l=(.07, .08, .115, 34), foot_r=(.07, -.08, .115, 34), hand_l=(.12, .095, .03), hand_r=(.12, -.095, .03)),
              44: {**SIT, "hip": (-.165, 0, -.366), "curl": 9, "head": (12, 0, 0)},
              48: {**SIT, "hip": (-.165, 0, -.354), "lean": -3, "foot_l": (.185, .085, .09, 76), "foot_r": (.185, -.085, .09, 76)},
              60: SIT},
        face={0: "idle", 33: "oof", 46: "blink", 49: "idle"}),
    "sit_loop": dict(length=72, loop=True, keys={0: SIT, 72: SIT}, layer=sit_layer,
                     face={0: "idle", 30: "blink", 34: "idle"}),
}


def face_at(track, frame):
    return track[max(f for f in track if f <= frame)]
