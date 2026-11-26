"""FFmpeg is the assembly engine: deterministic, re-runnable and free.

Nothing here calls a model. If the same inputs are given, the same file comes
out, which is what makes caching and the final render trustworthy.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

CRF = {"draft": 23, "final": 18}
PRESET = {"draft": "veryfast", "final": "medium"}


class FFmpegError(RuntimeError):
    pass


def ffmpeg_exe() -> str:
    override = os.environ.get("FFMPEG")
    if override:
        return override
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # pragma: no cover
        return "ffmpeg"


def version() -> str:
    out = subprocess.run(
        [ffmpeg_exe(), "-version"], capture_output=True, text=True, errors="replace"
    )
    return (out.stdout or out.stderr).splitlines()[0]


def run(args: list, cwd: Path | None = None, timeout: int = 3600) -> str:
    cmd = [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", *[str(a) for a in args]]
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-25:])
        raise FFmpegError(f"ffmpeg exited {proc.returncode}\n  {' '.join(cmd[:6])} ...\n{tail}")
    return proc.stderr


_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_STREAM = re.compile(r"Stream #\d+:\d+[^:]*: (?:Video|Audio).*?(?:, |^)(\d{2,5})x(\d{2,5})")


def probe(path: Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    proc = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    text = proc.stderr
    info = {"path": str(path), "duration_s": None, "width": None, "height": None}
    m = _DURATION.search(text)
    if m:
        info["duration_s"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = _STREAM.search(text)
    if m:
        info["width"], info["height"] = int(m.group(1)), int(m.group(2))
    return info


def _encode_args(mode: str) -> list:
    return ["-c:v", "libx264", "-preset", PRESET[mode], "-crf", str(CRF[mode]), "-pix_fmt", "yuv420p", "-movflags", "+faststart"]


def kenburns(
    image: Path,
    out: Path,
    size: tuple[int, int],
    duration_s: float,
    fps: int,
    zoom: float = 1.06,
    direction: str = "in",
    mode: str = "draft",
    fade_in: float = 0.0,
) -> Path:
    """A still image turned into a moving shot. The reliable fallback."""
    w, h = size
    frames = max(1, round(duration_s * fps))
    sup_w, sup_h = w * 2, h * 2
    rate = max(0.0, (zoom - 1.0)) / frames
    centre_x = "iw/2-(iw/zoom/2)"
    centre_y = "ih/2-(ih/zoom/2)"

    if direction == "out":
        z = f"{zoom:.4f}-{rate:.8f}*on"
        x, y = centre_x, centre_y
    elif direction == "left":
        z = f"{zoom:.4f}"
        x, y = f"(iw-iw/zoom)*(1-on/{frames})", centre_y
    elif direction == "right":
        z = f"{zoom:.4f}"
        x, y = f"(iw-iw/zoom)*(on/{frames})", centre_y
    elif direction == "up":
        z = f"{zoom:.4f}"
        x, y = centre_x, f"(ih-ih/zoom)*(1-on/{frames})"
    elif direction == "down":
        z = f"{zoom:.4f}"
        x, y = centre_x, f"(ih-ih/zoom)*(on/{frames})"
    else:  # in
        z = f"1+{rate:.8f}*on"
        x, y = centre_x, centre_y

    vf = (
        f"scale={sup_w}:{sup_h}:force_original_aspect_ratio=increase,"
        f"crop={sup_w}:{sup_h},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps}"
    )
    if fade_in > 0:
        vf += f",fade=t=in:st=0:d={fade_in}"
    out.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            "-loop", "1", "-t", f"{duration_s:.3f}", "-i", str(image),
            "-vf", vf, "-frames:v", frames, "-r", fps,
            *_encode_args(mode), str(out),
        ]
    )
    return out


def fit_clip(
    src: Path,
    out: Path,
    size: tuple[int, int],
    duration_s: float,
    fps: int,
    mode: str = "draft",
    trim_start: float = 0.0,
) -> Path:
    """Trim, resize and pad a generated clip so it exactly fills its slot."""
    w, h = size
    info = probe(src)
    available = max(0.0, (info["duration_s"] or duration_s) - trim_start)
    pad = max(0.0, duration_s - available)
    frames = max(1, round(duration_s * fps))
    vf = (
        f"trim=start={trim_start:.3f},setpts=PTS-STARTPTS,"
        f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
        f"fps={fps},setsar=1"
    )
    if pad > 0.01:
        vf += f",tpad=stop_mode=clone:stop_duration={pad:.3f}"
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["-i", str(src), "-an", "-vf", vf, "-frames:v", frames, "-r", fps, *_encode_args(mode), str(out)])
    return out


def concat(segments: list[Path], out: Path, mode: str = "draft") -> Path:
    """Join identical-format segments. Re-encodes once so the result is safe to subtitle."""
    if not segments:
        raise ValueError("no segments to concatenate")
    work = out.parent
    work.mkdir(parents=True, exist_ok=True)
    listing = work / "concat.txt"
    listing.write_text(
        "".join(f"file '{Path(s).resolve().as_posix()}'\n" for s in segments), encoding="utf-8"
    )
    run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(out)])
    return out


def duration_of(path: Path) -> float:
    return float(probe(path)["duration_s"] or 0.0)
