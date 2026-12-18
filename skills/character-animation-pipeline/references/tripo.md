# Generating and rigging with Tripo (MCP)

This is the standard route. Tool names are those of the Tripo Studio MCP server; check what the
session offers, because names, plans and prices change.

## Before spending credits
- **Ask before each spend that depends on a picture**: the user approves the reference and the four views before the model is made from
  them. Prices are not always reported by the tools; say so rather than guess a number.
- **What a character costs**: one multiview model task, one rig task and one export task. Add one image task if the views must be generated, and
  one per retargeted motion. The hand-made actions here cost nothing.
- Check that the plan allows **model export** through MCP. In our tests a Free account could generate and rig but not
  export, so the credits were spent and the mesh stayed out of reach. A Pro account exported a rigged GLB.
- Model files, previews and uploads can sit on different hosts. If the workspace blocks outbound traffic, find out
  which host failed and ask the user to allow that one. Do not route around the block.
- Models made through MCP may not be listed in the web library. Ask the server for its own list of assets.

## Steps
1. **Prepare one image per view.** One character, plain white background, A-pose, whole feet visible with a margin.
   Never upload the full character sheet: several figures in one image can be built as one fused object.
   Remove bags and props, and erase every trace of them. A leftover bit of strap came back as a scarf.
2. **Upload**: `tripo_create_image_upload_grant` with the exact byte size, then HTTP PUT the file with the returned
   headers. Use the `object_key`, never the URL.
3. **Views and model**. *The sheet already shows the character from the front, side and back?* Then skip the view generation: cut out one picture per
   view (same height, plain background, no labels) and send them straight to `tripo_multiview_to_model`. The artist's own views beat guessed
   ones. This worked for a flat-colour anime sheet: hair, bow, glasses, tie and shoes survived, with arms and legs separate. Leave a 3/4 view out: the
   tool takes front plus at least one of left, back and right. It does not say whose left is meant, so check one-sided details (a bag, a
   parting) in the preview, and say so to the user if they came out mirrored.
   *Only one good front picture?* Then `tripo_generate_multiview_images` draws the other sides. Look at
   all four, paint out mistakes, then call `tripo_multiview_to_model`. The sides are a guess, so show them to the user.
   Start with the plain texture settings. One run with detailed texture, delight and a face limit failed without a
   reason, and the same views worked with plain settings.
4. **Poll** `tripo_get_model_task` until it ends, then look at the preview from `tripo_get_model_asset`. Check that
   arms and legs are separate. Do not rig a model whose arms are fused to the body. Do not worry about the eyes or
   small lettering, which are often garbled; both get redrawn below. If a task stays in `submit` for over ten minutes,
   tell the user before cancelling, since a refund is not certain.
5. **Rig**: `tripo_rig_model`, topology `biped`, and **leave `spec` out**: the default Tripo skeleton is the one `imported.py` was made for. A `mixamo`,
   `unity` or `unreal` skeleton is only for a user who will animate in that engine instead.
6. **Motion (optional)**: `tripo_list_motion_presets`, then `tripo_retarget_model`, one at a time. These move bones
   only. There is no facial expression in them, and preset names describe the mood loosely, so watch each clip.
   **Animals on two legs** (a fox, a cat reporter) work when they stand like a person. Take the **tail** out of the picture, since it fuses
   to the legs, and add it afterwards with bones of its own (below). Keep big ears short of the shoulders. Ask for a flat, front-facing
   face with a small muzzle: the drawn face is projected from the front, so a long snout distorts it. This has not been tested as widely as
   human faces, so look twice at gate 2. Four-legged animals are outside this skill.
7. **Export**: `tripo_export_model` (glb), then `tripo_get_model_export`. Run `scripts/glb_tool.py inspect` on the
   file and confirm `meshes` is above 0 before promising anything.

Use one stable `idempotency_key` per intent. After an unclear failure, look the task up by its key. Resubmitting
under a new key can charge twice.

## Using the result here
Retargeted clips are skeleton-only files. `scripts/glb_tool.py merge` puts clips with the same skeleton in one GLB.

To use the hand-made actions instead, load the rigged model with `ImportedCharacter` in `scripts/imported.py`. It maps
the Tripo bone names, bakes the transforms, scales to height 1 and stretches the poses to the model's own limbs.
(A Mixamo name table is included but has not been tested.)

1. **Prepare the file.** Exports are compressed in a way Blender's Python build cannot read, and can hold a million
   triangles:
   ```bash
   npm install --no-save @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer
   node scripts/prepare_glb.mjs downloaded.glb model.glb 60000
   ```
2. **Copy `scripts/example_imported.py`** next to the model as `my_character.py` and set `MODEL`. Then
   `python scripts/render.py --character my_character.py --snapshot face.png` writes a flat picture of the face and
   `face_grid.png`, the same picture with coordinates. `FACE_CENTER` is (left-right, height) and `FACE_WIDTH` the size of
   the picture, in character heights. If the face is too high in the picture, raise the height; if the chin or brows are
   cut off, raise the width. Settle this first, since changing it later means measuring again.
3. **Measure the face.** Read the corners of each eye, three points on each brow and the middle of the mouth off the
   grid into `face.json`. The format is at the top of `scripts/facekit.py`. Left and right are as seen in the
   picture, `outer` is the corner nearer the edge of the picture, and `top` and `bottom` are the lash lines.
4. **Draw.** `python scripts/facekit.py draw face.png face.json expressions` writes every expression, plus a bolder
   set for pixel art, and `expressions/work/preview.png`. Look at the preview:
   - bangs that hang over an eye or brow stay in front of the new features (`"hair_over"`, on by default): hair joined to
     the hair outside the redrawn areas is pasted back on top, so the brow hides under the fringe as in the sheet. Set it to
     `false` for a face with no fringe if dark paint on the skin is wrongly kept
   - the first tile, `clean`, must show bare skin. For leftovers of a lash or brow, correct the points or add a polygon
     to `holes`. Everything inside a hole becomes skin, so keep holes off the hair. For paint over the hair, give an
     `outline` of the skin. A lash tip that lies on the hair itself is usually invisible at final size; leave it
   - `idle` should look like the original face. Tune `look`, `iris`, `brow_width`, `lashes` and `style`
   - judge them on the model with `render.py --face`, one close-up per expression, straight from the front
   **The resting face matters most**, because it is on screen most of the time. Eyes get a deep brown iris and two catch lights by default; set `"iris"`
   to the character's own eye colour (a dull grey reads as lifeless, `false` gives black eyes). `"rest"` (0 to 1, default .5) adds a soft smile and lifts
   the lower lids a little; 0 is the old flat stare, which suits a sullen or tired character. `"blush": "#e8817a"` adds rosy cheeks to idle and happy.
   A character whose personality is a grin can rest on another expression: `IDLE_FACE = "happy"` in the character file, or a picture's path.
   Different drawing styles, such as manga eyes, need your own SVG over `work/plate.png`, saved under the same names.

   **Faces painted by an image model.** Possible, and often more alive, but never load the pictures directly: their hair, background and soft edges
   let the baked face show through. Instead:
   1. `render.py --character my_character.py --snapshot face.png` (again if it is older than this version: it now writes `face_depth.png` beside it,
      which tells the face from hair in front of it and from the neck behind the chin)
   2. `render.py --character my_character.py --out close --face idle` gives a neutral close-up and `close/face_view.json`
   3. edit `close/face_idle.png` with the image model, one expression at a time, asking it to keep the framing, hair and face shape, and save the results as
      `ai/happy.png`, `ai/surprised.png` ... Any size works
   4. `python scripts/facekit.py adopt face.png face.json ai expressions --view close/face_view.json` lines each picture up with the model (from the
      camera numbers, then by matching the outline of face and hair), matches its skin tone, and keeps only the face itself. The masks come from
      `face.json` and the depth, never from the picture's colours, so dark eyes and open mouths stay whole. The map from close-up to snapshot is
      `facekit.to_snapshot()`: for a .36 close-up at 800 px and a FACE_WIDTH of .2 at 1000 px it is `x * 2.25 - 400`
   5. look at `expressions/work/preview.png`, then `render.py --face` again. If new eyes are much larger than the old ones and get cut off, add
      `--grow 1.5`; for blush or reshaped cheeks, `--region skin`. Image models drift: if one picture has other hair or a wider face, edit it again
      rather than keep it, because switching between expressions makes the difference jump out
5. **Repair prints.** Garbled lettering is covered the same way with `add_decal`, at the chest.
6. **Add a tail, ears or a long scarf** with extra bones. They lag behind the body by themselves:
   ```python
   TAIL = [(-.07, 0, .42), (-.16, 0, .40), (-.24, 0, .46), (-.28, 0, .56)]          # root to tip, in character heights
   bones = [(f"Tail{i}", "Hip" if i == 0 else f"Tail{i - 1}", TAIL[i], TAIL[i + 1]) for i in range(3)]
   c = ImportedCharacter(MODEL, extra_bones=bones)
   c.material("fur", "#e0772f", "#b9571c")
   for i in range(3):                                                             # overlapping pieces hide the joints
       c.tube(f"tail{i}", [TAIL[i], TAIL[i + 1]], [.035 + .012 * i, .047 - .004 * i], "fur", f"Tail{i}")
   c.load_face_decals(faces, (0, .81), .2)                                        # after the extra parts, as in step 4
   ```
7. **Add the bag and other props** with `part`, `ball` and `tube`, or `attach_glb`. `surface()` finds where the clothes
   are, so straps lie on them. Expect small tears where a fused garment bends hard, such as shorts in the sitting pose.

Check the licence of the plan for both the model and the motion presets before commercial use.
