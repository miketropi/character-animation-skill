# Outfits and hairstyles

Think of a paper doll. The body and skeleton are fixed; everything else is a separate piece in a **slot**, and one
piece per slot is visible. Every piece is weighted to the same skeleton, so a new outfit works with every action.
Three hairs, three tops and three bottoms are 9 pieces and 27 looks.

```python
c.part("top", "raincoat")          # everything after this belongs to top:raincoat
c.tube("coat_body", ..., "yellow", spine_weights)
c.wear(hair="buns", top="raincoat", bag=None)
```
Also list the piece in `WARDROBE`, so `--wardrobe` renders it.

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

## Shipping it

| Target | How |
|---|---|
| Real-time 3D | Ship one skeleton and the pieces, and toggle visibility |
| 2D game, few looks | Render each look as a finished sheet. Every sheet has the same layout, so changing clothes means changing the file |
| 2D game, many looks | Render each slot as a layer and stack them. Limbs crossing the body need front and back layers |
