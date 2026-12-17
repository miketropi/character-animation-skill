"""Reusable body language: idle, surprised, angry, sit_down, sit_loop. See references/animation.md.

Each entry: keys, length (frames at 24 fps), loop, optional layer, and a face track {from_frame: expression}.
"""
import math

TAU = 2 * math.pi
SIT = dict(hip=(-.165, 0, -.358), curl=5, head=(2, 0, 0),
           foot_l=(.185, .085, .062, 72), foot_r=(.185, -.085, .062, 72),
           hand_l=(.12, .035, -.115), hand_r=(.12, -.035, -.115))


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


ACTIONS = {
    "idle": dict(
        length=72, loop=True, keys={0: {}, 72: {}}, layer=breathe(72, 2, 1.4, 5),
        face={0: "idle", 40: "blink", 44: "idle"}),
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
