"""Build a character, animate it, and export preview images, frames, sprite sheets and video.

python render.py --out out                                  # contact sheet of key poses: look at this first
python render.py --out out --actions wave,jump --sheet      # the same sheet, only these actions
python render.py --out out --face                           # one close-up per expression, for judging faces and for image edits
python render.py --out out --actions wave --still 20        # one frame at full size; --compare ref.png puts the reference beside it
python render.py --out out --actions idle,angry --style toon
python render.py --out out --actions sit_down,sit_loop --style pixel --wear hair=buns,top=stripes,bag=none
python render.py --out out --actions walk --directions 8 --style pixel   # s, se, e, ne, n, nw, w, sw
python render.py --character mine.py --snapshot face.png    # flat face of a generated model, to measure and draw on
python render.py --out out --actions idle,wave --style 3d   # a generated model with its own textures, lit like a 3D render
python render.py --out out --wardrobe                        # every hair x top/bottom pairing, standing
"""
import argparse
import importlib.util
import itertools
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw  # noqa: E402

import charkit  # noqa: E402,F401    loads bpy first, so that a character file may import mathutils anywhere
import faces as face_art  # noqa: E402
from actions import face_at  # noqa: E402
from media import HOW, ffmpeg_problem  # noqa: E402
from moves import STYLES, actions_for  # noqa: E402
from pixelate import boosts, clean, find_palette, pixelate, sheet  # noqa: E402

COMPASS = ("s", "se", "e", "ne", "n", "nw", "w", "sw")        # where the character heads on screen; s is toward the viewer
STEP = {"toon": 2, "pixel": 3, "3d": 2}                      # from 24 fps: 12 fps, pixel 8 fps


def parse_wear(text):
    out = {}
    for pair in filter(None, (text or "").split(",")):
        slot, item = pair.split("=")
        out[slot] = None if item == "none" else item
    return out


PER_CELL = 6                                                 # rendered pixels behind every art pixel, each way


class Fit:
    """Frames that hold every pose, with one size of character in all actions.

    Pixel frames are cut to the character, so that almost every art pixel shows something. Other styles keep the square view
    of --scale and --size, and an action that needs more room, such as a jump, gets a larger frame instead of a smaller character.
    """

    def __init__(self, c, start, times, views, a, wanted):
        self.c, self.elevation, self.cell = c, a.elevation, PER_CELL if a.style == "pixel" else 1
        pixel, boxes = a.style == "pixel", {}
        for n in times:
            start(n)
            for azimuth in views.values():
                c.view(azimuth=azimuth, elevation=a.elevation, scale=2, at=(0, 0, 0), size=64)
                for f in times[n]:
                    c.scene.frame_set(f)
                    boxes.setdefault(n, []).append(c.extent())
        start("idle" if "idle" in times else next(iter(times)))                  # the same measure in every run
        c.scene.frame_set(0)
        b = c.extent()
        stand = b[3] - max(b[2], -.05)
        reach = {n: (max(max(-q[0], q[1]) for q in v), -min(q[2] for q in v), max(q[3] for q in v)) for n, v in boxes.items()
                 if n in wanted}
        up, down, half, edge = 0, 0, 0, 2                                        # 2: the outline and one clear pixel
        if pixel and a.frame:
            wide, low, high = (max(r[i] for r in reach.values()) for i in range(3))
            self.unit = (a.frame - 4) / max(2 * wide, low + high)
            reach = dict.fromkeys(reach, (wide, low, high))
        elif pixel:
            self.unit = a.tall / stand
        else:
            self.unit, edge = a.size / a.scale, max(8, a.size // 80)
            middle = .56 * math.cos(math.radians(a.elevation)) * self.unit       # the camera looks at the chest
            up, down, half = a.size / 2 + middle, a.size / 2 - middle, a.size / 2
        self.frames, self.height = {}, round(stand * self.unit)
        for n, (wide, low, high) in reach.items():
            d, u, h2 = (max(least, math.ceil(v * self.unit) + edge) for least, v in ((down, low), (up, high), (half, wide)))
            w, h = (a.frame, a.frame) if pixel and a.frame else (math.ceil(h2 / 4) * 8, math.ceil((u + d) / 8 - 1e-6) * 8)
            self.frames[n] = (w, h, min(round(d), h - 2))                        # spare rows go above the head
        sizes = ", ".join(f"{n} {self.frames[n][0]}x{self.frames[n][1]}" for n in wanted)
        print(f"character {self.height} {'art ' * pixel}pixels tall; frames: {sizes}")

    def aim(self, n, azimuth):
        """Point the camera so that the ground line and the body's middle fall on whole pixels."""
        w, h, down = self.frames[n]
        big, az, el = max(w, h), math.radians(azimuth), math.radians(self.elevation)
        up = charkit.Vector((-math.sin(el) * math.cos(az), -math.sin(el) * math.sin(az), math.cos(el)))
        self.c.view(azimuth=azimuth, elevation=self.elevation, scale=big / self.unit, at=up * ((h / 2 - down) / self.unit), size=big * self.cell)
        r = self.c.scene.render
        r.resolution_x, r.resolution_y = w * self.cell, h * self.cell

    def pivot(self, n):
        w, h, down = self.frames[n]
        return [w // 2, h - down]


def room(c, frames, scale):
    """The camera width that holds these frames from the current side, at least scale."""
    need = 0
    for f in frames:
        c.scene.frame_set(f)
        need = max(need, *map(abs, c.extent()))
    return max(scale, need * 2.06)


def check_margins(paths, least=6):
    """Frames whose character touches the border would be cropped in game."""
    bad = []
    for p in paths:
        box = Image.open(p).getchannel("A").getbbox()
        w, h = Image.open(p).size
        if box is None or min(box[0], box[1], w - box[2], h - box[3]) < least:
            bad.append(Path(p).name)
    return bad


def on_color(im, color, size=None, pixel=False):
    """The picture on a plain colour. size: fit it into a square of this size; pixel art only by whole steps."""
    if size:
        k = size / max(im.size)
        k = max(1, int(k)) if pixel and k >= 1 else k
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.NEAREST if pixel else Image.LANCZOS)
        o = Image.new("RGB", (size, size), color)
        o.paste(im, ((size - im.width) // 2, (size - im.height + 1) // 2), im)
        return o
    o = Image.new("RGB", im.size, color)
    o.paste(im, (0, 0), im)
    return o


def video(images, path, fps, repeat=1):
    """MP4 through ffmpeg, or a GIF when ffmpeg is missing or broken. The sprites never depend on it."""
    why = ffmpeg_problem()
    if not why:
        w, h = images[0].size
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                              "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p",
                              "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        _, said = p.communicate(b"".join(im.tobytes() for im in images * repeat))       # reads its messages, and survives an early end
        if not p.returncode:
            return path
        path.unlink(missing_ok=True)
        why = "ffmpeg failed: " + " ".join(said.decode(errors="replace").split())[:300]
    if why not in video.told:
        video.told.add(why)
        print(f"WARNING {why}. Writing GIF instead of MP4; {HOW}")
    path = path.with_suffix(".gif")
    images[0].save(path, save_all=True, append_images=images[1:], duration=1000 // fps, loop=0)
    return path


video.told = set()


def earlier(out, style):
    """What is known about the sheets that other runs left in this folder."""
    try:
        old = json.loads((out / f"{style}_sprites.json").read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in old.items() if (out / v["file"]).exists()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=str(Path(__file__).with_name("example_character.py")))
    ap.add_argument("--out", default="out")
    ap.add_argument("--actions", help="comma list; omit to render only the contact sheet")
    ap.add_argument("--sheet", action="store_true", help="contact sheet of the chosen --actions instead of the final render")
    ap.add_argument("--webp", action="store_true", help="also write a transparent animated WebP per action, for web pages")
    ap.add_argument("--still", type=int, metavar="FRAME", help="one full-size picture per chosen action at this frame")
    ap.add_argument("--compare", metavar="PICTURE", help="with --still: put the reference picture next to the frame; with --face: a folder of the sheet's expression cells, idle.png, happy.png ...")
    ap.add_argument("--face", nargs="?", const="all", metavar="NAMES", help="close-ups of the face, straight from the front: all expressions or a comma list")
    ap.add_argument("--face-scale", type=float, default=1.8, help="with --face: camera width in face widths")
    ap.add_argument("--snapshot", metavar="PNG", help="generated models: picture of the face at FACE_CENTER and FACE_WIDTH, plus a grid")
    ap.add_argument("--style", choices=STEP, default="toon")
    ap.add_argument("--wear", help="slot=item,slot=item; item 'none' removes a slot")
    ap.add_argument("--moves", choices=STYLES, help="body language; MOVES in the character file sets it for good")
    ap.add_argument("--fps", type=int, choices=(24, 12, 8, 6), help="pictures per second for every action; otherwise 12, and 8 in pixel art except for actions with a step of their own")
    ap.add_argument("--wardrobe", action="store_true")
    ap.add_argument("--azimuth", type=float, default=-28)
    ap.add_argument("--directions", type=int, choices=(1, 4, 8), default=1, help="render every action from 4 or 8 sides; replaces --azimuth")
    ap.add_argument("--elevation", type=float, default=4, help="camera height in degrees; 25 to 40 suits top-down games")
    ap.add_argument("--scale", type=float, default=1.3, help="toon and 3d: camera width in character heights; an action that needs more gets a larger frame")
    ap.add_argument("--size", type=int, default=640, help="toon and 3d: size of a standard frame in pixels")
    ap.add_argument("--tall", type=int, default=160, help="pixel style: height of the standing character in art pixels; frames are cut to fit")
    ap.add_argument("--frame", "--cells", dest="frame", type=int, help="pixel style: square frames of this size instead, with the character as large as they allow")
    ap.add_argument("--colors", type=int, default=56, help="pixel style: most colours in the palette")
    ap.add_argument("--merge", type=float, default=9, help="pixel style: merge colours closer than this")
    ap.add_argument("--background", default="#cfe3dc")
    ap.add_argument("--boost", default="", help="pixel style: HEX=FACTOR,... to protect small details")
    a = ap.parse_args()

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("character", a.character)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if a.snapshot:
        from facekit import grid
        mod.build({}).snapshot(a.snapshot, mod.FACE_CENTER, mod.FACE_WIDTH)
        print("wrote", a.snapshot, "and", grid(a.snapshot))
        return
    pixel = a.style == "pixel"
    if hasattr(mod, "make_faces"):                           # a character may bring its own face drawings
        faces = mod.make_faces(out / "faces", pixel)
    else:
        faces = face_art.make_all(out / "faces", pixel, skin=mod.SKIN, extra=getattr(mod, "FACE_EXTRA", ""))
    c = mod.build(faces, pixel)
    if getattr(mod, "SHAPE_FACES", None):
        if not getattr(c, "shape_face", None) and not c.use_shape_keys():
            raise SystemExit("SHAPE_FACES is set, but this model has no face shape keys with ARKit or VRM names")
        c.shape_face.tune(mod.SHAPE_FACES)
    if getattr(mod, "IDLE_FACE", None) and c.expressions():
        c.rest_face(mod.IDLE_FACE, pixel)
    wear = parse_wear(a.wear)
    ACTIONS = {**actions_for(a.moves or getattr(mod, "MOVES", "neutral")), **getattr(mod, "ACTIONS", {})}  # a character file may bring its own
    for mood, m in getattr(mod, "MOODS", {}).items():       # a mood: an action carried with another face
        if m["action"] not in ACTIONS:
            raise SystemExit(f"mood {mood!r} uses unknown action {m['action']!r}")
        ACTIONS[mood] = {**ACTIONS[m["action"]], "face": {0: m["face"]} if isinstance(m["face"], str) else m["face"]}
    props = {slot: None for x in ACTIONS.values() for slot in x.get("wear", {}) if slot in c.slots}

    ready = set()

    def start(action):
        """Select an action and dress for it: pieces that belong to one action stay hidden in the others."""
        if action not in ready:
            x = ACTIONS[action]
            c.animate(action, x["keys"], x["length"], x["loop"], x.get("layer"))
            ready.add(action)
        c.use(action)
        c.wear(**{**props, **ACTIONS[action].get("wear", {}), **wear})

    wanted = a.actions.split(",") if a.actions else list(ACTIONS)
    for n in wanted:
        if n not in ACTIONS:
            raise SystemExit(f"unknown action {n!r}; have {', '.join(ACTIONS)}")
    if a.style == "3d":
        c.lit()
    tmp = out / "frames"
    cam = dict(azimuth=a.azimuth, elevation=a.elevation, scale=a.scale)

    if a.wardrobe:
        start(wanted[0])
        hair, rest = mod.WARDROBE.get("hair", [None]), [s for s in mod.WARDROBE if s in ("top", "bottom")]
        combos = list(itertools.product(*[mod.WARDROBE[s] for s in rest]))
        grid = Image.new("RGB", (len(hair) * 400, len(combos) * 400), a.background)
        c.view(size=400, **cam)
        tmp.mkdir(exist_ok=True)
        for r, combo in enumerate(combos):
            for k, h in enumerate(hair):
                c.wear(**{**props, **wear, "hair": h, **dict(zip(rest, combo))})
                c.shot(0, tmp / "w.png", "idle")
                grid.paste(on_color(Image.open(tmp / "w.png"), a.background), (k * 400, r * 400))
        grid.save(out / "wardrobe.png")
        print("wrote", out / "wardrobe.png")
    elif a.face:
        names = c.expressions() if a.face == "all" else a.face.split(",")
        if getattr(c, "shape_face", None):
            print(f"face shape keys: {len(c.shape_face.keys)} ({c.shape_face.kind})")
            for n in names:
                if c.shape_face.missing(n):
                    print(f"  {n} needs keys this model lacks: {', '.join(c.shape_face.missing(n))}")
        if not c.expressions():
            print("WARNING this character has no drawn faces and no face shape keys; every close-up shows its painted face")
            names = names if a.face != "all" else ["idle"]
        start("idle" if "idle" in ACTIONS else wanted[0])
        front, y, z, half = c.face_box()
        scale, size = 2 * half * a.face_scale, 800           # arms may leave the frame here; the face is what counts
        c.view(azimuth=0, elevation=0, scale=scale, at=(0, y, z), size=size)
        tmp.mkdir(exist_ok=True)
        tiles = []
        for name in names:
            c.shot(0, out / f"face_{name}.png", name)
            im = on_color(Image.open(out / f"face_{name}.png"), a.background)
            ref = Path(a.compare or "") / f"{name}.png"
            if a.compare and Path(a.compare).is_dir() and ref.exists():       # the sheet's cell beside the model
                r = Image.open(ref).convert("RGBA")
                r = r.resize((max(1, r.width * size // r.height), size), Image.LANCZOS)
                both = Image.new("RGB", (r.width + size, size), a.background)
                both.paste(r, (0, 0), r)
                both.paste(im, (r.width, 0))
                im = both
            tiles.append((name, im))
        view = {"center": [y, z], "scale": scale, "size": size, "azimuth": 0, "elevation": 0}
        if hasattr(mod, "FACE_WIDTH"):                       # for facekit.py adopt: the snapshot's framing
            view.update(snapshot_width=mod.FACE_WIDTH, snapshot_center=list(mod.FACE_CENTER))
        (out / "face_view.json").write_text(json.dumps(view))
        cols, t = min(4 if not a.compare else 2, len(tiles)), 400
        wide = t * max(im.width // im.height for _, im in tiles)
        sheet_ = Image.new("RGB", (cols * wide, -(-len(tiles) // cols) * t), a.background)
        for i, (name, im) in enumerate(tiles):
            im = im.resize((t * im.width // im.height, t), Image.LANCZOS)
            ImageDraw.Draw(im).text((8, 6), name, fill="#1f2a36", font_size=26)
            sheet_.paste(im, (i % cols * wide, i // cols * t))
        sheet_.save(out / "faces.png")
        print("wrote", out / "faces.png", f"and {len(tiles)} close-ups")
    elif a.still is not None:
        tmp.mkdir(exist_ok=True)
        for n in wanted:
            start(n)
            c.view(size=900, **cam)
            c.view(size=900, **{**cam, "scale": room(c, [a.still], a.scale)})
            c.shot(a.still, tmp / "t.png", face_at(ACTIONS[n]["face"], a.still))
            shown = on_color(Image.open(tmp / "t.png"), a.background)
            if a.compare:                                    # judging from memory hides mistakes
                ref = Image.open(a.compare).convert("RGBA")
                ref = ref.resize((max(1, ref.width * shown.height // ref.height), shown.height), Image.LANCZOS)
                both = Image.new("RGB", (ref.width + shown.width, shown.height), a.background)
                both.paste(ref, (0, 0), ref)
                both.paste(shown, (ref.width, 0))
                shown = both
            shown.save(out / f"still_{n}_{a.still}.png")
            print("wrote", out / f"still_{n}_{a.still}.png")
    elif a.sheet or not a.actions:
        size, cols = 320, 6
        grid = Image.new("RGB", (cols * size, len(wanted) * 2 * size), a.background)
        tmp.mkdir(exist_ok=True)
        for r, n in enumerate(wanted):
            start(n)
            keys = sorted(ACTIONS[n]["keys"])
            length = ACTIONS[n]["length"]
            picks = keys[1:] if len(keys) > 3 else [round(length * i / cols) for i in range(cols)]
            picks = [picks[round(i * (len(picks) - 1) / (cols - 1))] for i in range(cols)] if len(picks) > cols else picks
            for v, az in enumerate((a.azimuth, -90)):        # the side view shows foot contact and arm clipping
                c.view(azimuth=az, scale=a.scale, size=size)
                c.view(azimuth=az, scale=room(c, picks, a.scale), size=size)
                for k, f in enumerate(picks):
                    c.shot(f, tmp / "t.png", face_at(ACTIONS[n]["face"], f))
                    grid.paste(on_color(Image.open(tmp / "t.png"), a.background), (k * size, (2 * r + v) * size))
        grid.save(out / "contact_sheet.png")
        print("wrote", out / "contact_sheet.png")
    else:
        k = PER_CELL
        step = {n: 24 // a.fps if a.fps else min(ACTIONS[n].get("step", 9), STEP[a.style]) for n in ACTIONS}
        for n in wanted:
            if ACTIONS[n]["length"] % step[n]:
                raise SystemExit(f"{n}: its length, {ACTIONS[n]['length']}, is not a multiple of its step, {step[n]}, so the last picture would come too early")
        views = {"": a.azimuth}
        if a.directions > 1:
            views = {f"_{COMPASS[v]}": -45 * v for v in range(0, 8, 8 // a.directions)}
        made = {n + tail for n in wanted for tail in views}
        kept = {name: m for name, m in earlier(out, a.style).items() if name not in made}
        sized = [*wanted, *({m.get("action", name) for name, m in kept.items()} & set(ACTIONS) - set(wanted))] if a.frame else wanted
        times = {n: range(0, ACTIONS[n]["length"] + (0 if ACTIONS[n]["loop"] else 1), step[n]) for n in sized}
        if "idle" in ACTIONS:
            times.setdefault("idle", [0])                    # only to measure the standing height
        fit = Fit(c, start, times, views, a, sized)
        info, files = {}, {}
        other = [name for name, m in kept.items() if abs(m.get("character_height", fit.height) - fit.height) > 1]
        if other:
            print(f"WARNING the character is {fit.height} px tall here, but another size in the earlier {', '.join(other)}; render them again together")
        for n in wanted:
            start(n)
            x = ACTIONS[n]
            for tail, azimuth in views.items():
                fit.aim(n, azimuth)
                d = tmp / f"{a.style}_{n}{tail}"
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir(parents=True)
                for i, f in enumerate(times[n]):                 # shape keys ease from one face into the next
                    c.shot(f, d / f"{i:03d}.png", face_at(x["face"], f), 1 if pixel else 3, .45 if i else 0)
                files[n, tail] = sorted(d.glob("*.png"))
                bad = check_margins(files[n, tail], 1 if pixel else 6)
                if bad:
                    print(f"WARNING {n}{tail}: character touches the frame edge in {bad[:5]}")
        pal = None
        if pixel:
            look = dict(character=Path(a.character).stem, wear=wear, colors=a.colors, merge=a.merge)
            note, seed = out / "pixel_palette.json", []
            if kept and note.exists():                       # colours of the earlier sheets stay, and only missing ones are added
                was = json.loads(note.read_text())
                if was.pop("palette_hex") and was == look:
                    seed = json.loads(note.read_text())["palette_hex"]
                else:
                    print("WARNING the earlier sheets here have another outfit or colour settings, so their palette differs from this one")
            pal = find_palette([f for v in files.values() for f in v[::2]], a.colors, a.merge, 3e-5, seed)
            note.write_text(json.dumps({**look, "palette_hex": ["%02x%02x%02x" % tuple(int(v) for v in p) for p in pal]}))
        boost = boosts(pal, {k: float(v) for k, v in (p.split("=") for p in filter(None, a.boost.split(",")))}) if pixel else None
        for n in wanted:
            shown = []
            for tail in views:
                ims = [Image.open(f) for f in files[n, tail]]
                if pixel:
                    ims = [clean(pixelate(im, pal, boost=boost, cell=k)) for im in ims]
                name = f"{n}{tail}"
                info[name] = {**sheet(ims, out / f"{a.style}_{name}.png"), "fps": 24 // step[n], "loop": ACTIONS[n]["loop"]}
                info[name].update(pivot=fit.pivot(n), character_height=fit.height)      # pivot: between the feet, from the top left corner
                if a.webp:
                    big = [im.resize((im.width * 4, im.height * 4), Image.NEAREST) for im in ims] if pixel else ims
                    big[0].save(out / f"{a.style}_{name}.webp", save_all=True, append_images=big[1:], duration=1000 * step[n] // 24,
                                loop=0 if ACTIONS[n]["loop"] else 1, lossless=pixel, quality=88, method=4, disposal=2)
                if "speed" in ACTIONS[n]:                    # how far the game should move the sprite, so feet do not skate
                    info[name]["pixels_per_second"] = round(ACTIONS[n]["speed"] * fit.unit, 1)
                if tail:
                    info[name].update(action=n, direction=tail[1:])
                shown.append([on_color(im, a.background, 640 if len(views) == 1 else 320, pixel) for im in ims])
            frames = shown[0]
            if len(views) > 1:                               # one video with every direction side by side
                frames = []
                for group in zip(*shown):
                    g = Image.new("RGB", (4 * 320, len(group) // 4 * 320))
                    for k, im in enumerate(group):
                        g.paste(im, (k % 4 * 320, k // 4 * 320))
                    frames.append(g)
            video(frames, out / f"{a.style}_{n}.mp4", 24 // step[n], 3 if ACTIONS[n]["loop"] else 1)
        (out / f"{a.style}_sprites.json").write_text(json.dumps({**kept, **info}, indent=1))
        c.set_face("idle")
        c.save(out / "character.blend")
        print(json.dumps(info))


if __name__ == "__main__":
    main()
