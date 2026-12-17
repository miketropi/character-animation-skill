"""Check that this computer and session can do the job properly. Run it before anything else.

python scripts/doctor.py            # characters, sprites, silent animation
python scripts/doctor.py --talk     # anything with speech
python scripts/doctor.py --lang en  # speech in a language other than Vietnamese
python scripts/doctor.py --json     # the same, for a program

Exit code 0 means ready. 1 means something REQUIRED is missing: stop, show the user the list, and wait.
Standard library only, so it runs before anything is installed.
"""
import argparse
import importlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRIPO = ("claude mcp add --transport http --scope user tripo https://msapi.tripo3d.ai/mcp", "claude mcp login tripo")
ELEVEN = ("claude mcp add --transport http --scope user elevenlabs https://api.elevenlabs.io/v1/mcp", "type /mcp inside Claude Code and sign in")
rows = []


def add(state, name, detail="", fix=""):
    rows.append({"state": state, "name": name, "detail": detail, "fix": fix})


def run(cmd, timeout=60, **k):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **k)
    except (OSError, subprocess.TimeoutExpired):
        return None


def install_hint(linux, mac, windows):
    return {"Darwin": mac, "Windows": windows}.get(platform.system(), linux)


def check_python():
    v = sys.version_info[:2]
    venv = "uv venv --python 3.13 .venv && uv pip install --python .venv -r scripts/requirements.txt    (then run every script with that Python)"
    if v not in ((3, 11), (3, 13)):
        add("MISSING", "Python for Blender", f"this is {v[0]}.{v[1]}; Blender's module exists for 3.13 (bpy 5.1 and later) and 3.11 (bpy 4.2 to 5.0)", venv)
        return False
    if platform.system() == "Linux" and platform.machine() not in ("x86_64", "AMD64"):
        add("MISSING", "Blender module", f"there is no bpy for Linux on {platform.machine()}", "use an x86_64 Linux, a Mac with Apple silicon, or Windows")
        return False
    if platform.system() == "Darwin" and platform.machine() == "x86_64" and v == (3, 13):
        add("MISSING", "Blender module", "there is no bpy for Intel Macs on Python 3.13", "use Python 3.11 and: pip install bpy==4.5.3")
        return False
    return True


def check_modules():
    fix = f'"{sys.executable}" -m pip install -r "{HERE / "requirements.txt"}"'
    ready = True
    sys_path = f"import sys; sys.path.insert(0, {str(HERE)!r}); "
    for module, what in (("numpy", "arrays"), ("PIL", "pictures"), ("cairosvg", "drawn faces"), ("cv2", "film backgrounds"), ("bpy", "Blender")):
        first = sys_path + "import svgpng; svgpng.load(); " if module == "cairosvg" else ""      # finds Homebrew's cairo on a Mac
        r = run([sys.executable, "-c", first + f"import {module} as m; print(getattr(getattr(m, 'app', m), 'version_string', getattr(m, '__version__', '')))"], 120)
        if r and r.returncode == 0:
            add("ok", f"{module} ({what})", (r.stdout.strip().splitlines() or [""])[-1])
            continue
        ready = False
        why = (r.stderr.strip().splitlines() or [""])[-1] if r else "did not start"
        hint = fix
        if module == "cairosvg" and "cairo" in why and "No module" not in why:
            hint = install_hint("sudo apt install libcairo2", "brew install cairo", "install the GTK runtime, which brings cairo")
        add("MISSING", f"{module} ({what})", why[:150], hint)
    return ready


def check_programs():
    r = run(["ffmpeg", "-hide_banner", "-encoders"])
    how = install_hint("sudo apt install ffmpeg", "brew install ffmpeg", "winget install ffmpeg")
    if not r or r.returncode:
        why = (r.stderr.strip().splitlines() or [""])[0][:200] if r else "needed for every video and for reading audio"
        add("MISSING", "ffmpeg", f"it is installed but does not start: {why}" if r else why, how.replace("brew install", "brew reinstall") if r else how)
    elif "libx264" not in r.stdout:
        add("MISSING", "ffmpeg with H.264", "this build has no libx264", how)
    else:
        add("ok", "ffmpeg")
    r = run(["node", "--version"])
    major = int(re.sub(r"\D.*", "", r.stdout.strip().lstrip("v")) or 0) if r and r.returncode == 0 else 0
    if major >= 18:
        add("ok", "Node.js (unpacks Tripo models)", r.stdout.strip())
    else:
        add("MISSING", "Node.js 18 or later", "Tripo's files are compressed and cannot be opened without it", install_hint("https://nodejs.org", "brew install node", "winget install OpenJS.NodeJS"))
    if next((c for c in ("cc", "gcc", "clang") if shutil.which(c)), None):
        add("ok", "C compiler (quick rendering)")
    else:
        add("advice", "C compiler", "rendering works but takes several times longer", install_hint("sudo apt install gcc", "xcode-select --install", "winget install LLVM.LLVM"))


def check_servers(talk):
    """Ask Claude Code which servers it has. Other apps keep their own list, so there Claude must look at its own tools."""
    wanted = [("Tripo MCP (3D models and rigs)", r"tripo3d\.ai|tripo", TRIPO)]
    if talk:
        wanted.append(("ElevenLabs MCP (voices)", r"elevenlabs", ELEVEN))
    r = run(["claude", "mcp", "list"], 90) if shutil.which("claude") else None
    for name, pattern, fix in wanted:
        line = next((x for x in (r.stdout if r else "").splitlines() if re.search(pattern, x, re.I)), None)
        if line and re.search(r"✓|✔|√|connected", line, re.I) and not re.search(r"needs|fail|not connected", line, re.I):
            add("ok", name, "connected")
        elif line:
            add("LOOK", name, f"added to Claude Code, but not signed in or not reachable: {line.strip()[:120]}", fix[1])
        else:
            add("LOOK", name, "not in Claude Code's own list; it only counts if its tools are in this session's tool list", "  then  ".join(fix))


def check_skill(talk, lang):
    need = ["charkit.py", "imported.py", "facekit.py", "faceplate.py", "render.py", "prepare_glb.mjs"] + ["talk.py", "lipsync.py", "perform.py"] * talk
    gone = [n for n in need if not (HERE / n).exists()]
    if gone:
        add("MISSING", "skill files", f"not here: {', '.join(gone)}", "get the current version: npx skills add miketropi/character-animation-skill")
    if talk:
        if not (HERE.parent.parent / "voice-performance" / "SKILL.md").exists():
            add("advice", "voice-performance skill", "not next to this one; use it if it is in the skill list, otherwise install it", "npx skills add miketropi/character-animation-skill")
        if lang != "vi":
            r = run([sys.executable, "-c", "import phonemizer, espeakng_loader"])
            if r and r.returncode == 0:
                add("ok", f"pronunciation for {lang} (lip sync)")
            else:
                add("MISSING", f"pronunciation for {lang} (lip sync)", "without it the mouth only guesses from the letters",
                    f'"{sys.executable}" -m pip install phonemizer-fork espeakng-loader')


def check_render():
    """Draw one frame for real."""
    with tempfile.TemporaryDirectory() as t:
        r = run([sys.executable, str(HERE / "render.py"), "--out", t, "--actions", "wave", "--still", "20"], 240, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        if r and r.returncode == 0 and list(Path(t).glob("still_*.png")):
            add("ok", "test picture", "Blender poses and draws a character")
        else:
            add("MISSING", "test picture", ((r.stderr if r else "").strip().splitlines() or ["took too long"])[-1][:200], "fix the first problem above, or report this line")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--talk", action="store_true")
    ap.add_argument("--lang", default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quick", action="store_true", help="skip the test picture")
    a = ap.parse_args()
    talk = a.talk or a.lang is not None
    check_skill(talk, (a.lang or "vi").split("-")[0])
    ready = check_python() and check_modules()
    check_programs()
    if ready and not a.quick:
        check_render()
    check_servers(talk)
    bad = [r for r in rows if r["state"] == "MISSING"]
    look = [r for r in rows if r["state"] == "LOOK"]
    if a.json:
        print(json.dumps({"ready": not bad and not look, "checks": rows}, indent=1))
    else:
        for r in rows:
            print(f"{r['state']:8} {r['name']}" + (f": {r['detail']}" if r["detail"] else ""))
            if r["state"] != "ok" and r["fix"]:
                print(f"{'':8}   -> {r['fix']}")
        if bad:
            print(f"\nNOT READY: {len(bad)} required item(s) missing. Stop here, show the user this list, and wait.")
        elif look:
            print("\nCHECK YOUR TOOLS: look for the tools of " + " and ".join(r["name"].split(" (")[0] for r in look)
                  + " in this session, deferred ones included.\nNot there? Then NOT READY: stop, show the user how to connect them, and wait.")
        else:
            print("\nREADY")
    sys.exit(1 if bad or look else 0)


if __name__ == "__main__":
    main()
