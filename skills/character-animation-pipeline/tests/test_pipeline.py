"""Quick checks that need no test framework: python tests/test_pipeline.py   (about a minute, no GPU, no network)

They catch broken poses and files, not ugly ones. Still look at the contact sheet.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import facekit  # noqa: E402
from actions import ACTIONS  # noqa: E402
from moves import STYLES, actions_for  # noqa: E402
from charkit import Character  # noqa: E402


def check_actions():
    """A startle or a hard jump moves about .08 a frame; anything well past that has been a mistake.

    Faces exist, loops close, feet stay above the floor, nothing jumps between frames."""
    c = Character()
    for name, a in ((f"{style} {n}", a) for style in STYLES for n, a in actions_for(style).items()):
        missing = set(a["face"].values()) - set(facekit.NAMES)
        assert not missing, f"{name}: facekit has no drawing for {missing}"
        assert 0 in a["face"], f"{name}: the face track must start at frame 0"
        assert a["length"] % 6 == 0, f"{name}: length {a['length']} must divide by 6, for both 12 and 8 fps"
        c.animate(name, a["keys"], a["length"], a["loop"], a.get("layer"))
        c.use(name)
        last, first = None, None
        for f in range(a["length"] + 1):
            c.scene.frame_set(f)
            now = {b: np.array(c.arm.pose.bones[b].head) for b in ("Head", "L_Hand", "R_Hand", "L_Foot", "R_Foot")}
            for b in ("L_Foot", "R_Foot"):
                assert now[b][2] > .04, f"{name} frame {f}: {b} is below the floor"
            if last:
                step = max(np.linalg.norm(now[b] - last[b]) for b in now)
                assert step < .09, f"{name} frame {f}: a joint jumps {step:.3f} in one frame"
            first, last = first or now, now
        if a["loop"]:
            gap = max(np.linalg.norm(first[b] - last[b]) for b in last)
            assert gap < .002, f"{name}: the loop does not close, gap {gap:.4f}"


def knee(c, pose, side):
    solved = c._solve(pose)
    h, k, f = (solved[f"{side}_{n}"].translation for n in ("Thigh", "Calf", "Foot"))
    return 180 - math.degrees((h - k).angle(f - k))


def check_gait():
    """The grounded foot must slide back evenly, or the character skates in a game. Nobody walks in a crouch."""
    c = Character()
    for style, name, stance in ((s, n, g) for s in STYLES for n, g in (("walk", .58), ("run", .36))):
        a = actions_for(style)[name]
        if name == "walk":
            bends = [knee(c, a["layer"](f, dict(c.REST_POSE)), "L") for f in range(24)]
            assert bends[0] < 20 and max(bends[4:9]) < 20 and 40 < max(bends) < 70, f"{style} walk: knee angles {[round(b) for b in bends]}"
            for f in range(24):                              # arms that hang from the shoulder: the elbow below it, not out to the side
                solved = c._solve(a["layer"](f, dict(c.REST_POSE)))
                arm = solved["L_Forearm"].translation - solved["L_Upperarm"].translation
                assert -arm.z > 1.8 * abs(arm.y), f"{style} walk frame {f}: the elbow sticks out, {tuple(arm)}"
            hips = [a["layer"](f, dict(c.REST_POSE))["hip"][1] for f in (7, 19)]
            assert hips[0] > 0 > hips[1], f"{style} walk: the hips lean away from the standing leg"
        n = int(stance * a["length"])
        xs = [a["layer"](f, dict(Character.REST_POSE))["foot_l"][0] for f in range(n)]
        steps = np.diff(xs)
        assert (steps < 0).all() and np.ptp(steps) < 1e-6, f"{name}: uneven ground speed {steps}"


def check_faces(folder):
    """Every expression is drawn, differs from idle, and the clean plate really is clean."""
    im = Image.new("RGB", (600, 600), "#222222")
    d = ImageDraw.Draw(im)
    d.ellipse([90, 60, 510, 560], fill="#d9a27c")
    for x in (200, 400):
        d.ellipse([x - 55, 240, x + 55, 320], fill="#ffffff", outline="#111111", width=6)
        d.ellipse([x - 20, 262, x + 20, 306], fill="#111111")
        d.line([x - 50, 200, x + 50, 200], fill="#111111", width=12)
    d.line([270, 440, 330, 440], fill="#702020", width=6)
    im.save(folder / "face.png")
    for style in ("open", "dot"):
        spec = dict(eye_left=dict(outer=[145, 280], inner=[255, 280], top=240, bottom=320),
                    eye_right=dict(outer=[455, 280], inner=[345, 280], top=240, bottom=320),
                    brow_left=[[150, 200], [200, 198], [250, 200]], brow_right=[[450, 200], [400, 198], [350, 200]],
                    mouth=[300, 440], style=style)
        out = folder / style
        facekit.make(folder / "face.png", spec, out)
        plate = np.asarray(Image.open(out / "work" / "plate.png")).astype(int)
        spot = plate[280, 200]
        assert spot[3] > 250 and abs(spot[:3] - (217, 162, 124)).max() < 12, f"old eye not erased: {spot}"
        assert plate[10, 10, 3] == 0, "the plate paints outside the skin"
        idle = np.asarray(Image.open(out / "idle.png")).astype(int)
        for n in facekit.NAMES:
            for p in ("", "px_"):
                got = np.asarray(Image.open(out / f"{p}{n}.png")).astype(int)
                assert n == "idle" or abs(got - idle).max() > 60, f"{p}{n} looks like idle"
    art = facekit.Face(dict(spec, style="open")).draw("idle")
    assert "#5a3a28" in art and art.count("#fdfaf2") == 4, "idle eyes need an iris and two catch lights each"
    assert "#000000" not in facekit.Face(dict(spec, style="open", iris=False)).draw("idle")


def check_hair_over(folder):
    """A lock of bangs over the brow stays in front of the drawn features; the old brow on bare skin is still replaced."""
    im = Image.new("RGB", (600, 600), "#222222")
    d = ImageDraw.Draw(im)
    d.ellipse([90, 60, 510, 560], fill="#d9a27c")
    for x in (200, 400):
        d.ellipse([x - 55, 240, x + 55, 320], fill="#ffffff", outline="#111111", width=6)
        d.line([x - 50, 200, x + 50, 200], fill="#111111", width=12)
    d.polygon([(120, 40), (260, 40), (190, 232), (150, 232)], fill="#1a1a1a")   # bangs from the hairline over the left brow
    im.save(folder / "face.png")
    spec = dict(eye_left=dict(outer=[145, 280], inner=[255, 280], top=240, bottom=320),
                eye_right=dict(outer=[455, 280], inner=[345, 280], top=240, bottom=320),
                brow_left=[[150, 200], [200, 198], [250, 200]], brow_right=[[450, 200], [400, 198], [350, 200]],
                mouth=[300, 440])
    for over in (True, False):
        out = folder / f"over_{over}"
        facekit.make(folder / "face.png", dict(spec, hair_over=over), out)
        lock = np.asarray(Image.open(out / "surprised.png")).astype(int)[215, 172]
        if over:
            assert lock[3] > 250 and lock[:3].sum() < 120, f"bangs were painted over: {lock}"
            assert (out / "work" / "hair_in_front.png").exists()
        right_brow = np.asarray(Image.open(out / "work" / "plate.png")).astype(int)[200, 400]
        assert abs(right_brow[:3] - (217, 162, 124)).max() < 12, f"old brow on bare skin not erased: {right_brow}"


def check_adopt(folder):
    """Painted faces from an image model cover the baked face, and touch neither hair nor the neck, whatever they hold there."""
    import cv2
    n, folder = 600, folder / "adopt"
    (folder / "ai").mkdir(parents=True)
    old = Image.new("RGB", (n, n), "#202020")
    d = ImageDraw.Draw(old)
    d.ellipse([110, 60, 490, 520], fill="#d9a27c")
    d.rectangle([250, 500, 350, 600], fill="#d9a27c")                    # neck, the same colour as the face
    d.rectangle([110, 40, 490, 130], fill="#202020")                      # fringe over the forehead
    for x in (210, 390):
        d.ellipse([x - 50, 250, x + 50, 320], outline="#111111", width=8)
        d.line([x - 45, 205, x + 45, 205], fill="#111111", width=10)
    d.line([270, 420, 330, 420], fill="#702020", width=6)
    old.save(folder / "face.png")
    depth = np.full((256, 256), 60000, np.uint16)                        # the neck lies far behind the chin, the fringe in front
    yy, xx = np.mgrid[:256, :256] * n / 256
    inface = ((xx - 300) / 190) ** 2 + ((yy - 290) / 230) ** 2 < 1
    depth[inface] = (20000 + 3000 * (((xx - 300) / 190) ** 2 + ((yy - 290) / 230) ** 2))[inface]
    depth[(yy < 130) & (yy > 40) & (xx > 110) & (xx < 490)] = 3000
    depth[(yy > 515) & (xx > 250) & (xx < 350)] = 50000
    Image.fromarray(depth).save(folder / "face_depth.png")
    (folder / "face_depth.json").write_text(json.dumps({"near": 1.9, "far": 2.1, "width": .2, "cells": 256}))
    spec = dict(eye_left=dict(outer=[160, 285], inner=[260, 285], top=250, bottom=320), eye_right=dict(outer=[440, 285], inner=[340, 285], top=250, bottom=320),
                brow_left=[[165, 205], [210, 203], [255, 205]], brow_right=[[435, 205], [390, 203], [345, 205]], mouth=[300, 420])
    ai = Image.new("RGB", (n, n), "#9a9a9a")                             # grey background, warmer skin, other features, dark scarf on the neck
    d = ImageDraw.Draw(ai)
    d.ellipse([110, 60, 490, 520], fill="#e6a476")
    d.rectangle([250, 500, 350, 600], fill="#7a1010")
    d.rectangle([110, 40, 490, 130], fill="#202020")
    for x in (210, 390):
        d.arc([x - 50, 260, x + 50, 330], 200, 340, fill="#111111", width=9)  # happy closed eyes
    d.chord([255, 395, 345, 460], 0, 180, fill="#3a0d0d")                 # open mouth: dark, must not open a hole
    ai = ai.rotate(1, translate=(6, -4), fillcolor="#9a9a9a")
    ai.save(folder / "ai" / "happy.png")
    facekit.adopt(folder / "face.png", spec, {"happy": folder / "ai" / "happy.png"}, folder / "out")
    got = np.asarray(Image.open(folder / "out" / "happy.png")).astype(int)
    seen = np.asarray(old.convert("RGBA")).astype(float)
    a = got[..., 3:] / 255
    seen = (got[..., :3] * a + seen[..., :3] * (1 - a)).astype(int)
    assert got[285, 160, 3] > 250 and abs(seen[285, 162] - (217, 162, 124)).max() < 25, f"old eye shows: {seen[285, 162]}"
    assert seen[430, 300].sum() < 250, "the open mouth was cut out"
    assert got[560, 300, 3] == 0, "the picture painted the neck"
    assert got[100, 300, 3] == 0 and got[10, 10, 3] == 0, "the picture painted hair or background"
    assert cv2.absdiff(seen[350:380, 280:320].astype(np.uint8), np.uint8([217, 162, 124])).max() < 30, "the picture's skin tone was not matched"


def check_body():
    """Short legs still stand on the floor, a held prop lands in the hands, and no face shows on the back of the head."""
    c = Character()
    c.material("skin", "#f6cfae")
    c.mats["face"] = c.mats["skin"]
    head = c.ball("head", (0, 0, .85), (.1, .1, .1), "face", "Head", uv=lambda v: (.5 + v.y, v.z))
    back = [head.data.uv_layers[0].data[i].uv[0] for p in head.data.polygons if p.center.x < -.02 for i in p.loop_indices]
    assert max(back) < .03, "the face is also drawn on the back of the head"
    c.proportions(legs=.7, wide=.016)
    hold = dict(hand_l=(.135, 0, -.07), hand_r=(.135, 0, -.07))
    foot = c.joint_in(hold, "L_Foot")
    assert (foot - c.joint("L_Foot")).length < .002 and abs(foot.z - .06) < .002, f"feet moved to {tuple(foot)}"
    m, hand = c.in_pose(hold, "R_Hand"), c.joint_in(hold, "R_Hand")
    assert (m @ hand - c.joint("R_Hand")).length < 1e-4, "a held prop misses the hand"


def speech(folder, name, words):
    """A stand-in recording: a hum for every word, silence for tags and gaps."""
    import wave
    rate, end = 16000, words[-1][2] + .4
    t = np.arange(int(end * rate)) / rate
    on = sum(((t >= a) & (t < b)).astype(float) for w, a, b in words if not w.startswith("["))
    with wave.open(str(folder / f"{name}.wav"), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(rate)
        f.writeframes((np.sin(2 * np.pi * 180 * t) * on * 9000).astype("<i2").tobytes())
    row = {"audio": f"{name}.wav", "lang": "vi", "words": [{"text": w, "start": a, "end": b} for w, a, b in words]}
    (folder / f"{name}.json").write_text(json.dumps(row))


def check_speech(folder):
    """Lips close on b, m, p, open on vowels, rest in silence, and tags become feelings at their own time."""
    from lipsync import VISEMES, Line, vietnamese
    from perform import FEELINGS, GESTURES, TAG_WORDS, DrawnFace, Mood, line_moods
    from talk import REACTIONS
    for word, want in {"bánh": "M A I", "không": "OO M", "gì": "S I", "quý": "U I", "phở": "F UH", "đẹp": "D E M", "nước": "D W UH"}.items():
        got = " ".join(v for v, _ in vietnamese(word))
        assert got == want, f"{word}: {got}, expected {want}"
    speech(folder, "a", [("[sad]", 0, .05), ("Bánh", .1, .5), ("mì", .6, 1.0), ("[sighs]", 1.4, 2.1), ("[excited]", 2.2, 2.25), ("ba", 2.3, 2.8)])
    line = Line(folder / "a.json")
    assert [w["text"] for w in line.words] == ["Bánh", "mì", "ba"] and len(line.tags) == 3
    for at in (k[0] for k in line.keys if k[1] == "M"):
        assert any(line.mouth(f / 24) == VISEMES["M"] for f in range(80) if abs(f / 24 - at) < .08), f"lips stay open at {at:.2f}"
    assert line.mouth(1.7)[1] < .05, "the mouth speaks during a pause"
    assert max(line.mouth(t)[1] for t in np.arange(.1, .5, .02)) > .5, "the mouth hardly opens on 'a'"
    mood = Mood(line_moods(line, 0))
    assert mood.at(.8)["smile"] < -.4 and mood.at(1.9)["open"] < .5 and mood.at(2.8)["smile"] > .8, "tags do not reach the face"
    assert {f for _, f in TAG_WORDS} | set(REACTIONS) | set(REACTIONS.values()) <= set(FEELINGS)
    assert all(set(g) & {"one", "both", "lean", "nods", "shakes"} for g in GESTURES.values())
    face = DrawnFace()
    shut, wide = (np.asarray(face.image({**mood.at(2.8)}, VISEMES[v], silent=0)).astype(int) for v in ("M", "A"))
    assert abs(shut - wide)[700:900, 400:600].max() > 100, "mouth shapes look the same"


def check_fastdraw(folder):
    """The quick renderer and Cycles agree, apart from the edges."""
    import fastdraw
    if not fastdraw.library():
        print("     no C compiler here, so Cycles draws everything")
        return
    c = Character()
    c.material("red", "#c04030", "#802010", "#ff9080")
    c.ball("ball", (0, 0, .5), (.3, .3, .3), "red", "Spine2")
    c.animate("still", {0: {}, 1: {}}, 1)
    c.use("still")
    c.view(size=200, scale=1)
    c.shot(0, folder / "fast.png")
    keep, fastdraw._lib = fastdraw._lib, False
    c.shot(0, folder / "cycles.png")
    fastdraw._lib = keep
    a, b = (np.asarray(Image.open(folder / f"{n}.png")).astype(int) for n in ("fast", "cycles"))
    off = (abs(a - b).max(2) > 40).mean()
    assert a[..., 3].max() == 255 and off < .02, f"{off:.1%} of the pixels differ"


def check_talk(folder):
    """A two-hander renders, with a moving mouth and sound."""
    speech(folder, "b", [("[laughs]", 0, .5), ("Ba", .6, 1.1), ("má", 1.2, 1.6)])
    speech(folder, "c", [("[surprised]", 0, .05), ("À", .1, .5)])
    scene = {"size": [640, 360], "lead_in": .1, "lead_out": .1,
             "cast": {"pip": {"character": "example_reporter.py", "x": -.45}, "biscuit": {"character": "example_baker.py", "x": .45}},
             "graphics": {"channel": "TEST", "names": {"pip": ["Pip", "Reporter"]}},
             "lines": [{"who": "pip", "file": "b.json", "look": "camera", "shots": [{"shot": "close:pip"}], "gestures": [{"at": "má", "do": "palm"}]},
                       {"who": "biscuit", "file": "c.json", "shots": [{"shot": "two"}], "gestures": [{"at": 0, "do": "show_loaf"}]}]}
    (folder / "scene.json").write_text(json.dumps(scene))
    run = [sys.executable, str(ROOT / "scripts" / "talk.py"), str(folder / "scene.json"), "--out", str(folder / "film")]
    subprocess.run([*run, "--draft"], check=True, capture_output=True)
    got = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(folder / "film" / "draft.mp4")],
                         check=True, capture_output=True, text=True).stdout.split()
    assert sorted(got) == ["audio", "video"], got
    subprocess.run([*run, "--style", "pixel", "--still", "1.0"], check=True, capture_output=True)
    still = next((folder / "film").glob("still_*.png"))
    a = np.asarray(Image.open(still).convert("RGB"))
    assert (a[4:8, :] == a[4, :]).all() and len(np.unique(a[:200].reshape(-1, 3), axis=0)) < 140, "the pixel film is not on its grid"
    still.unlink()
    subprocess.run([*run, "--still", "0.4", "1.0"], check=True, capture_output=True)
    a, b = (np.asarray(Image.open(p).convert("RGB")).astype(int) for p in sorted((folder / "film").glob("still_*.png")))
    assert abs(a - b).max() > 100, "the picture does not change between a laugh and a word"


def check_places():
    """Hands sent to a named place on the face get there on any proportions, and stay below the top of the head."""
    for legs in (1, .7):
        c = Character()
        c.material("face", "#f6cfae")
        c.ball("head", (0, 0, .82), (.12, .12, .12), "face", "Head", uv=lambda v: (.5 + v.y, v.z))
        if legs != 1:
            c.proportions(legs=legs)
        pose = dict(hand_l="cheek", hand_r="cheek", lean=8, head=(10, 15, 5))
        head = c.joint_in(pose, "Head")
        for side in "LR":
            hand = c.joint_in(pose, f"{side}_Hand")
            assert (hand - head).length < .2 and hand.z < head.z + .1, f"{side} hand is {tuple(hand)}, head joint {tuple(head)}"


def check_no_faces():
    """A character without drawn faces keeps its own and does not stop the render."""
    c = Character()
    c.set_face("laugh")
    assert c.face_image("no such face") is None


def check_reruns(folder):
    """Rendering one action again keeps what is known about the others, in the same colours and the same size."""
    folder = folder / "again"
    mine = folder / "mine.py"                                # mathutils before charkit: Blender must already be loaded
    folder.mkdir()
    mine.write_text("from mathutils import Matrix\nfrom example_baker import *\n")
    run = [sys.executable, str(ROOT / "scripts" / "render.py"), "--out", str(folder), "--character", str(mine)]
    read = lambda: json.loads((folder / "pixel_sprites.json").read_text())  # noqa: E731
    subprocess.run([*run, "--actions", "idle,wave", "--style", "pixel"], check=True, capture_output=True)
    old, colors = read(), json.loads((folder / "pixel_palette.json").read_text())["palette_hex"]
    subprocess.run([*run, "--actions", "jump", "--style", "pixel"], check=True, capture_output=True)
    new = read()
    assert set(new) == {"idle", "wave", "jump"} and all(new[k] == old[k] for k in old), "the earlier actions were lost"
    assert new["jump"]["character_height"] == old["idle"]["character_height"], "the character changed size between runs"
    assert json.loads((folder / "pixel_palette.json").read_text())["palette_hex"][:len(colors)] == colors, "the colours changed between runs"


def check_broken_ffmpeg(folder):
    """An ffmpeg that cannot start gives a warning and a GIF, not a crash."""
    folder = folder / "noffmpeg"
    (folder / "bin").mkdir(parents=True)
    fake = folder / "bin" / "ffmpeg"
    fake.write_text("#!/bin/sh\necho 'Library not loaded: libx265.215.dylib' >&2\nexit 134\n")
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{folder / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), "--out", str(folder), "--actions", "wave"],
                       check=True, capture_output=True, text=True, env=env)
    assert (folder / "toon_wave.gif").exists() and (folder / "toon_wave.png").exists() and "libx265" in r.stdout, r.stdout[-500:]


def check_3d(folder):
    """The lit style has soft shading where the flat one has plain colour."""
    run = [sys.executable, str(ROOT / "scripts" / "render.py"), "--actions", "idle", "--still", "0"]
    count = []
    for style in ("toon", "3d"):
        subprocess.run([*run, "--out", str(folder / style), "--style", style], check=True, capture_output=True)
        a = np.asarray(Image.open(folder / style / "still_idle_0.png"))
        count.append(len(np.unique(a.reshape(-1, 3), axis=0)))
    assert count[1] > 5 * count[0], f"colours in toon and 3d: {count}"


def check_shape_keys(folder):
    """A model with its own face keys, in any common naming, shows every expression with them, in close-ups and in films."""
    import shapes
    for name in ("eyeBlinkLeft", "eyeBlink_L", "Eye_Blink_L", "blendShape1.eyeBlinkLeft", "EyeBlinkLeft"):
        assert shapes.squash(name).endswith("eyeblinkleft"), name
    folder = folder / "shapes"
    folder.mkdir()
    mine = folder / "mine.py"
    mine.write_text("""import bpy
import example_character as base
from example_character import *

def build(faces, pixel=False):
    c = base.build(faces, pixel)
    c.faces = {}                                 # the drawn face stays as it is: only the keys move the face
    head = next(o for o in bpy.data.objects if o.type == "MESH" and o.name == "face")
    head.shape_key_add(name="Basis")
    front = max(v.co.x for v in head.data.vertices)
    for i, n in enumerate(["eyeBlink_L", "eyeBlink_R", "mouthSmile_L", "mouthSmile_R", "mouthFrown_L", "mouthFrown_R", "browInnerUp",
                           "browDown_L", "browDown_R", "jawOpen", "eyeWide_L", "eyeWide_R", "mouthPucker", "cheekSquint_L", "cheekSquint_R"]):
        k = head.shape_key_add(name=n)
        for v, b in zip(head.data.vertices, k.data):
            b.co.z += .004 * (i + 1) * (v.co.x > front - .03)       # each key moves the front of the face by its own amount
    sk = head.data.shape_keys                    # an animation from the file that must not win
    sk.key_blocks["jawOpen"].value = 1
    sk.key_blocks["jawOpen"].keyframe_insert("value", frame=1)
    c.use_shape_keys()
    return c

SHAPE_FACES = {"smug": {"mouthSmileLeft": .9, "browDownRight": .5}}
IDLE_FACE = "happy"
""")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), "--character", str(mine), "--out", str(folder),
                        "--face", "idle,happy,sad,smug,blink"], check=True, capture_output=True, text=True)
    assert "face shape keys: 15 (arkit)" in r.stdout, r.stdout[-600:]
    got = {n: np.asarray(Image.open(folder / f"face_{n}.png")).astype(int) for n in ("idle", "happy", "sad", "smug", "blink")}
    assert (got["idle"] == got["happy"]).all(), "IDLE_FACE did not reach the keys"
    assert abs(got["happy"] - got["sad"]).max() > 50 and abs(got["sad"] - got["blink"]).max() > 50, "the keys did not move the face"
    assert abs(got["smug"] - got["happy"]).max() > 50, "SHAPE_FACES did not add an expression"
    speech(folder, "s", [("[laughs]", 0, .5), ("Ba", .6, 1.1), ("má", 1.2, 1.6)])      # a film runs on the keys too
    (folder / "scene.json").write_text(json.dumps({"size": [320, 180], "lead_in": .1, "lead_out": .1, "cast": {"me": {"character": str(mine), "x": 0}},
                                                   "lines": [{"who": "me", "file": "s.json", "shots": [{"shot": "close:me"}]}]}))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "talk.py"), str(folder / "scene.json"), "--out", str(folder / "film"), "--still", ".3", "1.0"],
                   check=True, capture_output=True)
    a, b = (np.asarray(Image.open(p).convert("RGB")).astype(int) for p in sorted((folder / "film").glob("still_*.png")))
    assert abs(a - b).max() > 60, "the face keys did not act in the film"
    m = dict(open=1, squint=0, arc=0, look_x=.5, look_y=0, up=.5, worry=-.5, uneven=0, smile=.8, part=0)
    w = shapes.from_performance(m, (1.1, .8, 0, .5, .2), 1, 0)
    assert w["jawOpen"] > .3 and w["mouthSmileLeft"] > .5 and w["browDownLeft"] > .3 and all(0 <= v <= 1.5 for v in w.values()), w


def check_pack(folder):
    """The pack finds what the sheet has and the character lacks, and shows each expression under its sheet cell."""
    folder = folder / "pack"
    (folder / "cells").mkdir(parents=True)
    for n in ("idle", "happy", "laugh"):
        Image.new("RGB", (300, 300), "#ffd0a0").save(folder / "cells" / f"{n}.png")
    mine = folder / "mine.py"
    mine.write_text("from example_character import *\nMOODS = {'sleepy': {'action': 'idle', 'face': 'blink'}}\n")
    sheet = folder / "sheet.json"
    sheet.write_text(json.dumps({"expressions": {"idle": "cells/idle.png", "happy": "cells/happy.png", "laugh": "cells/laugh.png", "cry": "cells/cry.png"},
                                 "poses": ["wave", "dance"], "moods": {"sleepy": {}, "bored": {}}}))
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "pack.py"), str(mine), "--sheet", str(sheet), "--out", str(folder / "out")],
                       capture_output=True, text=True)
    missing = [line for line in r.stdout.splitlines() if line.startswith("MISSING")]
    assert r.returncode == 1 and all(w in r.stdout for w in ("expression cry", "cry.png", "pose dance", "mood bored")), r.stdout[-800:]
    assert not any("laugh" in m for m in missing), "laugh is drawn now"
    pack = json.loads((folder / "out" / "pack.json").read_text())
    assert "sleepy" in pack["moods"] and {"laugh", "sad"} <= set(pack["expressions"]) and "items" not in pack
    assert Image.open(folder / "out" / "preview.png").height > 3 * 240


def check_close_ups(folder):
    """--face gives a large, straight view of each expression; IDLE_FACE swaps the face at rest."""
    folder = folder / "close"
    mine = folder / "mine.py"
    folder.mkdir()
    mine.write_text("from example_character import *\nIDLE_FACE = 'happy'\n")
    run = [sys.executable, str(ROOT / "scripts" / "render.py"), "--out", str(folder), "--character", str(mine), "--face", "idle,happy,surprised"]
    subprocess.run(run, check=True, capture_output=True)
    shots = {n: np.asarray(Image.open(folder / f"face_{n}.png")) for n in ("idle", "happy", "surprised")}
    assert (shots["idle"] == shots["happy"]).all(), "IDLE_FACE did not replace the face at rest"
    assert abs(shots["surprised"].astype(int) - shots["happy"]).max() > 100
    seen = shots["surprised"][..., 3] > 0
    assert seen.mean() > .3, "the face does not fill the close-up"
    view = json.loads((folder / "face_view.json").read_text())
    assert view["azimuth"] == 0 and view["size"] == 800


def check_render(folder):
    """The command line writes sheets whose size matches the JSON, in both styles and from several sides."""
    run = [sys.executable, str(ROOT / "scripts" / "render.py"), "--out", str(folder)]
    subprocess.run([*run, "--actions", "idle,jump", "--style", "pixel", "--frame", "128"], check=True, capture_output=True)
    for m in json.loads((folder / "pixel_sprites.json").read_text()).values():
        assert m["frame_width"] == m["frame_height"] == 128, m
    subprocess.run([*run, "--actions", "idle,jump", "--style", "pixel"], check=True, capture_output=True)
    feet = []
    for name, m in json.loads((folder / "pixel_sprites.json").read_text()).items():
        x0, y0, x1, y1 = Image.open(folder / m["file"]).crop((0, 0, m["frame_width"], m["frame_height"])).getbbox()
        assert x0 > 0 and y0 > 0 and x1 < m["frame_width"] and y1 < m["frame_height"], f"{name}: cut off"
        assert y1 - y0 >= 145 and (name != "idle" or y1 - y0 > .9 * m["frame_height"]), f"{name}: character is small in its frame"
        feet.append(y1 - m["pivot"][1])
    assert abs(feet[0] - feet[1]) <= 2, f"actions do not stand on the same line: {feet}"
    (folder / "pixel_sprites.json").unlink()                 # otherwise the sheets above stay listed
    subprocess.run([*run, "--actions", "run", "--style", "pixel", "--directions", "4"], check=True, capture_output=True)
    said = subprocess.run([*run, "--actions", "jump", "--character", str(ROOT / "scripts" / "example_baker.py")], check=True, capture_output=True, text=True).stdout
    assert "WARNING" not in said, f"the jump does not fit its frame: {said}"
    assert json.loads((folder / "pixel_sprites.json").read_text())["run_s"]["fps"] == 12, "a run needs 12 pictures a second in pixel art too"
    for style, count in (("pixel", 4), ("toon", 1)):
        info = json.loads((folder / f"{style}_sprites.json").read_text())
        assert len(info) == count, info.keys()
        for name, m in info.items():
            im = Image.open(folder / m["file"])
            assert im.size[0] == m["columns"] * m["frame_width"] and im.size[1] == m["rows"] * m["frame_height"], name
            assert m["rows"] == math.ceil(m["frames"] / m["columns"]), name
            assert im.getchannel("A").getextrema() == (0, 255), f"{name}: sheet is empty or not transparent"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        failed = 0
        for fn, args in ((check_actions, ()), (check_gait, ()), (check_body, ()), (check_faces, (Path(t),)), (check_hair_over, (Path(t),)), (check_speech, (Path(t),)), (check_fastdraw, (Path(t),)), (check_talk, (Path(t),)), (check_places, ()), (check_no_faces, ()), (check_adopt, (Path(t),)), (check_close_ups, (Path(t),)), (check_pack, (Path(t),)), (check_shape_keys, (Path(t),)), (check_reruns, (Path(t),)), (check_broken_ffmpeg, (Path(t),)), (check_3d, (Path(t),)), (check_render, (Path(t),))):
            try:
                fn(*args)
                print("ok  ", fn.__name__)
            except (AssertionError, subprocess.CalledProcessError) as e:
                failed += 1
                print("FAIL", fn.__name__, e, (getattr(e, "stderr", b"") or b"").decode()[-800:])
        sys.exit(bool(failed))
