"""Expressions for models that already have face shape keys (blendshapes, morph targets) instead of a drawn face.

Avatars from VRoid (VRM), Ready Player Me, Avaturn or Character Creator, and heads made with an ARKit add-on, can move their own
eyelids, brows and mouth. ShapeFace finds their keys whatever the naming (eyeBlinkLeft, eyeBlink_L, Eye_Blink_L, Fcl_EYE_Close_L ...)
and turns the same expression names the drawn faces use, "happy", "sad", "laugh" ..., into weights for them. A generated model whose
eyes and mouth are only painted on cannot do this: shape keys need modelled lids and lips, so it keeps the drawn face.

Tune a character in its file:
    SHAPE_FACES = {"happy": {"mouthSmileLeft": .9, "mouthSmileRight": .9}, "smug": {"mouthSmileLeft": .7, "browDownRight": .5}}
Entries replace the expression of that name, or add a new one; names are ARKit's (or the VRM presets', for a VRM model).
"""
import re

SIDES = ("Left", "Right")
ARKIT = [f"{p}{s}" for p in ("eyeBlink", "eyeLookDown", "eyeLookIn", "eyeLookOut", "eyeLookUp", "eyeSquint", "eyeWide") for s in SIDES] + [
    "jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose", "mouthFunnel", "mouthPucker", "mouthLeft", "mouthRight",
    *[f"{p}{s}" for p in ("mouthSmile", "mouthFrown", "mouthDimple", "mouthStretch") for s in SIDES],
    "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
    *[f"{p}{s}" for p in ("mouthPress", "mouthLowerDown", "mouthUpperUp", "browDown") for s in SIDES],
    "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight",
    "noseSneerLeft", "noseSneerRight", "tongueOut"]
# VRM expression presets, with the names VRoid and VRM 0.x use for them
VRM = {"happy": ("happy", "joy", "alljoy"), "angry": ("angry", "allangry"), "sad": ("sad", "sorrow", "allsorrow"),
       "relaxed": ("relaxed", "fun", "allfun"), "surprised": ("surprised", "allsurprised"),
       "blink": ("blink", "eyeclose", "alleyeclose"), "blinkLeft": ("blinkleft", "eyecloseleft"), "blinkRight": ("blinkright", "eyecloseright"),
       "aa": ("aa", "mtha"), "ih": ("ih", "mthi"), "ou": ("ou", "mthu"), "ee": ("ee", "mthe"), "oh": ("oh", "mtho")}


def _both(name, w):
    return {f"{name}Left": w, f"{name}Right": w}


def _mix(*parts):
    out = {}
    for p in parts:
        out.update(p)
    return out


# Weights for each expression the face kits draw. Cover the mouth: the eyes and brows alone should still tell them apart.
EXPRESSIONS = {
    "idle": _mix(_both("mouthSmile", .12), _both("eyeSquint", .06)),
    "blink": _both("eyeBlink", 1),
    "happy": _mix(_both("mouthSmile", .78), _both("cheekSquint", .5), _both("eyeSquint", .45), _both("mouthDimple", .2), _both("browOuterUp", .15)),
    "laugh": _mix(_both("mouthSmile", 1), {"jawOpen": .42}, _both("cheekSquint", .85), _both("eyeSquint", .8), _both("eyeBlink", .55),
                  {"browInnerUp": .25}, _both("mouthUpperUp", .3), _both("mouthLowerDown", .35)),
    "sad": _mix({"browInnerUp": 1}, _both("mouthFrown", .85), {"mouthShrugLower": .5}, _both("eyeLookDown", .5), _both("eyeBlink", .22),
                _both("mouthPress", .25), _both("browOuterUp", 0)),
    "angry": _mix(_both("browDown", .95), _both("eyeSquint", .5), _both("noseSneer", .45), _both("mouthFrown", .45), _both("mouthPress", .35),
                  {"jawForward": .1}),
    "surprised": _mix(_both("eyeWide", .9), {"browInnerUp": .8}, _both("browOuterUp", .8), {"jawOpen": .32, "mouthFunnel": .25}),
    "pout": _mix({"mouthPucker": .95, "mouthFunnel": .15, "mouthShrugLower": .6, "mouthShrugUpper": .3, "cheekPuff": .25},
                 _both("browDown", .4), {"browInnerUp": .3}, _both("eyeSquint", .2)),
    "curious": _mix({"browOuterUpLeft": .9, "browInnerUp": .45}, _both("eyeWide", .35), {"mouthPucker": .25, "mouthLeft": .15}),
    "curious_up": _mix({"browOuterUpLeft": .65, "browInnerUp": .35}, _both("eyeLookUp", .6), {"mouthPucker": .12}),
    "skeptical": {"browDownRight": .65, "browOuterUpLeft": .5, "eyeSquintRight": .55, "mouthLeft": .3, "mouthPressLeft": .3},
    "wink": _mix({"eyeBlinkRight": 1, "cheekSquintRight": .6, "mouthSmileRight": .7, "mouthSmileLeft": .45}, {"browOuterUpLeft": .2}),
    "oof": _mix(_both("eyeBlink", .7), _both("eyeSquint", .7), _both("browDown", .4), {"browInnerUp": .4}, _both("mouthStretch", .5),
                _both("mouthLowerDown", .2)),
    "eyeroll": _mix(_both("eyeLookUp", .9), _both("browOuterUp", .2), {"mouthLeft": .2}, _both("mouthPress", .2)),
}
EXPRESSIONS_VRM = {
    "idle": {"relaxed": .15}, "blink": {"blink": 1}, "happy": {"happy": .8}, "laugh": {"happy": 1, "aa": .4}, "sad": {"sad": 1},
    "angry": {"angry": 1}, "surprised": {"surprised": 1}, "pout": {"angry": .35, "ou": .45}, "curious": {"surprised": .35},
    "curious_up": {"surprised": .3}, "skeptical": {"angry": .3, "relaxed": .2}, "wink": {"blinkRight": 1, "happy": .4},
    "oof": {"blink": .5, "angry": .3, "ee": .3}, "eyeroll": {"relaxed": .3},
}


def squash(name):
    """A key's name reduced for matching: lower case, no separators, a lone L or R spelled out. eyeBlink_L and Eye_Blink_L give eyeblinkleft."""
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    words = [w.lower() for w in re.split(r"[^A-Za-z0-9]+", words) if w]
    return "".join({"l": "left", "r": "right"}.get(w, w) for w in words)


class ShapeFace:
    """The face keys of one character, and the expression they show."""

    def __init__(self, meshes):
        self.keys, self.kind = {}, None
        arkit = {squash(n): n for n in ARKIT}
        vrm = {alias: n for n, names in VRM.items() for alias in names}
        found = {"arkit": {}, "vrm": {}}
        self.cleared = 0
        for o in meshes:
            blocks = o.data.shape_keys.key_blocks if getattr(o.data, "shape_keys", None) else []
            for b in blocks[1:]:
                s = squash(b.name)
                for table, kind in ((arkit, "arkit"), (vrm, "vrm")):
                    hit = max((a for a in table if s.endswith(a)), key=len, default=None)   # prefixes such as blendShape1. are ignored
                    if hit:
                        found[kind].setdefault(table[hit], []).append(b)
        self.kind = max(found, key=lambda k: len(found[k]))
        for o in meshes:                                     # an animation that came with the model would overwrite every weight
            sk = getattr(o.data, "shape_keys", None)
            if sk and sk.animation_data and any(b in sk.key_blocks.values() for v in found[self.kind].values() for b in v):
                sk.animation_data_clear()
                self.cleared += 1
            if sk:
                for b in sk.key_blocks[1:]:
                    b.value = 0.0
        self.keys = found[self.kind]
        self.table = {k: dict(v) for k, v in (EXPRESSIONS if self.kind == "arkit" else EXPRESSIONS_VRM).items()}
        self.now = {}

    def __bool__(self):                                      # enough keys to make faces with
        return len(self.keys) >= (12 if self.kind == "arkit" else 4)

    def tune(self, table):
        for name, weights in table.items():
            self.table[name] = dict(weights)

    def weights(self, name, fallback=None):
        while name not in self.table and fallback and name in fallback and name != "idle":
            name = fallback[name]
        return self.table.get(name, self.table.get("idle", {}))

    def show(self, weights, ease=0.0):
        """Set the keys. ease 0 jumps, .5 goes half way from the face shown before (for a softer change between expressions)."""
        target = {k: 0.0 for k in self.keys}
        target.update({k: v for k, v in weights.items() if k in self.keys})
        for k, v in target.items():
            v = self.now.get(k, 0.0) * ease + v * (1 - ease)
            self.now[k] = v
            for b in self.keys[k]:
                b.value = max(0.0, min(1.0, v))

    def missing(self, name):
        """Keys an expression asks for that this model does not have."""
        return [k for k in self.table.get(name, {}) if k not in self.keys]


def from_performance(m, mouth, blink=1.0, silent=1.0):
    """ARKit weights for a moment of a talking film: perform.py's mood values m and lipsync's viseme (width, opening, round, teeth, tongue)."""
    width, opening, round_, teeth, tongue = mouth
    smile, w = m["smile"], {}

    def put(*parts, **more):
        for p in parts:
            w.update(p)
        w.update(more)
    put(_both("mouthSmile", max(0, smile) * .8), _both("mouthFrown", max(0, -smile) * .8))
    put(_both("eyeSquint", m["squint"] * .7 + m["arc"] * .5), _both("cheekSquint", m["squint"] * .6 + m["arc"] * .7))
    shut = 1 - min(1, m["open"]) * blink
    put(_both("eyeBlink", max(shut, m["arc"] * .6)), _both("eyeWide", max(0, m["open"] - 1) * 3))
    up, worry = m["up"], m["worry"]
    w["browInnerUp"] = max(0, up) * .6 + max(0, worry) * .8
    put(_both("browOuterUp", max(0, up) * .6), _both("browDown", max(0, -worry) * .9 + max(0, -up) * .4))
    w["browOuterUpLeft"] = w["browOuterUpLeft"] + m["uneven"] * .5
    look_x, look_y = m["look_x"], m["look_y"]
    put({"eyeLookOutLeft": max(0, look_x), "eyeLookInRight": max(0, look_x), "eyeLookInLeft": max(0, -look_x),
              "eyeLookOutRight": max(0, -look_x)}, _both("eyeLookDown", max(0, look_y)), _both("eyeLookUp", max(0, -look_y)))
    w["jawOpen"] = opening * .55 + m["part"] * .3 * silent
    w["mouthFunnel"], w["mouthPucker"] = round_ * opening * .6, round_ * (1 - opening) * .7
    put(_both("mouthStretch", max(0, width - 1) * 1.2), _both("mouthUpperUp", teeth * .25 * (1 - silent)))
    if width < .9 and opening < .05:                         # m b p: lips pressed
        put(_both("mouthPress", .5), mouthClose=.3)
    w["tongueOut"] = 0.0
    put(_both("mouthLowerDown", tongue * .2))
    return w


def vrm_performance(m, mouth, blink=1.0, silent=1.0):
    """The same moment for a VRM model, which has a few whole-face presets and five vowels instead of ARKit's parts."""
    width, opening, round_, teeth, tongue = mouth
    return {"happy": max(0, m["smile"]) * .7 + m["arc"] * .3, "sad": max(0, m["worry"]) * .8, "angry": max(0, -m["worry"]) * .8,
            "surprised": max(0, m["open"] - 1) * 3, "blink": max(1 - min(1, m["open"]) * blink, m["arc"] * .6),
            "aa": opening * (1 - round_) * .8, "oh": opening * round_ * .8, "ou": round_ * (1 - opening) * .7,
            "ee": max(0, width - 1) * 2 * (1 - round_), "ih": teeth * .3 * (1 - opening)}
