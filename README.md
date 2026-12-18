# Character Animation Skill

An [Agent Skill](https://agentskills.io) that takes a character from an idea or a picture to animated 2D or pixel-art sprites, using a 3D rig behind the scenes.

[![Promo: from an idea to a rigged, animated, dressed-up and pixelated character](docs/promo_preview.webp)](https://pub-0645c3b9d3674132af6b362484df0f3c.r2.dev/character-animation-skill/character_animation_skill_promo_en.mp4)

<p align="center">
  <b>Watch with sound (17 s):</b>
  <a href="https://pub-0645c3b9d3674132af6b362484df0f3c.r2.dev/character-animation-skill/character_animation_skill_promo_en.mp4">English</a> ·
  <a href="https://pub-0645c3b9d3674132af6b362484df0f3c.r2.dev/character-animation-skill/character_animation_skill_promo_vi.mp4">Vietnamese</a>
</p>

The character in the video is the one in this repo, built, rigged and rendered with the code here. Titles and music were added afterwards, and the voices are from ElevenLabs. Character design by **Bina**, used with permission.

## See it

![Star Girl in toon and pixel style, going through five actions](docs/demo.gif)

These are five of the twelve built-in actions, straight from `render.py`: model, skeleton, motion and faces. No Blender window and no GPU needed.

![Biscuit the baker in toon and pixel style, going through six actions](docs/biscuit.gif)

Biscuit started as a short description of a baker boy. Presenting the loaf is an action of his own, see [`example_baker.py`](skills/character-animation-pipeline/scripts/example_baker.py).

## What it does

- **Plans the work** in steps with a picture to approve at each one, so mistakes are caught early
- **Generates the model and rig** with Tripo, from one front picture. Simple rounded mascots can be built in Blender through Python instead
- **Redraws the face** of a generated model, so it can change expression like a 2D drawing: measure a few points, get 14 expressions
- **Renders 4 or 8 directions** for top-down games
- **Animates from key poses**, with automatic knees and elbows, swinging hair and 2D expressions
- **Starts from a character sheet**: turnaround, expressions, poses and moods, approved before anything is paid for; `pack.py` checks the finished character against it
- **Expressions that match the sheet**: 14 drawn faces including laugh and sad, or the model's own ARKit and VRM face shape keys with the same names, a resting face with life in it, close-ups beside the sheet, and faces painted by an image model fitted cleanly
- **Moves in character**: feminine, masculine or neutral body language for every action, or your own mix
- **Makes them talk**: lip sync, faces that follow the emotion in the voice, gestures, camera shots and subtitles
- **Swaps outfits and hairstyles** on one skeleton, so every action works with every look
- **Three looks**: flat toon, pixel art, or lit 3D with the model's own textures
- **Exports** transparent sprite sheets, JSON frame data, MP4 previews and a `.blend` file

## Works best with Claude

Built and tested with **Claude Opus 5.5**, and designed for Anthropic's Claude models, in Claude Code or the Claude app. The workflow relies on the model looking at its own renders and fixing what it sees, so pick a model that can read images and run code.

The skill follows the open Agent Skills format, so other agents can load it too, but they have not been tested.

## What you need

Quality depends on these, so the skill checks them first and stops to tell you if one is missing.

| | For |
|---|---|
| [Tripo Studio MCP](https://www.tripo3d.ai/product-doc/studio/mcp/mcp-guide), with a plan that can export models | the 3D model and rig |
| [ElevenLabs MCP](https://elevenlabs.io/mcp) | anything with speech |
| **Python 3.13 or 3.11** (Blender's `bpy` exists for no other version), ffmpeg, Node.js 18+; on a Mac also `brew install cairo` | posing, rendering, video |

```bash
claude mcp add --transport http --scope user tripo https://msapi.tripo3d.ai/mcp
claude mcp login tripo
claude mcp add --transport http --scope user elevenlabs https://api.elevenlabs.io/v1/mcp   # then /mcp to sign in
```

Both services spend your own credits. `python scripts/doctor.py --talk` shows what is ready on your computer.

## Install

**Any agent that supports skills**, with the [skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add miketropi/character-animation-skill
```

**Claude Code**, as a plugin:

```
/plugin marketplace add miketropi/character-animation-skill
/plugin install character-animation@character-animation-skill
```

The plugin brings the two MCP addresses with it, so you only sign in.

**By hand**: copy the folders in `skills/` into your agent's skills folder, such as `~/.claude/skills/`.

Then ask for something like:

> Here's my mascot. Make it idle, wave and look surprised, as detailed pixel sprites for Godot.

> Turn this script into a 40 second news report in Vietnamese: a reporter interviews a baker, with native voices and natural expressions.

## Use the scripts without an agent

```bash
cd skills/character-animation-pipeline
uv venv --python 3.13 .venv && source .venv/bin/activate                  # Windows: .venv\Scripts\activate
uv pip install -r scripts/requirements.txt

python scripts/render.py --out out                                        # key poses of every action
python scripts/render.py --out out --actions idle,angry --style toon      # sprites and video
python scripts/render.py --out out --actions walk,run --directions 8       # top-down game
python scripts/render.py --out out --actions idle --style 3d              # real light, for generated models
python scripts/render.py --out out --actions walk,idle --moves feminine    # or masculine
python scripts/render.py --out out --face                                 # close-ups of every expression
python scripts/render.py --out out --wardrobe                             # every outfit
python scripts/render.py --out out --character scripts/example_star_girl.py \
    --actions sit_down,sit_loop --style pixel --wear hair=ponytail,top=bear,bottom=culottes
python scripts/glb_tool.py inspect model.glb                              # what is really inside a GLB
```

`No matching distribution found for bpy` means the Python version is wrong. MP4 output needs a working `ffmpeg`; without it you get GIFs.

## Layout

Two skills that work alone or together. `voice-performance` casts, directs and records lines with ElevenLabs, in native voices with emotion tags. `character-animation-pipeline` does everything visual:

```
skills/character-animation-pipeline/
├── SKILL.md                     workflow the agent follows
├── references/                  setup, sheet, shape keys, quality, Tripo, animation, talking, wardrobe, styles
├── tests/                       quick self-check, no framework needed
└── scripts/
    ├── charkit.py               skeleton, meshes, toon materials, IK, hair physics
    ├── example_character.py     Pip, a simple template; copy it to make your own
    ├── example_baker.py         Biscuit: stout body, glasses, a prop and his own action
    ├── example_star_girl.py     Star Girl, the showcase above
    ├── example_imported.py      template for a generated, rigged GLB
    ├── imported.py              load that GLB with the same actions, styles and slots
    ├── faceplate.py             erase a painted face
    ├── shapes.py                expressions and lip sync on a model's own ARKit or VRM face shape keys
    ├── facekit.py               draw 14 expressions in its place, or fit faces painted by an image model
    ├── prepare_glb.mjs          unpack and thin a downloaded GLB (Node.js)
    ├── actions.py               idle, wave, walk, run, jump, surprised, angry, curious, skeptical, wink, sitting
    ├── pack.py                  checks the character against its sheet and lists what it can swap in
    ├── moves.py                 the same actions with feminine or masculine body language
    ├── faces.py                 2D expressions
    ├── doctor.py                check that everything needed is there
    ├── talk.py                  film a conversation from recorded lines
    ├── lipsync.py               sounds to mouth shapes, Vietnamese built in
    ├── perform.py               feelings, gestures and blinking
    ├── fastdraw.py              quick flat renderer in C, falls back to Cycles
    ├── example_reporter.py      Pip with a microphone
    ├── pixelate.py              frames to pixel art
    ├── svgpng.py, media.py      find cairo and ffmpeg, and explain when they are broken
    ├── render.py                command line entry point
    └── glb_tool.py              inspect and merge GLB files
```

## Limits

- The built-in modeller is for simple, rounded, flat-coloured characters, not realistic ones
- Two-legged characters only
- The clothes a generated model comes with are fused to it; only extras such as bags can be swapped
- No cloth simulation, so skirts and long coats are not a good fit
- Talking characters stand still: no finger movement, and they do not walk while speaking
- Toon materials are for rendering; a real-time 3D engine needs its own shader

## Support

If this skill helped you, you can [buy me a coffee ☕](https://buymeacoffee.com/mikebeplusu). Thank you!

## License

The code and the sample characters Pip and Biscuit are released under the [MIT License](LICENSE).

**Star Girl is not.** Her character design is © Bina and is shown here with permission. That covers `example_star_girl.py`, the images and videos in `docs/` except `docs/biscuit.gif`, and anything rendered from them. You can run the example to learn from it; ask the artist before using the character in your own work. See [NOTICE.md](NOTICE.md).

Models and motion you get from third-party services keep their own terms.
