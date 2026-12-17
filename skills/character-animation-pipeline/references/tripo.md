# Generating and rigging with Tripo (MCP)

Use this route for detailed characters. Tool names are those of the Tripo Studio MCP server; check what the
session offers, because names, plans and prices change.

## Before spending credits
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
3. **Views and model**: from one good front picture, `tripo_generate_multiview_images` draws the other sides. Look at
   all four, paint out mistakes, then call `tripo_multiview_to_model`. The sides are a guess, so show them to the user.
   Start with the plain texture settings. One run with detailed texture, delight and a face limit failed without a
   reason, and the same views worked with plain settings.
4. **Poll** `tripo_get_model_task` until it ends, then look at the preview from `tripo_get_model_asset`. Check that
   arms and legs are separate. Do not rig a model whose arms are fused to the body. Do not worry about the eyes or
   small lettering, which are often garbled; both get redrawn below. If a task stays in `submit` for over ten minutes,
   tell the user before cancelling, since a refund is not certain.
5. **Rig**: `tripo_rig_model`, topology `biped`. Choose the `spec` for the target, such as `mixamo`, `unity` or `unreal`.
6. **Motion (optional)**: `tripo_list_motion_presets`, then `tripo_retarget_model`, one at a time. These move bones
   only. There is no facial expression in them, and preset names describe the mood loosely, so watch each clip.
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
   - the first tile, `clean`, must show bare skin. For leftovers of a lash or brow, correct the points or add a polygon
     to `holes`. Everything inside a hole becomes skin, so keep holes off the hair. For paint over the hair, give an
     `outline` of the skin. A lash tip that lies on the hair itself is usually invisible at final size; leave it
   - `idle` should look like the original face. Tune `look`, `iris`, `brow_width`, `lashes` and `style`
   Different drawing styles, such as manga eyes, need your own SVG over `work/plate.png`, saved under the same names.
5. **Repair prints.** Garbled lettering is covered the same way with `add_decal`, at the chest.
6. **Add the bag and other props** with `part`, `ball` and `tube`, or `attach_glb`. `surface()` finds where the clothes
   are, so straps lie on them. Expect small tears where a fused garment bends hard, such as shorts in the sitting pose.

Check the licence of the plan for both the model and the motion presets before commercial use.
