"""charkit: build, pose and render flat-shaded characters in Blender from plain Python.

Run with the `bpy` module (pip install bpy) or inside Blender (blender -b -P script.py).
Conventions: the character is about 1 unit tall, stands on z=0, faces +X, and its LEFT side is +Y.
"""
import contextlib
import math
from pathlib import Path
import os
import sys

try:
    import bpy
except ModuleNotFoundError:
    raise SystemExit("Blender's Python module (bpy) is not installed in this Python, " + sys.version.split()[0] + ". It exists only for Python 3.13 "
                     "(bpy 5.1 and later) and 3.11 (bpy 4.2 to 5.0): uv venv --python 3.13 .venv, then install scripts/requirements.txt "
                     "there. See references/setup.md.") from None
import numpy as np
from mathutils import Matrix, Vector

import fastdraw

# ---------------------------------------------------------------- scene and skeleton

LEFT_BONES = [  # name, parent, head, tail ("L_" is mirrored to "R_")
    ("Thigh", "Hip", (0, .042, .42), (0, .046, .24)),
    ("Calf", "L_Thigh", (0, .046, .24), (0, .05, .06)),
    ("Foot", "L_Calf", (0, .05, .06), (.07, .056, .02)),
    ("Clavicle", "Spine2", (0, .015, .655), (0, .05, .65)),
    ("Upperarm", "L_Clavicle", (0, .05, .65), (-.004, .112, .588)),
    ("Forearm", "L_Upperarm", (-.004, .112, .588), (-.004, .176, .524)),
    ("Hand", "L_Forearm", (-.004, .176, .524), (-.004, .2, .498)),
]
CENTER_BONES = [
    ("Root", None, (0, 0, 0), (.1, 0, 0)),
    ("Hip", "Root", (0, 0, .42), (0, 0, .47)),
    ("Spine1", "Hip", (0, 0, .47), (0, 0, .56)),
    ("Spine2", "Spine1", (0, 0, .56), (0, 0, .66)),
    ("Neck", "Spine2", (0, 0, .66), (0, 0, .71)),
    ("Head", "Neck", (0, 0, .71), (0, 0, .95)),
]


def lin(hex_color):
    """sRGB hex -> linear RGBA, so flat colours render as exactly the hex you typed."""
    h = hex_color.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)


def smooth(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


@contextlib.contextmanager
def quiet():
    """Blender logs a line per saved frame, which buries warnings. Errors on stderr still show."""
    sys.stdout.flush()
    keep, null = os.dup(1), os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    try:
        yield
    finally:
        os.dup2(keep, 1)
        os.close(keep)
        os.close(null)


class Character:
    """Owns the armature, the materials and every mesh part, grouped into wardrobe slots."""

    def __init__(self, extra_bones=()):
        """extra_bones: (name, parent, head, tail) for anything that should swing: hair, ears, tails."""
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        data = bpy.data.armatures.new("Rig")
        self.arm = bpy.data.objects.new("Rig", data)
        self.scene.collection.objects.link(self.arm)
        bpy.context.view_layer.objects.active = self.arm
        bpy.ops.object.mode_set(mode="EDIT")
        rows = list(CENTER_BONES)
        for side, sign in (("L", 1), ("R", -1)):
            for name, parent, head, tail in LEFT_BONES:
                rows.append((f"{side}_{name}", parent.replace("L_", f"{side}_"),
                             (head[0], sign * head[1], head[2]), (tail[0], sign * tail[1], tail[2])))
        rows += list(extra_bones)
        for name, parent, head, tail in rows:
            b = data.edit_bones.new(name)
            b.head, b.tail = head, tail
            b.parent = data.edit_bones[parent] if parent else None
        bpy.ops.object.mode_set(mode="OBJECT")
        self.bones = data.bones
        self.rest = {b.name: b.matrix_local.copy() for b in data.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in data.bones}
        self.order = []

        def walk(b):
            self.order.append(b.name)
            for c in b.children:
                walk(c)
        for b in data.bones:
            if not b.parent:
                walk(b)
        self.extra = [r[0] for r in extra_bones]
        self.mats, self.faces, self.slots, self._tag = {}, {}, {}, ("base", "body")
        self._pictures = {}
        self.source, self.is_lit = {}, False
        self.looks = {}                                      # the materials again, in the form fastdraw wants
        self._render_setup()

    # Imported rigs override these: their bone names, and limb lengths relative to the built-in skeleton.
    names = {}
    leg_scale = arm_scale = 1.0
    toe_out = 6

    def bone(self, name):
        """The rig's own name for a standard bone such as 'L_Calf' or 'Spine1'."""
        return self.names.get(name, name)

    def joint(self, name):
        return self.rest[self.bone(name)].translation.copy()

    # ------------------------------------------------------------ materials

    def material(self, name, color, shade=None, rim=None, image=None, mask=None, shade_at=-.1, rim_at=.75):
        """Flat emission colour, plus optional hard shadow band, edge tone, or image (the face).

        mask: PNG whose alpha cuts holes, for crisp shapes such as a fringe. Needs a uv function on the mesh.
        """
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nodes, link = m.node_tree.nodes, m.node_tree.links.new
        nodes.clear()
        out, em = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = lin(color)
        link(em.outputs[0], out.inputs[0])
        cur = None

        def mix(top, mask):
            nonlocal cur
            x = nodes.new("ShaderNodeMix")
            x.data_type, x.name = "RGBA", "SHADE"
            link(mask, x.inputs[0])
            if cur is None:
                x.inputs[6].default_value = lin(color)
            else:
                link(cur, x.inputs[6])
            x.inputs[7].default_value = lin(top)
            cur = x.outputs[2]

        if image:
            t = nodes.new("ShaderNodeTexImage")
            t.name = "FACE"
            t.image = bpy.data.images.load(os.path.abspath(image), check_existing=True)
            cur = t.outputs[0]
        if shade:
            g, d = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeVectorMath")
            d.operation = "DOT_PRODUCT"
            d.inputs[1].default_value = Vector((.55, -.55, .6)).normalized()
            link(g.outputs["Normal"], d.inputs[0])
            c = nodes.new("ShaderNodeMath")
            c.operation, c.inputs[1].default_value = "LESS_THAN", shade_at
            link(d.outputs["Value"], c.inputs[0])
            mix(shade, c.outputs[0])
        if rim:
            w, c = nodes.new("ShaderNodeLayerWeight"), nodes.new("ShaderNodeMath")
            c.operation, c.inputs[1].default_value = "GREATER_THAN", rim_at
            link(w.outputs["Facing"], c.inputs[0])
            mix(rim, c.outputs[0])
        if cur is not None:
            link(cur, em.inputs[0])
        if mask:
            t, clear, x = (nodes.new(f"ShaderNode{k}") for k in ("TexImage", "BsdfTransparent", "MixShader"))
            t.image = bpy.data.images.load(os.path.abspath(mask), check_existing=True)
            link(t.outputs["Alpha"], x.inputs[0])
            link(clear.outputs[0], x.inputs[1])
            link(em.outputs[0], x.inputs[2])
            link(x.outputs[0], out.inputs[0])
        self.mats[name] = m
        rgb = lambda h: [int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)] if h else None  # noqa: E731
        self.looks[m.name] = dict(color=rgb(color), shade=rgb(shade), rim=rgb(rim), shade_at=shade_at, rim_at=rim_at,
                                  image=fastdraw.pixels(image) if image else None, cut=fastdraw.pixels(mask) if mask else None)
        return m

    def load_faces(self, paths):
        """paths: {expression: png}. The first one becomes the material named 'face'."""
        self.faces = {k: bpy.data.images.load(os.path.abspath(p), check_existing=True) for k, p in paths.items()}
        self.material("face", "#ffffff", image=next(iter(paths.values())))

    FACE_FALLBACK = {"curious_up": "curious", "eyeroll": "skeptical", "curious": "surprised", "skeptical": "angry",
                     "wink": "happy", "happy": "idle", "oof": "blink", "pout": "angry",
                     "laugh": "happy", "sad": "blink"}

    def use_shape_keys(self, meshes=None, tune=None):
        """Show expressions with the model's own face shape keys (ARKit or VRM names). Returns False when it has too few."""
        import shapes
        face = shapes.ShapeFace(meshes if meshes is not None else [o for o in self.scene.objects if o.type == "MESH"])
        if not face:
            return False
        if tune:
            face.tune(tune)
        self.shape_face = face
        return True

    def expressions(self):
        """Every expression this character can show, drawn or with shape keys."""
        shaped = list(self.shape_face.table) if getattr(self, "shape_face", None) else []
        return list(dict.fromkeys([*self.faces, *shaped]))

    def face_image(self, name):
        """The drawing for an expression, or the closest one this character has."""
        while name not in self.faces and name != "idle":
            name = self.FACE_FALLBACK.get(name, "idle")
        return self.faces.get(name) or next(iter(self.faces.values()), None)

    def rest_face(self, face, pixel=False):
        """Use another face at rest: the name of one of the character's expressions, or a picture (its px_ twin in pixel art)."""
        if getattr(self, "shape_face", None) and face in self.shape_face.table:
            self.shape_face.table["idle"] = dict(self.shape_face.table[face])
            if not self.faces:
                return
        if face in self.faces:
            self.faces["idle"] = self.faces[face]
            return
        p = Path(face)
        if pixel and p.with_name("px_" + p.name).exists():
            p = p.with_name("px_" + p.name)
        if not p.exists():
            raise SystemExit(f"IDLE_FACE {face!r} is neither an expression of this character ({', '.join(self.faces)}) nor a picture")
        self.faces["idle"] = bpy.data.images.load(str(p.resolve()))

    def set_face(self, name, ease=0.0):
        if getattr(self, "shape_face", None):                # its own lids, brows and mouth
            self.shape_face.show(self.shape_face.weights(name, self.FACE_FALLBACK), ease)
        if self.faces:                                       # a model without drawn faces keeps the one it came with
            self.show_face(self.face_image(name))
        elif not getattr(self, "shape_face", None) and not getattr(self, "_told", False):
            self._told = True
            print("WARNING this character has no drawn faces and no face shape keys, so its expression will not change; see load_face_decals")

    def show_face(self, image):
        """Put one Blender image on the face."""
        self.mats["face"].node_tree.nodes["FACE"].image = image
        self.looks[self.mats["face"].name]["image"] = self._bytes(image)

    def _bytes(self, image):
        """The picture's pixels, read once."""
        if image.name not in self._pictures:
            self._pictures[image.name] = fastdraw.pixels(image)
        return self._pictures[image.name]

    # ------------------------------------------------------------ meshes

    def part(self, slot, item):
        """Following meshes belong to wardrobe slot `slot`, item `item`. Slot 'base' is always worn."""
        self._tag = (slot, item)

    def mesh(self, name, verts, faces, mat, weights, uv=None, smooth_shade=True):
        """weights: a bone name, or a function(vertex) -> {bone: weight}. uv: function(vertex) -> (u, v)."""
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in verts], [], faces)
        o = bpy.data.objects.new(name, me)
        self.scene.collection.objects.link(o)
        me.materials.append(self.mats[mat])
        me.polygons.foreach_set("use_smooth", [smooth_shade] * len(me.polygons))
        if uv:
            layer = me.uv_layers.new()
            for lp in me.loops:
                layer.data[lp.index].uv = uv(me.vertices[lp.vertex_index].co)
            if mat == "face":                                # front only; the corner of the drawing is plain skin
                for p in me.polygons:
                    if p.center.x < 0:
                        for i in p.loop_indices:
                            layer.data[i].uv = (.02, .02)
        for i, v in enumerate(me.vertices):
            for bone, w in (weights(v.co) if callable(weights) else {weights: 1}).items():
                if w > 0:
                    bone = self.bone(bone)
                    if bone not in self.rest:
                        raise KeyError(f"mesh {name!r} is weighted to unknown bone {bone!r}")
                    g = o.vertex_groups.get(bone) or o.vertex_groups.new(name=bone)
                    g.add([i], w, "REPLACE")
        o.parent = self.arm
        o.modifiers.new("Armature", "ARMATURE").object = self.arm
        self.slots.setdefault(self._tag[0], {}).setdefault(self._tag[1], []).append(o)
        return o

    @staticmethod
    def _rings(rings, caps=True):
        n = len(rings[0])
        verts = [v for r in rings for v in r]
        faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
                 for k in range(len(rings) - 1) for i in range(n)]
        if caps:
            faces += [tuple(range(n))[::-1], tuple(range((len(rings) - 1) * n, len(rings) * n))]
        return verts, faces

    def ball(self, name, center, radii, mat, weights, uv=None, rot=None, n=36, keep=None):
        """Ellipsoid. keep(point) -> bool cuts it open, e.g. a hair cap with a fringe (use n=120 for fine teeth)."""
        c, rot = Vector(center), rot or Matrix.Identity(3)
        radii = (radii,) * 3 if isinstance(radii, (int, float)) else radii
        rings = [[c + rot @ Vector((radii[0] * math.sin(p) * math.cos(q), radii[1] * math.sin(p) * math.sin(q),
                                    radii[2] * math.cos(p))) for q in np.linspace(0, 2 * math.pi, n, endpoint=False)]
                 for p in np.linspace(.02, math.pi - .02, n // 2)]
        verts, faces = self._rings(rings)
        if keep:
            verts, faces = self._trim(verts, faces, keep)
        return self.mesh(name, verts, faces, mat, weights, uv)

    @staticmethod
    def _trim(verts, faces, keep):
        """Drop what keep() rejects and pull the points along the cut onto its edge, so the outline is smooth, not stepped."""
        inside = [bool(keep(v)) for v in verts]
        faces = [f for f in faces if any(inside[i] for i in f)]
        move = {}
        for f in faces:
            for i in f:
                if inside[i]:
                    continue
                for j in f:
                    if inside[j]:
                        good, bad = verts[j], verts[i]
                        for _ in range(8):
                            mid = (good + bad) / 2
                            good, bad = (mid, bad) if keep(mid) else (good, mid)
                        if i not in move or (good - verts[i]).length < (move[i] - verts[i]).length:
                            move[i] = good
        return [move.get(i, v) for i, v in enumerate(verts)], faces

    def tube(self, name, points, radii, mat, weights, n=28, sub=8, caps=True):
        """Smooth tube through points. Each radius is r or (r_front_back, r_side). Limbs, torsos, hair, straps."""
        pts = [Vector(p) for p in points]
        rad = [r if isinstance(r, tuple) else (r, r) for r in radii]
        last, centers, rs = len(pts) - 1, [], []
        for k in range(last):
            a, b, c, d = pts[max(k - 1, 0)], pts[k], pts[k + 1], pts[min(k + 2, last)]
            for s in range(sub + (k == last - 1)):
                t = s / sub
                centers.append(.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                     + (3 * b - a - 3 * c + d) * t ** 3))
                u = smooth(t)
                rs.append([rad[k][j] * (1 - u) + rad[k + 1][j] * u for j in (0, 1)])
        rings = []
        for k, c in enumerate(centers):
            t = (centers[min(k + 1, len(centers) - 1)] - centers[max(k - 1, 0)]).normalized()
            front = Vector((1, 0, 0)) - t * t.x
            if front.length < .2:
                front = Vector((0, 0, 1)) - t * t.z
            front.normalize()
            side = t.cross(front)
            rings.append([c + front * math.cos(q) * rs[k][0] + side * math.sin(q) * rs[k][1]
                          for q in np.linspace(0, 2 * math.pi, n, endpoint=False)])
        return self.mesh(name, *self._rings(rings, caps), mat, weights)

    @staticmethod
    def by_height(*keys):
        """Weights that blend down a limb: by_height((.47,'Hip'), (.40,'L_Thigh'), ...), highest first."""
        def f(v):
            if v[2] >= keys[0][0]:
                return {keys[0][1]: 1}
            for (a, ba), (b, bb) in zip(keys, keys[1:]):
                if v[2] >= b:
                    t = smooth((a - v[2]) / (a - b))
                    return {ba: 1 - t, bb: t} if ba != bb else {ba: 1}
            return {keys[-1][1]: 1}
        return f

    def arm_weights(self, side):
        """Weights for a sleeve or bare arm running shoulder -> wrist."""
        s, e, h = (self.joint(f"{side}_{n}") for n in ("Upperarm", "Forearm", "Hand"))
        axis, length = (h - s).normalized(), (h - s).length
        elbow = (e - s).dot(axis) / length

        def f(v):
            t = (Vector(v) - s).dot(axis) / length
            a, k = smooth((t - elbow + .17) / .34), smooth((t + .1) / .28)
            return {f"{side}_Clavicle": 1 - k, f"{side}_Upperarm": k * (1 - a), f"{side}_Forearm": k * a}
        return f

    def scale_head(self, k, pivot=(0, 0, .8)):
        """Resize everything that follows only the head, including its swinging parts. Call it last."""
        own, pivot = {"Head", *[n for n in self.extra if self.parent[n] == "Head"]}, Vector(pivot)
        for items in self.slots.values():
            for o in (o for objs in items.values() for o in objs):
                if {g.name for g in o.vertex_groups} <= own:
                    for v in o.data.vertices:
                        v.co = pivot + (v.co - pivot) * k

    def proportions(self, legs=1.0, wide=0.0, deep=1.0):
        """Reshape the finished body and its skeleton together. Call it after building, before wear().

        legs: leg length, .7 for a stocky or small child. wide: extra half-width of body and stance, .02 is stout.
        deep: torso thickness from chest to back. The head keeps its size, so use scale_head for that.
        """
        hip = self.joint("Hip").z

        def move(p):
            x, y, z = p
            if abs(y) > 1e-9:                                # widen the trunk, carry the arms outward, spare neck and head
                y += math.copysign(wide * smooth(abs(y) / .05) * (1 - smooth((z - .66) / .05)), y)
            x *= 1 + (deep - 1) * smooth((z - hip + .08) / .06) * (1 - smooth((z - .62) / .06))
            z = z if z < .07 else .07 + (z - .07) * legs if z < hip else z - (hip - .07) * (1 - legs)
            return Vector((x, y, z))

        for items in self.slots.values():
            for o in (o for objs in items.values() for o in objs):
                for v in o.data.vertices:
                    v.co = move(v.co)
        bpy.context.view_layer.objects.active = self.arm
        bpy.ops.object.mode_set(mode="EDIT")
        for b in self.arm.data.edit_bones:
            b.head, b.tail = move(b.head), move(b.tail)
        bpy.ops.object.mode_set(mode="OBJECT")
        self.rest = {b.name: b.matrix_local.copy() for b in self.arm.data.bones}
        self.leg_scale *= legs

    def in_pose(self, pose, bone):
        """Matrix from a point in the posed character to the place to build it, so a prop lands right in the hands.

        pose: a key as in ACTIONS. m = c.in_pose(HOLD, "R_Hand"); c.ball("loaf", m @ c.joint_in(HOLD, "R_Hand"),
        (.05, .09, .04), "crust", "R_Hand", rot=m.to_3x3())
        """
        b = self.bone(bone)
        return self.rest[b] @ self._solve(self._land(self._full(pose)))[b].inverted()

    def joint_in(self, pose, name):
        """Where a joint is while the character holds this pose."""
        return self._solve(self._land(self._full(pose)))[self.bone(name)].translation.copy()

    def wear(self, **choice):
        """wear(hair='bob', top='hoodie', bag=None): show one item per slot and hide the rest."""
        for slot, items in self.slots.items():
            if slot != "base" and slot not in choice:
                choice[slot] = next(iter(items))
            for item, objs in items.items():
                for o in objs:
                    o.hide_render = o.hide_viewport = not (slot == "base" or choice[slot] == item)
        for slot, item in choice.items():
            if item is not None and item not in self.slots.get(slot, {}):
                raise KeyError(f"no item {item!r} in slot {slot!r}; have {list(self.slots.get(slot, {}))}")

    # ------------------------------------------------------------ animation

    REST_POSE = dict(
        hip=(0, 0, 0),            # offset of the hips from standing: forward, left, up
        lean=0, curl=0,           # degrees: whole-torso lean, and spine bend; + is forward
        head=(0, 0, 0),           # degrees: nod down, turn left, tilt
        foot_l=(0, .05, .06, 0), foot_r=(0, -.05, .06, 0),          # ankle x, y, z in world space, toe-up degrees
        hand_l=(.015, .075, -.16), hand_r=(.015, -.075, -.16),      # wrist relative to its shoulder
        elbows=1,                 # 1: elbows point out to the sides, 0: they hang down, as when running
        # A hanging or swinging arm is described by angles instead of a place for the hand: upper arm forward, upper arm away from the body,
        # elbow bend, forearm toward the middle, and how much of this counts (1) against the hand target (0).
        swing_l=(0, 14, 12, 0, 0), swing_r=(0, 14, 12, 0, 0),
        shoulder_l=(0, 0), shoulder_r=(0, 0),                       # degrees: collar bone forward, up
        wrist_l=(0, 0), wrist_r=(0, 0),                             # degrees: hand bent forward, palm turned back (down when the elbow is bent)
        grip=.3,                  # fingers, when the model has them: 0 flat and open, .3 relaxed, 1 a fist
        hips=(0, 0), chest=(0, 0),                                  # degrees: left side up, turn left. They are independent
        under=0,                  # 1: foot x = 0 is below the hip joint, for gaits. 0: it is where the ankle stands, often a little behind
        knees=1,                  # 1: knees slightly apart, 0: parallel, negative: together
    )

    # Where a wrist goes for a hand at this place: forward, to the side and up from the middle of the face, in half face widths,
    # measured from the front of the face.
    LANDMARKS = {"cheek": (-.22, .88, -1.0), "chin": (.10, .12, -1.24), "mouth": (.22, .12, -.75), "temple": (-.45, 1.02, .12)}

    def face_box(self):
        """(front, middle left-right, middle height, half width) of the face in the standing pose."""
        if getattr(self, "face_area", None):
            return self.face_area
        own = [o for o in bpy.data.objects if o.type == "MESH" and "face" in self.mats and self.mats["face"].name in o.data.materials]
        head, group = own, self.bone("Head")
        if not head:
            head = [o for o in bpy.data.objects if o.type == "MESH" and group in o.vertex_groups]
        pts = [v.co for o in head for v in o.data.vertices
               if own or any(g.group == o.vertex_groups[group].index and g.weight > .5 for g in v.groups)]
        if not pts:
            j = self.joint("Head")
            return j.x + .1, j.y, j.z + .1, .1
        low, high = (Vector([pick(p[i] for p in pts) for i in range(3)]) for pick in (min, max))
        self.face_area = (high.x, (low.y + high.y) / 2, (low.z + high.z) / 2, (high.y - low.y) / 2)
        return self.face_area

    def _full(self, key):
        """A key with every channel filled in. A hand target switches the swinging of that arm off."""
        p = {**self.REST_POSE, **key}
        for s in "lr":
            if f"hand_{s}" in key and f"swing_{s}" not in key:
                p[f"swing_{s}"] = (*p[f"swing_{s}"][:4], 0)
        return p

    def _fingers(self):
        """{finger bone: (axis to curl about, degrees at a full fist)} for rigs that have them."""
        if getattr(self, "_curl", None) is None:
            self._curl = {}
            for s, sign in (("L", 1), ("R", -1)):
                hand = self.bone(f"{s}_Hand")
                below = [n for n in self.order if self.parent[n] == hand and n not in self.extra]
                roots = {n: (self.rest[n].translation - self.rest[hand].translation) for n in below}
                long_ = [n for n in below if any(self.parent[k] == n for k in self.order) and "thumb" not in n.lower()]
                if len(long_) < 3:
                    continue
                along = sum((roots[n] for n in long_), Vector()).normalized()
                across = max((roots[a] - roots[b] for a in long_ for b in long_), key=lambda v: v.length)
                palm = along.cross(across).normalized()
                if palm.dot(Vector((0, -sign, -.7))) < 0:           # in an A-pose the palm looks down and toward the body
                    palm = -palm
                axis = along.cross(palm).normalized()
                for rank, n in enumerate(sorted(long_, key=lambda n: -roots[n].x)):      # from the index finger to the little one
                    joint = n
                    for share in (62, 80, 60):
                        self._curl[joint] = (axis, share * (.85 + .1 * rank))
                        joint = next((k for k in self.order if self.parent[k] == joint), None)
                        if joint is None:
                            break
        return self._curl

    def _land(self, pose):
        """Replace a hand target given by name, such as "cheek" or ("cheek", (forward, out, up)), by its place in this pose."""
        if not any(isinstance(pose[k][0] if isinstance(pose[k], (tuple, list)) else pose[k], str) for k in ("hand_l", "hand_r")):
            return pose
        plain = {**pose, "hand_l": self.REST_POSE["hand_l"], "hand_r": self.REST_POSE["hand_r"]}
        solved, done = self._solve(plain), dict(plain)
        front, cy, cz, half = self.face_box()
        moved = solved[self.bone("Head")] @ self.rest[self.bone("Head")].inverted()
        for key, side, sign in (("hand_l", "L", 1), ("hand_r", "R", -1)):
            want = pose[key]
            name, more = (want, (0, 0, 0)) if isinstance(want, str) else want if isinstance(want[0], str) else (None, None)
            if name is None:
                done[key] = want
                continue
            if name not in self.LANDMARKS:
                raise KeyError(f"unknown place {name!r} for {key}; have {', '.join(self.LANDMARKS)}")
            x, y, z = self.LANDMARKS[name]
            at = moved @ Vector((front + x * half + more[0], cy + sign * (y * half + more[1]), cz + z * half + more[2]))
            shoulder = solved[self.bone(f"{side}_Upperarm")].translation
            done[key] = tuple((at - shoulder) / self.arm_scale)
        return done

    def animate(self, name, keys, length, loop=False, layer=None, spring=9.0, fps=24):
        """Bake an action. keys: {frame: {channel: value}}; unspecified channels are at REST_POSE.

        layer(frame, pose) may return a changed pose, for breathing and fidgets on top of the keys.
        For loops, give key 0 and key `length` the same pose and use whole sine cycles in layer.
        """
        frames = sorted(keys)
        names = list(self.REST_POSE)
        flat = []
        for f in frames:
            unknown = set(keys[f]) - set(names)
            if unknown:
                raise KeyError(f"unknown pose channels {unknown}; use {names}")
            p = self._land(self._full(keys[f]))
            flat.append(np.concatenate([np.atleast_1d(np.array(p[n], float)) for n in names]))
        flat = np.array(flat)
        sizes = [np.size(self.REST_POSE[n]) for n in names]

        def slope(j):
            if loop and j in (0, len(frames) - 1) and len(frames) > 2:
                d0 = (flat[-1] - flat[-2]) / (frames[-1] - frames[-2])
                d1 = (flat[1] - flat[0]) / (frames[1] - frames[0])
            elif j in (0, len(frames) - 1):
                return flat[0] * 0
            else:
                d0 = (flat[j] - flat[j - 1]) / (frames[j] - frames[j - 1])
                d1 = (flat[j + 1] - flat[j]) / (frames[j + 1] - frames[j])
            total = np.where(d0 + d1 == 0, 1, d0 + d1)
            return np.where(d0 * d1 > 0, 2 * d0 * d1 / total, 0)   # monotone: never overshoots a key

        def sample(f):
            if f <= frames[0] or len(frames) == 1:
                v = flat[0]
            elif f >= frames[-1]:
                v = flat[-1]
            else:
                i = max(k for k, x in enumerate(frames) if x <= f)
                h = frames[i + 1] - frames[i]
                t = (f - frames[i]) / h
                v = ((2 * t ** 3 - 3 * t * t + 1) * flat[i] + (t ** 3 - 2 * t * t + t) * slope(i) * h
                     + (-2 * t ** 3 + 3 * t * t) * flat[i + 1] + (t ** 3 - t * t) * slope(i + 1) * h)
            pose, at = {}, 0
            for n, s in zip(names, sizes):
                pose[n] = float(v[at]) if s == 1 else tuple(float(x) for x in v[at:at + s])
                at += s
            return layer(f, pose) if layer else pose

        solved = [self._solve(sample(f)) for f in range(length + 1)]
        self._swing(solved, loop, spring, fps)
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        self.arm.animation_data_create()
        self.arm.animation_data.action = act
        prev = {}
        for f, mats in enumerate(solved):
            for n in self.order:
                p, pb = self.parent[n], self.arm.pose.bones[n]
                local = self.rest[p].inverted() @ self.rest[n] if p else self.rest[n]
                basis = local.inverted() @ (mats[p].inverted() @ mats[n] if p else mats[n])
                loc, q, _ = basis.decompose()
                if n in prev and prev[n].dot(q) < 0:
                    q.negate()
                prev[n] = q
                pb.rotation_mode, pb.rotation_quaternion, pb.location = "QUATERNION", q, loc
                pb.keyframe_insert("rotation_quaternion", frame=f)
                pb.keyframe_insert("location", frame=f)
        return act

    def use(self, action_name):
        act = bpy.data.actions[action_name]
        self.arm.animation_data_create()
        self.arm.animation_data.action = act
        if getattr(act, "slots", None):          # Blender 4.4+
            self.arm.animation_data.action_slot = act.slots[0]

    @staticmethod
    def _ik(a, target, l1, l2, pole):
        """Two-bone IK. Returns the middle joint and the reachable end point."""
        v = target - a
        d = max(min(v.length, (l1 + l2) * .999), abs(l1 - l2) * 1.001 + 1e-6)
        v.normalize()
        c = max(-1, min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))
        p = (pole - v * pole.dot(v)).normalized()
        return a + v * l1 * c + p * l1 * math.sqrt(1 - c * c), a + v * d

    def _solve(self, pose):
        rad = math.radians
        ry, rz, rx = (lambda d, ax=ax: Matrix.Rotation(rad(d), 3, ax) for ax in "YZX")

        def about(pos, rot, pivot, base):
            return Matrix.Translation(pos) @ rot.to_4x4() @ Matrix.Translation(-pivot) @ base

        def basis(d, side):
            d = d.normalized()
            side = (side - d * side.dot(d)).normalized()
            return Matrix((d, side, d.cross(side))).transposed()

        nod, turn, tilt = pose["head"]
        lean, curl = pose["lean"], pose["curl"]
        own = {self.bone(n): n for n in ("Hip", "Spine1", "Spine2", "Neck", "Head", *(f"{s}_{p}" for s in "LR" for p in
                                         ("Thigh", "Calf", "Foot", "Clavicle", "Upperarm", "Forearm", "Hand")))}
        curls = self._fingers()
        (up, round_), (chest_up, chest_round) = pose["hips"], pose["chest"]
        untwist = rz((chest_round - round_) / 2) @ rx((chest_up - up) / 2)       # the spine shares what hips and chest differ by
        extra = {"Spine1": untwist @ ry(curl * .5), "Spine2": untwist @ ry(curl * .5 - lean * .15), "Neck": ry(nod * .3),
                 "Head": rz(turn - chest_round) @ rx(tilt - chest_up) @ ry(nod * .7 - lean * .45 - curl * .6)}
        hip = self.joint("Hip")
        out = {}
        preset = {"Hip": about(hip + Vector(pose["hip"]) * self.leg_scale, ry(lean) @ rz(round_) @ rx(up), hip, self.rest[self.bone("Hip")])}
        for actual in self.order:
            p, n = self.parent[actual], own.get(actual)
            base = out[p] @ self.rest[p].inverted() @ self.rest[actual] if p else self.rest[actual].copy()
            pos = base.translation.copy()
            if n is None:
                if actual in curls and pose["grip"]:
                    axis, most = curls[actual]
                    now = base.to_3x3() @ self.rest[actual].to_3x3().inverted() @ axis
                    base = about(pos, Matrix.Rotation(rad(most * pose["grip"]), 3, now), pos, base)
                out[actual] = base
                continue
            if n in preset:
                out[actual] = preset[n]
                continue
            if n in extra:
                out[actual] = about(pos, extra[n], pos, base)
                continue
            s, sign = n[0], 1 if n.startswith("L_") else -1
            if n.endswith("_Thigh"):
                knee0, foot0 = self.joint(f"{s}_Calf"), self.joint(f"{s}_Foot")
                key = "foot_l" if s == "L" else "foot_r"
                x, y, z, up = pose[key]
                stand = Vector(self.REST_POSE[key][:3])       # keys move the foot from where this rig stands
                target = foot0 + (Vector((x, y, z)) - stand) * self.leg_scale
                target.x += pose["under"] * (self.joint(n).x - foot0.x)
                knee, ankle = self._ik(pos, target, (knee0 - self.joint(n)).length,
                                       (foot0 - knee0).length, Vector((1, sign * .12 * pose["knees"], .55)))
                side = Vector((0, 1, 0))
                r1 = basis(knee - pos, side) @ basis(knee0 - self.joint(n), side).transposed()
                r2 = basis(ankle - knee, side) @ basis(foot0 - knee0, side).transposed()
                out[actual] = about(pos, r1, self.joint(n), self.rest[actual])
                preset[f"{s}_Calf"] = about(knee, r2, knee0, self.rest[self.bone(f"{s}_Calf")])
                preset[f"{s}_Foot"] = about(ankle, rz(sign * self.toe_out) @ ry(-up), foot0, self.rest[self.bone(f"{s}_Foot")])
            elif n.endswith("_Clavicle"):
                ahead, lift = pose["shoulder_l" if s == "L" else "shoulder_r"]
                out[actual] = about(pos, rz(-sign * ahead) @ rx(sign * lift), pos, base)
            elif n.endswith("_Upperarm"):
                elbow0, hand0 = self.joint(f"{s}_Forearm"), self.joint(f"{s}_Hand")
                target = pos + Vector(pose["hand_l" if s == "L" else "hand_r"]) * self.arm_scale
                elbow, hand = self._ik(pos, target, (elbow0 - self.joint(n)).length, (hand0 - elbow0).length,
                                       Vector((-.4, sign * pose["elbows"], -.2 - (1 - pose["elbows"]))))
                r1 = (elbow0 - self.joint(n)).rotation_difference(elbow - pos).to_matrix()
                r2 = (hand0 - elbow0).rotation_difference(hand - elbow).to_matrix()
                fore, away, bend, inward, free = pose["swing_l" if s == "L" else "swing_r"]
                flex, back = pose["wrist_l" if s == "L" else "wrist_r"]
                turn = rz(chest_round)                           # the arms hang from the chest and turn with it
                upper0, lower0, ahead0 = elbow0 - self.joint(n), hand0 - elbow0, Vector((1, 0, 0))

                def limb(f, o):
                    """Direction of a limb that hangs down, swung f forward and o outward, and the side of it that faces front."""
                    f, o = rad(f), rad(o)
                    return (turn @ Vector((math.sin(f) * math.cos(o), sign * math.sin(o), -math.cos(f) * math.cos(o))),
                            turn @ Vector((math.cos(f), 0, math.sin(f))))
                if free:
                    (d1, f1), (d2, f2) = limb(fore, away), limb(fore + bend, -inward)
                    s1 = basis(d1, f1) @ basis(upper0, ahead0).transposed()
                    s2 = Matrix.Rotation(rad(sign * back), 3, d2) @ basis(d2, f2) @ basis(lower0, ahead0).transposed()
                    r1 = r1.to_quaternion().slerp(s1.to_quaternion(), free).to_matrix()
                    r2 = r2.to_quaternion().slerp(s2.to_quaternion(), free).to_matrix()
                    elbow = pos + r1 @ upper0
                out[actual] = about(pos, r1, self.joint(n), self.rest[actual])
                preset[f"{s}_Forearm"] = about(elbow, r2, elbow0, self.rest[self.bone(f"{s}_Forearm")])
                if flex:
                    hinge = (r2 @ lower0).cross(r2 @ ahead0).normalized()
                    preset[f"{s}_Hand"] = about(elbow + r2 @ lower0, Matrix.Rotation(rad(flex), 3, hinge) @ r2, hand0, self.rest[self.bone(f"{s}_Hand")])
            else:
                out[actual] = base
        return out

    def _swing(self, solved, loop, strength, fps):
        """Damped spring on the extra bones, driven by how their root accelerates."""
        count = len(solved) - 1
        for n in self.extra:
            p = self.parent[n]
            local = self.rest[p].inverted() @ self.rest[n]
            tip = [(m[p] @ local).translation + (m[p].to_3x3() @ self.rest[p].to_3x3().inverted()) @ Vector((0, 0, .04))
                   for m in solved]
            acc = []
            for i in range(count + 1):
                if loop:
                    a, b, c = tip[(i - 1) % count], tip[i % count], tip[(i + 1) % count]
                else:
                    a, b, c = tip[max(i - 1, 0)], tip[i], tip[min(i + 1, count)]
                acc.append((c - 2 * b + a) * fps * fps)
            side = 1 if self.joint(n).y > .01 else -1 if self.joint(n).y < -.01 else 0
            x = v = Vector((0, 0, 0))
            angles = []
            for _ in range(3 if loop else 1):            # loops: run until the swing is periodic
                angles = []
                for a in acc:
                    for _ in range(4):
                        v = v + (-420 * x - 11 * v - strength * a) / (4 * fps)
                        x = x + v / (4 * fps)
                    angles.append(x.copy())
            if loop:
                angles[-1] = angles[0]
            for m, a in zip(solved, angles):
                fwd = max(-35, min(35, math.degrees(a.x)))
                roll = max(-38, min(38, math.degrees(a.z) * side - math.degrees(a.y)))
                base = m[p] @ local
                pos = base.translation.copy()
                rot = Matrix.Rotation(math.radians(roll), 3, "X") @ Matrix.Rotation(math.radians(fwd), 3, "Y")
                m[n] = Matrix.Translation(pos) @ rot.to_4x4() @ Matrix.Translation(-pos) @ base

    # ------------------------------------------------------------ rendering

    def _render_setup(self):
        s = self.scene
        s.render.engine = "CYCLES"               # works headless without a GPU; emission needs no bounces
        s.cycles.device, s.cycles.samples, s.cycles.max_bounces = "CPU", 12, 0
        s.cycles.use_denoising = False
        s.render.film_transparent = True
        s.view_settings.view_transform = "Standard"
        s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGBA"
        s.render.use_persistent_data = True
        s.render.fps = 24
        self.cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        self.cam.data.type = "ORTHO"
        s.collection.objects.link(self.cam)
        s.camera = self.cam

    def view(self, azimuth=-28, elevation=4, scale=1.3, at=(0, 0, .56), size=640):
        """azimuth 0 looks at the face, negative shows more of the character's right side."""
        a, e = math.radians(azimuth), math.radians(elevation)
        d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
        self.cam.location = Vector(at) + d * 4
        self.cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        self.cam.data.ortho_scale = scale
        self.scene.render.resolution_x = self.scene.render.resolution_y = size

    def lit(self, samples=24):
        """Switch from flat drawing to an ordinary lit 3D render with the same textures and drawn faces. Call it after build."""
        if self.is_lit:
            return
        self.is_lit = True
        for m in {s.material for o in self.scene.objects if o.type == "MESH" for s in o.material_slots if s.material}:
            nodes, link = m.node_tree.nodes, m.node_tree.links
            em = next((n for n in nodes if n.type == "EMISSION"), None)
            if em is None:                                   # already an ordinary material
                continue
            for n in nodes:
                if n.name.startswith("SHADE"):               # the drawn shadow would double the real one
                    for k in list(n.inputs[0].links):
                        link.remove(k)
                    n.inputs[0].default_value = 0
            b = nodes.new("ShaderNodeBsdfPrincipled")
            b.inputs["Roughness"].default_value = .75
            b.inputs["Specular IOR Level"].default_value = .25
            if em.inputs[0].links:
                link.new(em.inputs[0].links[0].from_socket, b.inputs["Base Color"])
            else:
                b.inputs["Base Color"].default_value = em.inputs[0].default_value
            for k in list(em.outputs[0].links):
                link.new(b.outputs[0], k.to_socket)
            self._relief(bpy.data.materials.get(self.source.get(m.name, "")), m, b)
        for name, turn, power, soft in (("Key", (-38, -32, 0), 2.6, 12), ("Fill", (-12, 48, 0), .9, 40)):
            sun = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
            sun.data.energy, sun.data.angle = power, math.radians(soft)
            sun.parent = self.cam                            # light from the viewer's side in every direction the character turns
            sun.rotation_euler = [math.radians(v) for v in turn]
            self.scene.collection.objects.link(sun)
        w = self.scene.world or bpy.data.worlds.new("World")
        self.scene.world, w.use_nodes = w, True
        sky = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
        if sky is None:
            sky, end = w.node_tree.nodes.new("ShaderNodeBackground"), w.node_tree.nodes.new("ShaderNodeOutputWorld")
            w.node_tree.links.new(sky.outputs[0], end.inputs[0])
        sky.inputs[0].default_value, sky.inputs[1].default_value = (.92, .95, 1, 1), .42
        s = self.scene.cycles
        s.samples, s.max_bounces, s.use_denoising = samples, 2, True
        s.transparent_max_bounces = 8                        # cut-out shapes such as a fringe

    def _relief(self, old, new, shader):
        """Bring the normal map and the roughness of a generated model's own material along."""
        was = old and next((n for n in old.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not was:
            return
        nodes, link = new.node_tree.nodes, new.node_tree.links.new

        def source(socket, kind):
            while socket.links:
                n = socket.links[0].from_node
                if n.type == kind:
                    return n
                socket = next((i for i in n.inputs if i.links), None)
                if socket is None:
                    return None

        rough = source(was.inputs["Roughness"], "TEX_IMAGE")
        if rough and rough.image:
            t, split = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeSeparateColor")
            t.image = rough.image
            link(t.outputs[0], split.inputs[0])
            link(split.outputs[1], shader.inputs["Roughness"])          # glTF keeps it in green
        elif not was.inputs["Roughness"].links:
            shader.inputs["Roughness"].default_value = max(.35, was.inputs["Roughness"].default_value)
        bump = source(was.inputs["Normal"], "TEX_IMAGE")
        if bump and bump.image:
            t, n = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
            t.image = bump.image
            link(t.outputs[0], n.inputs["Color"])
            link(n.outputs[0], shader.inputs["Normal"])

    def picture(self, region=(0, 1, 0, 1), smooth=3):
        """The current frame as (RGBA array, (left, top)), or None when only Cycles can draw this character."""
        seen = [o for o in self.scene.objects if o.type == "MESH" and not o.hide_render]
        if self.is_lit or not fastdraw.library() or any(o.data.materials[0].name not in self.looks or len(o.data.materials) > 1 for o in seen):
            return None
        r = self.scene.render
        return fastdraw.draw(seen, self.looks, self.cam, (r.resolution_x, r.resolution_y), region, smooth)

    def extent(self):
        """(left, right, bottom, top) of the current frame on the camera's plane, from the point it looks at, in character heights."""
        import numpy as np
        m = np.array(self.cam.matrix_world)
        deps, box = bpy.context.evaluated_depsgraph_get(), []
        for o in self.scene.objects:
            if o.type == "MESH" and not o.hide_render:
                me = o.evaluated_get(deps).data
                p = np.empty(len(me.vertices) * 3, np.float32)
                me.vertices.foreach_get("co", p)
                p = (p.reshape(-1, 3) - m[:3, 3]) @ m[:3, :2]
                box.append((*p.min(0), *p.max(0)))
        x0, y0, x1, y1 = np.array(box).T
        return float(x0.min()), float(x1.max()), float(y0.min()), float(y1.max())

    def shot(self, frame, path, face=None, smooth=3, ease=0.0):
        self.scene.frame_set(int(frame))
        if face:
            self.set_face(face, ease)
        got = self.picture(smooth=smooth)
        if got:
            from PIL import Image
            Image.fromarray(got[0]).save(path, compress_level=1)
            return
        self.scene.render.filepath = str(path)
        with quiet():
            bpy.ops.render.render(write_still=True)

    def save(self, path):
        for slot, items in self.slots.items():
            for item, objs in items.items():
                c = bpy.data.collections.get(f"{slot}:{item}") or bpy.data.collections.new(f"{slot}:{item}")
                if c.name not in self.scene.collection.children:
                    self.scene.collection.children.link(c)
                for o in objs:
                    if o.name not in c.objects:
                        c.objects.link(o)
                    if o.name in self.scene.collection.objects:
                        self.scene.collection.objects.unlink(o)
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
