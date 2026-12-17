"""Biscuit: a stout baker boy, and a tour of what a character file may contain.

FACE_EXTRA draws glasses over every expression, proportions() makes him stocky, in_pose() puts a loaf in his hands,
and ACTIONS adds a move of his own, with the loaf visible only there.
"""
import math
import sys
from pathlib import Path

from charkit import Character, Matrix, Vector

SKIN = "#f6cfae"
INK = "#2a2030"
WARDROBE = {"hair": ["curls"], "top": ["apron"], "bottom": ["trousers"], "prop": ["loaf"]}

HOLD = dict(lean=-7, curl=-3, head=(-6, 0, 3), hand_l=(.135, -.005, -.075), hand_r=(.135, .005, -.075))


def FACE_EXTRA(pixel):
    w = 40 if pixel else 20
    return (f'<g fill="none" stroke="#5a3b2e" stroke-width="{w}"><circle cx="335" cy="612" r="112"/><circle cx="665" cy="612" r="112"/>'
            f'<path d="M447 600Q500 570 553 600"/></g>')


def build(faces, pixel=False):
    c = Character(extra_bones=[("Puff", "Head", (-.01, 0, .98), (-.01, 0, 1.05))])
    edge = .82 if pixel else .75
    for name, color, shade, rim in (
            ("skin", SKIN, "#e8b48f", None), ("orange", "#e8782a", "#c45f1c", None),
            ("hat", "#ffffff", "#dcd8d0", "#e6e2da"), ("mint", "#8fd6b6", "#6fb897", "#7cc5a5"),
            ("cream", "#f7e8c6", "#e0cfa5", "#e9d9b4"), ("trou", "#8a5a38", "#6e4528", "#7a4e30"),
            ("trou_far", "#7a4d2f", "#6e4528", "#6e4528"), ("shoe", "#3a2a24", "#2b1f1a", None),
            ("sole", "#fbeed7", "#e6d3b3", None), ("crust", "#d99a4e", "#b97c35", None),
            ("score", "#f3d49a", "#f3d49a", None)):
        c.material(name, color, shade, rim, rim_at=edge)
    c.load_faces(faces)

    c.part("base", "body")
    c.ball("face", (0, 0, .846), (.109, .121, .108), "face", "Head", n=64,
           uv=lambda v: ((v.y + .15) / .3, (v.z - .7) / .3))
    c.tube("neck", [(-.005, 0, .67), (-.02, 0, .76)], [.03, .028], "skin", c.by_height((.73, "Head"), (.69, "Neck")))
    for s, sign in (("L", 1), ("R", -1)):
        c.ball(f"{s}_ear", (-.005, sign * .122, .82), (.016, .02, .026), "skin", "Head")
        hand = c.joint(f"{s}_Hand")
        c.ball(f"{s}_hand", hand + (c.joint(f"{s}_Hand") - c.joint(f"{s}_Forearm")).normalized() * .022,
               (.022, .024, .028), "skin", f"{s}_Hand")
        c.ball(f"{s}_thumb", hand + Vector((.02, sign * .004, -.012)), (.01, .01, .015), "skin", f"{s}_Hand")
        leg = c.by_height((.47, "Hip"), (.40, f"{s}_Thigh"), (.28, f"{s}_Thigh"), (.21, f"{s}_Calf"), (0, f"{s}_Calf"))
        c.tube(f"{s}_leg", [(0, sign * .042, .43), (0, sign * .046, .24), (0, sign * .05, .06)], [.04, .034, .03], "skin", leg)
        c.ball(f"{s}_shoe", (.036, sign * .054, .032), (.08, .045, .036), "shoe", f"{s}_Foot")
        c.ball(f"{s}_sole", (.037, sign * .054, .009), (.083, .048, .014), "sole", f"{s}_Foot")

    # hair: orange cap at the back + curly fringe of little balls
    c.part("hair", "curls")
    def cap_keep(p):
        return p.z > .80 + max(0, p.x) * 1.2 and p.x < .03
    c.ball("hair_cap", (-.012, 0, .856), (.123, .135, .125), "orange", "Head", n=64, keep=cap_keep)
    cx, cz = -.012, .905
    for k in range(9):
        phi = math.radians(-72 + 18 * k)
        px, py = cx + .126 * math.cos(phi), .136 * math.sin(phi)
        c.ball(f"curl{k}", (px, py, cz - .004 + .006 * (k % 2)), (.03, .03, .027), "orange", "Head", n=16)
    for sign in (1, -1):
        for j, (xx, zz) in enumerate(((-.01, .86), (-.05, .835), (-.09, .86))):
            c.ball(f"sidecurl{sign}{j}", (xx, sign * .128, zz), .03, "orange", "Head", n=16)
        c.ball(f"backcurl{sign}", (-.1, sign * .07, .84), .036, "orange", "Head", n=16)
    c.ball("backcurl0", (-.125, 0, .85), .04, "orange", "Head", n=16)

    # chef hat
    c.tube("hat_band", [(-.012, 0, .925), (-.012, 0, .985)], [(.136, .146), (.14, .15)], "hat", "Head", n=40)
    c.ball("hat_puff", (-.012, 0, 1.05), (.15, .16, .085), "hat", "Head", n=40)
    for k in range(5):
        a = 2 * math.pi * k / 5
        c.ball(f"hat_lobe{k}", (-.012 + .095 * math.cos(a), .1 * math.sin(a), 1.03), .062, "hat", "Head", n=20)

    # shirt (cream) + apron (mint)
    spine = c.by_height((.64, "Spine2"), (.58, "Spine2"), (.50, "Spine1"), (.45, "Hip"))
    c.part("top", "apron")
    c.tube("shirt_torso", [(0, 0, .45), (.006, 0, .52), (.002, 0, .6), (-.003, 0, .65), (-.003, 0, .685)],
           [(.11, .114), (.125, .125), (.092, .108), (.05, .066), (.027, .034)], "cream", spine, n=40)
    for s, sign in (("L", 1), ("R", -1)):
        sh, h = c.joint(f"{s}_Upperarm"), c.joint(f"{s}_Hand")
        sh = sh - Vector((0, sign * .012, .004))
        c.tube(f"{s}_sleeve", [sh, sh.lerp(h, .35), sh.lerp(h, .7), sh.lerp(h, .95)],
               [.045, .045, .045, .034], "cream", c.arm_weights(s))
        c.ball(f"{s}_shoulder", sh, .046, "cream", f"{s}_Clavicle")
        c.tube(f"{s}_cuff", [sh.lerp(h, .9), sh.lerp(h, 1.02)], [.036, .034], "cream", f"{s}_Forearm", sub=3)
    c.ball("apron_front", (.004, 0, .5), (.14, .128, .14), "mint", spine,
           n=64, keep=lambda p: p.x > .0 and p.z < .625 and p.z > .385)
    c.ball("apron_bib", (.01, 0, .6), (.1, .082, .05), "mint", spine, n=40, keep=lambda p: p.x > .03 and p.z > .6)
    c.ball("apron_pocket", (.117, 0, .5), (.012, .05, .03), "hat", spine, n=20)
    for sign in (1, -1):
        c.tube(f"apron_strap{sign}", [(.075, sign * .04, .64), (.02, sign * .07, .685), (-.04, sign * .03, .69)],
               [.008, .008, .008], "mint", spine, n=10)
    c.ball("apron_bow", (-.1, 0, .5), (.03, .06, .03), "mint", spine, n=16)

    # trousers
    c.part("bottom", "trousers")
    c.ball("trou_hips", (0, 0, .45), (.105, .118, .06), "trou", "Hip")
    for s, sign in (("L", 1), ("R", -1)):
        w = c.by_height((.46, "Hip"), (.39, f"{s}_Thigh"), (.28, f"{s}_Thigh"), (.2, f"{s}_Calf"), (0, f"{s}_Calf"))
        c.tube(f"trou_{s}", [(0, sign * .04, .455), (0, sign * .045, .28), (0, sign * .049, .09)],
               [(.072, .06), (.065, .056), (.056, .05)], "trou_far" if s == "L" else "trou", w)

    c.proportions(legs=.68, wide=.016, deep=1.12)
    # loaf: placed so it lands between the hands in the present pose
    c.part("prop", "loaf")
    m = c.in_pose(HOLD, "R_Hand")
    mid = (c.joint_in(HOLD, "L_Hand") + c.joint_in(HOLD, "R_Hand")) / 2 + Vector((.045, 0, .035))
    c.ball("loaf", m @ mid, (.05, .105, .042), "crust", "R_Hand", rot=m.to_3x3(), n=40)
    for k in (-1, 0, 1):
        c.ball(f"score{k}", m @ (mid + Vector((0, k * .045, .037))), (.028, .007, .006), "score", "R_Hand",
               rot=m.to_3x3() @ Matrix.Rotation(math.radians(30), 3, "Z"), n=12)
    c.scale_head(1.4 if pixel else 1.3)
    c.wear()
    return c


# For talk.py: gestures only he has. The loaf shows while the gesture lasts.
GESTURES = {"show_loaf": {"hand_l": HOLD["hand_l"], "hand_r": HOLD["hand_r"], "lean": -5, "lift": .6, "nod": -4, "wear": {"prop": "loaf"}}}

# The loaf is there from the first frame to the last, so the action starts and ends with it already held.
LOW = dict(lean=3, hand_l=(.10, 0, -.13), hand_r=(.10, 0, -.13))
ACTIONS = {"present": dict(
    length=84, loop=False, wear={"prop": "loaf"},
    keys={0: LOW, 10: {**LOW, "hip": (0, 0, -.03), "lean": 9, "curl": 4, "head": (8, 0, 0)},
          20: {**HOLD, "hip": (.02, 0, .012), "head": (-9, 0, 6)}, 26: {**HOLD, "hip": (.01, 0, -.006)},
          46: {**HOLD, "head": (-6, 8, 8)}, 62: {**HOLD, "head": (-6, -8, -6)}, 84: LOW},
    face={0: "idle", 6: "blink", 12: "happy", 74: "idle"})}
