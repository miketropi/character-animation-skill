"""Quick checks that need no test framework: python tests/test_pipeline.py   (about a minute, no GPU, no network)

They catch broken poses and files, not ugly ones. Still look at the contact sheet.
"""
import json
import math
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
from charkit import Character  # noqa: E402


def check_actions():
    """A startle or a hard jump moves about .08 a frame; anything well past that has been a mistake.

    Faces exist, loops close, feet stay above the floor, nothing jumps between frames."""
    c = Character()
    for name, a in ACTIONS.items():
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


def check_gait():
    """The grounded foot must slide back evenly, or the character skates in a game."""
    for name, stance in (("walk", .58), ("run", .36)):
        a = ACTIONS[name]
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


def check_render(folder):
    """The command line writes sheets whose size matches the JSON, in both styles and from several sides."""
    run = [sys.executable, str(ROOT / "scripts" / "render.py"), "--out", str(folder), "--scale", "1.5"]
    subprocess.run([*run, "--actions", "run", "--style", "pixel", "--directions", "4"], check=True, capture_output=True)
    subprocess.run([*run, "--actions", "jump"], check=True, capture_output=True)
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
        for fn, args in ((check_actions, ()), (check_gait, ()), (check_body, ()), (check_faces, (Path(t),)), (check_render, (Path(t),))):
            try:
                fn(*args)
                print("ok  ", fn.__name__)
            except (AssertionError, subprocess.CalledProcessError) as e:
                failed += 1
                print("FAIL", fn.__name__, e, (getattr(e, "stderr", b"") or b"").decode()[-800:])
        sys.exit(bool(failed))
