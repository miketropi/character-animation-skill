---
name: voice-performance
description: Write, direct and record spoken lines with ElevenLabs so they sound like a native speaker with real feeling, and save them with the timing that animation, subtitles or editing need. Covers choosing a voice by language and regional accent, writing for the ear, emotion and sound tags such as [warmly] or [sighs], one take per line for dialogue, and exporting audio plus word and tag times. Use this whenever the user wants a voice-over, narration, dubbing, dialogue, a news report, an interview, a podcast intro or talking characters, mentions ElevenLabs or text to speech, or complains that a generated voice sounds flat, foreign or robotic. Pairs with character-animation-pipeline for lip sync.
license: MIT
compatibility: Designed for Claude models. REQUIRES the ElevenLabs MCP server (or an API key) and Python. Generating speech spends the user's ElevenLabs credits.
metadata:
  version: "1.1.0"
---

# Voice performance

A voice sounds native and alive when three things agree: who speaks, what they say, and how they feel while saying it.
The text alone cannot rescue the wrong voice, and tags cannot rescue a sentence nobody would say aloud.

Tool names below are from the ElevenLabs MCP server; check what the session offers, because names and models change.

## Step 0. Preflight

Look for the ElevenLabs tools in this session, such as `creative_generate_speech` and `creative_list_voices`, deferred ones included. An
`ELEVENLABS_API_KEY` that the user has set up works too. **With neither, stop**: tell the user what is missing, and wait.
```bash
claude mcp add --transport http --scope user elevenlabs https://api.elevenlabs.io/v1/mcp   # then /mcp to sign in
```
Do not replace it with a system voice, another speech engine, or silence "for now". The accent and the feeling are the point of this
skill, and everything built on a stand-in has to be redone. You may finish the script text while waiting, and nothing else.

## Workflow

### 1. Cast
For each speaker note the language, region, age, and character. Then list voices **with the language code**, or you get
voices that speak the language with a foreign accent. Read `references/voices.md` for choosing between accents and for
casting children. Tell the user which voice you chose and why, in one line.

### 2. Write for the ear
- Short sentences, one idea each. Read it aloud in your head; if you would run out of breath, cut it.
- Use the words people in that region say, not a translation. A Southern Vietnamese child says "dạ"; a Hanoi reporter says
  "quý vị".
- Only facts the user gave. Invent no names, numbers or quotes for something presented as real, and label fiction as such.
- Write the language's own numbers and names the way they are read. Respell a foreign name if the voice would stumble
  ("Pip" became "Píp").

### 3. Direct with tags
Use a model that performs tags (`eleven_v4` or `eleven_v3`). Put a tag where the feeling **changes**, right before the
words it colours:

> [sad] Hôm đầu tiên, cả mẻ bánh cháy đen. [sighs] Em buồn lắm. [warmly] Nhưng bà em nói, mai mình nướng lại.

One tag every one to three sentences is plenty. Read `references/tags.md` for the list, what each does to a face, and what
does not work.

### 4. Record
1. Create one flow for the project, so all lines stay together.
2. Estimate one line with `estimate_only`, and tell the user the total before a long script.
3. Generate **one line per turn of speech, one take each** (`generations_count: 1`). Never put two speakers in one call.
   Do not repeat a call to retry: that charges twice. Check the status instead.

### 5. Save audio and timing
Get the run status with all session ids and save the reply to a file, then:
```bash
python scripts/fetch_lines.py status.json --out audio --lang vi
```
This writes `01.mp3`, `01.json` and so on. The JSON has the start and end of every word **and every tag**, so no separate
transcription is needed. Keep the files: download links expire.

### 6. Check, then hand over
Look at the printed lines: every sentence present, no tag spoken as a word, no strange length (about 3 to 5 Vietnamese
syllables or 2 to 3 English words a second). You cannot hear it, so say that, and ask the user to listen for accent and
feeling before anything expensive is built on top.

For talking characters, continue with the `character-animation-pipeline` skill, `references/talking.md`. Its `talk.py`
reads these files directly: words drive the mouth, tags drive the face.

## Reporting back
Give the voice names, what was spent, and which lines carry which tags, so the user can ask for "line 3, sadder". Change one
thing at a time and regenerate only that line. Mention that the rights to use a voice depend on their plan, and never
imitate a real person's voice without that person's consent.
