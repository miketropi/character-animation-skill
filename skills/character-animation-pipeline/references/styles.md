# Render styles

## Toon
Materials are pure emission, so the rendered colour is exactly the hex code and lighting never changes it.
`material(color, shade, rim)` adds one hard shadow band and an edge tone. Use the edge tone on large areas of one
colour, so an arm crossing the chest stays visible. 12 fps looks more hand-drawn than 24.

Colours of real drawings are rarely pure. Sample them from the reference rather than picking by eye.

## Pixel
`pixelate.py` renders large, then lets the pixels in each cell vote. That keeps hard edges and exact colours, where
ordinary resizing would invent blurry in-between ones. The palette is shared by all frames, so colours do not flicker.

- **Size** is the height of the standing character in art pixels: `--tall 160` by default. The frame is cut to each
  action, so no resolution is lost on empty space. Detail costs pixels, so choose by what must be readable:

  | `--tall` | What survives | Use |
  |---|---|---|
  | 224 | prints, buttons, laces, fingers | hero character, dialogue, trailer |
  | 160 | iris, glasses, mouth shapes, folds | default |
  | 96-112 | eyes, mouth, main colours | many characters on screen |
  | 64 | pose and silhouette; drop the mouth, enlarge the head more | tiny tiles |

- **A game that demands square frames** gets `--frame 128`. All actions then share that frame and the character is drawn as large
  as the widest pose allows, so leave a wide or high action (jump, big wave) out of the run if it makes the others small.
  Say how many of the 128 pixels the character really has; `render.py` prints it.
- **Palette**: up to 56 colours by default, shared by all sheets of the run. Go down to 16-24 only for a deliberately retro look,
  because on a painted model that flattens folds, blush and prints. Single specks from the texture are removed.
- **Faces** use a separate, bolder set (`faces.py --pixel`). Anything thinner than one final pixel disappears in
  some frames and flickers.
- **Thin stripes and small emblems** break up. Use two wide stripes instead of four narrow ones.
- **`--boost HEX=1.4`**, with a hex from your own `material()` calls, gives a small but important colour more votes, such as a badge or hair clip.
- **Painted textures** from generated models have hundreds of near-identical colours. If the shading still looks noisy, raise `--merge`
  to 14, then 18; `--tall 224` helps a busy outfit more than any palette setting. `scale_head(1.3)` or so in `build` keeps the face readable.
- Expect a few stray pixels, since the source is 3D. For a hero character, clean key frames by hand.

## 3D
`--style 3d` renders the model's own textures with a key light, a soft fill and shadows, at 12 fps with a transparent background. The light stays on the
viewer's side for every direction. Drawn faces from `load_face_decals` are lit too and still change expression; a model without
them keeps its one painted face, so `surprised` and `angry` look like `idle`. `--size 960` gives larger frames. It is much slower than toon (Blender's path
tracer: about 3 seconds a frame at 640 px on two cores), so settle the poses in toon first. Films (`talk.py`) have toon and pixel only.

## Frames of toon and 3D
Standard frames are `--size` (640) square. An action that needs more room, such as a jump, gets a larger frame while the character keeps its size, so the
others do not shrink. Place every sprite by its `pivot` and scale all by the same factor.

## Directions
`--directions 4` or `8` renders every action from each side and adds the direction to the file name: `walk_e` heads right on
screen, `walk_s` comes toward the viewer, `walk_n` walks away, `walk_w` heads left. With 8, `se` is toward the viewer and right. Use `--elevation 25` to `40` for a top-down game. From high up, hair and hats
hide the face, so check the `s` view first. A good start is `--directions 4 --elevation 25`. A side-scroller needs only `e`; mirror it in the engine.

## For a web page or app
- `--webp` adds a transparent animated WebP per action, ready for an `<img>`. MP4 has no transparency; use it for social media only.
- For actions that react to a click, use the PNG sheet with CSS `steps()` or a canvas, with the numbers from the JSON.
- Good defaults: toon, shown at 160 to 240 px, so the 640 px frames stay sharp on any screen. Frames can differ in size, so set one scale factor, not one height.

## Importing into a game
- Texture filter: **Point** in Unity, **Nearest** in Godot. Compression off.
- Scale by whole numbers (2x, 3x, 4x).
- Take the frame size, columns, frame count, fps and loop flag from `*_sprites.json`. Rendering one action again updates only its entry.
- In Godot: AnimatedSprite2D, new SpriteFrames, one animation per sheet, "Add frames from sprite sheet" with `columns` and
  `rows`, then set the fps and loop from the JSON. Skip the empty cells after the last frame.
- Move the sprite `pixels_per_second` (walk and run) times your display scale, so the feet do not skate.
- Frames of different actions have different sizes. Put the sprite's origin at `pivot` from the JSON (x, y from the top left
  corner, the point between the feet) and every action stands on the same spot.
