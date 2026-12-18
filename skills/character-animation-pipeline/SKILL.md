---
name: character-animation-pipeline
description: Turn a character idea or reference picture into an animated character, using a 3D rig rendered as flat 2D cartoon, pixel art or a lit 3D look. Covers the character sheet (turnaround, expressions, poses, moods), an AI 3D model and rig (Tripo via MCP), drawn faces matched to the sheet or the model's own ARKit and VRM face shape keys, hand-made actions such as idle, surprised, angry or sitting, swappable outfits and hairstyles, sprite sheets and preview videos, and talking characters with lip sync, facial acting, gestures and camera shots for news reports, interviews and explainers. Use this whenever the user wants to rig, animate, pose, pixelate, dress up or make sprites of a character, asks for a chibi, mascot or game character with several states, wants 3D turned into a 2D look, wants a character to speak or present, or has a GLB that "shows nothing", even if they never mention Blender or Tripo.
license: MIT, except the Star Girl character (see NOTICE.md)
compatibility: Designed for Claude models (tested with Claude Opus 5.5). REQUIRES Python 3.13 or 3.11 exactly, the Tripo MCP server with a plan that can export models, Blender as a Python module (bpy), ffmpeg and Node.js 18+. Anything with speech also REQUIRES the ElevenLabs MCP server and the voice-performance skill. Checked by scripts/doctor.py before any work starts.
metadata:
  version: "1.9.0"
---

# Character animation pipeline

Pose a 3D character, but let people see a 2D drawing. The 3D rig gives free camera angles and reusable motion; flat colours
and a drawn face give the 2D look. Changing the style or the action then means re-rendering, not redrawing.

**Quality comes first, and quality comes from the right tools.** A model from Tripo, a rig, drawn faces and real recorded voices
are what make the result worth showing. The same request done without them gives something the user will throw away, and that
costs them more than waiting a few minutes to connect a tool. So the first step is always to check, and to stop if
something is missing.

## Getting the scripts

This skill's scripts, references and examples live in https://github.com/miketropi/character-animation-skill under
`skills/character-animation-pipeline`. If `scripts/` is not next to this file, clone that repository into a new empty folder
and use `skills/character-animation-pipeline` there as the skill's folder. Paths below are relative to that folder.

## Step 0. Preflight, before anything else

Do this before planning, drawing or writing any code.

```bash
python scripts/doctor.py                  # characters, sprites, animation without speech
python scripts/doctor.py --talk --lang vi # anything with speech; give the language
```

| Needed | For | Check |
|---|---|---|
| **Tripo MCP**, on a plan that can export | the 3D model and its rig | its tools are in this session, such as `tripo_multiview_to_model` and `tripo_export_model`. Search deferred tools too |
| **Python 3.13 or 3.11** (no other version has Blender), **Blender** (`bpy`), ffmpeg, Node.js | posing, rendering, opening Tripo's files | `doctor.py` |
| **A front picture of the character** | the model is only as good as this picture | the user's own, or an image-generation tool in this session |
| **ElevenLabs MCP** and the `voice-performance` skill | every job with speech | its tools are in this session, such as `creative_generate_speech` |

`doctor.py` checks the computer and Claude Code's list of servers. It cannot see connectors that come from the app or a plugin, so for
the MCP rows your own tool list decides. Whether the Tripo plan can export cannot be looked up: ask, unless an earlier export worked.

**If anything in the table is missing, stop.** Send one message and wait for the answer:
- what is missing and what it is for, in a few words each
- the exact command or click for each, from `doctor.py` or `references/setup.md`
- that Tripo and ElevenLabs spend the user's own credits

Fix what you can without the user, such as `pip install` inside a virtual environment. Do not sign in, buy or upgrade for them.

Do not begin "in the meantime", and do not swap in something weaker: no hand-built model instead of Tripo, no system or
open-source voice instead of ElevenLabs, no silent or beeping placeholder, no reference drawn from basic shapes. These look
like progress and produce the bad result this step exists to prevent. Nobody there to answer? Leave the message and end there.

**The one exception** is the user choosing the hand-built route after hearing what it is: a simple, rounded, flat mascot made from
balls and tubes, with no cost and changeable clothes, but far less detail. It must be their choice, in
their words, for this job. You may name it as an alternative, with that description, but recommend connecting Tripo. "Just do it" or "make it quick" is not that choice. Then read `references/building.md`.

## Workflow

Stop at each **gate**. Judge the picture against the list in `references/quality.md`, fix what fails, look again, and only then show
it to the user. Show your own best version, not the first one. A wrong proportion costs one still to fix at gate 2 and a
full re-render of every action at gate 4. If nobody can answer at a gate, keep the picture to show later and go on.

### 1. Brief
Collect the reference or idea, the personality and how the character carries itself (feminine, masculine or neutral moves), the list of actions, the target (game, web, video) and the look (toon, pixel, or 3d: the model's own textures with real light).
Ask for what is missing in one message. The target decides the output: a game gets sprite sheets (pixel or toon; ask whether the engine needs a fixed frame size), a web page or app
gets `--webp` with transparency, a video gets the film route. If the reference shows
someone else's character, say once that they need the artist's permission to publish or sell it, then carry on.

Say what will be bought (picture, views, model, rig, export, voices) and get a yes before spending. A simple brief does not shorten the
route: a simple character still needs a good model and a drawn face.

### 2. Character sheet (gate 1)
**Always make the sheet before building anything**, even for a simple character, and read `references/sheet.md` for it. The sheet has a
turnaround (front, left, back, right, 3/4; A-pose, arms clear of the body, hands out of pockets, whole feet, no props), the expressions,
the poses, and the moods and states. From the user's art, edit that art into each page; from an idea,
generate it. Write `sheet/sheet.json`. The user approves the sheet before any credit is spent, because the model and the faces
are made from it. A sheet the user brings is checked against the same list and completed, not redrawn.

### 3. Model, rig and face (gate 2)
**A model that already has face shape keys** (VRM, Ready Player Me, Avaturn, Character Creator, or ARKit keys from an add-on) needs no drawn
face: its keys show every expression by themselves. Read `references/shape_keys.md` and tune it with `SHAPE_FACES` against the sheet.

Read `references/tripo.md` and follow it: the turnaround views, model, rig, export, `prepare_glb.mjs`, `example_imported.py`, then the drawn face
with `facekit.py` matched to the sheet's expressions, the repaired prints, and any bag or prop the brief needs. Do not skip the face. A generated
face is a blurry texture that cannot move, and the drawn one is most of what makes the result look like a cartoon.

```bash
python scripts/render.py --character my_character.py --out out --actions idle --still 0 --compare front.png
python scripts/render.py --character my_character.py --out out --face --compare sheet/expressions   # each face beside its sheet cell
```
Full-body frames show body language; at that size eyes and mouth are a few pixels. Judge expressions in the close-ups, and the idle face above all,
since it is on screen most of the time. Faces painted by an image model go through `facekit.py adopt`, never straight into `load_face_decals`
(`references/tripo.md`, step 4).

Then pack it: `python scripts/pack.py my_character.py --sheet sheet/sheet.json --out pack` must report nothing missing. Everything after this,
sprites, films, later scenes, takes expressions and moods from the pack by name instead of making them again.

### 4. Contact sheet (gate 3)
```bash
python scripts/render.py --character my_character.py --out out
python scripts/render.py --character my_character.py --out out --actions wave,jump --sheet     # only these
python scripts/render.py --character my_character.py --out out --actions wave --still 20       # one frame, full size
```
Look at `contact_sheet.png` yourself before the user does. It has two rows per action, the normal view and a side view.

### 5. Animation (gate 4)
Ready-made actions live in `scripts/actions.py`: `idle`, `wave`, `walk`, `run`, `jump`, `surprised`, `angry`, `curious`,
`skeptical`, `wink`, `sit_down`, `sit_loop`. `walk` and `run` loop on the spot, so the game moves the sprite. Pick or invent actions that suit the personality in the brief, not only generic ones.
`MOVES = "feminine"` or `"masculine"` in the character file carries all of them
differently. For a new one, and for choosing the moves, read `references/animation.md`. Put your own in a dict called `ACTIONS` in
the character file. Show the contact sheet or a rough video for timing first, then
render the final frames.

### 6. Export
```bash
python scripts/render.py --character my_character.py --out out --actions idle,angry --style toon
python scripts/render.py --character my_character.py --out out --actions idle,angry --style pixel
python scripts/render.py --character my_character.py --out out --actions walk,run --directions 8 --elevation 30
python scripts/render.py --character my_character.py --out out --wardrobe
```
With a C compiler on the machine, flat characters are drawn directly, at about ten frames a second. Without one,
Blender's Cycles does it and takes several times longer (`CHARKIT_RENDER=cycles` forces this). Each run writes a transparent sprite sheet and an MP4 per action, a JSON file with the frame layout, and
`character.blend`, where every wardrobe item is its own collection. Read `references/styles.md` for pixel size,
palette and game-engine import settings, and `references/wardrobe.md` before adding clothes or hair.

### Talking characters
For anything with speech (a report, an interview, an explainer, a dialogue), the order is: preflight with `--talk`, script,
voices with the `voice-performance` skill, characters through steps 2 to 4, then the film. Read `references/talking.md`. `scripts/talk.py`
turns recorded lines and a scene file into a film with lip sync, facial acting, gestures, shots, name straps and subtitles,
in the toon or the pixel style. Watch the draft against the film list in
`references/quality.md` before the final render.

## Things that go wrong

- **"The GLB opens but shows nothing."** It holds only a skeleton and motion. Confirm with
  `python scripts/glb_tool.py inspect file.glb`: `meshes=0` means there is no character in it.
- **Expressions look muddy on a 3D face.** Keep the face a 2D texture and swap the image per frame. Generated
  models in particular tend to smear the whites of the eyes.
- **Expressions vanish in pixel art.** The face is too small. Enlarge the head (`scale_head` on a generated model) and
  draw bolder faces for the pixel version.
- **Blender says a required extension is missing** when opening a downloaded GLB. Run `scripts/prepare_glb.mjs` on it.
- **Trousers look like a skirt** in flat or tiny renders. Make the far leg a tone darker.
- **Colours differ between sheets in pixel art.** A later run in the same `--out` folder keeps the colours of the earlier one as
  long as the outfit and the colour settings are the same. Otherwise render all actions in one run.
- **An arm is hidden.** The default camera shows the character's right side, and `wave` and `wink` use the left hand.
  `--azimuth 20` shows the other side.
- **The character is cut off mid-jump.** It should not happen: every action gets a frame large enough for all its poses, at one
  size of character. `--scale` only sets the standard frame. Line the sprites up by `pivot`, not by the frame's centre.
- **Pixel art lost its detail.** The character has too few pixels or colours. Raise `--tall` (224), then `--colors`, and avoid
  `--frame` unless the game needs it.
- **Loops jump.** The first and last key must be the same pose, and any sine in the layer must complete whole cycles.

## Reporting back

Say which parts were made here and which came from a service (model, skeleton, motion clips), because the
licences differ. Report flaws you can see in the render instead of waiting for the user to find them.
