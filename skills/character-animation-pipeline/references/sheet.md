# The character sheet

Everything later is checked against the sheet: the model against its views, the drawn faces against its expressions, the actions
against its poses. A character built without one drifts: the back is invented and the angry face belongs to someone else. Make it
first, get it approved, then spend credits.

## What it holds

| Page | Contents | Feeds |
|---|---|---|
| **Turnaround** | front, left, back, right, plus a 3/4 view; A-pose, arms clear of the body, hands open and out of pockets, whole feet, no props, plain light background, same scale and ground line in every view | `tripo_multiview_to_model` (front, left, back, right; the 3/4 is for judging) |
| **Expressions** | head and shoulders, straight from the front, the same size and framing in every cell, one expression per cell (see below) | `face.json` settings for `facekit.py draw`, or pictures for `facekit.py adopt`; the bar for `render.py --face` |
| **Poses** | 4 to 8 full-body poses that show how the character carries itself: standing, walking, sitting, their signature gesture | actions, `MOVES`, `ACTIONS` in the character file |
| **Moods and states** | the same character tired, excited, shy, proud, hurt ... as a face plus a pose | `MOODS` in the character file |

Only the turnaround is paid for in model credits; the other pages are pictures.

## The expression page
This page decides most of how alive the character feels, so give it the most care.

- **Cells.** At least: `idle` (the resting face, the one seen most), `happy`, `laugh`, `sad`, `angry`, `surprised`, `pout`, `curious`, `blink`.
  Add what the personality needs: a smug one gets `skeptical`, a clown gets `wink`. The face kit draws all of these, plus `oof`, `curious_up`
  and `eyeroll`; any other face needs your own SVG or a painted picture brought in with `adopt`.
- **Same framing in every cell**: straight from the front, eyes at the same height, same zoom. Then a cell can be laid beside the
  model's close-up and compared line for line.
- **Only the face changes**: eye shape and colour, lashes, hair framing and face width stay; only lids, brows, mouth and cheeks move.
- **Each one readable from the eyes alone.** Cover the mouth: happy and laugh have closed, upturned eyes; sad has the inner ends of
  the brows lifted and the gaze down; angry has the brows pulled down to the nose and the lids narrowed; surprised has whites all round.
  If two cells look alike with the mouth covered, they will look alike on the model at sprite size.
- **The resting face**: an eye colour with catch lights and a soft, slightly warm mouth. A blank stare here makes the whole character feel empty.

Save each cell as its own picture, `sheet/expressions/idle.png`, `happy.png` ..., cut from the page at the same size.

## How to make it
The image tool makes better pages one at a time than one huge sheet. Keep a fixed description of the character (hair, colours,
every garment, proportions in heads, eye colour) and paste it into every prompt, so the pages match. A prompt for a page:

> Character sheet page, [turnaround | expression sheet | pose sheet] of [the fixed description]. [The cells, in order.]
> Same character in every cell, same proportions and colours, flat even light, plain off-white background, no text inside the
> drawing, cells evenly spaced on a grid.

For the expression page add: "head and shoulders, straight front view, identical framing and size in every cell, only the facial
expression changes". From the user's own art, edit that art into each page instead of generating from words, so the design stays theirs.
Labels go outside the drawing or not at all: a word painted next to a view ends up in the model's texture.

## Checks before showing it (gate 1)
- Every view is the same person: hair length and parting, every garment, shoe colour, no invented strap, pocket or scarf
- Left and right are not swapped between views: a parting, a bag strap or a badge stays on its side
- The expression page passes the list above, mouth-covered test included
- Poses keep proportions; hands readable; nothing cut by the cell border

The user approves the sheet before anything is paid for. Changing it later means a new model and new faces.

## Writing it down
Describe the sheet in `sheet/sheet.json`. Pack checks the finished character against it:

```json
{"name": "Mai",
 "views": {"front": "front.png", "left": "left.png", "back": "back.png", "right": "right.png", "three_quarter": "three_quarter.png"},
 "expressions": {"idle": "expressions/idle.png", "happy": "expressions/happy.png", "laugh": "expressions/laugh.png",
                 "sad": "expressions/sad.png", "angry": "expressions/angry.png", "surprised": "expressions/surprised.png"},
 "poses": ["idle", "walk", "sit_loop", "wave"],
 "moods": {"sleepy": {"action": "idle", "face": "blink"}, "proud": {"action": "idle", "face": "happy"}}}
```
The names are the ones the scripts use.

## From sheet to pack
1. Turnaround: cut one picture per view and build the model (`references/tripo.md`, step 3)
2. Expressions, in this order:
   - set what the whole face shares from the `idle` cell: `iris` (eye colour), `rest`, `blush`, `brow_width`, `lashes`, `style`
   - `python scripts/render.py --character my_character.py --out close --face --compare sheet/expressions` puts every close-up beside its
     cell. Go through them with the mouth-covered test; fix what reads differently by moving points in `face.json`
   - an expression the kit draws too differently from the sheet (a special smile, manga tears): draw it yourself over `work/plate.png`, or
     paint it from the close-up with an image model and bring it in with `facekit.py adopt` (`references/tripo.md`, step 4)
   - a model with its own face shape keys skips the drawing: tune `SHAPE_FACES` until the close-ups match (`references/shape_keys.md`)
   - set `IDLE_FACE` if the character rests on another face, and `MOODS` for the mood page
3. `python scripts/pack.py my_character.py --sheet sheet/sheet.json --out pack` lists anything the sheet has and the character lacks,
   writes `pack/pack.json`, and `pack/preview.png` with each expression under its sheet cell, then every mood. Fix until nothing is missing.
   From then on, renders, films and later scenes take expressions and moods by name from the pack.
