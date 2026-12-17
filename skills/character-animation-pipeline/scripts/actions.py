"""Reusable body language: idle, wave, walk, run, jump, surprised, angry, curious, skeptical, wink, sit_down, sit_loop.
See references/animation.md. walk and run stay in place: the game moves the sprite.

Each entry: keys, length (frames at 24 fps), loop, optional layer, and a face track {from_frame: expression}.
Optional: wear={"prop": "loaf"} shows a piece in this action only; speed, in character heights per second.
A character file can add its own in a dict of the same shape, also called ACTIONS.
"""
import math

TAU = 2 * math.pi
SIT = dict(hip=(-.165, 0, -.358), curl=5, head=(2, 0, 0),
           foot_l=(.185, .085, .062, 72), foot_r=(.185, -.085, .062, 72),
           hand_l=(.12, .035, -.115), hand_r=(.12, -.035, -.115))

CHIN = dict(hip=(.022, -.012, -.01), lean=11, curl=6, head=(-7, 4, 12),
            hand_r=(.083, .028, .036), hand_l=(-.03, .08, -.14))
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


def gait(length, stride, lift, stance, crouch, bob, lean, arm, bent, push):
    """One full cycle, two steps, on the spot. stance: share of the cycle each foot spends on the ground.

    The grounded foot slides back at a steady speed, so in a game it does not skate when the sprite moves
    2 * stride / stance per cycle (in character heights).
    """
    def layer(f, p):
        t = f / length
        for key, side, phase in (("foot_l", 1, 0.0), ("foot_r", -1, .5)):
            u = (t + phase) % 1
            if u < stance:                              # heel lands in front, sole rolls, toe pushes off behind
                k = u / stance
                x, z = stride * (1 - 2 * k), 0
                pitch = 16 * max(0, 1 - k / .2) - push * smooth01((k - .62) / .38)
            else:                                       # swing: fold the knee, then reach
                k = (u - stance) / (1 - stance)
                x, z = -stride * math.cos(math.pi * k), lift * math.sin(math.pi * k) ** 1.2
                pitch = -push * (1 - smooth01(k / .6)) + 16 * smooth01((k - .55) / .45)
            heel = .075 * math.sin(math.radians(-pitch)) if pitch < 0 else .02 * math.sin(math.radians(pitch))
            p[key] = (x, side * .043, .06 + z + heel, pitch)
        step = TAU * 2 * (t - stance / 4)               # two bobs a cycle, highest as a foot passes under the body
        swing = math.cos(TAU * t)                       # +1 when the left foot is in front
        p["hip"] = (0, -.008 * math.sin(TAU * t) * (1 if stance > .5 else .4), -crouch + bob * (math.cos(step) if stance > .5 else -math.cos(step)))
        p["elbows"] = 1 - .4 * bent
        p["lean"], p["curl"] = lean, 2 + 1.5 * math.cos(step)
        p["head"] = (-lean * .3 + 1.5 * math.cos(step + .6), 3 * swing, 2 * math.sin(TAU * t))
        for key, side, s in (("hand_l", 1, -swing), ("hand_r", -1, swing)):
            ahead = max(0, s)                           # bent: 0 for loose walking arms, 1 for elbows held at right angles
            p[key] = (.015 + arm * s + bent * .012, side * (.07 + .004 * bent - .03 * ahead),
                      -.165 + bent * .055 + (.35 * arm + bent * .055) * ahead + .012 * abs(s))
        return p
    return layer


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
    "walk": dict(length=24, loop=True, speed=.283, keys={0: {}, 24: {}}, face={0: "idle"},
                 layer=gait(24, stride=.082, lift=.035, stance=.58, crouch=.009, bob=.007, lean=3, arm=.07, bent=.1, push=32)),
    "run": dict(length=18, loop=True, speed=.926, keys={0: {}, 18: {}}, face={0: "idle"},
                layer=gait(18, stride=.125, lift=.095, stance=.36, crouch=.022, bob=.022, lean=13, arm=.07, bent=1, push=48)),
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
                       hand_r=(.085, .03, .04), hand_l=(-.03, .08, -.14)),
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
