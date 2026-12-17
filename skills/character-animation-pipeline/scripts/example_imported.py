"""Template for a generated, rigged model. Set the paths and the framing, then run render.py --character on it.

Before the first render, in the folder that holds your model:
  node prepare_glb.mjs downloaded.glb model.glb      unpack and thin the mesh
  python render.py --character my_character.py --snapshot face.png     writes face.png and face_grid.png
  write face.json from the grid                                        format: top of facekit.py
  python facekit.py draw face.png face.json expressions
render.py puts the scripts folder on the import path, so this file can live next to your model.
"""
from pathlib import Path

from imported import ImportedCharacter

HERE = Path(__file__).resolve().parent
MODEL = HERE / "model.glb"
EXPRESSIONS = HERE / "expressions"                    # idle.png, blink.png, curious.png ... with alpha
FACE_CENTER, FACE_WIDTH = (0, .81), .2                # left-right and height, as fractions of total height
SKIN = "#e3ae84"
WARDROBE = {}


def make_faces(folder, pixel=False):
    """Bolder drawings named px_*.png are used for pixel art when they exist."""
    out = {}
    for p in sorted(EXPRESSIONS.glob("*.png")):
        if not p.name.startswith("px_"):
            bold = p.with_name(f"px_{p.name}")
            out[p.stem] = bold if pixel and bold.exists() else p
    return out


def build(faces, pixel=False):
    c = ImportedCharacter(MODEL)
    if faces:
        c.load_face_decals(faces, FACE_CENTER, FACE_WIDTH)
    # c.add_decal("SHIRT", "shirt.png", (0, .61), .2)            repaired print or lettering
    # extra pieces, see references/wardrobe.md:
    # c.material("red", "#c8372d", "#96241d")
    # c.part("neck", "scarf")
    # c.tube("scarf", c.around(c.joint("Neck"), lift=.014, inner=True), [.02] * 25, "red", "Neck")
    if pixel:
        c.scale_head(1.3)                                       # small heads lose their expression at sprite size
    return c
