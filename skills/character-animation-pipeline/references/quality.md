# The bar for each gate

Open the picture, go down the list, and write pass or fail for each line. Fix every fail and look again. After three rounds without a
pass, show the user the picture, name the problem, and ask. Do not call something finished that you would describe as rough.

Compare with the reference side by side (`--still ... --compare front.png`). Judged from memory, everything looks fine.

## Gate 1: character sheet
- Turnaround: one figure per view, A-pose, arms and legs clear of the body, feet whole, plain background, same scale and ground line
- The design matches the brief or the user's art: hair shape, colours, every garment, proportions
- The views are the same person: same hair length, same clothes, no invented scarf, strap or pocket; one-sided details stay on their side
- No bag, weapon or prop on the turnaround, and no trace of one
- Expressions: same face in every cell, only the expression changes; the resting face looks alive and like this character
- Poses and moods: same proportions, readable hands, nothing cut by the cell border
- `sheet/sheet.json` lists every view, expression, pose and mood, with the names the scripts use

## Gate 2: the still
- `pack.py` reports nothing missing, and in its preview each expression on the model reads as the same feeling as its cell on the sheet:
  the same eye shape (closed, wide, narrowed), brow angle and mouth. Where it does not, change `face.json` settings or draw that one
- Recognisable at a glance next to the reference: silhouette, head size, hair, colours
- The face is **drawn**, sharp, and in the style of the reference. No ghost of the old eyes, no smear, no grey patch on the skin
- Both eyes look at the same point; brows and mouth sit where the reference has them
- In the `--face` close-ups: every expression reads at a glance, and `idle` looks alive and like this character: an iris with catch lights, a soft
  mouth, not a blank stare. Then check one full-body frame: if the face is lost there, enlarge the head or plan close shots, do not redraw it
- Faces from shape keys: `render.py --face` lists no expression that lacks keys it needs, and each reads as its sheet cell; tune
  weak ones with `SHAPE_FACES` rather than accept a face that barely moves
- Faces from an image model: no line of the old face anywhere, no see-through eyes, no paint on hair or neck, the same hair and face width in
  every expression
- Letters and emblems are readable or repaired, never garbled
- No hole, spike, or piece floating off the body

## Gate 3: contact sheet
- Feet on the ground, knees bend forward, hands not inside thighs, hair or torso
- The face is not hidden by hair, the neck or an arm
- Every expression can be told apart from the others at the final size
- Clothes do not tear or stretch into webs at the armpits, hips and knees

## Gate 4: motion
- Anticipation before a fast move, a settle after it. Nothing starts or stops dead
- Loops close without a jump; grounded feet do not slide
- At least two things move at any time: breath, head, hair, a blink
- The action would be understood with the face covered

## Film
- The voices are from ElevenLabs, native to the language, and the user has listened to them
- Lips shut on b, m and p. The mouth rests in pauses
- The face changes when the feeling changes, and the listener reacts
- No shot cuts a hat, hand or chin by accident, and no sliver of a partner at the edge
- The background is a place, not a plain colour: generated or carefully drawn, at the right scale, in the palette of the characters
- Subtitles break between phrases, cover no face, and have every accent mark
- Sound: every word clear over the music

## Movement
- The moves suit the character: compare `--moves feminine`, `masculine` and `neutral` on `idle` and `walk` before settling
- Side view of the walk: the front leg lands almost straight, no crouch, and the hips go over the standing leg
- Arms in idle, walk and run: elbows point back, not sideways; shoulders slope; the hand follows a little late
- Hands meant for the face touch it, and neither cover the eyes nor rise above the head

## Pixel art, on top of the above
- The character fills its frame, and is at least 160 art pixels tall unless the user asked for small sprites
- Eyes and mouth readable at the real size, not only enlarged
- Set beside the toon version, nothing that identifies the character is gone: glasses, badge, hair clip, print, laces. Otherwise raise `--tall` first, then `--colors`
- One palette in every sheet, no flickering specks, outline unbroken
