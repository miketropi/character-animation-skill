"""Is there an ffmpeg that really runs? Being on the PATH is not enough: an upgrade of one of its libraries can break it."""
import functools
import subprocess

HOW = "install or repair it: brew reinstall ffmpeg, sudo apt install ffmpeg, or winget install ffmpeg"


@functools.lru_cache(None)
def ffmpeg_problem():
    """None when ffmpeg works, otherwise the reason in one line."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True, errors="replace", timeout=60)
    except FileNotFoundError:
        return "ffmpeg is not installed"
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"ffmpeg does not start: {e}"
    if r.returncode:
        why = (r.stderr or r.stdout).strip().splitlines() or [f"exit code {r.returncode}"]
        return f"ffmpeg does not start: {why[0][:300]}"
    return None


def need_ffmpeg():
    if ffmpeg_problem():
        raise SystemExit(f"{ffmpeg_problem()}; {HOW}")
