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
- **`--boost HEX=1.4`**, with a hex from your own `material()` calls, gives a small but important colour more votes, such as a badge or hair clip.
- **Painted textures** from generated models have hundreds of near-identical colours. Use `--colors 18 --merge 24` so
  shading does not turn into noise, `--cells 160` if the outfit is busy, and `scale_head(1.3)` or so in `build`.
- Expect a few stray pixels, since the source is 3D. For a hero character, clean key frames by hand.

## Directions
`--directions 4` or `8` renders every action from each side and adds the direction to the file name: `walk_e` heads right on
screen, `walk_s` comes toward the viewer, `walk_n` walks away, `walk_w` heads left. With 8, `se` is toward the viewer and right. Use `--elevation 25` to `40` for a top-down game. From high up, hair and hats
hide the face, so check the `s` view first. A good start is `--directions 4 --elevation 25 --scale 1.45 --cells 160`. A side-scroller needs only `e`; mirror it in the engine.

## Importing into a game
- Texture filter: **Point** in Unity, **Nearest** in Godot. Compression off.
- Scale by whole numbers (2x, 3x, 4x).
- Take the frame size, columns, frame count, fps and loop flag from `*_sprites.json`.
- In Godot: AnimatedSprite2D, new SpriteFrames, one animation per sheet, "Add frames from sprite sheet" with `columns` and
  `rows`, then set the fps and loop from the JSON. Skip the empty cells after the last frame.
- Move the sprite `pixels_per_second` (walk and run) times your display scale, so the feet do not skate.
- Put the pivot at the feet, so actions of different heights line up.
