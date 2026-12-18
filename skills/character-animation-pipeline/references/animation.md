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
| `swing_l`, `swing_r` | a hanging arm in degrees: upper arm forward, away from the body, elbow bend, forearm inward; last number 1 to use it instead of the hand target | `(0, 14, 12, 0, 0)` |
| `shoulder_l`, `shoulder_r` | collar bone forward, up, in degrees | `(0, 0)` |
| `wrist_l`, `wrist_r` | hand bent forward, palm turned back, in degrees | `(0, 0)` |
| `grip` | fingers, if the model has them: 0 open, 1 fist | `.3` |
| `elbows` | 1 points them out to the sides, 0 lets them hang down | `1` |
| `hips`, `chest` | (left side up, turn left) in degrees, each on its own; the spine takes up the difference | `(0, 0)` |
| `knees` | 1 slightly apart, 0 parallel, negative together | `1` |

**Two ways to move an arm.** When the hand has a goal (a hip, a face, a prop), give `hand_l`. When the arm hangs or swings, give `swing_l`:
```python
8: dict(swing_l=(-25, 15, 10, 0, 1), shoulder_l=(-5, -3), wrist_l=(10, 20))
```
A hand target on a hanging arm pushes the elbow out to the side and squares the shoulders, like a coat hanger. That is what makes a walk look stiff.

**Hands on the face go by name**: `hand_l="cheek"`, also `"chin"`, `"mouth"` and `"temple"`, or `("cheek", (forward, out, up))` to shift it. The place is
worked out from this character's head in this pose. Numbers copied from another character miss, because a chibi's cheek is beside
its shoulder and a tall model's is far above it; that is how hands end up over the head. Use `elbows=.15` with both hands up.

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

Hand targets in numbers are for charkit's own proportions and are scaled to the arms of an imported rig. Near the face, use the names above.

## Feminine, masculine, or neither
`MOVES = "feminine"` or `"masculine"` in the character file changes how all ready-made actions are carried; `render.py --moves` tries one for
a single run, and `"neutral"` is the default. Decide it in the brief: use what the user says about the character. If they name a gender but no manner, start with that
set, show the contact sheet, and adjust.

| | feminine | masculine |
|---|---|---|
| Stance | weight on one leg, that hip higher, feet close | feet wide, weight even, hips level |
| Walk | feet near one line, hips sway and roll 4-5°, soft arms | wide track, hips quiet, shoulders turn 8° |
| Arms | near the body, elbows back, shoulders low, the hand trails softly | away from the body, larger swing, hands half closed |
| Head | a tilt of 3-8° | level, tilt under 2° |
| `surprised` | a small hop, hands to the cheeks | a heavy step back, hands up before the chest |
| `angry` | hands on hips, looks away, pouts | a stomp, fists down, a glare |
| `jump` | light, one heel kicked up | deep crouch, full reach |
| `sit_loop` | knees together, hands in the lap | knees apart, hands by the thighs |

**Personality comes before gender.** These are habits of cartoon acting, not rules about people: a tomboy, a knight, a shy boy or a calm old lady needs another mix.
Take single actions from either set, or change one number:
```python
from actions import make_gait
from moves import actions_for
soft = actions_for("feminine")
ACTIONS = {"idle": soft["idle"], "surprised": soft["surprised"],
           "walk": make_gait(24, .085, .58, lift=.035, width=.03, sway=.009, roll=2.5, chest=5)}
```
**How much?** The pout belongs in `angry` and perhaps one more action; in every action it stops meaning anything. Swagger (`chest` above 10, `out` above .03) is for
someone who shows off. For a child, keep the neutral walk and idle: children do not sway their hips, and it looks wrong. Their charm
comes from quick, round moves and the face.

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
`make_gait(length, stride, stance, ...)` in `actions.py` builds both, with the ground speed worked out. Change `stride`, `lift`, `lean` and `arm` for a sneak, a march
or a tired walk; `knee` is the bend of the standing leg (8° is upright, 35° is a sneak). The height of the hips follows from the legs, so do not set it yourself.
The arms swing from the shoulder: `arm` and `bend` are (back, front) in degrees, `out` keeps them off the body (raise it for a bulky coat if the sleeve sinks in),
`shoulder` moves the collar bones, and `wrist` is how far the hand trails behind. Softness is in the delays: forearm after upper arm, hand after forearm.
The neutral speeds are .28 character heights per second for `walk` and .93 for `run`. `render.py` writes the matching `pixels_per_second` into the JSON. Small sprites often look better faster than that.

Walk and run are drawn at 12 pictures a second in pixel art too, because at 8 they look choppy. Give any quick action of your own `step=2`
(24 / step pictures a second; its length must be a multiple of the step), or set all of them with `render.py --fps 12`. More pictures mean larger sheets.

## Checking
Body language is judged in full-body frames, faces in `render.py --face` close-ups: at full-body size the eyes are a few pixels, and `--scale` cannot
zoom in, because every action keeps the room its widest pose needs. Render the contact sheet after every change, and run `tests/test_pipeline.py` for a jumpy joint or an open loop. The side view shows what the front view hides: feet sliding, hips
below the floor, hands inside the thighs. To fix a hand that sinks in, move its target out by about the limb's radius.
