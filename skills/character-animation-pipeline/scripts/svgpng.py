"""SVG to PNG through cairosvg, loaded only when a picture is drawn.

cairosvg needs the cairo library of the system, which pip does not bring. On a Mac, Homebrew puts it where Python does not look,
so this adds those folders first.
"""
import os
import sys


def load():
    if sys.platform == "darwin":
        known = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "")
        more = ["/opt/homebrew/lib", "/usr/local/lib", "/opt/local/lib", "/usr/lib", os.path.expanduser("~/lib")]
        os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join(dict.fromkeys([*filter(None, known.split(":")), *more]))
    try:
        import cairosvg
    except ModuleNotFoundError as e:
        raise SystemExit(f"{e.name} is not installed here: \"{sys.executable}\" -m pip install cairosvg") from None
    except OSError as e:
        how = {"darwin": "brew install cairo", "win32": "install the GTK runtime, which brings cairo"}.get(sys.platform, "sudo apt install libcairo2")
        raise SystemExit(f"cannot draw faces: the cairo library is missing ({str(e).splitlines()[0]}). Fix: {how}") from None
    return cairosvg


def svg2png(**options):
    return load().svg2png(**options)
