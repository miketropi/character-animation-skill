"""Film a conversation: characters that speak recorded lines with matching mouths, faces, gestures and camera shots.

python talk.py scene.json --out out --draft            # 12 fps, small: watch the timing and the acting
python talk.py scene.json --out out --still 12.5       # one finished frame
python talk.py scene.json --out out                    # the film, 24 fps
python talk.py scene.json --out out --style pixel      # the same film as pixel art, 12 fps

scene.json is described in references/talking.md. Each character renders in its own process, then everything is
combined with the background, name straps, subtitles and sound.
"""
import argparse
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

from lipsync import VISEMES, Line  # noqa: E402
from media import need_ffmpeg  # noqa: E402
import shapes  # noqa: E402
from perform import Blinks, Body, DrawnFace, Mood, PlateFace, feeling_for, line_moods, smooth  # noqa: E402

REACTIONS = {"warm": "warm", "laugh": "happy", "happy": "warm", "excited": "happy", "sad": "worried", "sigh": "worried", "proud": "warm", "surprised": "curious",
             "curious": "curious", "angry": "worried", "worried": "worried", "shy": "warm", "whisper": "curious"}


# ------------------------------------------------------------ the plan: who does what, when

class Scene:
    def __init__(self, path, cell=0):
        self.path, self.cell = Path(path).resolve(), cell    # cell: screen pixels per art pixel, 0 for smooth pictures
        d = self.d = json.loads(self.path.read_text())
        self.folder = self.path.parent
        self.size = tuple(d.get("size", (1920, 1080)))
        self.cast = d["cast"]
        self.lines, t = [], d.get("lead_in", .8)
        for row in d["lines"]:
            line = Line(self.folder / row["file"], row.get("lang"))
            t += row.get("gap", .25)
            self.lines.append({**row, "line": line, "start": t, "end": t + line.duration})
            t = self.lines[-1]["end"]
        self.length = t + d.get("lead_out", 1.2)
        self.shots = self._shots()

    def cue(self, row, at):
        return row["start"] + row["line"].find(at)

    def _shots(self):
        out = []
        for row in self.lines:
            for k, s in enumerate(row.get("shots", [])):
                at = 0 if k == 0 and "at" not in s else s["at"]
                start = row["start"] - .12 if at == 0 else self.cue(row, at) - .08       # cut just ahead of the word
                out.append({"push": .04, **s, "start": start})
        if not out:
            out = [{"shot": "wide", "push": .04, "start": 0}]
        out[0]["start"] = 0
        for a, b in zip(out, out[1:] + [{"start": self.length}]):
            a["end"] = b["start"]
        return out

    def shot_at(self, t):
        return next((s for s in reversed(self.shots) if t >= s["start"]), self.shots[0])

    def camera(self, t, sizes):
        """(centre x, centre height, width) in character heights."""
        s = self.shot_at(t)
        aspect = self.size[0] / self.size[1]
        kind, _, who = s["shot"].partition(":")
        xs = [c["x"] for c in self.cast.values()]
        tops = max(v["top"] for v in sizes.values())
        if kind in ("medium", "close"):
            m, x = sizes[who], self.cast[who]["x"]
            up, down = (m["top"] + .07, m["face"] - .50) if kind == "medium" else (min(m["top"] + .04, m["face"] + .30), m["face"] - .27)
            h = up - down
            w = h * aspect
            others = [v for k, v in zip(self.cast, xs) if k != who]
            side = np.sign(np.mean(others) - x) if others else 0
            cx, cz = x + side * w * .04, (up + down) / 2          # leave room in the direction of the look
        elif kind == "two":
            w = max(xs) - min(xs) + 1.0
            cx, cz = sum(xs) / len(xs), tops + .10 - w / aspect / 2
        elif kind == "wide":
            w = max(max(xs) - min(xs) + 1.7, (tops + .42) * aspect)
            cx, cz = sum(xs) / len(xs), tops + .20 - w / aspect / 2
        else:
            raise SystemExit(f"unknown shot {s['shot']!r}; use wide, two, medium:name or close:name")
        k = smooth((t - s["start"]) / max(s["end"] - s["start"], .1)) if s["end"] - s["start"] < 3 else (t - s["start"]) / (s["end"] - s["start"])
        zoom = (1 - (0 if self.cell else s["push"]) * k) / s.get("zoom", 1)      # pixels crawl when the camera creeps, so it holds still
        if kind == "wide":                                   # keep the ground at the same height in the frame
            return cx + s.get("dx", 0), w * zoom / aspect * .35 + s.get("dz", 0), w * zoom
        return cx + s.get("dx", 0), cz + s.get("dz", 0) + (1 - zoom) * w / aspect * .12, w * zoom

    def plan(self, who):
        """Moods, gestures, stressed words and where the body points, for one character."""
        c, seed = self.cast[who], sum(map(ord, who))
        r = random.Random(seed)
        moods, cues, beats, aim, blink = [(0, c.get("mood", "warm"))], [], [], [(0, "partner")], []
        base = c.get("mood", "warm")
        for row in self.lines:
            line, a, b = row["line"], row["start"], row["end"]
            if row["who"] == who:
                moods += line_moods(line, a, row.get("mood", base))
                moods += [(self.cue(row, m["at"]), m["do"]) for m in row.get("moods", [])]
                beats += [(a + t, s) for t, s in line.stress]
                aim.append((a - .30, row.get("look", "partner")))
                aim += [(self.cue(row, x["at"]), x["to"]) for x in row.get("looks", [])]
                blink += [a - .18]
                for g in row.get("gestures", []):
                    s = self.cue(row, g["at"])
                    cues.append((s, s + g.get("for", 1.3), g["do"], g.get("gain", 1.0)))
                end = row.get("end_mood", base)
                moods.append((b + .05, end))
            else:                                            # listening is acting too
                aim.append((a + .15, "partner"))
                for tag, s, e in line.tags:
                    f = REACTIONS.get(feeling_for(tag))
                    if f:
                        moods.append((a + s + .45, f))
                moods += [(self.cue(row, m["at"]), m["do"]) for m in row.get("reactions", {}).get(who, []) if isinstance(m, dict) and "gesture" not in m]
                for g in row.get("reactions", {}).get(who, []):
                    if "gesture" in g:
                        s = self.cue(row, g["at"])
                        cues.append((s, s + g.get("for", 1.2), g["gesture"], g.get("gain", .8)))
                for w, n in zip(line.words, line.words[1:]):
                    if n["start"] - w["end"] > .18 and r.random() < .6:
                        cues.append((a + w["end"], a + w["end"] + .75, "nod", .7))
                blink += [a + .25]
        return dict(moods=moods, cues=cues, beats=beats, aim=sorted(aim), blink=blink)


def bend(track, t, ease, value):
    """Follow a list of (time, key) with eased changes."""
    v = value(track[0][1])
    for at, k in track[1:]:
        x = smooth((t - at) / ease)
        if x <= 0:
            break
        v += (value(k) - v) * x
    return v


# ------------------------------------------------------------ one character

def load(scene, who, work):
    """Build the character and its talking face."""
    pixel = bool(scene.cell)
    c = scene.cast[who]
    path = Path(c["character"])
    for base in (scene.folder, Path(__file__).resolve().parent):
        if (base / path).exists():
            path = base / path
            break
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(f"character_{who}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    faces_dir = work / f"faces_{who}"
    if c.get("face"):                                        # generated model: cleaned skin and the facekit measurements
        f = scene.folder / c["face"]
        talker = PlateFace(scene.folder / c["plate"], json.loads(f.read_text()), pixel)
        pictures = mod.make_faces(faces_dir, pixel)
    else:
        talker = mod.talking_face() if hasattr(mod, "talking_face") else DrawnFace(getattr(mod, "SKIN", "#f6cfae"), extra=getattr(mod, "FACE_EXTRA", ""), bold=pixel)
        if hasattr(mod, "make_faces"):
            pictures = mod.make_faces(faces_dir, pixel)
        else:
            import faces
            pictures = faces.make_all(faces_dir, pixel, skin=mod.SKIN, extra=getattr(mod, "FACE_EXTRA", ""))
    rig = mod.build(pictures, pixel)
    if getattr(mod, "SHAPE_FACES", None) and (getattr(rig, "shape_face", None) or rig.use_shape_keys()):
        rig.shape_face.tune(mod.SHAPE_FACES)
    if getattr(mod, "IDLE_FACE", None) and rig.faces:
        rig.rest_face(mod.IDLE_FACE, pixel)
    return mod, rig, talker


def measure(rig):
    import bpy
    top = max(v.co.z for o in bpy.data.objects if o.type == "MESH" and not o.hide_render for v in o.data.vertices)
    return {"top": top, "face": rig.joint("Head").z + .12}


def perform(scene, who, work, times, sizes, threads, scale, fps):
    """Render this character for every time it is in frame: PNG layers plus their offsets."""
    import bpy
    from PIL import Image

    import fastdraw
    from charkit import Vector, quiet
    mod, rig, talker = load(scene, who, work)
    c, plan = scene.cast[who], scene.plan(who)
    others = [v["x"] for k, v in scene.cast.items() if k != who]
    side = float(np.sign(np.mean(others) - c["x"])) if others else 1.0     # +1: the partner stands to screen right
    toward = {"partner": side * c.get("turn", 34), "camera": side * 9, "away": -side * 25}
    custom = getattr(mod, "GESTURES", {})
    mood = Mood(plan["moods"])
    seed = sum(map(ord, who))
    body = Body(mood, plan["cues"], plan["beats"], getattr(mod, "TALK_HOLD", None), seed, custom=custom)
    if getattr(mod, "OFFER", None):                          # a reporter passes the microphone while the other one speaks
        key, offset = next(iter(mod.OFFER.items()))
        turns = [(0, 0.0)]
        for row in scene.lines:
            turns.append((row["start"] - .30, 0.0 if row["who"] == who else 1.0))
        body.hold_at = lambda t: np.array(offset) * bend(turns, t, .45, float)
    blinks = Blinks(scene.length, seed, plan["blink"])
    frames = int(scene.length * 24) + 2
    rig.animate("talk", {0: {}, frames: {}}, frames, layer=lambda f, p: body.pose(f / 24, p))
    rig.use("talk")
    s = rig.scene
    s.render.threads_mode, s.render.threads = "FIXED", threads
    s.render.image_settings.compression = 5
    s.cycles.samples = 10
    W, H = (int(v * scale) // 2 * 2 for v in scene.size)
    s.render.resolution_x, s.render.resolution_y = W, H
    s.render.use_border = s.render.use_crop_to_border = True
    out = work / who
    out.mkdir(parents=True, exist_ok=True)
    nodes = [m.node_tree.nodes["FACE"] for m in bpy.data.materials if m.node_tree and "FACE" in m.node_tree.nodes]
    sheet = work / f"{who}_face.png"
    image, layers, last = None, {}, None
    shaped = bool(getattr(rig, "shape_face", None)) and not nodes     # no drawn face: the model's own keys carry the acting
    fast = rig.picture((0, .01, 0, .01)) is not None
    look = next((d for v in rig.looks.values() for d in v.get("decals", []) if d["name"] == "FACE"), None) or rig.looks.get("face")
    speak = [(r["start"], r["end"], r["line"]) for r in scene.lines if r["who"] == who]
    props = {slot: None for g in custom.values() for slot in g.get("wear", {})}
    worn = None
    for k, t in enumerate(times):
        if k % 200 == 0:
            print(f"{who} {k}/{len(times)}", flush=True)
        cx, cz, w = scene.camera(t, sizes)
        h = w * H / W
        left, right = .5 + (c["x"] - .62 - cx) / w, .5 + (c["x"] + .62 - cx) / w
        low, high = .5 + (-.06 - cz) / h, .5 + (sizes[who]["top"] + .16 - cz) / h
        left, right, low, high = max(left, 0), min(right, 1), max(low, 0), min(high, 1)
        if scene.cell:                                       # line the layer up with the pixel grid
            gx, gy = scene.cell / W, scene.cell / H
            left, right, low, high = math.floor(left / gx) * gx, math.ceil(right / gx) * gx, math.floor(low / gy) * gy, math.ceil(high / gy) * gy
        if right - left < .004 or high - low < .004:
            continue
        m = mood.at(t)
        for a, b, n, g in plan["cues"]:                      # gestures may move the eyes
            if a <= t <= b:
                for e in ("look_x", "look_y"):
                    m[e] += body.spec(n).get(e, 0)
        shape, silent = VISEMES["rest"], 1.0
        for a, b, line in speak:
            if a <= t <= b:
                shape = line.mouth(t - a, frame=1 / fps)
                silent = 1 - smooth(shape[1] / .12) if shape != VISEMES["M"] else 0
        yaw = bend(plan["aim"], t, .55, toward.__getitem__)
        gaze = bend(plan["aim"], t, .22, lambda x: {"partner": .55 * side, "camera": 0.0, "away": -.8 * side}[x])
        dart = random.Random(int(t / 1.3) * 7 + seed)
        m["look_x"] = max(-1, min(1, m["look_x"] + gaze * (1 - abs(yaw) / 60) + dart.uniform(-.10, .10)))
        if shaped:                                           # its own face keys: mood, gaze, blinks and visemes as weights
            rig.shape_face.show((shapes.from_performance if rig.shape_face.kind == "arkit" else shapes.vrm_performance)(m, shape, blinks.amount(t), silent), .35)
            key = last
        else:
            key = (tuple(np.round(list(m.values()), 2)), tuple(np.round(shape, 2)), round(blinks.amount(t), 1), round(silent, 1))
        if key != last:
            drawn = talker.image(m, shape, blinks.amount(t), silent)
            if fast:
                look["image"] = fastdraw.pixels(drawn)
                last = key
        if key != last:
            drawn.save(sheet, compress_level=1)
            old, image = image, bpy.data.images.load(str(sheet), check_existing=False)      # a reload would keep the cached picture
            for n in nodes:
                n.image = image
            if old:
                bpy.data.images.remove(old)
            last = key
        wear = dict(props)
        for a, b, n, g in plan["cues"]:
            if a - .02 <= t <= b + .3:
                wear.update(body.spec(n).get("wear", {}))
        if wear != worn:
            rig.wear(**{**getattr(mod, "TALK_WEAR", {}), **wear})
            worn = wear
        az = -yaw
        a = math.radians(az)
        rig.view(azimuth=az, elevation=3, scale=w, at=Vector((-math.sin(a), math.cos(a), 0)) * (cx - c["x"]) + Vector((0, 0, cz)))
        s.render.resolution_x, s.render.resolution_y = W, H
        s.render.border_min_x, s.render.border_max_x, s.render.border_min_y, s.render.border_max_y = left, right, low, high
        s.frame_set(int(round(t * 24)))
        path = out / f"{k:05d}.png"
        layers[k] = (int(left * W + 1e-3), int(round((1 - high) * H)))
        if fast:
            got, layers[k] = rig.picture((left, right, low, high), 1 if scene.cell else 3)
            Image.fromarray(got).save(path, compress_level=1)
            continue
        s.render.filepath = str(path)
        with quiet():
            bpy.ops.render.render(write_still=True)
    (work / f"{who}.json").write_text(json.dumps(layers))


# ------------------------------------------------------------ picture and sound

def find_font(bold=True):
    for p in ("/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if os.path.exists(p):
            return p
    return None


class Graphics:
    """Name straps, channel badge and subtitles."""

    def __init__(self, scene, W, H):
        from PIL import ImageFont
        g = self.g = scene.d.get("graphics", {})
        self.scene, self.W, self.H, self.u = scene, W, H, H / 1080
        path = str(scene.folder / g["font"]) if g.get("font") else find_font()
        self.font = lambda px: ImageFont.truetype(path, int(px * self.u)) if path else ImageFont.load_default(int(px * self.u))
        self.color, self.dark = g.get("color", "#e0552f"), g.get("dark", "#1f2a37")
        self.captions = self._captions() if g.get("captions", True) else []
        self.straps, seen = [], set()
        for row in scene.lines:
            who = row["who"]
            if who not in seen and who in g.get("names", {}):
                seen.add(who)
                self.straps.append((row["start"] + .5, row["start"] + min(4.6, max(3.2, row["end"] - row["start"] - .3)), self._strap(*g["names"][who])))
        self.badge = self._badge(g["channel"], g.get("live")) if g.get("channel") else None
        self.cache = {}

    def _captions(self):
        out = []
        size = lambda g: len(" ".join(x["text"] for x in g))  # noqa: E731
        for row in self.scene.lines:
            group, words = [], row["line"].words
            chosen = [row["line"].find(b) for b in row.get("caption_breaks", [])]     # each starts a new subtitle
            for k, w in enumerate(words):
                if chosen:
                    group.append(w)
                    if k == len(words) - 1 or words[k + 1]["start"] in chosen:
                        out.append([row["start"] + group[0]["start"] - .05, row["start"] + w["end"] + .18, " ".join(x["text"] for x in group)])
                        group = []
                    continue
                group.append(w)
                last = k == len(words) - 1 or words[k + 1]["start"] - w["end"] > .45
                if last or w["text"][-1] in ".!?…" or (w["text"][-1] in ",;:" and size(group) > 22):
                    parts, total = math.ceil(size(group) / 42), size(group)      # break long phrases into equal parts, not a full line and an orphan
                    for n in range(parts):
                        take = [x for j, x in enumerate(group) if n <= (size(group[:j]) + len(x["text"]) / 2) * parts / total < n + 1]
                        if take:
                            out.append([row["start"] + take[0]["start"] - .05, row["start"] + take[-1]["end"] + .18, " ".join(x["text"] for x in take)])
                    group = []
        for a, b in zip(out, out[1:]):
            if len(b[2]) < 9 and b[0] - a[1] < .3 and len(a[2]) + len(b[2]) < 48 and a[2][-1] not in ".!?…":
                b[0], b[2], a[2] = a[0], f"{a[2]} {b[2]}", ""
            elif a[1] > b[0] or b[0] - a[1] < .35:
                a[1] = b[0]
        return [c for c in out if c[2]]

    def _strap(self, name, role):
        from PIL import Image, ImageDraw
        u, a, b = self.u, self.font(46), self.font(28)
        w = int(max(a.getlength(name), b.getlength(role)) + 84 * u)
        im = Image.new("RGBA", (w, int(134 * u)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, w - 1, 82 * u], 12 * u, fill=self.dark)
        d.rectangle([0, 0, 14 * u, 82 * u], fill=self.color)
        d.rounded_rectangle([0, 76 * u, b.getlength(role) + 62 * u, 133 * u], 12 * u, fill=self.color)
        d.text((40 * u, 41 * u), name, font=a, fill="#ffffff", anchor="lm")
        d.text((40 * u, 106 * u), role, font=b, fill="#ffffff", anchor="lm")
        return im

    def _badge(self, channel, live):
        from PIL import Image, ImageDraw
        u, a = self.u, self.font(27)
        w1, w2 = a.getlength(channel) + 44 * u, (a.getlength(live) + 74 * u if live else 0)
        im = Image.new("RGBA", (int(w1 + w2), int(54 * u)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], 10 * u, fill=self.dark)
        if live:
            d.rounded_rectangle([0, 0, w2, im.height - 1], 10 * u, fill=self.color)
            d.ellipse([20 * u, 20 * u, 34 * u, 34 * u], fill="#fff")
            d.text((48 * u, 27 * u), live, font=a, fill="#fff", anchor="lm")
        d.text((w2 + 22 * u, 27 * u), channel, font=a, fill="#fff", anchor="lm")
        return im

    def badge_on(self, t):
        """"badge": [from, to] in seconds keeps it off a title or a sign."""
        a, b = self.g.get("badge", [0, 1e9])
        return a <= t < b

    def draw(self, im, t):
        from PIL import Image, ImageDraw
        u = self.u
        if self.badge and self.badge_on(t):
            im.paste(self.badge, (int(60 * u), int(48 * u)), self.badge)
        for a, b, strap in self.straps:
            if a < t < b + .35:
                k = smooth((t - a) / .35) * smooth((b + .35 - t) / .35)
                x = int(60 * u - (1 - k) * (strap.width + 80 * u))
                im.paste(strap, (x, int(self.H - 316 * u)), strap)
        for a, b, text in self.captions:
            if a <= t < b:
                if text not in self.cache:
                    f = self.font(46)
                    w = int(f.getlength(text) + 60 * u)
                    c = Image.new("RGBA", (w, int(78 * u)), (0, 0, 0, 0))
                    d = ImageDraw.Draw(c)
                    d.rounded_rectangle([0, 0, w - 1, c.height - 1], 16 * u, fill=(20, 24, 32, 190))
                    d.text((w / 2, c.height / 2), text, font=f, fill="#fff", anchor="mm")
                    self.cache[text] = c
                c = self.cache[text]
                im.paste(c, ((self.W - c.width) // 2, int(self.H - 132 * u)), c)
                break


class Backdrop:
    """A picture standing behind the characters: {"image", "wide": its width in character heights, "floor": from the bottom, 0-1}."""

    def __init__(self, scene, W, H):
        import cv2
        self.cv2, self.W, self.H = cv2, W, H
        b = scene.d.get("background", {})
        self.color = b.get("color", "#bcd9d3")
        self.im = None
        if b.get("image"):
            self.im = cv2.imread(str(scene.folder / b["image"]))
            if self.im is None:
                raise SystemExit(f"cannot read background {b['image']}")
            self.im = self.im[..., ::-1].copy()
            self.wide, self.floor, self.depth, self.blur = b.get("wide", 6.0), b.get("floor", .2), b.get("depth", .9), b.get("pixel_blur", 0.0) if scene.cell else b.get("blur", 1.0)
            self.center = sum(c["x"] for c in scene.cast.values()) / len(scene.cast)

    def draw(self, cx, cz, w):
        from PIL import Image, ImageColor
        if self.im is None:
            return Image.new("RGB", (self.W, self.H), ImageColor.getrgb(self.color))
        cv2 = self.cv2
        ih, iw = self.im.shape[:2]
        per = iw / self.wide
        seen = self.wide * .62 if w > self.wide else w * self.depth + (1 - self.depth) * self.wide * .6      # far things grow less in close-ups
        x = iw / 2 + (cx - self.center) * per * self.depth
        y = ih * (1 - self.floor) - cz * per * (.55 + .45 * min(1, seen / w))
        k = self.W / (seen * per)
        m = np.float32([[k, 0, self.W / 2 - k * x], [0, k, self.H / 2 - k * y]])
        out = cv2.warpAffine(self.im, m, (self.W, self.H), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        sigma = self.blur * max(0, 2.1 - w) * 7 * self.H / 1080
        if sigma > .6:                                       # close shots have a soft background; blur a quarter-size copy
            small = cv2.resize(out, (self.W // 4, self.H // 4), interpolation=cv2.INTER_AREA)
            out = cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma / 4), (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        return Image.fromarray(out)


def compose(scene, work, k, t, sizes, back, graphics, layers, W, H):
    from PIL import Image, ImageDraw, ImageFilter
    cx, cz, w = scene.camera(t, sizes)
    im = back.draw(cx, cz, w)
    px = W / w
    ground = H / 2 + cz * px
    if ground < H + 20:
        shade = Image.new("L", (W // 4, H // 4), 0)
        d = ImageDraw.Draw(shade)
        for c in scene.cast.values():
            x = W / 2 + (c["x"] - cx) * px
            d.ellipse([v / 4 for v in (x - .19 * px, ground - .020 * px, x + .19 * px, ground + .030 * px)], fill=70)
        im.paste(Image.new("RGB", (W, H), "#20242c"), (0, 0), shade.filter(ImageFilter.GaussianBlur(2)).resize((W, H)))
    alone = scene.shot_at(t)["shot"].partition(":")[2]
    for who, c in scene.cast.items():
        at = layers[who].get(str(k))
        if at and (who == alone or not alone or abs(c["x"] - cx) < w * .5):     # no sliver of a partner at the edge of a single
            part = Image.open(work / who / f"{k:05d}.png")
            im.paste(part, tuple(at), part)
    graphics.draw(im, t)
    return im


class PixelGraphics(Graphics):
    """The same straps, badge and subtitles in a pixel font that has Vietnamese, at the one size where its pixels are whole.

    Text sits on a finer grid than the picture, as in most games: at the size of the picture's pixels it would not fit.
    """
    NATIVE = 25                                              # VT323 is drawn on a grid of 1/25 of its height

    def __init__(self, scene, W, H):
        from PIL import ImageFont
        g = scene.d.get("graphics", {})
        path = scene.folder / g["pixel_font"] if g.get("pixel_font") else Path(__file__).with_name("fonts") / "VT323-Regular.ttf"
        self.type = ImageFont.truetype(str(path), g.get("pixel_font_size", self.NATIVE))
        self.big, self.small = max(1, round(scene.cell * .6)), max(1, round(scene.cell * .4))
        super().__init__(scene, W, H)
        self.cache = {}

    def _label(self, text, fill, zoom, left=0, notch=False):
        from PIL import Image, ImageDraw
        w, h = int(self.type.getlength(text)) + 16 + left, 28
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.fontmode = "1"                                     # no soft edges
        d.rectangle([0, 0, w - 1, h - 1], fill=fill)
        if notch:                                            # corners missing one pixel read as rounded
            for x in (0, w - 1):
                for y in (0, h - 1):
                    im.putpixel((x, y), (0, 0, 0, 0))
        d.text((8 + left, 2), text, font=self.type, fill="#ffffff")
        return im.resize((w * zoom, h * zoom), Image.NEAREST)

    def _join(self, parts, size):
        from PIL import Image
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        for part, at in parts:
            im.paste(part, at, part)
        return im

    def _strap(self, name, role):
        from PIL import ImageDraw
        a, b = self._label(name, self.dark, self.big, 4), self._label(role, self.color, self.small)
        ImageDraw.Draw(a).rectangle([0, 0, 4 * self.big - 1, a.height], fill=self.color)
        return self._join([(a, (0, 0)), (b, (0, a.height))], (max(a.width, b.width), a.height + b.height))

    def _badge(self, channel, live):
        from PIL import ImageDraw
        b, z = self._label(channel, self.dark, self.small), self.small
        if not live:
            return b
        a = self._label(live, self.color, z, 12)
        ImageDraw.Draw(a).rectangle([8 * z, 11 * z, 14 * z - 1, 17 * z - 1], fill="#ffffff")
        return self._join([(a, (0, 0)), (b, (a.width, 0))], (a.width + b.width, a.height))

    def draw(self, im, t):
        u = self.u
        if self.badge and self.badge_on(t):
            im.paste(self.badge, (int(50 * u), int(40 * u)), self.badge)
        for a, b, strap in self.straps:
            if a < t < b + .35:
                k = smooth((t - a) / .35) * smooth((b + .35 - t) / .35)
                im.paste(strap, (int(50 * u - (1 - k) * (strap.width + 60 * u)), int(self.H - 150 * u - strap.height)), strap)
        for a, b, text in self.captions:
            if a <= t < b:
                if text not in self.cache:
                    zoom = self.big if (self.type.getlength(text) + 16) * self.big < self.W * .94 else self.small
                    self.cache[text] = self._label(text, (24, 22, 34, 255), zoom, notch=True)
                box = self.cache[text]
                im.paste(box, ((self.W - box.width) // 2, int(self.H - 40 * u - box.height)), box)
                break


class PixelFilm:
    """Layers and backdrop reduced to a small picture with few colours, then enlarged without smoothing."""

    def __init__(self, scene, work, layers, W, H):
        from PIL import Image

        from pixelate import find_palette
        self.scene, self.work, self.layers, self.cell = scene, work, layers, scene.cell
        self.w, self.h = W // scene.cell, H // scene.cell
        self.back, self.graphics = Backdrop(scene, self.w, self.h), PixelGraphics(scene, W, H)
        self.colors = {}
        for who in scene.cast:                               # one palette per character for the whole film
            names = sorted(layers[who], key=int)
            step = max(1, len(names) // 40)
            self.colors[who] = find_palette([work / who / f"{int(k):05d}.png" for k in names[::step]], 56, 9, 2e-5) if names else None
        self.wall = None
        if self.back.im is not None:                         # the most used colours themselves, not averages of them
            some = Image.fromarray(self.back.im[::2, ::2]).convert("RGBA")
            few = find_palette([some], scene.d["background"].get("colors", 72), 8, 1e-5).astype(np.uint8)
            self.wall = Image.new("P", (1, 1))
            self.wall.putpalette(few.tobytes() + few[:1].tobytes() * (256 - len(few)))
        self.seen = {}

    def frame(self, k, t, sizes):
        from PIL import Image

        from pixelate import clean, pixelate
        cx, cz, w = self.scene.camera(t, sizes)
        key = (round(cx, 4), round(cz, 4), round(w, 4))
        if key not in self.seen:                             # the camera holds still within a shot
            im = self.back.draw(cx, cz, w)
            if self.wall is not None:
                im = im.quantize(palette=self.wall, dither=0).convert("RGB")
            px, ground = self.w / w, int(self.h / 2 + cz * self.w / w)
            if ground < self.h:
                a = np.asarray(im).copy()
                yy, xx = np.mgrid[:self.h, :self.w]
                for c in self.scene.cast.values():
                    x = self.w / 2 + (c["x"] - cx) * px
                    spot = ((xx - x) / (.19 * px)) ** 2 + ((yy - ground) / max(.028 * px, 2)) ** 2 < 1
                    a[spot] = a[spot] * .72
                im = Image.fromarray(a)
            self.seen = {key: im}
        im = self.seen[key].copy()
        alone = self.scene.shot_at(t)["shot"].partition(":")[2]
        for who, c in self.scene.cast.items():
            at = self.layers[who].get(str(k))
            if at and (who == alone or not alone or abs(c["x"] - cx) < w * .5):
                part = Image.open(self.work / who / f"{k:05d}.png")
                wide = Image.new("RGBA", (part.width + 2 * self.cell, part.height + 2 * self.cell))      # room for the outline
                wide.paste(part, (self.cell, self.cell))
                part = clean(pixelate(wide, self.colors[who], cell=self.cell))
                im.paste(part, (at[0] // self.cell - 1, at[1] // self.cell - 1), part)
        im = im.resize((self.w * self.cell, self.h * self.cell), Image.NEAREST)
        self.graphics.draw(im, t)
        return im


def mix(scene, path):
    """All lines at their places, evened out in loudness, over optional music and room tone."""
    rate = 48000
    total = np.zeros(int(scene.length * rate) + rate)
    read = lambda p: np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],  # noqa: E731
                                                  check=True, capture_output=True).stdout, np.float32)
    speech = np.zeros_like(total)
    for row in scene.lines:
        a = read(row["line"].audio_path)
        loud = np.abs(a) > .02
        a = a * (.11 / (np.sqrt((a[loud] ** 2).mean()) + 1e-9)) * row.get("volume", 1)
        i = int(row["start"] * rate)
        speech[i:i + len(a)] += a[:len(speech) - i]
    total += speech
    for s in scene.d.get("sounds", []):                      # {"file", "at" seconds or "end", "volume", "duck": under the voices}
        a = read(scene.folder / s["file"]) * s.get("volume", .3)
        i = int((s.get("at", 0) if s.get("at") != "end" else scene.length - len(a) / rate) * rate)
        a = a[:len(total) - i]
        if s.get("duck"):
            env = np.convolve(np.abs(speech[i:i + len(a)]) > .01, np.ones(rate // 2) / (rate // 2), "same")
            a = a * (1 - .75 * np.clip(env * 3, 0, 1))
        total[i:i + len(a)] += a
    total = total[:int(scene.length * rate)]
    total *= .89 / max(np.abs(total).max(), .89)
    stereo = (np.repeat(total[:, None], 2, 1) * 32767).astype("<i2")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(rate), "-ac", "2", "-i", "-", str(path)], input=stereo.tobytes(), check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene")
    ap.add_argument("--out", default="out")
    ap.add_argument("--draft", action="store_true", help="12 fps at 0.4 size")
    ap.add_argument("--style", choices=("toon", "pixel"), default="toon")
    ap.add_argument("--cell", type=int, default=4, help="pixel style: screen pixels per art pixel")
    ap.add_argument("--still", type=float, nargs="+", metavar="SECONDS", help="only these moments")
    ap.add_argument("--from", dest="start", type=float, default=0)
    ap.add_argument("--to", dest="end", type=float)
    ap.add_argument("--plan", action="store_true", help="print the timeline and stop")
    ap.add_argument("--only", help=argparse.SUPPRESS)
    ap.add_argument("--threads", type=int, default=0, help=argparse.SUPPRESS)
    a = ap.parse_args()
    scene = Scene(a.scene, a.cell if a.style == "pixel" else 0)
    need_ffmpeg()                                            # before an hour of rendering, not after it
    out = Path(a.out).resolve()
    if a.plan:
        for s in scene.shots:
            print(f"{s['start']:6.2f}  shot {s['shot']}")
        for r in scene.lines:
            print(f"{r['start']:6.2f}  {r['who']}: {' '.join(w['text'] for w in r['line'].words)}\n        feelings {[(round(t, 1), f) for t, f in line_moods(r['line'], r['start'])]}")
        print(f"{scene.length:6.2f}  end")
        return
    fps, scale = (12, .4) if a.draft and not scene.cell else (12, 1.0) if scene.cell else (24, 1.0)      # pixel films are quick as they are
    end = min(a.end or scene.length, scene.length)
    times = a.still or [a.start + k / fps for k in range(int((end - a.start) * fps))]
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    if a.only == "measure":
        sizes = {}
        for who in scene.cast:
            _, rig, _ = load(scene, who, work)
            sizes[who] = measure(rig)
        (work / "sizes.json").write_text(json.dumps(sizes))
        return
    if a.only:
        perform(scene, a.only, work, times, json.loads((work / "sizes.json").read_text()), a.threads, scale, fps)
        return
    again = [sys.executable, str(Path(__file__).resolve()), a.scene, "--out", str(out), "--from", str(a.start), "--to", str(end)]
    again += ["--style", a.style, "--cell", str(a.cell)]
    again += ["--draft"] * a.draft + (["--still", *map(str, a.still)] if a.still else [])
    subprocess.run([*again, "--only", "measure"], check=True, stdout=subprocess.DEVNULL)
    cores = os.cpu_count() or 2
    jobs = [subprocess.Popen([*again, "--only", w, "--threads", str(max(1, cores // len(scene.cast)))]) for w in scene.cast]
    if any([j.wait() for j in jobs]):
        raise SystemExit("a character failed to render; see the messages above")
    sizes = json.loads((work / "sizes.json").read_text())
    layers = {w: json.loads((work / f"{w}.json").read_text()) for w in scene.cast}
    W, H = (int(v * scale) // 2 * 2 for v in scene.size)
    if scene.cell:
        W, H = W // scene.cell * scene.cell, H // scene.cell * scene.cell
        film = PixelFilm(scene, work, layers, W, H)
        picture = lambda k, t: film.frame(k, t, sizes)  # noqa: E731
    else:
        back, graphics = Backdrop(scene, W, H), Graphics(scene, W, H)
        picture = lambda k, t: compose(scene, work, k, t, sizes, back, graphics, layers, W, H)  # noqa: E731
    if a.still:
        for k, t in enumerate(times):
            picture(k, t).save(out / f"still_{t:05.1f}.png")
        print("wrote", len(times), "stills to", out)
        return
    mix(scene, work / "sound.wav")
    name = out / ("draft.mp4" if a.draft else "film_pixel.mp4" if scene.cell else "film.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                          "-ss", str(a.start), "-i", str(work / "sound.wav"), "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(name)], stdin=subprocess.PIPE)
    for k, t in enumerate(times):
        p.stdin.write(picture(k, t).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg failed")
    print("wrote", name)


if __name__ == "__main__":
    main()
