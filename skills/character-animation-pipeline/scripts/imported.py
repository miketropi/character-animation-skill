"""Use a rigged GLB (Tripo and similar) with the same actions, styles and wardrobe as a built character.

c = ImportedCharacter("model.glb")            # run prepare_glb.mjs first if the file is compressed or heavy
c.load_face_decals({"idle": "idle.png", ...}, center=(y, z), width=.2)
c.part("bag", "backpack"); c.attach_glb("bag.glb", "Spine2", size=.3, at=(-.1, 0, .6))
"""
import json
import math
from pathlib import Path

import bpy
import numpy as np
from PIL import Image

from charkit import Character, Matrix, Vector, quiet

TRIPO_NAMES = {"Spine1": "Waist", "Spine2": "Spine02", "Neck": "NeckTwist01"}
MIXAMO_NAMES = {"Hip": "mixamorig:Hips", "Spine1": "mixamorig:Spine", "Spine2": "mixamorig:Spine2", "Neck": "mixamorig:Neck",
                "Head": "mixamorig:Head",
                **{f"{s}_{a}": f"mixamorig:{side}{b}" for s, side in (("L", "Left"), ("R", "Right")) for a, b in
                   (("Thigh", "UpLeg"), ("Calf", "Leg"), ("Foot", "Foot"), ("Clavicle", "Shoulder"), ("Upperarm", "Arm"),
                    ("Forearm", "ForeArm"), ("Hand", "Hand"))}}


class ImportedCharacter(Character):
    toe_out = 0

    def __init__(self, path, names=None, turn=0, extra_bones=()):
        """turn: degrees about the vertical axis, if the model does not face +X.

        extra_bones: (name, parent, head, tail) in the normalised space, height 1 and feet at z=0.
        """
        super().__init__()
        for o in list(bpy.data.objects):
            if o is not self.cam:
                bpy.data.objects.remove(o)
        self.scene.camera = self.cam
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        new = [o for o in bpy.data.objects if o not in before]
        rigs = [o for o in new if o.type == "ARMATURE"]
        body = [o for o in new if o.type == "MESH" and o.vertex_groups]
        if not rigs or not body:
            raise ValueError(f"{path} needs a skinned mesh and a skeleton; run glb_tool.py inspect on it")
        self.arm = rigs[0]
        for o in new:
            if o is not self.arm and o not in body:            # importer helpers such as bone shapes
                bpy.data.objects.remove(o)
        for b in self.arm.pose.bones:
            b.custom_shape = None
        pts = [o.matrix_world @ v.co for o in body for v in o.data.vertices]
        low, high = min(p.z for p in pts), max(p.z for p in pts)
        fix = Matrix.Scale(1 / (high - low), 4) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Translation((0, 0, -low))
        for o in body:                                         # bake every transform, so rest space equals world space
            m = fix @ o.matrix_world
            o.parent = None
            o.data.transform(m)
            o.matrix_world = Matrix.Identity(4)
        self.arm.data.transform(fix @ self.arm.matrix_world)
        self.arm.matrix_world = Matrix.Identity(4)
        for o in body:
            o.parent = self.arm
            o.matrix_parent_inverse = Matrix.Identity(4)
        bpy.context.view_layer.objects.active = self.arm
        if extra_bones:
            bpy.ops.object.mode_set(mode="EDIT")
            for name, parent, head, tail in extra_bones:
                b = self.arm.data.edit_bones.new(name)
                b.head, b.tail = head, tail
                b.parent = self.arm.data.edit_bones[(names or TRIPO_NAMES).get(parent, parent)]
            bpy.ops.object.mode_set(mode="OBJECT")
        data = self.arm.data
        self.names = names if names is not None else self._guess_names(data.bones)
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
        self.extra = [e[0] for e in extra_bones]
        missing = [n for n in ("Hip", "Spine1", "Spine2", "Head", "L_Thigh", "L_Calf", "L_Foot", "L_Upperarm", "L_Forearm", "L_Hand")
                   if self.bone(n) not in self.rest]
        if missing:
            raise ValueError(f"cannot find bones for {missing}; pass names={{standard: actual}}. The rig has {self.order}")
        self.leg_scale = (self.joint("L_Thigh").z - self.joint("L_Foot").z) / .36
        self.arm_scale = ((self.joint("L_Forearm") - self.joint("L_Upperarm")).length
                          + (self.joint("L_Hand") - self.joint("L_Forearm")).length) / .178
        self.body = body
        self.slots = {"base": {"body": list(body)}}
        self.use_shape_keys(list(body))                     # an avatar with ARKit or VRM face keys moves its own face
        self.materials_flat()

    @staticmethod
    def _guess_names(bones):
        for table in (TRIPO_NAMES, MIXAMO_NAMES):
            if all(v in bones for v in table.values()):
                return table
        return {}

    # ------------------------------------------------------------ look

    def materials_flat(self, shade=.80, shade_at=-.35, only=None):
        """Replace lit materials with their texture as flat colour, with one soft-coloured shadow band."""
        for o in only or self.body:
            for slot in o.material_slots:
                old = slot.material
                tex = next((n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
                lit = next((n for n in old.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                plain = tuple(lit.inputs["Base Color"].default_value) if lit else (.8, .8, .8, 1)
                m = bpy.data.materials.new(f"flat_{old.name}")
                m.use_nodes = True
                nodes, link = m.node_tree.nodes, m.node_tree.links.new
                nodes.clear()
                out, em = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeEmission")
                link(em.outputs[0], out.inputs[0])
                t = nodes.new("ShaderNodeTexImage" if tex else "ShaderNodeRGB")
                t.name = "BASE"
                if tex:
                    t.image = tex
                else:                                          # untextured props keep their own colour
                    t.outputs[0].default_value = plain
                geo, dot, less, mix = (nodes.new(f"ShaderNode{k}") for k in ("NewGeometry", "VectorMath", "Math", "Mix"))
                dot.operation, less.operation = "DOT_PRODUCT", "LESS_THAN"
                dot.inputs[1].default_value = Vector((.55, -.55, .6)).normalized()
                less.inputs[1].default_value = shade_at
                link(geo.outputs["Normal"], dot.inputs[0])
                link(dot.outputs["Value"], less.inputs[0])
                mix.data_type, mix.blend_type, mix.name = "RGBA", "MULTIPLY", "SHADE"
                link(less.outputs[0], mix.inputs[0])
                link(t.outputs[0], mix.inputs[6])
                mix.inputs[7].default_value = (shade, shade * .97, shade * 1.02, 1)
                link(mix.outputs[2], em.inputs[0])
                slot.material = m
                self.source[m.name] = old.name                 # lit() takes the roughness and the relief from it
                old.use_fake_user = True
                f = lambda v: v ** (1 / 2.2)  # noqa: E731    the factors above are for linear light
                self.looks[m.name] = dict(color=[255 * f(min(max(v, 0), 1)) for v in plain[:3]], image=self._bytes(tex) if tex else None,
                                          uv=next((x.name for x in o.data.uv_layers if x.active_render), None), multiply=True,
                                          shade=[f(shade), f(shade * .97), f(shade * 1.02)], shade_at=shade_at, decals=[])

    def load_face_decals(self, paths, center, width, turn=0, depth=.11):
        """Project drawn expressions onto the head, hiding the face that is baked into the texture.

        paths: {expression: square PNG with alpha}. center: (y, z) of the picture's middle, as seen from the front.
        width: size of the picture. turn: degrees the face is turned to its left relative to the body.
        depth: how far behind the frontmost point the picture may still land. Too small leaves old eyes at the sides.
        """
        self.faces = {k: bpy.data.images.load(str(Path(p).resolve()), check_existing=True) for k, p in paths.items()}
        self.add_decal("FACE", next(iter(self.faces.values())), center, width, "Head", turn, depth)
        near = [v.co.x for o in self.body for v in o.data.vertices if abs(v.co.y - center[0]) < width / 3 and abs(v.co.z - center[1]) < width / 3]
        self.face_area = (max(near, default=.1), center[0], center[1], width / 2)

    def add_decal(self, name, image, center, width, bone=None, turn=0, depth=.11):
        """Project a picture straight onto the front of the body: faces, shirt prints, badges, repaired lettering."""
        if not isinstance(image, bpy.types.Image):
            image = bpy.data.images.load(str(Path(image).resolve()), check_existing=True)
        spin, pivot = Matrix.Rotation(-math.radians(turn), 3, "Z"), self.joint(bone or "Hip")
        cy, cz = center[0], center[1] - pivot.z
        for o in self.body:
            me, group = o.data, o.vertex_groups.get(self.bone(bone)) if bone else None
            co = [spin @ (v.co - Vector((pivot.x, 0, pivot.z))) for v in me.vertices]
            facing = [(spin @ v.normal).x > .02 for v in me.vertices]
            allowed = [not bone or bool(group) and any(g.group == group.index and g.weight > .3 for g in v.groups) for v in me.vertices]
            inside = [i for i, p in enumerate(co) if allowed[i] and abs(p.y - cy) < width / 2 and abs(p.z - cz) < width / 2]
            if not inside:
                continue
            front = max(co[i].x for i in inside)
            layer, mask = me.uv_layers.new(name=name), me.color_attributes.new(f"{name}_mask", "FLOAT_COLOR", "POINT")
            for i, p in enumerate(co):
                mask.data[i].color = (float(allowed[i] and facing[i] and p.x > front - depth),) * 3 + (1,)
            for lp in me.loops:
                p = co[lp.vertex_index]
                layer.data[lp.index].uv = ((p.y - cy) / width + .5, (p.z - cz) / width + .5)
            for m in {s.material for s in o.material_slots}:
                nodes, link = m.node_tree.nodes, m.node_tree.links.new
                uv, t, at, mul, mix = (nodes.new(f"ShaderNode{k}") for k in ("UVMap", "TexImage", "VertexColor", "Math", "Mix"))
                uv.uv_map, at.layer_name, t.name, t.extension, t.image = name, f"{name}_mask", name, "CLIP", image
                mul.operation, mix.data_type = "MULTIPLY", "RGBA"
                em = next(n for n in nodes if n.type == "EMISSION")
                link(uv.outputs[0], t.inputs[0])
                link(t.outputs["Alpha"], mul.inputs[0])
                link(at.outputs["Color"], mul.inputs[1])
                link(mul.outputs[0], mix.inputs[0])
                link(em.inputs[0].links[0].from_socket, mix.inputs[6])
                link(t.outputs["Color"], mix.inputs[7])
                link(mix.outputs[2], em.inputs[0])
                self.looks[m.name]["decals"].append(dict(name=name, uv=name, mask=f"{name}_mask", image=self._bytes(image)))

    def surface(self, origin, direction, reach=.15, inner=False):
        """Where a ray from inside the body leaves it, and the normal there. For straps, badges and bags.

        reach: how far out to look. Keep it short, or a strap over the shoulder lands on the head instead.
        inner: the first layer met from inside, such as the neck, instead of the outermost, such as a hood around it.
        """
        best = None
        for o in self.body:
            d = Vector(direction).normalized()
            hit, loc, normal, _ = o.ray_cast(*((Vector(origin), d) if inner else (Vector(origin) + d * reach, -d)), distance=reach)
            if hit and (best is None or ((loc - Vector(origin)).length > (best[0] - Vector(origin)).length) != inner):
                best = (loc, normal)
        if best is None:
            raise ValueError(f"no surface from {tuple(origin)} toward {tuple(direction)}")
        return best

    def around(self, center, lift=.008, start=0, end=360, n=25, tilt=0, reach=.15, inner=False):
        """Points that hug the body at one height, for scarves, belts and headbands. Feed them to tube().

        center: a point inside the body at that height. lift: gap from the cloth, about the tube's own radius.
        start, end: degrees, 0 is the front, 90 the character's left. tilt: degrees, + lowers the front.
        inner: see surface(); use it for a scarf inside a hood or collar.
        """
        out, c = [], Vector(center)
        for i in range(n):
            a = math.radians(start + (end - start) * i / (n - 1))
            d = Vector((math.cos(a), math.sin(a), -math.tan(math.radians(tilt)) * math.cos(a))).normalized()
            hit, _ = self.surface(c, d, reach, inner)
            out.append(hit - c)
        size = np.array([p.length for p in out])
        closed = abs(end - start) >= 360
        pad = (lambda a: np.r_[a[-3:-1], a, a[1:3]]) if closed else (lambda a: np.r_[a[:1], a[:1], a, a[-1:], a[-1:]])
        wide = np.max([pad(size)[k:k + n] for k in range(5)], 0)      # bridge folds and gaps instead of dipping into them
        smooth = np.convolve(pad(wide), np.ones(5) / 5, "valid")
        return [c + p.normalized() * (max(s, r) + lift) for p, s, r in zip(out, smooth, size)]

    def snapshot(self, path, center, width, size=1000):
        """Flat front picture of one square area, in the same framing add_decal uses. Paint over it to make a decal."""
        shades = [m.node_tree.nodes["SHADE"] for o in self.body for m in (s.material for s in o.material_slots)]
        old = [tuple(n.inputs[7].default_value) for n in shades]
        for n in shades:
            n.inputs[7].default_value = (1, 1, 1, 1)
        self.view(azimuth=0, elevation=0, scale=width, at=(0, *center), size=size)
        self.scene.render.filepath = str(Path(path).resolve())
        with quiet():
            bpy.ops.render.render(write_still=True)
        for n, v in zip(shades, old):
            n.inputs[7].default_value = v
        self.depth_map(Path(path).with_name(Path(path).stem + "_depth.png"), center, width)

    def depth_map(self, path, center, width, cells=256):
        """How far back the surface lies at each point of the snapshot, as a 16-bit picture (0: nothing there).

        facekit uses it to tell the face from what lies in front of it (hair) or behind it (the neck under the chin).
        """
        deps, out = bpy.context.evaluated_depsgraph_get(), np.zeros((cells, cells))
        cam = self.cam.matrix_world
        right, up = cam.to_3x3() @ Vector((1, 0, 0)), cam.to_3x3() @ Vector((0, 1, 0))
        ahead = -(cam.to_3x3() @ Vector((0, 0, 1)))
        middle = Vector((0, *center))
        for r in range(cells):
            for k in range(cells):
                p = middle + right * ((k + .5) / cells - .5) * width + up * (.5 - (r + .5) / cells) * width - ahead * 2
                hit, loc, *_ = self.scene.ray_cast(deps, p, ahead, distance=4)
                if hit:
                    out[r, k] = (loc - p).dot(ahead)
        seen = out > 0
        if seen.any():
            near, far = out[seen].min(), out[seen].max()
            out[seen] = 1 + (out[seen] - near) / max(far - near, 1e-6) * 65000
        Image.fromarray(out.astype(np.uint16)).save(path)
        (Path(path).with_suffix(".json")).write_text(json.dumps({"near": float(near) if seen.any() else 0, "far": float(far) if seen.any() else 0,
                                                                 "width": width, "cells": cells}))

    def scale_head(self, k, pivot=None):
        """Enlarge the head of a one-piece mesh, easing out through the neck by bone weight. Call it after the decals."""
        pivot = Vector(pivot) if pivot is not None else self.joint("Head")
        bone = self.bone("Head")
        if getattr(self, "face_area", None):
            (x, y, z, half), p = self.face_area, pivot
            self.face_area = (p.x + (x - p.x) * k, p.y + (y - p.y) * k, p.z + (z - p.z) * k, half * k)
        family = {bone}
        for n in self.order:                                   # jaw, eyes and hair bones under the head count too
            if self.parent[n] in family:
                family.add(n)
        for items in self.slots.values():
            for o in (o for objs in items.values() for o in objs):
                groups = {g.index for g in o.vertex_groups if g.name in family}
                for v in o.data.vertices:
                    w = min(1, sum(g.weight for g in v.groups if g.group in groups))
                    if w:
                        v.co = v.co + (v.co - pivot) * (k - 1) * w

    def show_face(self, image):
        for m in {s.material for o in self.body for s in o.material_slots}:
            node = m.node_tree.nodes.get("FACE")
            if node:
                node.image = image
                for d in self.looks[m.name]["decals"]:
                    if d["name"] == "FACE":
                        d["image"] = self._bytes(image)

    # ------------------------------------------------------------ props

    def attach_glb(self, path, bone, size, at, turn=0, lean=0, flat=True):
        """Hang an unrigged GLB on one bone, as a wardrobe item. size: its height. at: its centre."""
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        made = []
        for o in [o for o in bpy.data.objects if o not in before]:
            if o.type != "MESH":
                continue
            o.data.transform(o.matrix_world)
            o.parent, o.matrix_world = None, Matrix.Identity(4)
            made.append(o)
        for o in [o for o in bpy.data.objects if o not in before and o not in made]:
            bpy.data.objects.remove(o)
        pts = np.array([v.co for o in made for v in o.data.vertices])
        low, high = pts.min(0), pts.max(0)
        m = (Matrix.Translation(Vector(at)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Rotation(math.radians(lean), 4, "Y")
             @ Matrix.Scale(size / (high[2] - low[2]), 4) @ Matrix.Translation(-Vector((low + high) / 2)))
        for o in made:
            o.data.transform(m)
            g = o.vertex_groups.new(name=self.bone(bone))
            g.add(range(len(o.data.vertices)), 1, "REPLACE")
            o.parent = self.arm
            o.modifiers.new("Armature", "ARMATURE").object = self.arm
            self.slots.setdefault(self._tag[0], {}).setdefault(self._tag[1], []).append(o)
        if flat:
            self.materials_flat(only=made)
        return made
