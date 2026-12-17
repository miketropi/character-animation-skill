# Outfits and hairstyles

Think of a paper doll. The body and skeleton are fixed; everything else is a separate piece in a **slot**, and one
piece per slot is visible. Every piece is weighted to the same skeleton, so a new outfit works with every action.
Three hairs, three tops and three bottoms are 9 pieces and 27 looks.

```python
c.part("top", "raincoat")          # everything after this belongs to top:raincoat
c.tube("coat_body", ..., "yellow", spine_weights)
c.wear(hair="buns", top="raincoat", bag=None)
```
Also list the piece in `WARDROBE`, so `--wardrobe` renders it. A slot that `wear` is not told about shows its first piece;
pass `None`, or `--wear bag=none` on the command line, to leave it empty.

## Body shape and accessories
- `c.proportions(legs=.7, wide=.016, deep=1.1)` after the body is built makes it stocky; `c.scale_head(1.3)` enlarges the head.
- Glasses, freckles or a beard belong on the face: set `FACE_EXTRA` in the character file to SVG that goes over every
  expression (1000 x 1000, eyes at x 335 and 665, y 615). See `scripts/example_baker.py`.
- For entirely different faces, define `make_faces(folder, pixel)` and return `{expression: png}`. An expression you leave
  out falls back to a similar one.
- Import `Vector` and `Matrix` from `charkit`, not from `mathutils`, which exists only after Blender has loaded.

## Rules
1. **Same weights as the body part underneath.** Reuse `arm_weights` for sleeves and the same `by_height` keys for
   trousers. Different weights let skin show through at the elbow or knee.
2. **Leave a gap.** Clothes need a slightly larger radius than the limb inside them. If skin still shows, cut away the
   hidden body part for that outfit.
3. **Swinging parts need a bone.** Ponytails, ears and tails go in `extra_bones`, with the head of the bone at the
   attachment point.
4. **Test new clothes on the most extreme action**, usually sitting, not on the standing pose.
5. **Avoid free-hanging cloth.** Skirts and long coats collapse when the legs fold, because bone weights cannot
   simulate fabric. Use trousers or shorts, or plan for a cloth simulation. Keep child characters covered in
   every pose.

## On a generated model
The original clothes stay on, but slots still work for extras. Use the standard bone names (`Spine2`, `Head`, `L_Hand`);
they are translated for you. Call `surface(origin, direction)` to find the cloth, then lift straps about .005 off it.
`around(center)` gives a whole ring of such points. A scarf with a loose end:

```python
from charkit import Matrix, Vector      # take both from here: mathutils exists only once Blender is loaded

c.material("red", "#c8372d", "#96241d")              # before anything uses the colour
c.part("neck", "scarf")
neck = c.joint("Neck")                                # a point inside the neck, the centre of the ring
ring = c.around(neck + Vector((0, 0, .015)), lift=.014, tilt=10, inner=True)   # inner: under a hood, not around it
c.tube("scarf", ring, [.02] * len(ring), "red", "Neck")
end = [ring[2]] + [c.surface((0, .035, z), (1, 0, 0))[0] + Vector((.012, 0, 0)) for z in (.67, .62, .57)]
c.tube("scarf_end", end, [(.008, .02)] * 4, "red", "Spine2")
```
To make the end flutter, give it a bone of its own in `extra_bones`.

## Shipping it

| Target | How |
|---|---|
| Real-time 3D | Ship one skeleton and the pieces, and toggle visibility |
| 2D game, few looks | Render each look as a finished sheet. Every sheet has the same layout, so changing clothes means changing the file |
| 2D game, many looks | Render each slot as a layer and stack them. Limbs crossing the body need front and back layers |
