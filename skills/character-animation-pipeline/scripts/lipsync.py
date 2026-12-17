"""Turn a recorded line and its word times into mouth shapes, loudness and stressed words.

python lipsync.py line.json            # prints the track; the format is in references/talking.md

A line file holds {"audio": "01.mp3", "lang": "vi", "words": [{"text": "Xin", "start": .08, "end": .16}, ...]}.
Vietnamese is spelled the way it is said, so it is read straight from the text. Other languages use phonemizer
(pip install phonemizer-fork espeakng-loader) when it is installed, and a rough reading of the letters when it is not.
"""
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import numpy as np

from media import need_ffmpeg

RATE = 16000

# width, opening, roundness, upper teeth, tongue; all 0 to 1, width 1 is the resting mouth
VISEMES = {
    "rest": (.90, .00, .0, .0, .0),
    "M": (.82, .00, .0, .0, .0),       # m b p: lips pressed together
    "F": (.95, .16, .0, 1., .0),       # f v: teeth on the lower lip
    "A": (1.12, 1.0, .25, .5, .6),     # a ah
    "E": (1.25, .62, .1, .8, .5),      # e as in "bed"
    "EH": (1.25, .42, .0, .8, .4),     # closed e
    "I": (1.30, .24, .0, 1., .2),      # i y
    "W": (1.18, .26, .0, .9, .2),      # u with spread lips, Vietnamese ư
    "UH": (.98, .48, .2, .5, .4),      # schwa, ơ â
    "O": (.78, .78, .9, .2, .3),       # open o
    "OO": (.60, .50, 1., .0, .0),      # closed o, ô
    "U": (.42, .30, 1., .0, .0),       # u w
    "S": (1.08, .18, .0, 1., .0),      # s x ch r: teeth together
    "D": (1.02, .30, .1, .6, 1.),      # d t n l: tongue behind the teeth
}
CLOSED = ("M", "F")                    # these must be seen, or speech looks dubbed

# ------------------------------------------------------------ Vietnamese

ONSETS = {"ngh": None, "ng": None, "gh": None, "nh": "D", "ch": "S", "tr": "S", "th": "D", "ph": "F", "kh": None, "gi": "S", "qu": "U",
          "b": "M", "m": "M", "p": "M", "v": "F", "đ": "D", "t": "D", "n": "D", "l": "D", "d": "S", "x": "S", "s": "S", "r": "S",
          "c": None, "k": None, "g": None, "h": None}
VOWELS = {"a": "A", "ă": "A", "â": "UH", "e": "E", "ê": "EH", "i": "I", "y": "I", "o": "O", "ô": "OO", "ơ": "UH", "u": "U", "ư": "W"}
CODAS = {"m": "M", "p": "M", "n": "D", "t": "D", "nh": "I", "ch": "I", "ng": None, "c": None}
TONES = dict.fromkeys(map(ord, "\u0300\u0301\u0303\u0309\u0323"))


def vietnamese(word):
    """[(viseme, share of the word's time)]"""
    w = unicodedata.normalize("NFC", unicodedata.normalize("NFD", word.lower()).translate(TONES))
    w = "".join(c for c in w if c.isalpha())
    out, onset = [], next((o for o in sorted(ONSETS, key=len, reverse=True) if w.startswith(o)), "")
    if onset == "gi" and len(w) == 2 or onset == "gi" and w[2:3] not in VOWELS:
        onset = "g"                                          # gì, gìn: the i is the vowel
        out.append(("S", .25))
    elif onset and ONSETS[onset]:
        out.append((ONSETS[onset], .28))
    rest = w[len(onset):]
    coda = next((c for c in ("nh", "ch", "ng", "m", "p", "n", "t", "c") if rest.endswith(c)), "")
    core = [VOWELS[c] for c in rest[:len(rest) - len(coda)] if c in VOWELS]
    if not core:
        return out or [("UH", 1)]
    main = 0 if len(core) == 1 else 1 if len(core) == 3 or (core[0] in ("U", "O") and core[1] in ("A", "E", "EH", "I", "UH") and not coda == "" and rest[0] in "uo") else 0
    out += [(v, 1.0 if k == main else .55) for k, v in enumerate(core)]
    if coda in ("ng", "c") and rest[:len(rest) - len(coda)][-1:] in ("o", "ô", "u"):
        out.append(("M", .30))                               # không, học, cùng: the lips close at the end
    elif coda and CODAS[coda]:
        out.append((CODAS[coda], .30))
    return out


# ------------------------------------------------------------ other languages

IPA = [("tʃ", "S"), ("dʒ", "S"), ("ts", "S"), ("aʊ", "A U"), ("oʊ", "O U"), ("əʊ", "UH U"), ("aɪ", "A I"), ("eɪ", "EH I"), ("ɔɪ", "O I"),
       *[(c, "M") for c in "mbp"], *[(c, "F") for c in "fvɱ"], *[(c, "U") for c in "wuʊɥy"], *[(c, "S") for c in "szʃʒɹrɾʁɕʑʂʐ"],
       *[(c, "D") for c in "tdnlɫθðɲɗɭ"], *[(c, "I") for c in "iɪj"], *[(c, "EH") for c in "eø"], *[(c, "E") for c in "ɛæœ"],
       *[(c, "A") for c in "aɑɐ"], *[(c, "O") for c in "ɔɒ"], ("o", "OO"), *[(c, "UH") for c in "əʌɜɚɤɯɨ"]]
LETTERS = [("th", "D"), ("sh", "S"), ("ch", "S"), ("oo", "U"), ("ee", "I"), ("ou", "A U"), ("ow", "O U"), ("ai", "EH I"), ("ay", "EH I"),
           *[(c, "M") for c in "mbp"], *[(c, "F") for c in "fv"], *[(c, "S") for c in "szjcxr"], *[(c, "D") for c in "tdnl"],
           ("a", "A"), ("e", "E"), ("i", "I"), ("y", "I"), ("o", "O"), ("u", "UH"), ("w", "U"), ("q", "U")]
_speaker = {}


def _ipa(words, lang):
    if lang not in _speaker:
        _speaker[lang] = None
        try:
            import espeakng_loader
            from phonemizer.backend import EspeakBackend
            from phonemizer.backend.espeak.wrapper import EspeakWrapper
            EspeakWrapper.set_library(espeakng_loader.get_library_path())
            EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
            _speaker[lang] = EspeakBackend({"en": "en-us", "fr": "fr-fr", "pt": "pt-br", "zh": "cmn"}.get(lang, lang))
        except Exception as e:                               # missing package, or a language it does not know
            print(f"lipsync: no phoneme reader for {lang!r} ({e}); reading the letters instead", file=sys.stderr)
    return _speaker[lang].phonemize(words) if _speaker[lang] else None


def _scan(text, table):
    out, i = [], 0
    while i < len(text):
        for k, v in table:
            if text.startswith(k, i):
                out += [(x, 1.0 if x in "A E EH I W UH O OO U".split() else .45) for x in v.split()]
                i += len(k)
                break
        else:
            if text[i] == "ː" and out:                       # long vowel
                out[-1] = (out[-1][0], out[-1][1] * 1.5)
            i += 1
    return out


def shapes(words, lang):
    """Mouth shapes for each word."""
    if lang == "vi":
        return [vietnamese(w) for w in words]
    said = _ipa(words, lang)
    return [_scan(p, IPA) if said else _scan(w.lower(), LETTERS) for w, p in zip(words, said or words)]


# ------------------------------------------------------------ a whole line

def load_audio(path):
    need_ffmpeg()
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


class Line:
    """One spoken line: .words, .tags [(name, start, end)], .duration, .loud(t), .stress [(time, strength)], .mouth(t)"""

    def __init__(self, path, lang=None):
        path = Path(path)
        d = json.loads(path.read_text())
        self.lang = (lang or d.get("lang", "en")).split("-")[0]
        self.audio_path = path.parent / d["audio"]
        self.audio = load_audio(self.audio_path)
        self.duration = len(self.audio) / RATE
        hop = RATE // 100
        n = len(self.audio) // hop
        rms = np.sqrt((self.audio[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)
        rms = np.convolve(np.pad(rms, 2, mode="edge"), np.ones(5) / 5, "valid")
        self.level = np.clip(rms / (np.percentile(rms, 95) + 1e-9), 0, 1.3)
        self.words, self.tags = self._split(d["words"])
        self.keys = self._keys()
        self.stress = self._stress()

    @staticmethod
    def _split(raw):
        """Separate the [tags] that the voice performed from the words that it said."""
        words, tags, open_ = [], [], None
        for w in raw:
            t = w["text"]
            if open_ is not None:
                open_[0] += " " + t
                open_[2] = w["end"]
            elif t.startswith("["):
                open_ = [t, w["start"], w["end"]]
            elif any(c.isalnum() for c in t):
                words.append({"text": t, "start": w["start"], "end": w["end"]})
            if open_ is not None and open_[0].endswith("]"):
                tags.append((open_[0].strip("[]").lower(), open_[1], open_[2]))
                open_ = None
        return words, tags

    def loud(self, t):
        return float(np.interp(t * 100, np.arange(len(self.level)), self.level, left=0, right=0))

    def _keys(self):
        """[(time, viseme)] Word ends are trimmed to the sound, since the last word of a phrase is timed into the silence."""
        keys = [(0.0, "rest")]
        for k, (w, seq) in enumerate(zip(self.words, shapes([w["text"] for w in self.words], self.lang))):
            a, b = w["start"], w["end"]
            after = self.words[k + 1]["start"] if k + 1 < len(self.words) else self.duration
            b = min(after, b + .04)                          # times are a little short inside a phrase
            while b - a > .16 and self.loud(b - .02) < .10:
                b -= .02
            if a - keys[-1][0] > .22:                        # a pause: let the mouth close first
                keys += [(keys[-1][0] + .10, "rest"), (a - .06, "rest")]
            total, t = sum(s for _, s in seq) or 1, a
            for v, s in seq:
                d = (b - a) * s / total
                keys.append((t + d / 2, v))
                t += d
            keys.append((b, None))                           # marks the end of the word
        ends = [t for t, v in keys if v is None]
        keys = [k for k in keys if k[1]]
        if ends:
            keys += [(ends[-1] + .10, "rest"), (self.duration, "rest")]
        return sorted(keys, key=lambda k: k[0])

    def _stress(self):
        """Words said louder than the ones around them, at least .45 s apart. Gestures land on these."""
        level = [max(self.loud(w["start"] + (w["end"] - w["start"]) * k / 6) for k in range(1, 6)) for w in self.words]
        out = []
        for k, (w, v) in enumerate(zip(self.words, level)):
            near = level[max(0, k - 4):k + 5]
            punch = .25 if w["text"].rstrip('"”').endswith("!") else 0
            score = (v - np.mean(near)) / (np.std(near) + .05) + punch * 2
            if score > .75 and (not out or w["start"] - out[-1][0] > .45):
                out.append((w["start"], min(1.0, .45 + score * .25)))
        return out

    def mouth(self, t, lead=.035, frame=1 / 24):
        """(width, opening, roundness, teeth, tongue) at time t. The mouth moves slightly before the sound, as in life."""
        t += lead
        for at, v in self.keys:                              # a closed lip sound must land on a frame
            if v in CLOSED and abs(at - t) <= frame * .55:
                return VISEMES[v]
        times = [k[0] for k in self.keys]
        i = int(np.searchsorted(times, t, "right")) - 1
        if i < 0 or i >= len(self.keys) - 1:
            return VISEMES["rest"]
        (a, va), (b, vb) = self.keys[i], self.keys[i + 1]
        x = min(max((t - a) / max(b - a, 1e-6), 0), 1)
        x = x * x * (3 - 2 * x)
        p = np.array(VISEMES[va]) * (1 - x) + np.array(VISEMES[vb]) * x
        p[1] *= .62 + .5 * min(self.loud(t), 1.1)            # louder speech opens wider
        return tuple(p)

    def find(self, at):
        """Seconds for a cue: a number, or words from the line."""
        if isinstance(at, (int, float)):
            return float(at)
        bare = lambda s: re.sub(r"[^\w ]", "", unicodedata.normalize("NFC", s.lower())).split()  # noqa: E731
        want, have = bare(at), [(bare(w["text"]) or [""])[0] for w in self.words]
        for k in range(len(have) - len(want) + 1):
            if have[k:k + len(want)] == want:
                return self.words[k]["start"]
        raise ValueError(f"cue {at!r} is not in the line: {' '.join(w['text'] for w in self.words)}")


if __name__ == "__main__":
    line = Line(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print("tags", line.tags)
    print("stress", [(round(t, 2), round(s, 2)) for t, s in line.stress])
    print("mouth", " ".join(f"{t:.2f}:{v}" for t, v in line.keys))
