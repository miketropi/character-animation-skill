# Faces from the model's own shape keys

Some models can move their face themselves: avatars from VRoid (VRM), Ready Player Me, Avaturn or Character Creator, and heads given
ARKit shape keys with an add-on such as FaceKeys or Faceit. For them, expressions are weights on those keys instead of drawn pictures,
and the face stays fully 3D: it turns, catches light and opens its mouth for real.

A model from Tripo, or any model whose eyes and mouth are only painted on, cannot do this. Shape keys need modelled eyelids and lips;
without them a "blink" key has nothing to close. Those keep the drawn face (`references/tripo.md`, step 4).

## What happens by itself
`ImportedCharacter` looks for face keys when it loads a model. It recognises ARKit's 52 names in the usual spellings (`eyeBlinkLeft`,
`eyeBlink_L`, `Eye_Blink_L`, with prefixes such as `blendShape1.`) and the VRM presets (`happy`, `angry`, `sad`, `blink`, `aa` ...,
also VRoid's `Fcl_ALL_Joy` style). With enough of them, every expression name works on the keys: `set_face("sad")`, the actions'
faces, `IDLE_FACE`, `MOODS`, `render.py --face`, `pack.py`. An animation that came with the model and drives the keys is removed,
because it would overwrite every expression.

In sprites, the keys ease from one face into the next over a few frames instead of jumping. In talking films (`talk.py`) mood, gaze,
blinks and lip sync all become weights: smiles and frowns, brows, eyelids, `jawOpen`, `mouthFunnel`, `mouthPucker`, pressed lips for m, b, p.

For a hand-built character or a model whose keys were added after loading, call `c.use_shape_keys()` in `build`.

## Checking and tuning
```bash
python scripts/render.py --character my_character.py --out close --face --compare sheet/expressions
```
It prints how many face keys were found, and for each expression the keys it wanted and the model lacks. Judge each close-up beside its
sheet cell with the mouth covered. ARKit keys are made for a realistic face; a stylised one often needs more. Change or add expressions
in the character file, by ARKit names (VRM names for a VRM model):

```python
SHAPE_FACES = {
    "happy": {"mouthSmileLeft": 1, "mouthSmileRight": 1, "cheekSquintLeft": .8, "cheekSquintRight": .8, "eyeSquintLeft": .6, "eyeSquintRight": .6},
    "smug": {"mouthSmileLeft": .8, "browDownRight": .5, "eyeSquintRight": .4},
}
```
A new name such as `smug` is then an expression like any other: in actions, `MOODS` and `sheet.json`.

## Limits
- Eyeballs that are separate objects do not turn: the `eyeLook` keys move only the lids. A rig with eye bones can be aimed with them.
- Teeth and tongue follow only if they carry the same keys, which ARKit avatars usually do.
- A VRM model has a few whole-face presets instead of parts, so expressions are mixes of those, and lip sync uses its five vowels.
- In pixel art, a face of a few dozen pixels shows the keys poorly; enlarge the head or plan close shots.
