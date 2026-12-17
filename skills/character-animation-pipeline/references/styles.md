# Render styles

## Toon
Materials are pure emission, so the rendered colour is exactly the hex code and lighting never changes it.
`material(color, shade, rim)` adds one hard shadow band and an edge tone. Use the edge tone on large areas of one
colour, so an arm crossing the chest stays visible. 12 fps looks more hand-drawn than 24.

Colours of real drawings are rarely pure. Sample them from the reference rather than picking by eye.

## Pixel
`pixelate.py` renders large, then lets the pixels in each cell vote. That keeps hard edges and exact colours, where
ordinary resizing would invent blurry in-between ones. The palette is shared by all frames, so colours do not flicker.

- **Size**: 128 px cells suit a figure of about 100 px with a readable face. At 64 px, drop the mouth and
  enlarge the head more.
- **Faces** use a separate, bolder set (`faces.py --pixel`). Anything thinner than one final pixel disappears in
  some frames and flickers.
- **Thin stripes and small emblems** break up. Use two wide stripes instead of four narrow ones.
- **`--boost HEX=1.4`** gives a small but important colour more votes, such as a badge or hair clip.
- Expect a few stray pixels, since the source is 3D. For a hero character, clean key frames by hand.

## Importing into a game
- Texture filter: **Point** in Unity, **Nearest** in Godot. Compression off.
- Scale by whole numbers (2x, 3x, 4x).
- Take the frame size, columns, frame count, fps and loop flag from `*_sprites.json`.
- Put the pivot at the feet, so actions of different heights line up.
