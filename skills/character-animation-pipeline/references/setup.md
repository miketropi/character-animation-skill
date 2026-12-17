# Connecting what the skill needs

Give the user only the rows they are missing. They run these; you do not sign in for them.

## Tripo MCP (3D models and rigs)
In a terminal:
```bash
claude mcp add --transport http --scope user tripo https://msapi.tripo3d.ai/mcp
claude mcp login tripo
```
In the Claude app: Settings, Connectors, Add custom connector, with the same address. It uses a personal Tripo Studio account and
its credits. The plan must allow **export**: in our tests a Free account could generate and rig but not export, and a Pro
account could. Ask which plan they have before spending anything.

## ElevenLabs MCP (voices)
```bash
claude mcp add --transport http --scope user elevenlabs https://api.elevenlabs.io/v1/mcp
```
Then type `/mcp` in Claude Code and sign in. In the Claude app: the ElevenLabs connector in the directory.

New servers appear after a restart of the session. Come back to the same request afterwards.

The Claude Code plugin in this repository brings both server addresses with it, so there only the two sign-ins remain.

## Blender, as a Python module
`bpy` fits one Python version only: **3.13** for bpy 5.1 and later, **3.11** for 4.2 to 5.0 (Intel Macs: 3.11 with bpy 4.5.3).
```bash
uv venv --python 3.13 .venv
uv pip install --python .venv -r scripts/requirements.txt
.venv/bin/python scripts/doctor.py        # Windows: .venv\Scripts\python
```
Run every script of the skill with that Python. The Blender app itself is not needed, and a Blender MCP server is not either, but the
saved `character.blend` opens in the app.

## The rest
ffmpeg, Node.js 18 or later, and preferably a C compiler. `doctor.py` prints the command for the system it runs on.

## A picture of the character
Any image-generation tool in the session will do. The ElevenLabs server has one (`creative_generate_image`), and so do several other
connectors. Without one, the user must supply a clean front picture.
