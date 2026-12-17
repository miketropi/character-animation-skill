"""Build a character, animate it, and export preview images, frames, sprite sheets and video.

python render.py --out out                                  # contact sheet of key poses: look at this first
python render.py --out out --actions idle,angry --style toon
python render.py --out out --actions sit_down,sit_loop --style pixel --wear hair=buns,top=stripes,bag=none
python render.py --out out --wardrobe                        # every hair x top/bottom pairing, standing
"""
import argparse
import importlib.util
import itertools
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image  # noqa: E402

import faces as face_art  # noqa: E402
from actions import ACTIONS, face_at  # noqa: E402
from pixelate import boosts, find_palette, pixelate, sheet  # noqa: E402

STEP = {"toon": 2, "pixel": 3}                               # from 24 fps: 12 fps toon, 8 fps pixel


def parse_wear(text):
    out = {}
    for pair in filter(None, (text or "").split(",")):
        slot, item = pair.split("=")
        out[slot] = None if item == "none" else item
    return out


def check_margins(paths):
    """Frames whose character touches the border would be cropped in game."""
    bad = []
    for p in paths:
        box = Image.open(p).getchannel("A").getbbox()
        w, h = Image.open(p).size
        if box is None or min(box[0], box[1], w - box[2], h - box[3]) < 6:
            bad.append(Path(p).name)
    return bad


def on_color(im, color, size=None, pixel=False):
    if size:
        im = im.resize((size, size), Image.NEAREST if pixel else Image.LANCZOS)
    o = Image.new("RGB", im.size, color)
    o.paste(im, (0, 0), im)
    return o


def video(images, path, fps, repeat=1):
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found, writing GIF instead")
        path = path.with_suffix(".gif")
        images[0].save(path, save_all=True, append_images=images[1:], duration=1000 // fps, loop=0)
        return path
    w, h = images[0].size
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                          "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p",
                          "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)
    for im in images * repeat:
        p.stdin.write(im.tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg failed")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", default=str(Path(__file__).with_name("example_character.py")))
    ap.add_argument("--out", default="out")
    ap.add_argument("--actions", help="comma list; omit to render only the contact sheet")
    ap.add_argument("--style", choices=STEP, default="toon")
    ap.add_argument("--wear", help="slot=item,slot=item; item 'none' removes a slot")
    ap.add_argument("--wardrobe", action="store_true")
    ap.add_argument("--azimuth", type=float, default=-28)
    ap.add_argument("--scale", type=float, default=1.3, help="camera width in character heights")
    ap.add_argument("--cells", type=int, default=128, help="pixel sprite size")
    ap.add_argument("--background", default="#cfe3dc")
    ap.add_argument("--boost", default="", help="pixel style: HEX=FACTOR,... to protect small details")
    a = ap.parse_args()

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("character", a.character)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    pixel = a.style == "pixel"
    if hasattr(mod, "make_faces"):                           # a character may bring its own face drawings
        faces = mod.make_faces(out / "faces", pixel)
    else:
        faces = face_art.make_all(out / "faces", pixel, skin=mod.SKIN)
    c = mod.build(faces, pixel)
    wear = parse_wear(a.wear)
    c.wear(**wear)
    wanted = a.actions.split(",") if a.actions else list(ACTIONS)
    for n in wanted:
        if n not in ACTIONS:
            raise SystemExit(f"unknown action {n!r}; have {', '.join(ACTIONS)}")
        x = ACTIONS[n]
        c.animate(n, x["keys"], x["length"], x["loop"], x.get("layer"))
    tmp = out / "frames"
    cam = dict(azimuth=a.azimuth, scale=a.scale)

    if a.wardrobe:
        c.use(wanted[0])
        hair, rest = mod.WARDROBE.get("hair", [None]), [s for s in mod.WARDROBE if s in ("top", "bottom")]
        combos = list(itertools.product(*[mod.WARDROBE[s] for s in rest]))
        grid = Image.new("RGB", (len(hair) * 400, len(combos) * 400), a.background)
        c.view(size=400, **cam)
        tmp.mkdir(exist_ok=True)
        for r, combo in enumerate(combos):
            for k, h in enumerate(hair):
                c.wear(**{**wear, "hair": h, **dict(zip(rest, combo))})
                c.shot(0, tmp / "w.png", "idle")
                grid.paste(on_color(Image.open(tmp / "w.png"), a.background), (k * 400, r * 400))
        grid.save(out / "wardrobe.png")
        print("wrote", out / "wardrobe.png")
    elif not a.actions:
        size, cols = 320, 6
        grid = Image.new("RGB", (cols * size, len(wanted) * 2 * size), a.background)
        tmp.mkdir(exist_ok=True)
        for r, n in enumerate(wanted):
            c.use(n)
            keys = sorted(ACTIONS[n]["keys"])
            length = ACTIONS[n]["length"]
            picks = keys[1:] if len(keys) > 3 else [round(length * i / cols) for i in range(cols)]
            picks = [picks[round(i * (len(picks) - 1) / (cols - 1))] for i in range(cols)] if len(picks) > cols else picks
            for v, az in enumerate((a.azimuth, -90)):        # the side view shows foot contact and arm clipping
                c.view(azimuth=az, scale=a.scale, size=size)
                for k, f in enumerate(picks):
                    c.shot(f, tmp / "t.png", face_at(ACTIONS[n]["face"], f))
                    grid.paste(on_color(Image.open(tmp / "t.png"), a.background), (k * size, (2 * r + v) * size))
        grid.save(out / "contact_sheet.png")
        print("wrote", out / "contact_sheet.png")
    else:
        size, step = a.cells * 5 if pixel else 640, STEP[a.style]
        c.view(size=size, **cam)
        info, files = {}, {}
        for n in wanted:
            c.use(n)
            d = tmp / f"{a.style}_{n}"
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
            x = ACTIONS[n]
            for i, f in enumerate(range(0, x["length"] + (0 if x["loop"] else 1), step)):
                c.shot(f, d / f"{i:03d}.png", face_at(x["face"], f))
            files[n] = sorted(d.glob("*.png"))
            bad = check_margins(files[n])
            if bad:
                print(f"WARNING {n}: character touches the frame edge in {bad[:5]}; raise --scale")
        pal = find_palette([f for v in files.values() for f in v]) if pixel else None
        boost = boosts(pal, {k: float(v) for k, v in (p.split("=") for p in filter(None, a.boost.split(",")))}) if pixel else None
        for n in wanted:
            ims = [Image.open(f) for f in files[n]]
            if pixel:
                ims = [pixelate(im, pal, a.cells, boost) for im in ims]
            info[n] = {**sheet(ims, out / f"{a.style}_{n}.png"), "fps": 24 // step, "loop": ACTIONS[n]["loop"]}
            shown = [on_color(im, a.background, 640, pixel) for im in ims]
            video(shown, out / f"{a.style}_{n}.mp4", 24 // step, 3 if ACTIONS[n]["loop"] else 1)
        (out / f"{a.style}_sprites.json").write_text(json.dumps(info, indent=1))
        c.set_face("idle")
        c.save(out / "character.blend")
        print(json.dumps(info))


if __name__ == "__main__":
    main()
