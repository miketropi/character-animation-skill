# Talking characters

`scripts/talk.py` films a news report, an interview, an explainer or a conversation from recorded lines. The mouth follows the
sounds, the face follows the emotion tags that the voice performed, the hands and head mark the stressed words, and the
listener reacts. You write the script and direct it; nothing is keyed by hand.

Before anything: `python scripts/doctor.py --talk --lang xx`. Without the ElevenLabs tools in the session, stop and ask the user to connect
them. Do not film with a system voice, a silent track or beeps, not even as a draft, because timing and acting come from the recording.
Characters come from the main workflow, through Tripo. `example_reporter.py` and `example_baker.py` show how files are laid out; they are
not stand-ins for the user's own cast.

## 1. Voices
Each line is an audio file and a JSON file with the time of every word and tag. The `voice-performance` skill makes both with
ElevenLabs. From any other source, write the JSON yourself:
```json
{"audio": "01.mp3", "lang": "en", "words": [{"text": "[sighs]", "start": 0.0, "end": 0.8}, {"text": "Well,", "start": 0.9, "end": 1.2}]}
```
Vietnamese mouth shapes come from the spelling. For other languages run `pip install phonemizer-fork espeakng-loader` (GPL
licensed, used only when installed); without it the letters are read roughly, which is passable for wide shots only.

## 2. The scene file
```json
{
 "size": [1920, 1080], "lead_in": 1.0, "lead_out": 1.5,
 "background": {"image": "street.png", "wide": 7.4, "floor": 0.155},
 "cast": {
  "pip": {"character": "example_reporter.py", "x": -0.48, "mood": "warm"},
  "biscuit": {"character": "example_baker.py", "x": 0.48, "mood": "shy"}
 },
 "graphics": {"channel": "MORNING NEWS", "live": "LIVE", "names": {"pip": ["Pip", "Reporter"], "biscuit": ["Biscuit", "Baker"]}},
 "sounds": [{"file": "music.wav", "at": 0.5, "volume": 0.1, "duck": true}],
 "lines": [
  {"who": "pip", "file": "audio/01.json", "look": "camera",
   "shots": [{"shot": "wide", "zoom": 0.6, "push": 0.1}, {"at": "I am Pip", "shot": "medium:pip"}],
   "gestures": [{"at": "bakery", "do": "present", "for": 1.4}]},
  {"who": "biscuit", "file": "audio/02.json", "gap": 0.3, "end_mood": "happy",
   "shots": [{"shot": "close:biscuit"}],
   "gestures": [{"at": "here it is", "do": "show_loaf", "for": 3}],
   "reactions": {"pip": [{"at": "burnt", "do": "worried"}, {"at": "here it is", "gesture": "nod"}]}}
 ]
}
```
`at` is seconds into the line or words from it, so cues survive a new recording. Distances are in character heights.

| Field | Values |
|---|---|
| `shot` | `wide`, `two`, `medium:name`, `close:name`. `push` moves in slowly, negative pulls out; `zoom`, `dx`, `dz` adjust the frame |
| `look` | `camera` or `partner` (default). `looks: [{"at", "to"}]` changes it inside a line |
| `mood`, `end_mood`, `moods` | any name in `FEELINGS` in `perform.py`; only needed where the tags do not say it |
| `do` | `palm` `both_palms` `wide` `present` `chest` `cheer` `point_up` `hips` `think` `shrug` `shy` `fists` `count` `knead` `scratch` `nod` `shake` `bow` `wave`, or one from the character's own `GESTURES` |
| `graphics.badge` | `[from, to]` in seconds, to keep the channel badge off a sign or title |
| `caption_breaks` | words that start a new subtitle, if the automatic breaks split a phrase badly |
| `background` | `image`, `wide`: its width in character heights, `floor`: height of the ground line from the bottom, 0 to 1. A door should be a bit taller than the character |

## 3. Render
```bash
python scripts/talk.py scene.json --plan                  # timeline with shots, lines and feelings
python scripts/talk.py scene.json --out out --still 3 12.5  # single frames, full size
python scripts/talk.py scene.json --out out --draft       # small and quick, with sound
python scripts/talk.py scene.json --out out               # final
python scripts/talk.py scene.json --out out --style pixel # the same scene as pixel art
```
With a C compiler present, a minute of two characters takes about one minute as a draft and six at 1080p on two cores.

### Pixel art
The same scene file works. The picture is 480 x 270 enlarged four times (`--cell 3` gives 640 x 360, `--cell 5` a coarser 384 x 216), at 12 frames a second, with
bolder faces, an outline, one fixed palette per character, and a camera that cuts but never creeps, because a moving camera makes
pixels crawl. Subtitles use VT323 (`scripts/fonts`, OFL licence), which has Vietnamese; `graphics.pixel_font` and
`pixel_font_size` replace it, and the size must be the one at which the font's pixels are whole. Flat backgrounds convert best;
`background.colors` (72) limits them, and `blur` is ignored (`pixel_blur` brings it back), since soft edges do not look like pixel art. Close shots carry the acting, since a face in a wide shot is only about 30 pixels.
8-bit music suits it better than a piano.

## Directing
1. **Let the tags act first.** Render a draft with no gestures at all. Add gestures only where the body should say something
   the face does not. One every three or four seconds is a lot.
2. **Cut on meaning.** Wide to show where we are, medium for information, close for feeling. Change the shot when the
   speaker or the thought changes, not on a timer. Two to six seconds each.
3. **Show the listener** at the moment that matters to them: the two-shot during a question, the single during the answer.
4. **Reporters look at the camera, guests look at the reporter.** The reporter turns to the guest when asking.
5. **Contrast.** A quiet, still close-up after a lively wide shot does more than a bigger gesture.
6. Bring props in or out on a cut, so that nobody sees them appear.
7. **Give it a place.** A plain backdrop makes good characters look unfinished. Generate one wide picture, flat colours, no people, floor
   visible along the bottom, in the characters' palette; or draw one with as much care as the cast.

Fictional reports should look fictional: invent the channel, and do not copy a real one's name, logo or graphics.

## Making a character talk
- **Built with charkit**: works as it is. `FACE_EXTRA` (glasses, freckles) is kept. A character with its own drawing style can
  define `talking_face()` that returns an object like `DrawnFace` in `perform.py`.
- `IDLE_FACE` in the character file sets the face between lines, as in sprites.
- **Generated model**: give the facekit files in the cast entry: `"face": "face.json", "plate": "expressions/work/plate.png"`.
- `TALK_HOLD`, `OFFER` and `GESTURES` in the character file add a microphone or private moves; see `example_reporter.py` and
  `example_baker.py`.

`python scripts/perform.py feelings.png` draws every feeling and mouth shape. `python scripts/lipsync.py 01.json` prints the
mouth track and stressed words of a line.

## Checking
Look at stills at: a "b", "m" or "p" (lips closed), an open "a", a laugh or sigh, the first frame of each shot. You cannot hear the
film, so ask the user to watch the draft with sound before the final render.

Limits: fingers do not move, hands do not follow objects, and everyone stands. Teeth and tongue are drawn, not modelled.
