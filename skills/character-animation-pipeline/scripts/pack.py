"""Check a character against its sheet and write its pack: everything later work swaps in by name.

python pack.py my_character.py --sheet sheet/sheet.json --out pack

The pack is the character file plus pack.json, which lists what exists: expressions, actions and moods, the resting face and the
body language. preview.png shows every expression beside its cell on the sheet, and every mood, so nothing is discovered missing or
off-model in the middle of a film. Exit code 1 when the sheet asks for something the character does not have.

sheet.json, written when the sheet is approved (references/sheet.md):
{"name": "Mai", "views": {"front": "front.png", "left": "left.png", "back": "back.png", "right": "right.png"},
 "expressions": {"idle": "expressions/idle.png", "happy": "expressions/happy.png", "laugh": "expressions/laugh.png", "sad": "expressions/sad.png"},
 "poses": ["idle", "wave", "sit_loop"], "moods": {"sleepy": {"action": "idle", "face": "blink"}}}
"expressions" may also be a plain list of names, when the sheet's expression page is one picture.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import charkit  # noqa: E402,F401  Blender first
import faces as face_art  # noqa: E402
from actions import face_at  # noqa: E402
from moves import actions_for  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def load(path, out):
    spec = importlib.util.spec_from_file_location("character", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(path).resolve().parent))
    spec.loader.exec_module(mod)
    pictures = mod.make_faces(out / "faces", False) if hasattr(mod, "make_faces") else \
        face_art.make_all(out / "faces", False, skin=mod.SKIN, extra=getattr(mod, "FACE_EXTRA", ""))
    c = mod.build(pictures, False)
    if getattr(mod, "SHAPE_FACES", None):
        if getattr(c, "shape_face", None) or c.use_shape_keys():
            c.shape_face.tune(mod.SHAPE_FACES)
    if getattr(mod, "IDLE_FACE", None) and c.expressions():
        c.rest_face(mod.IDLE_FACE)
    acts = {**actions_for(getattr(mod, "MOVES", "neutral")), **getattr(mod, "ACTIONS", {})}
    for mood, m in getattr(mod, "MOODS", {}).items():
        acts[mood] = {**acts[m["action"]], "face": {0: m["face"]} if isinstance(m["face"], str) else m["face"]}
    return mod, c, acts


def problems(sheet, c, acts, mod, base):
    bad = []
    for v, p in sheet.get("views", {}).items():
        if not (base / p).exists():
            bad.append(f"view {v}: {p} is missing")
    for e in sheet.get("expressions") or []:
        if e not in c.expressions():
            bad.append(f"expression {e}: not drawn (it would fall back to {c.FACE_FALLBACK.get(e, 'idle')})")
    for p in sheet.get("poses", []):
        if p not in acts:
            bad.append(f"pose {p}: no action of that name")
    moods = getattr(mod, "MOODS", {})
    for m, want in sheet.get("moods", {}).items():
        if m not in moods:
            bad.append(f"mood {m}: add it to MOODS, e.g. {json.dumps(want)}")
    for e, p in (sheet.get("expressions") or {}).items() if isinstance(sheet.get("expressions"), dict) else ():
        if not (base / p).exists():
            bad.append(f"expression {e}: sheet picture {p} is missing")
    for m in moods.values():
        if m["action"] not in acts:
            bad.append(f"MOODS: unknown action {m['action']}")
        for face in ([m["face"]] if isinstance(m["face"], str) else m["face"].values()):
            if face not in c.expressions():
                bad.append(f"MOODS: face {face} is not drawn")
    return bad


def preview(c, acts, out, sheet=None, base=None, background="#cfe3dc"):
    """Each expression as a close-up, under its cell from the sheet when there is one; then every mood."""
    t = 240
    cells = sheet.get("expressions") if sheet and isinstance(sheet.get("expressions"), dict) else {}
    names = list(dict.fromkeys([*cells, *c.expressions()])) or ["idle"]
    start = "idle" if "idle" in acts else next(iter(acts))
    x = acts[start]
    c.animate("_pack", x["keys"], x["length"], x["loop"], x.get("layer"))
    c.use("_pack")
    c.wear(**{s: None for s in c.slots if s != "base"})       # bare, so every expression can be judged
    front, y, z, half = c.face_box()
    c.view(azimuth=0, elevation=0, scale=4 * half, at=(0, y, z), size=t)
    rows = []
    if cells:
        rows.append([(f"sheet: {n}", fit(base / cells[n], t) if n in cells and (base / cells[n]).exists() else None) for n in names])
    have = c.expressions()
    rows.append([(n if n in have else f"{n}: MISSING", shot(c, out, n) if n in have else None) for n in names])
    c.view(azimuth=-30, scale=1.1, at=(0, 0, .55), size=t)
    moods = [(n, posed(c, acts, n, out)) for n in acts if n in getattr(c, "_moods", ())]
    if moods:
        rows.append(moods)
    cols = max(len(r) for r in rows)
    sheet_ = Image.new("RGB", (cols * t, len(rows) * (t + 26)), background)
    d = ImageDraw.Draw(sheet_)
    for r, row in enumerate(rows):
        for k, (label, im) in enumerate(row):
            if im is not None:
                sheet_.paste(im, (k * t, r * (t + 26) + 26), im)
            d.text((k * t + 6, r * (t + 26) + 4), label, fill="#1f2a36", font_size=17)
    sheet_.save(out / "preview.png")
    return out / "preview.png"


def fit(path, t):
    im = Image.open(path).convert("RGBA")
    im.thumbnail((t, t), Image.LANCZOS)
    o = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    o.paste(im, ((t - im.width) // 2, (t - im.height) // 2))
    return o


def shot(c, out, face, frame=0):
    p = out / "work" / "t.png"
    c.shot(frame, p, face)
    return Image.open(p).convert("RGBA").copy()


def posed(c, acts, n, out):
    x = acts[n]
    c.animate(f"_m_{n}", x["keys"], x["length"], x["loop"], x.get("layer"))
    c.use(f"_m_{n}")
    f = x["length"] // 2
    return shot(c, out, face_at(x["face"], f), f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("character")
    ap.add_argument("--sheet", help="sheet.json; without it the pack is written but nothing is checked")
    ap.add_argument("--out", default="pack")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    (out / "work").mkdir(parents=True, exist_ok=True)
    mod, c, acts = load(a.character, out)
    c._moods = set(getattr(mod, "MOODS", {}))
    sheet = json.loads(Path(a.sheet).read_text()) if a.sheet else {}
    bad = problems(sheet, c, acts, mod, Path(a.sheet).resolve().parent) if a.sheet else []
    manifest = {
        "character": str(Path(a.character).resolve()),
        "name": sheet.get("name", Path(a.character).stem),
        "expressions": {**({k: "shape keys" for k in c.shape_face.table} if getattr(c, "shape_face", None) else {}),
                        **{k: bpy_path(v) for k, v in c.faces.items()}},
        "shape_keys": c.shape_face.kind if getattr(c, "shape_face", None) else None,
        "idle_face": getattr(mod, "IDLE_FACE", None),
        "moves": getattr(mod, "MOVES", "neutral"),
        "actions": [n for n in acts if n not in c._moods],
        "moods": getattr(mod, "MOODS", {}),
        "sheet": str(Path(a.sheet).resolve()) if a.sheet else None,
        "missing": bad,
    }
    (out / "pack.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print("wrote", out / "pack.json", "and", preview(c, acts, out, sheet, Path(a.sheet).resolve().parent if a.sheet else None))
    for b in bad:
        print("MISSING", b)
    sys.exit(1 if bad else 0)


def bpy_path(image):
    return str(Path(charkit.bpy.path.abspath(image.filepath)).resolve()) if image.filepath else image.name


if __name__ == "__main__":
    main()
