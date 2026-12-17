---
name: character-animation-pipeline
description: Turn a character idea or reference picture into an animated character, using a 3D rig rendered as flat 2D cartoon or pixel art. Covers the character sheet, choosing between an AI 3D model (Tripo via MCP) and a model built in Blender with Python, rigging, hand-made actions such as idle, surprised, angry or sitting, swappable outfits and hairstyles, sprite sheets and preview videos. Use this whenever the user wants to rig, animate, pose, pixelate, dress up or make sprites of a character, asks for a chibi, mascot or game character with several states, wants 3D turned into a 2D look, or has a GLB that "shows nothing", even if they never mention Blender or Tripo.
license: MIT, except the Star Girl character (see NOTICE.md)
compatibility: Designed for Claude models (tested with Claude Opus 5.5). Needs Python with bpy (headless Blender), numpy, pillow and cairosvg. ffmpeg for MP4 previews. Tripo MCP and Node.js are optional and only used for generated models.
metadata:
  version: "1.2.0"
---

# Character animation pipeline

Pose a simple 3D character, but let people see a 2D drawing. The 3D rig gives free camera angles and
reusable motion; flat colours and a drawn face give the 2D look. Changing the style, the outfit or the
action then means re-rendering, not redrawing.

Paths below are relative to this skill's folder.

## Setup

```bash
pip install -r scripts/requirements.txt     # bpy must match the Python version, see its PyPI page
python scripts/render.py --out out          # sample character, contact sheet of every action
python tests/test_pipeline.py               # optional, about a minute; rerun it after changing scripts or actions
```

If `bpy` has no wheel for the Python at hand, run the same scripts with Blender's own Python.

## Workflow

Stop at each **gate** and show the user a picture. If nobody can answer, review the picture yourself against the list at
that gate, keep it to show later, and go on. A wrong proportion costs one still to fix at gate 1 and
a full re-render of every action at gate 3.

### 1. Brief
Collect the reference or idea, the list of actions, the target (game, web, video) and whether outfits must
change. The target decides the frame size, frame rate and file type. If the reference shows someone else's
character, say once that they need the artist's permission to publish or sell it, then carry on.

### 2. Character sheet (gate 1)
For a simple original design described in words, gate 2 can stand in for the sheet. Otherwise make one sheet with front, side and back views in an A-pose, the expressions, the palette as hex codes, and each
wardrobe item. Arms must be clear of the body and hands out of pockets: an arm fused to the torso cannot be
rigged. Draw simple flat designs as SVG. Use an image-generation tool for painterly ones, after telling the
user it costs credits.

### 3. Choose how to get the model

| Design | Route |
|---|---|
| Round shapes, flat colours, dot or cartoon eyes, outfits that change | **Build it** with `scripts/charkit.py`. No cost, clean parts, easy to dress |
| Realistic or intricate: folds, armour, creatures | **Generate it** with Tripo. Read `references/tripo.md` first |

Both routes use the same actions, styles and wardrobe slots. A generated model comes back as one fused mesh, so the
clothes it was made with cannot be taken off, but bags, hats and other extras can be added as slots. If whole outfits
must change, prefer building. Leave bags and props out of the picture you send, and add them afterwards.

To use a generated model: `node scripts/prepare_glb.mjs`, then copy `scripts/example_imported.py` and set its paths.
Its painted face cannot move. Measure the eyes, brows and mouth once and `scripts/facekit.py` erases them and draws 11
expressions in their place; `references/tripo.md` has the steps.

To build: copy `scripts/example_character.py`, then change shapes, colours and slots. `scripts/example_star_girl.py` is a
richer example to read for technique: her own drawn faces, a masked hairline, shirt prints, a ponytail. `scripts/example_baker.py` shows a stout body, glasses, a
held prop and an action of his own. Star Girl's design belongs
to its artist (see `NOTICE.md`), so learn from the code but do not reuse the character. Measure proportions from
the sheet (head height, shoulder width, hem height, as fractions of total height) instead of guessing.

### 4. Still frame (gate 2)
```bash
python scripts/render.py --character my_character.py --out out
python scripts/render.py --character my_character.py --out out --actions wave,jump --sheet     # only these
python scripts/render.py --character my_character.py --out out --actions wave --still 20       # one frame, full size
```
Look at `contact_sheet.png` yourself before the user does. It has two rows per action, the normal view and a
side view. Check that:
- feet sit on the ground and knees bend forward
- hands are not inside the thighs, hair or torso
- the face is not covered by hair, the neck or an arm
- the emblem on the chest is not buried in the shirt

### 5. Animation (gate 3)
Ready-made actions live in `scripts/actions.py`: `idle`, `wave`, `walk`, `run`, `jump`, `surprised`, `angry`, `curious`,
`skeptical`, `wink`, `sit_down`, `sit_loop`. `walk` and `run` loop on the spot, so the game moves the sprite. Pick or invent actions that suit the personality in the brief, not only generic ones.
For a new one, read `references/animation.md`. Put your own in a dict called `ACTIONS` in
the character file. Show the contact sheet or a rough video for timing first, then
render the final frames.

### 6. Export
```bash
python scripts/render.py --character my_character.py --out out --actions idle,angry --style toon
python scripts/render.py --character my_character.py --out out --actions idle,angry --style pixel
python scripts/render.py --character my_character.py --out out --actions walk,run --directions 8 --elevation 30
python scripts/render.py --character my_character.py --out out --wardrobe
```
On two CPU cores, expect about 0.5 s per toon frame of a simple character and 1 s for a generated one, times the number
of directions. Each run writes a transparent sprite sheet and an MP4 per action, a JSON file with the frame layout, and
`character.blend`, where every wardrobe item is its own collection. Read `references/styles.md` for pixel size,
palette and game-engine import settings, and `references/wardrobe.md` before adding clothes or hair.

## Things that go wrong

- **"The GLB opens but shows nothing."** It holds only a skeleton and motion. Confirm with
  `python scripts/glb_tool.py inspect file.glb`: `meshes=0` means there is no character in it.
- **Expressions look muddy on a 3D face.** Keep the face a 2D texture and swap the image per frame. Generated
  models in particular tend to smear the whites of the eyes.
- **Expressions vanish in pixel art.** The face is too small. Enlarge the head (`scale_head` on a generated model) and
  draw bolder faces for the pixel version.
- **Blender says a required extension is missing** when opening a downloaded GLB. Run `scripts/prepare_glb.mjs` on it.
- **Trousers look like a skirt** in flat or tiny renders. Make the far leg a tone darker.
- **Colours differ between sheets in pixel art.** Each run picks its own palette. Render all actions in one run.
- **An arm is hidden.** The default camera shows the character's right side, and `wave` and `wink` use the left hand.
  `--azimuth 20` shows the other side.
- **The character is cut off mid-jump.** `render.py` warns when a frame touches the border. Raise `--scale`;
  `jump` and tall hats need about 1.5.
- **Loops jump.** The first and last key must be the same pose, and any sine in the layer must complete whole cycles.

## Reporting back

Say which parts were made here and which came from a service (model, skeleton, motion clips), because the
licences differ. Report flaws you can see in the render instead of waiting for the user to find them.
