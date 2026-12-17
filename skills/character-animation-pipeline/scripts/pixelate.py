"""Turn rendered RGBA frames into pixel-art sprites: majority vote per cell, fixed palette, 1 px outline.

python pixelate.py FRAMES_DIR OUT_PREFIX [--cells 128] [--colors 24] [--boost e3a83b=1.4]

Majority voting keeps hard edges and exact colours; ordinary resizing would blur them into new colours.
The palette is taken from all frames together, so colours do not shift during the animation.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

LUMA = np.sqrt([.3, .59, .11])


def find_palette(paths, limit=24, min_distance=14):
    """Most common colours over the frames, skipping near-duplicates made by antialiasing."""
    count = {}
    for p in paths:
        a = np.asarray(Image.open(p).convert("RGBA"))
        px = a[a[..., 3] == 255][:, :3].astype(np.int64)
        key, n = np.unique(px @ [65536, 256, 1], return_counts=True)
        for k, c in zip(key.tolist(), n.tolist()):
            count[k] = count.get(k, 0) + c
    total, out = sum(count.values()), []
    for k, n in sorted(count.items(), key=lambda x: -x[1]):
        c = np.array([k >> 16, k >> 8 & 255, k & 255], float)
        if n < total * 2e-4 or len(out) >= limit:
            break
        if all(np.linalg.norm((c - o) * LUMA) * 1.7 > min_distance for o in out):
            out.append(c)
    return np.array(out)


def pixelate(image, palette, cells=128, boost=None, outline=(36, 28, 44)):
    a = np.asarray(image.convert("RGBA")).astype(float)
    k = a.shape[0] // cells
    if k < 3 or a.shape[0] != a.shape[1]:
        raise ValueError(f"need square frames at least 3x larger than {cells} cells, got {a.shape[:2]}")
    a = a[:k * cells, :k * cells]
    idx = (((a[..., None, :3] - palette) * LUMA) ** 2).sum(-1).argmin(-1)
    solid = a[..., 3] > 127

    def vote(mask):
        return mask.reshape(cells, k, cells, k).sum((1, 3))

    votes = np.stack([vote((idx == i) & solid) for i in range(len(palette))], -1)
    cover = vote(solid) >= k * k / 2
    out = np.zeros((cells, cells, 4), np.uint8)
    win = (votes * (np.ones(len(palette)) if boost is None else boost)).argmax(-1)
    out[cover] = np.c_[palette[win[cover]], np.full(cover.sum(), 255)]
    if outline:
        n = np.zeros_like(cover)
        n[1:] |= cover[:-1]
        n[:-1] |= cover[1:]
        n[:, 1:] |= cover[:, :-1]
        n[:, :-1] |= cover[:, 1:]
        out[n & ~cover] = (*outline, 255)
    return Image.fromarray(out)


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
    ap.add_argument("--colors", type=int, default=24)
    ap.add_argument("--fps", type=int, default=8)
    ap.add_argument("--no-outline", action="store_true")
    ap.add_argument("--boost", action="append", default=[], metavar="HEX=FACTOR")
    a = ap.parse_args()
    files = sorted(Path(a.frames).glob("*.png"))
    if not files:
        raise SystemExit(f"no PNG frames in {a.frames}")
    pal = find_palette(files, a.colors)
    b = boosts(pal, {x.split("=")[0]: float(x.split("=")[1]) for x in a.boost})
    kw = dict(outline=None) if a.no_outline else {}
    info = sheet([pixelate(Image.open(f), pal, a.cells, b, **kw) for f in files], a.out + ".png")
    info["fps"] = a.fps
    Path(a.out + ".json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info), f"palette={len(pal)}")
