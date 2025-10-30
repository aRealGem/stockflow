from pathlib import Path
from typing import Optional

from stockflow.utils import run, which


def make_test_clip_mp4(dst: Path, width=320, height=180, fps=24, seconds=6) -> None:
    """
    Create a small 6s MP4 (H.264 yuv420p) from the testsrc2 generator.
    """
    cmd = [
        which("ffmpeg"),
        "-v", "error",
        "-y",
        "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={fps}",
        "-t", str(seconds),
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(dst),
    ]
    run(cmd)


def make_test_clip_mov_prores(dst: Path, width=320, height=180, fps=24, seconds=6) -> None:
    """
    Create a small 6s MOV (ProRes HQ yuv422p10le) for decision/transcode tests.
    """
    cmd = [
        which("ffmpeg"),
        "-v", "error",
        "-y",
        "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={fps}",
        "-t", str(seconds),
        "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
        str(dst),
    ]
    run(cmd)


def make_banded_clip_mp4(dst: Path, width=320, height=180, fps=24, seconds=6, bh=13) -> None:
    """
    Create a clip with a solid bottom band (to simulate trail-cam OSD).
    We'll later verify band-hide changed that region.
    """
    cmd = [
        which("ffmpeg"),
        "-v", "error",
        "-y",
        "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={fps}",
        "-t", str(seconds),
        "-vf", f"drawbox=x=0:y=ih-{bh}:w=iw:h={bh}:color=white:t=fill",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(dst),
    ]
    run(cmd)


def _extract_frame_hash(text: str) -> Optional[str]:
    """
    Accept both 'framehash' (...,hash=MD5HEX) and 'framemd5' (CSV with last column = MD5HEX).
    Return 32‑char hex string or None.
    """
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        last = line.split(",")[-1].strip()
        # handle 'hash=MD5HEX' or 'MD5=HEX' (framehash/md5 muxers)
        if "=" in last:
            last = last.split("=", 1)[-1].strip()
        h = last.lower()
        if len(h) == 32 and all(c in "0123456789abcdef" for c in h):
            return h
    return None


def framemd5_bottom_band(path: Path, bh: int) -> str:
    """
    Hash the bottom BH rows (frame 0).
    Prefer 'framehash -hash MD5' (prints 'hash=...'); fall back to 'framemd5'.
    """
    base = [
        which("ffmpeg"),
        "-v", "error",
        "-i", str(path),
        "-vf", f"crop=iw:{bh}:0:ih-{bh}",
        "-frames:v", "1",
    ]

    # Try framehash first
    cp = run(base + ["-f", "framehash", "-hash", "MD5", "-"])
    h = _extract_frame_hash(cp.stdout)
    if h:
        return h

    # Fallback: framemd5 (CSV last column is MD5)
    cp = run(base + ["-f", "framemd5", "-"])
    h = _extract_frame_hash(cp.stdout)
    assert h, f"No hash found in framehash/framemd5 output.\nSTDOUT:\n{cp.stdout}\nSTDERR:\n{cp.stderr}"
    return h


