# Generating and rigging with Tripo (MCP)

Use this route for detailed characters. Tool names are those of the Tripo Studio MCP server; check what the
session offers, because names, plans and prices change.

## Before spending credits
- Ask the user, or check their plan page, whether the plan allows **model export** through MCP. On a plan without
  it, generation and rigging still succeed and use credits, but the mesh cannot be downloaded.
- Model files, previews and uploads can sit on different hosts. If the workspace blocks outbound traffic, find out
  which host failed and ask the user to allow that one. Do not route around the block.
- Models made through MCP may not be listed in the web library. Ask the server for its own list of assets.

## Steps
1. **Prepare one image per view.** One character, plain white background, A-pose, whole feet visible with a margin.
   Never upload the full character sheet: several figures in one image can be built as one fused object.
2. **Upload**: `tripo_create_image_upload_grant` with the exact byte size, then HTTP PUT the file with the returned
   headers. Use the `object_key`, never the URL.
3. **Model**: `tripo_multiview_to_model` if you have several real views, otherwise `tripo_image_to_model`. With one
   image the back is a guess, so tell the user.
4. **Poll** `tripo_get_model_task` until it ends, then look at the preview from `tripo_get_model_asset`. Check that
   arms and legs are separate and the eyes are clean. Do not rig a model whose arms are fused to the body.
5. **Rig**: `tripo_rig_model`, topology `biped`. Choose the `spec` for the target, such as `mixamo`, `unity` or `unreal`.
6. **Motion (optional)**: `tripo_list_motion_presets`, then `tripo_retarget_model`, one at a time. These move bones
   only. There is no facial expression in them, and preset names describe the mood loosely, so watch each clip.
7. **Export**: `tripo_export_model` (glb), then `tripo_get_model_export`. Run `scripts/glb_tool.py inspect` on the
   file and confirm `meshes` is above 0 before promising anything.

Use one stable `idempotency_key` per intent. After an unclear failure, look the task up by its key. Resubmitting
under a new key can charge twice.

## Using the result here
Retargeted clips are skeleton-only files. `scripts/glb_tool.py merge` puts clips with the same skeleton in one GLB.
`charkit.py` animates its own skeleton. To animate a Tripo rig by hand, import the GLB in Blender, print the rest
position of every bone, and map its names (`L_Thigh`, `L_Calf`, `L_Upperarm` and so on) onto the same IK approach.

Check the licence of the plan for both the model and the motion presets before commercial use.
