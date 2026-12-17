"""Turn rendered RGBA frames into pixel-art sprites: majority vote per cell, fixed palette, 1 px outline.

python pixelate.py FRAMES_DIR OUT_PREFIX [--cells 128] [--colors 56] [--boost e3a83b=1.4]

Majority voting keeps hard edges and exact colours; ordinary resizing would blur them into new colours.
The palette is taken from all frames together, so colours do not shift during the animation.
"""
import argparse
import ctypes
import json
from pathlib import Path

import numpy as np
from PIL import Image

import fastdraw

LUMA = np.sqrt([.3, .59, .11])


def find_palette(paths, limit=24, min_distance=14, rarest=2e-4, seed=()):
    """Most common colours over the frames, skipping near-duplicates made by antialiasing.

    seed: hex colours that come first, from an earlier run. Up to 16 may be added to them.
    """
    count = {}
    for p in paths:
        a = np.asarray((p if isinstance(p, Image.Image) else Image.open(p)).convert("RGBA"))
        px = a[a[..., 3] == 255][:, :3].astype(np.int64)
        key, n = np.unique(px @ [65536, 256, 1], return_counts=True)
        for k, c in zip(key.tolist(), n.tolist()):
            count[k] = count.get(k, 0) + c
    total, out = sum(count.values()), [np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) for h in seed]
    limit = max(limit, len(out) + 16) if out else limit
    for k, n in sorted(count.items(), key=lambda x: -x[1]):
        c = np.array([k >> 16, k >> 8 & 255, k & 255], float)
        if n < total * rarest or len(out) >= limit:
            break
        if all(np.linalg.norm((c - o) * LUMA) * 1.7 > min_distance for o in out):
            out.append(c)
    return np.array(out)


def _votes(a, palette, boost, k, rows, cols):
    """The winning colour of every cell, and which cells are covered."""
    lib = fastdraw.library()
    if lib and len(palette) <= 256:
        a, pal, b = np.ascontiguousarray(a), np.ascontiguousarray(palette, np.float32), np.ascontiguousarray(boost, np.float32)
        win = np.empty((rows, cols), np.int32)
        lib.vote(*(ctypes.c_void_p(x) if i in (0, 4, 5, 7) else ctypes.c_int(x) for i, x in enumerate(
            (a.ctypes.data, a.shape[1], a.shape[0], k, pal.ctypes.data, b.ctypes.data, len(pal), win.ctypes.data))))
        return np.maximum(win, 0), win >= 0
    idx = (((a[..., None, :3].astype(float) - palette) * LUMA) ** 2).sum(-1).argmin(-1)
    solid = a[..., 3] > 127

    def vote(mask):
        return mask.reshape(rows, k, cols, k).sum((1, 3))

    votes = np.stack([vote((idx == i) & solid) for i in range(len(palette))], -1)
    return (votes * boost).argmax(-1), vote(solid) >= k * k / 2


def pixelate(image, palette, cells=128, boost=None, outline=(36, 28, 44), cell=None):
    """cells: sprites across a square frame. cell: pixels per sprite pixel instead, for pictures of any shape."""
    a = np.asarray(image.convert("RGBA"))
    k = cell or a.shape[0] // cells
    if not cell and (k < 3 or a.shape[0] != a.shape[1]):
        raise ValueError(f"need square frames at least 3x larger than {cells} cells, got {a.shape[:2]}")
    rows, cols = (a.shape[0] // k, a.shape[1] // k) if cell else (cells, cells)
    a = a[:k * rows, :k * cols]
    win, cover = _votes(a, palette, np.ones(len(palette)) if boost is None else boost, k, rows, cols)
    out = np.zeros((rows, cols, 4), np.uint8)
    out[cover] = np.c_[palette[win[cover]], np.full(cover.sum(), 255)]
    if outline:
        n = np.zeros_like(cover)
        n[1:] |= cover[:-1]
        n[:-1] |= cover[1:]
        n[:, 1:] |= cover[:, :-1]
        n[:, :-1] |= cover[:, 1:]
        out[n & ~cover] = (*outline, 255)
    return Image.fromarray(out)


def clean(sprite, near=46):
    """Remove single pixels that differ only slightly from what surrounds them: noise from a painted texture.

    Strong contrasts stay, because a lone bright pixel is usually the light in an eye.
    """
    a = np.asarray(sprite).copy()
    c, solid = a[..., :3].astype(int), a[..., 3] > 0
    around = [np.roll(c, s, (0, 1)) for s in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    alone = np.logical_and.reduce([(n != c).any(-1) for n in around]) & solid
    for i, n in enumerate(around[:3]):                       # two neighbours must agree on the new colour
        for m in around[i + 1:]:
            fix = alone & (n == m).all(-1) & (np.sqrt((((n - c) * LUMA) ** 2).sum(-1)) * 1.7 < near)
            inside = np.roll(solid, 1, 0) & np.roll(solid, -1, 0) & np.roll(solid, 1, 1) & np.roll(solid, -1, 1)
            a[fix & inside, :3] = n[fix & inside]
            alone &= ~fix
    return Image.fromarray(a)


def sheet(sprites, path, columns=8):
    w, h = sprites[0].size
    rows = -(-len(sprites) // columns)
    s = Image.new("RGBA", (columns * w, rows * h))
    for i, im in enumerate(sprites):
        s.paste(im, (i % columns * w, i // columns * h))
    s.save(path)
    return dict(file=Path(path).name, frame_width=w, frame_height=h, columns=columns, rows=rows, frames=len(sprites))


def boosts(palette, spec):
    """spec: {hex: factor}. Raises the vote of small but important colours (eyes, emblem)."""
    b = np.ones(len(palette))
    for h, f in (spec or {}).items():
        c = np.array([int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], float)
        b[(((palette - c) * LUMA) ** 2).sum(-1).argmin()] = f
    return b


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("frames")
    ap.add_argument("out")
    ap.add_argument("--cells", type=int, default=128)
    ap.add_argument("--colors", type=int, default=56)
    ap.add_argument("--fps", type=int, default=8)
    ap.add_argument("--no-outline", action="store_true")
    ap.add_argument("--boost", action="append", default=[], metavar="HEX=FACTOR")
    a = ap.parse_args()
    files = sorted(Path(a.frames).glob("*.png"))
    if not files:
        raise SystemExit(f"no PNG frames in {a.frames}")
    pal = find_palette(files, a.colors, 9, 3e-5)
    b = boosts(pal, {x.split("=")[0]: float(x.split("=")[1]) for x in a.boost})
    kw = dict(outline=None) if a.no_outline else {}
    info = sheet([clean(pixelate(Image.open(f), pal, a.cells, b, **kw)) for f in files], a.out + ".png")
    info["fps"] = a.fps
    Path(a.out + ".json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info), f"palette={len(pal)}")
