"""Erase the eyes, brows and mouth that are painted on a generated model, leaving clean skin to draw on.

1. ImportedCharacter.snapshot("face.png", center, width)   a flat picture of the face
2. faceplate.clean("face.png", "plate.png", holes, outline)   outlines in the picture's own pixels
3. draw each expression over plate.png and pass the results to load_face_decals with the same center and width

Skin is filled in from its surroundings, so blush and painted shading survive.
"""
import argparse
import json

import numpy as np
from PIL import Image, ImageDraw


def _blur(a, sigma):
    """Gaussian blur of a float array, done small for speed when sigma is large."""
    k = max(1, int(sigma // 6))
    h, w = a.shape[:2]
    small = a[:h // k * k, :w // k * k].reshape(h // k, k, w // k, k, -1).mean((1, 3))
    s = sigma / k
    r = int(3 * s) + 1
    g = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * s * s))
    g /= g.sum()
    for axis in (0, 1):
        pad = [(0, 0)] * 3
        pad[axis] = (r, r)
        p = np.pad(small, pad, mode="edge")
        small = sum(g[i] * np.take(p, range(i, i + small.shape[axis]), axis) for i in range(2 * r + 1))
    if k == 1:
        return small.reshape(a.shape)
    layers = [np.asarray(Image.fromarray(small[..., c].astype(np.float32)).resize((w, h), Image.BICUBIC)) for c in range(small.shape[2])]
    return np.stack(layers, -1).reshape(a.shape)


def _mask(size, polygons):
    m = Image.new("L", size, 0)
    for p in polygons:
        ImageDraw.Draw(m).polygon([tuple(q) for q in p], fill=255)
    return np.asarray(m) > 0


def clean(snapshot, out, holes, outline, dark=440):
    """holes: polygons around each feature to erase. outline: polygon of the skin area, or a boolean mask.

    dark: sum of R, G and B below which a pixel counts as ink or hair and is never sampled as skin.
    """
    raw = np.asarray(Image.open(snapshot).convert("RGB")).astype(float)
    size = raw.shape[1], raw.shape[0]
    hole, skin = _mask(size, holes), outline if isinstance(outline, np.ndarray) else _mask(size, [outline])
    inner = _blur(skin.astype(float), 4) > .97
    known = inner & ~hole & (raw.sum(2) > dark)
    if known.sum() < 500:
        raise ValueError("almost no skin left to sample; check the outline, or lower dark for darker skin")
    fill = np.zeros_like(raw)
    for sigma in (90, 45, 22):                                # coarse first, then finer wherever skin is close by
        weight = _blur(known.astype(float), sigma)
        guess = _blur(raw * known[..., None], sigma) / (weight[..., None] + 1e-5)
        near = np.clip(weight * 6, 0, 1)[..., None] if sigma < 90 else 1
        fill = fill * (1 - near) + guess * near
    color = np.where(known[..., None], raw, fill)
    alpha = np.clip(_blur(hole.astype(float), 5) * 2.2, 0, 1) * np.clip(_blur(skin.astype(float), 3) * 2 - 1, 0, 1)
    Image.fromarray(np.dstack([color, alpha * 255]).clip(0, 255).astype(np.uint8), "RGBA").save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("snapshot")
    ap.add_argument("out")
    ap.add_argument("regions", help='JSON file: {"holes": [[[x, y], ...], ...], "outline": [[x, y], ...]}')
    ap.add_argument("--dark", type=float, default=440)
    a = ap.parse_args()
    r = json.load(open(a.regions))
    print(clean(a.snapshot, a.out, r["holes"], r["outline"], a.dark))
