"""Pip: an original sample character. Copy this file and edit it to make a new one.

build(faces, pixel) must return a charkit.Character. Slots make the wardrobe:
every item is a separate mesh on the same skeleton, so every action works with every outfit.
"""
import math

# Matrix and Vector come from charkit too. A plain "from mathutils import" works only after Blender (bpy) is loaded.
from charkit import Character

SKIN = "#f6cfae"
WARDROBE = {  # what each slot offers; the first item is the default
    "hair": ["beanie", "buns"],
    "top": ["hoodie", "stripes"],
    "bottom": ["pants", "shorts"],
    "bag": ["satchel"],
}


def build(faces, pixel=False):
    c = Character(extra_bones=[                              # swinging parts get their own bone
        ("Pompom", "Head", (-.01, 0, .985), (-.01, 0, 1.04)),
        ("L_Bun", "Head", (-.01, .085, .93), (-.01, .13, .97)),
        ("R_Bun", "Head", (-.01, -.085, .93), (-.01, -.13, .97)),
    ])
    edge = .82 if pixel else .75
    for name, color, shade, rim in (
            ("skin", SKIN, "#e8b48f", None), ("brown", "#5b3a2e", "#472c24", None),
            ("mustard", "#e3a83b", "#c48a2a", None), ("cream", "#fbeed7", "#e6d3b3", None),
            ("coral", "#e0705a", "#c25844", "#cc6250"), ("white", "#fdf8ef", "#e3dccf", "#e8e1d4"),
            ("navy", "#3f5578", "#334663", "#4a6288"), ("teal", "#3f8f8c", "#2f7371", "#367f7d"),
            ("teal_far", "#37807e", "#2f7371", "#2f7371"), ("leather", "#8a5638", "#6f432a", None)):
        c.material(name, color, shade, rim, rim_at=edge)
    c.load_faces(faces)

    # --- base: head, hands, legs, boots. Always worn.
    c.part("base", "body")
    c.ball("face", (0, 0, .846), (.107, .118, .108), "face", "Head", n=64,
           uv=lambda v: ((v.y + .15) / .3, (v.z - .7) / .3))
    c.tube("neck", [(-.005, 0, .67), (-.02, 0, .76)], [.024, .022], "skin", c.by_height((.73, "Head"), (.69, "Neck")))
    for s, sign in (("L", 1), ("R", -1)):
        c.ball(f"{s}_ear", (-.005, sign * .118, .82), (.016, .02, .026), "skin", "Head")
        hand = c.joint(f"{s}_Hand")
        c.ball(f"{s}_hand", hand + (c.joint(f"{s}_Hand") - c.joint(f"{s}_Forearm")).normalized() * .022,
               (.019, .021, .026), "skin", f"{s}_Hand")
        c.ball(f"{s}_thumb", hand + type(hand)((.018, sign * .004, -.012)), (.009, .009, .014), "skin", f"{s}_Hand")
        leg = c.by_height((.47, "Hip"), (.40, f"{s}_Thigh"), (.28, f"{s}_Thigh"), (.21, f"{s}_Calf"), (0, f"{s}_Calf"))
        c.tube(f"{s}_leg", [(0, sign * .042, .43), (0, sign * .046, .24), (0, sign * .05, .06)], [.036, .031, .027], "skin", leg)
        c.ball(f"{s}_boot", (.032, sign * .054, .03), (.074, .04, .033), "leather", f"{s}_Foot")
        c.tube(f"{s}_shaft", [(0, sign * .05, .115), (0, sign * .05, .04)], [.041, .038], "leather", f"{s}_Foot")
        c.ball(f"{s}_sole", (.033, sign * .054, .008), (.077, .043, .013), "cream", f"{s}_Foot")

    # --- hair: the cap is one ball with the face opening cut away
    def fringe(p):
        if p.x > .03:
            return p.z > .879 + .018 * abs(math.sin(p.y * 62)) - .55 * max(0, abs(p.y) - .085)
        return p.z > .79 + max(0, p.x) * 1.5

    for item in ("beanie", "buns"):
        c.part("hair", item)
        c.ball(f"{item}_hair", (-.012, 0, .856), (.12, .13, .122), "brown", "Head", n=140, keep=fringe)
    c.part("hair", "beanie")
    c.ball("beanie_cap", (-.012, 0, .888), (.129, .139, .112), "mustard", "Head", n=96, keep=lambda p: p.z > .915)
    c.tube("beanie_cuff", [(-.012, 0, .902), (-.012, 0, .934)], [(.131, .141), (.126, .135)], "cream", "Head", n=48)
    c.ball("pompom", (-.012, 0, 1.015), .034, "cream", "Pompom")
    c.part("hair", "buns")
    for s, sign in (("L", 1), ("R", -1)):
        c.ball(f"{s}_bun", (-.012, sign * .108, .95), .043, "brown", f"{s}_Bun")
        c.ball(f"{s}_tie", (-.012, sign * .086, .932), (.028, .02, .028), "coral", "Head")

    # --- tops: same cut, different material and details
    spine = c.by_height((.64, "Spine2"), (.58, "Spine2"), (.50, "Spine1"), (.45, "Hip"))
    for item, mat, cuff in (("hoodie", "coral", "cream"), ("stripes", "white", "white")):
        c.part("top", item)
        c.tube(f"{item}_torso", [(0, 0, .455), (0, 0, .52), (-.002, 0, .6), (-.003, 0, .65), (-.003, 0, .685)],
               [(.07, .09), (.073, .09), (.061, .076), (.047, .06), (.026, .032)], mat, spine, n=40)
        for s, sign in (("L", 1), ("R", -1)):
            sh, h = c.joint(f"{s}_Upperarm"), c.joint(f"{s}_Hand")
            sh = sh - type(sh)((0, sign * .012, .004))
            c.tube(f"{item}_{s}_sleeve", [sh, sh.lerp(h, .35), sh.lerp(h, .7), sh.lerp(h, .95)],
                   [.037, .037, .04, .029], mat, c.arm_weights(s))
            c.ball(f"{item}_{s}_shoulder", sh, .0375, mat, f"{s}_Clavicle")
            c.tube(f"{item}_{s}_cuff", [sh.lerp(h, .93), sh.lerp(h, 1.03)], [.029, .027], cuff, f"{s}_Forearm", sub=3)
    c.part("top", "hoodie")
    c.ball("hood", (-.055, 0, .675), (.05, .072, .038), "coral", "Spine2")
    c.ball("pocket", (.052, 0, .505), (.026, .046, .024), "cream", "Spine1")
    c.part("top", "stripes")
    for k, (z, r) in enumerate(((.49, (.0745, .0925)), (.54, (.0735, .0905)), (.59, (.065, .081)))):
        c.tube(f"stripe_{k}", [(0, 0, z - .009), (0, 0, z + .009)], [r, r], "navy", spine, n=48, sub=3)

    # --- bottoms: the far leg is a tone darker so the two legs stay readable when flat or tiny
    for item, hem, z in (("pants", .05, .1), ("shorts", .058, .27)):
        c.part("bottom", item)
        c.ball(f"{item}_hips", (0, 0, .44), (.062, .084, .042), "teal", "Hip")
        for s, sign in (("L", 1), ("R", -1)):
            w = c.by_height((.46, "Hip"), (.39, f"{s}_Thigh"), (.28, f"{s}_Thigh"), (.2, f"{s}_Calf"), (0, f"{s}_Calf"))
            c.tube(f"{item}_{s}", [(0, sign * .04, .455), (0, sign * .045, (.455 + z) / 2), (0, sign * .049, z)],
                   [(.058, .046), (.054, .049), (hem, hem)], "teal_far" if s == "L" else "teal", w)

    c.part("bag", "satchel")
    c.ball("satchel", (-.015, -.112, .43), (.05, .022, .042), "leather", "Hip")
    c.tube("strap", [(.0, -.1, .46), (.066, -.05, .53), (.06, .02, .6), (.01, .055, .672), (-.05, .03, .62), (-.066, -.04, .54), (-.02, -.1, .46)],
           [(.004, .01)] * 7, "leather", spine, n=12)

    c.scale_head(1.28 if pixel else 1.15)                     # small sprites read better with a bigger head
    c.wear()
    return c
