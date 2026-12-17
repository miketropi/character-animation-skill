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

Feet are in world space so they stay planted while the hips move. Hands are relative to the shoulder so they
travel with the body. An arm reaches about .18; farther targets just straighten it.

## Recipe
```python
ACTIONS["nod"] = dict(
    length=36, loop=False,                      # frames at 24 fps
    keys={0: {}, 8: dict(head=(16, 0, 0)), 16: dict(head=(-4, 0, 0)), 24: dict(head=(12, 0, 0)), 36: {}},
    face={0: "idle", 8: "blink", 12: "happy"},  # expression from that frame on
)
```

1. **Anticipate**: a small move the opposite way first, such as a squash before a jump.
2. **Hit the main pose quickly**, in 5 to 8 frames for a surprise, 15 to 25 for something heavy.
3. **Go past it, then settle**: add a key slightly beyond the pose, then the resting pose.
4. **Hold** long enough to read, with a little life in it: a tremble, a breath, a tilt.
5. **Return to `{}`** if the action must chain with `idle`.

Switch the face slightly before the body's main pose. People read the eyes first.

## Loops
Make key `0` and key `length` identical and put all the movement in `layer(frame, pose)`, using
`sin(2π · cycles · frame / length)` with a whole number of cycles. For actions that end somewhere new, make two:
`sit_down` plays once, then `sit_loop` starts from its last pose.

## Checking
Render the contact sheet after every change. The side view shows what the front view hides: feet sliding, hips
below the floor, hands inside the thighs. To fix a hand that sinks in, move its target out by about the limb's radius.
