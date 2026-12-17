"""Body language for a character: the same actions, carried differently.

MOVES = "feminine"       in the character file, or render.py --moves masculine. "neutral" is the plain set from actions.py.

feminine: narrow steps, weight on one leg, hips that sway, hands near the body, smaller and rounder moves, a pout instead of a stomp.
masculine: wide stance, quiet hips, shoulders that swing, arms away from the body, bigger and heavier moves.
These are starting points. The character's own personality comes first: see "Feminine, masculine, or neither" in references/animation.md.
"""
import math

from actions import ACTIONS, SIT, TAU, breathe, make_gait, smooth01

STYLES = ("neutral", "feminine", "masculine")
# How each style stands. Every key that leaves a channel out gets it from here, so actions still chain through the standing pose.
STAND = {
    "feminine": dict(hip=(0, .012, -.003), hips=(4, -3), chest=(-2, 2), head=(0, 0, 3), elbows=.6, knees=.2,
                     foot_l=(-.004, .036, .06, 0), foot_r=(.026, -.04, .06, 0), swing_l=(3, 13, 14, -3, 1), swing_r=(-2, 13, 18, -2, 1),
                     shoulder_l=(0, -5), shoulder_r=(0, -3), wrist_l=(-8, 20), wrist_r=(-10, 20), grip=.3),
    "masculine": dict(curl=-2, head=(1, 0, 0), knees=1.6, foot_l=(.004, .068, .06, 0), foot_r=(-.004, -.068, .06, 0),
                      swing_l=(1, 25, 18, 5, 1), swing_r=(1, 25, 18, 5, 1), wrist_l=(0, 15), wrist_r=(0, 15), grip=.55),
}


def carried(keys, style, width, reach, size):
    """The keys of a ready-made action in another style. width: feet, reach: hands to the side, size: lean, curl and head."""
    out = {}
    for f, key in keys.items():
        new = dict(STAND[style])
        if key:
            new.update(hips=(0, 0), chest=(0, 0), head=(0, 0, 0), hip=(0, 0, 0), curl=0)
        for k, v in key.items():
            if k.startswith("foot_"):
                v = (v[0], v[1] * width, *v[2:])
            elif k.startswith("hand_") and not isinstance(v, str) and not isinstance(v[0], str):
                v = (v[0], v[1] * reach, v[2])
            elif k in ("lean", "curl"):
                v = v * size
            elif k == "head":
                v = tuple(x * size for x in v)
            new[k] = v
            if k.startswith("hand_"):                       # a target for the hand, so the arm does not hang
                new.pop(f"swing_{k[-1]}", None)
        out[f] = new
    return out


def pout_layer(f, p):
    if 24 <= f <= 40:                                       # "hmph": two small shakes of the head, dying out
        n, t, r = p["head"]
        p["head"] = (n, t + 9 * smooth01((f - 24) / 3) * smooth01((40 - f) / 12) * math.sin(TAU * (f - 24) / 9), r)
    return p


def feminine():
    s = "feminine"
    stand = STAND[s]
    a = {n: {**x, "keys": carried(x["keys"], s, .74, .86, .85)} for n, x in ACTIONS.items() if n not in ("walk", "run")}
    a["idle"] = {**ACTIONS["idle"], "keys": {0: stand, 72: stand}, "layer": idle_layer(.005, 1.6, 1.1, 3)}
    a["walk"] = make_gait(24, .078, .58, lift=.032, knee=7, lean=1, push=28,
                          width=.02, sway=.013, roll=4.5, twist=5, chest=4, tilt=3,
                          arm=(-25, 15), out=13, bend=(6, 24), inward=-5, shoulder=6, drop=5, wrist=15, palm=30, grip=.28)
    a["run"] = make_gait(18, .108, .36, lift=.08, knee=22, lean=8, push=44, bounce=.017,
                         width=.026, sway=.008, roll=4, twist=6, chest=7, tilt=2.5,
                         arm=(-36, 14), out=18, bend=(66, 92), inward=12, shoulder=9, drop=5, wrist=17, palm=65, grip=.35)
    cheeks = dict(hand_l="cheek", hand_r="cheek", elbows=.15)
    back = dict(foot_l=(-.04, .036, .06, 0), foot_r=(-.04, -.036, .06, 0), knees=-.2)
    a["surprised"] = dict(length=60, loop=False, keys={      # a small hop back, both hands fly to the cheeks
        0: stand,
        5: dict(hip=(0, 0, -.035), lean=6, head=(8, 0, 0), elbows=.3, knees=.1, foot_l=(-.01, .036, .06, 0), foot_r=(.01, -.038, .06, 0),
                hand_l=(.06, .045, -.125), hand_r=(.06, -.045, -.125)),
        11: dict(hip=(-.02, 0, .045), lean=-6, curl=-4, head=(-8, 0, 0), knees=0, foot_l=(-.02, .036, .105, -18), foot_r=(-.03, -.036, .115, -26), **cheeks),
        17: dict(hip=(-.04, 0, -.03), lean=3, curl=2, head=(3, 0, 3), **back, **cheeks),
        23: dict(hip=(-.04, 0, -.004), lean=-3, curl=-2, head=(-3, 0, 5), **back, **cheeks),
        46: dict(hip=(-.04, 0, -.006), lean=-2, curl=-1, head=(-2, 0, 8), **back, **cheeks),
        60: stand}, face=ACTIONS["surprised"]["face"])
    akimbo = dict(hip=(0, .02, -.006), hips=(5, 0), chest=(-3, -6), foot_l=(-.004, .036, .06, 0), foot_r=(.04, -.05, .06, 0), knees=.2,
                  hand_l=(.012, .045, -.118), hand_r=(.012, -.045, -.118))
    a["angry"] = dict(length=72, loop=False, layer=pout_layer, keys={      # breathes in, hands on hips, turns the head away and pouts
        0: stand,
        9: {**akimbo, "lean": -4, "curl": -4, "head": (-9, 4, 0), "hip": (0, .01, .004)},
        16: {**akimbo, "lean": 5, "curl": 4, "head": (9, 2, -3), "hip": (.008, .02, -.018)},
        23: {**akimbo, "lean": -3, "curl": -2, "head": (-7, 22, 7)},
        58: {**akimbo, "lean": -2, "curl": -1, "head": (-5, 24, 9)},
        72: stand}, face={0: "idle", 7: "pout", 66: "blink", 69: "idle"})
    wing = lambda f, o, z: dict(hand_l=(f, o, z), hand_r=(f, -o, z), elbows=.5)  # noqa: E731
    a["jump"] = dict(length=42, loop=False, keys={           # a light hop with one heel kicked up
        0: stand,
        7: dict(hip=(-.015, 0, -.065), lean=13, curl=5, head=(-5, 0, 0), knees=-.1, foot_l=(0, .036, .06, 0), foot_r=(0, -.036, .06, 0), **wing(-.05, .075, -.12)),
        13: dict(hip=(.006, 0, .04), lean=1, curl=-3, head=(-9, 0, 4), knees=0, foot_l=(-.004, .034, .105, -42), foot_r=(-.03, -.036, .12, -48), **wing(.045, .105, -.07)),
        18: dict(hip=(0, 0, .12), hips=(3, 0), lean=1, curl=-2, head=(-6, 0, 8), knees=0, foot_l=(.004, .034, .20, -34), foot_r=(-.115, -.036, .27, -70), **wing(.05, .115, -.03)),
        23: dict(hip=(0, 0, .04), lean=3, curl=0, head=(4, 0, 5), knees=0, foot_l=(.004, .036, .108, -18), foot_r=(-.04, -.036, .14, -34), **wing(.045, .115, -.06)),
        26: dict(hip=(0, 0, -.018), lean=5, curl=2, head=(6, 0, 3), knees=0, foot_l=(.004, .036, .06, 0), foot_r=(-.004, -.036, .062, -4), **wing(.045, .1, -.08)),
        29: dict(hip=(-.012, 0, -.055), lean=10, curl=4, head=(4, 0, 0), knees=-.1, foot_l=(.004, .036, .06, 0), foot_r=(0, -.036, .06, 0), **wing(.04, .085, -.12)),
        36: {**stand, "hip": (0, .008, 0), "lean": -1}, 42: stand}, face=ACTIONS["jump"]["face"])
    together = dict(knees=-.35, elbows=.5)
    sit = {**SIT, **together, "head": (2, 0, 4), "foot_l": (.185, .034, .062, 66), "foot_r": (.185, -.034, .062, 66), "hand_l": (.115, -.02, -.11), "hand_r": (.12, .02, -.105)}
    down = carried(ACTIONS["sit_down"]["keys"], s, .5, .86, .8)
    a["sit_down"] = {**ACTIONS["sit_down"], "keys": {0: stand, **{f: {**k, **together} for f, k in down.items() if 0 < f < 60}, 60: sit}}
    a["sit_loop"] = dict(length=72, loop=True, keys={0: sit, 72: sit}, face=ACTIONS["sit_loop"]["face"], layer=sit_soft)
    return a


def sit_soft(f, p):
    p = breathe(72, 2, 1.1, 6)(f, p)
    w = 5 * math.sin(TAU * 2 * f / 72)                       # both feet tip together
    for k in ("foot_l", "foot_r"):
        p[k] = (*p[k][:3], p[k][3] + w)
    return p


def masculine():
    s = "masculine"
    stand = STAND[s]
    a = {n: {**x, "keys": carried(x["keys"], s, 1.28, 1.14, 1)} for n, x in ACTIONS.items() if n not in ("walk", "run")}
    a["idle"] = {**ACTIONS["idle"], "keys": {0: stand, 72: stand}, "layer": idle_layer(.002, .3, 1.7, 2)}
    a["walk"] = make_gait(24, .092, .58, lift=.036, knee=9, lean=2, push=26,
                          width=.058, sway=.009, roll=.5, twist=2, chest=8, tilt=.5,
                          arm=(-24, 24), out=25, bend=(12, 28), inward=5, shoulder=7, wrist=5, palm=15, grip=.6)
    a["run"] = make_gait(18, .138, .36, lift=.10, knee=25, lean=15, push=48, bounce=.02,
                         width=.05, sway=.004, roll=1, twist=4, chest=10, tilt=.5,
                         arm=(-50, 28), out=18, bend=(84, 102), inward=14, shoulder=12, wrist=4, palm=15, grip=.95)
    wide = dict(foot_l=(.02, .075, .06, 0), foot_r=(-.085, -.08, .06, 0), knees=1.6)
    guard = dict(hand_l=(.10, .085, .0), hand_r=(.075, -.10, -.03), elbows=.6)
    a["surprised"] = dict(length=60, loop=False, keys={      # one heavy step back, weight low, hands up in front of the chest
        0: stand,
        5: dict(hip=(.005, 0, -.03), lean=6, head=(8, 0, 0), elbows=.6, hand_l=(.05, .085, -.12), hand_r=(.04, -.095, -.13),
                foot_l=(.008, .07, .06, 0), foot_r=(-.015, -.072, .06, 0), knees=1.6),
        10: dict(hip=(-.03, -.008, .006), lean=-9, curl=-5, head=(-8, 0, 0), foot_l=(.02, .072, .06, 0), foot_r=(-.06, -.08, .10, -10), **guard),
        15: dict(hip=(-.045, -.008, -.05), lean=4, curl=3, head=(3, 0, 0), chest=(0, -8), **wide, **guard),
        23: dict(hip=(-.04, -.008, -.034), lean=0, curl=0, head=(-2, 0, 0), chest=(0, -8), **wide, **guard),
        46: dict(hip=(-.04, -.008, -.036), lean=1, curl=1, head=(-1, 4, 0), chest=(0, -6), **wide, **guard),
        60: stand}, face=ACTIONS["surprised"]["face"])
    firm = dict(foot_l=(.004, .07, .06, 0), foot_r=(-.004, -.07, .06, 0), knees=1.6)
    salute = dict(hip=(.005, -.008, -.004), lean=-2, curl=-3, hand_l="temple", hand_r=(.01, -.10, -.15), elbows=.8, **firm)
    a["wink"] = dict(length=60, loop=False, keys={           # a short nod and a two-finger salute, feet stay put
        0: stand, 7: dict(hip=(0, 0, -.022), lean=5, head=(8, 0, 0), hand_l=(.07, .095, -.11), hand_r=(.01, -.10, -.15), elbows=.8, **firm),
        16: {**salute, "head": (-7, 5, 5)}, 21: {**salute, "head": (-3, 5, 7)}, 36: {**salute, "head": (-4, 5, 6)},
        43: {**salute, "head": (2, 4, 3), "hand_l": (.12, .12, .07)}, 60: stand}, face=ACTIONS["wink"]["face"])
    sit = {**SIT, "knees": 2.2, "curl": 3, "foot_l": (.185, .105, .062, 72), "foot_r": (.185, -.105, .062, 72), "hand_l": (.125, .05, -.10), "hand_r": (.125, -.05, -.10)}
    a["sit_down"]["keys"][60] = sit
    a["sit_loop"] = {**ACTIONS["sit_loop"], "keys": {0: sit, 72: sit}, "layer": breathe(72, 2, 1.5, 4)}
    return a


def idle_layer(sway, roll, depth, look):
    """Breathing, plus a slow shift of the weight."""
    breath = breathe(72, 2, depth, look)

    def layer(f, p):
        p = breath(f, p)
        w = math.sin(TAU * f / 72)
        x, y, z = p["hip"]
        p["hip"] = (x, y + sway * w, z)
        p["hips"] = (p["hips"][0] + roll * w, p["hips"][1])
        for k, late in (("l", 0), ("r", .4)):                # shoulders rise with the breath, the arms drift after them
            (a, up), (fore, *rest) = p[f"shoulder_{k}"], p[f"swing_{k}"]
            p[f"shoulder_{k}"] = (a, up + 1.6 * math.sin(TAU * 2 * f / 72))
            p[f"swing_{k}"] = (fore + 1.5 * math.sin(TAU * f / 72 - late), *rest)
        p["chest"] = (p["chest"][0] - .4 * roll * w, p["chest"][1])
        return p
    return layer


def actions_for(style="neutral"):
    """The ready-made actions in this style."""
    if style not in STYLES:
        raise SystemExit(f"unknown moves {style!r}; have {', '.join(STYLES)}")
    return dict(ACTIONS) if style == "neutral" else {"feminine": feminine, "masculine": masculine}[style]()
