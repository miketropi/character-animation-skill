"""Save generated speech as numbered audio files with their word and tag times.

python fetch_lines.py status.json --out audio --lang vi            # result of creative_get_flow_run_status
python fetch_lines.py status.json --out audio --lang vi --start 5  # carry on numbering from 05

Each line becomes NN.mp3 and NN.json: {"audio", "lang", "voice", "voice_id", "model", "script", "words": [{"text", "start", "end"}]}.
Tags such as [sighs] stay in the list with their own times, because the animation uses them.
A reply of the ElevenLabs API's "with-timestamps" endpoint (audio_base64 and alignment) works too.
"""
import argparse
import base64
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path


def words_from_characters(a):
    """Group the API's character times into words."""
    out, now = [], None
    for c, s, e in zip(a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"]):
        if c.isspace():
            now = None
        elif now is None:
            now = {"text": c, "start": s, "end": e}
            out.append(now)
        else:
            now["text"] += c
            now["end"] = e
    return out


def download(url, path):
    host = urllib.parse.urlparse(url).hostname or ""
    if not (host.endswith("elevenlabs.io") or host.endswith("elevenlabsusercontent.com") or host == "storage.googleapis.com"):
        raise SystemExit(f"unexpected download address: {host}")
    r = subprocess.run(["curl", "-sSf", "--proto", "=https", "-o", str(path), url], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"download failed: {r.stderr.strip()}\nIf this workspace blocks {host}, ask the user to allow it. Links expire after a while.")


def lines(d):
    """(audio url or bytes, words, details) for every finished piece of speech in any of the known shapes."""
    if isinstance(d, list):
        for x in d:
            yield from lines(x)
    elif "audio_base64" in d:
        yield base64.b64decode(d["audio_base64"]), words_from_characters(d["alignment"]), d
    else:
        if d.get("pending"):
            print(f"note: {len(d['pending'])} lines are still being generated; ask for the status again", file=sys.stderr)
        for m in d.get("media", []):
            if m.get("kind") == "audio":
                yield m["url"], m.get("words"), {"voice": m.get("voice", {}).get("name"), "voice_id": m.get("voice", {}).get("voice_id"),
                                                 "model": m.get("model_id"), "script": m.get("prompt")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("status")
    ap.add_argument("--out", default="audio")
    ap.add_argument("--lang", required=True, help="language code, such as vi or en")
    ap.add_argument("--start", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n = a.start - 1
    for n, (audio, words, info) in enumerate(lines(json.loads(Path(a.status).read_text())), a.start):
        path = out / f"{n:02d}.mp3"
        if isinstance(audio, bytes):
            path.write_bytes(audio)
        else:
            download(audio, path)
        if not words:
            raise SystemExit(f"{path.name} has no word times. Transcribe it with creative_transcribe_audio and merge its words.")
        row = {"audio": path.name, "lang": a.lang, **{k: info.get(k) for k in ("voice", "voice_id", "model", "script")},
               "words": [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in words if w["text"].strip()]}
        path.with_suffix(".json").write_text(json.dumps(row, ensure_ascii=False, indent=1))
        said = " ".join(w["text"] for w in row["words"])
        print(f"{path}  {row['words'][-1]['end']:.1f} s  {said}")
    if n < a.start:
        raise SystemExit("no finished speech in this file")


if __name__ == "__main__":
    main()
