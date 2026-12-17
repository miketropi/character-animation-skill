# Making an action

An action is a few key poses. `Character.animate` works out elbows and knees (two-bone IK), eases between keys
without overshooting them, and makes the extra bones (hair, ears, pompoms) swing.

## Pose channels
The character is about 1 unit tall, faces +X, and its left is +Y. Anything left out stays at the standing pose,
so each key describes a whole pose, not a change from the previous key.

| Channel | Meaning | Standing |
|---|---|---|
| `hip` | hips moved forward, left, up | `(0, 0, 0)` |
| `lean`, `curl` | torso lean and spine bend in degrees, + is forward | `0` |
| `head` | nod down, turn left, tilt, in degrees | `(0, 0, 0)` |
| `foot_l`, `foot_r` | ankle x, y, z in the world, toe-up degrees | `(0, ±.05, .06, 0)` |
| `hand_l`, `hand_r` | wrist relative to its own shoulder | `(.015, ±.075, -.16)` |
| `elbows` | 1 points them out to the sides, 0 lets them hang down | `1` |

Feet are in world space so they stay planted while the hips move. Hands are relative to the shoulder so they
travel with the body. An arm reaches about .18; farther targets just straighten it.

## Recipe
In your character file, next to `build`. `render.py` adds them to the ready-made ones:
```python
ACTIONS = {"nod": dict(
    length=36, loop=False,                      # frames at 24 fps, a multiple of 6
    keys={0: {}, 8: dict(head=(16, 0, 0)), 16: dict(head=(-4, 0, 0)), 24: dict(head=(12, 0, 0)), 36: {}},
    face={0: "idle", 8: "blink", 12: "happy"},  # expression from that frame on
)}
```

1. **Anticipate**: a small move the opposite way first, such as a squash before a jump.
2. **Hit the main pose quickly**, in 5 to 8 frames for a surprise, 15 to 25 for something heavy.
3. **Go past it, then settle**: add a key slightly beyond the pose, then the resting pose.
4. **Hold** long enough to read, with a little life in it: a tremble, a breath, a tilt.
5. **Return to `{}`** if the action must chain with `idle`.

Switch the face slightly before the body's main pose. People read the eyes first.

## Acting
Give each expression its own silhouette, so it reads even without the face. `curious` leans in with a hand at the chin,
`skeptical` leans back with hands on hips and a tapping foot, `wink` opens up with one hand high and a heel off the floor.

Two faces in one action are livelier than one held face: a glance up, an eye-roll, a blink on the way back.
If the character lacks a face, `FACE_FALLBACK` in `charkit.py` picks a similar one, so an action never breaks.

Hand targets are for charkit's own proportions and are scaled to the arms of an imported rig. Check hands near the
face again there, above all after enlarging the head.

## Loops
Make key `0` and key `length` identical and put all the movement in `layer(frame, pose)`, using
`sin(2π · cycles · frame / length)` with a whole number of cycles. For actions that end somewhere new, make two:
`sit_down` plays once, then `sit_loop` starts from its last pose.

## Holding things
Parts are built around the standing character, so a loaf for outstretched hands cannot simply be placed in front of it.
`in_pose` converts a point in the pose to the place to build it:
```python
HOLD = dict(lean=-7, hand_l=(.135, -.005, -.075), hand_r=(.135, .005, -.075))
c.part("prop", "loaf")
m = c.in_pose(HOLD, "R_Hand")                              # the bone that carries it
middle = (c.joint_in(HOLD, "L_Hand") + c.joint_in(HOLD, "R_Hand")) / 2
c.ball("loaf", m @ middle, (.05, .105, .042), "crust", "R_Hand", rot=m.to_3x3())
```
Add `wear={"prop": "loaf"}` to the action, and the loaf shows only there, in the same run as everything else. It is
visible for the whole action, so start and end with it in hand. Call `proportions()` before `in_pose()`.

## Walking and running
`gait()` in `actions.py` builds both. Change `stride`, `lift`, `bob`, `lean` and `arm` for a sneak, a march or a tired walk.
Keep the ground speed even, or the feet skate: move the sprite `2 * stride / stance` character heights per cycle. That is
.28 per second for `walk` and .93 for `run`. `render.py` writes the matching `pixels_per_second` into the JSON. Small sprites often look better faster than that.

## Checking
Render the contact sheet after every change, and run `tests/test_pipeline.py` for a jumpy joint or an open loop. The side view shows what the front view hides: feet sliding, hips
below the floor, hands inside the thighs. To fix a hand that sinks in, move its target out by about the limb's radius.
