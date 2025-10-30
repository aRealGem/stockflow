# stockflow/qc/probe.py
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from ..utils import parse_fraction, run


@dataclass
class AudioInfo:
    codec_name: Optional[str]
    sample_rate: Optional[int]
    channels: Optional[int]


@dataclass
class VideoProbe:
    path: Path
    container: Optional[str]
    size_bytes: int

    width: int
    height: int
    fps: Optional[float]
    duration: Optional[float]

    codec_name: Optional[str]
    pix_fmt: Optional[str]
    bits_per_raw_sample: Optional[int]

    audio: Optional[AudioInfo]


def probe_video(path: Path, ffprobe: str = "ffprobe") -> VideoProbe:
    """
    Run ffprobe and return structured information about the first video stream.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    cp = run(
        [
            ffprobe, "-v", "error",
            "-print_format", "json",
            "-show_streams",
            "-show_format",
            str(path),
        ]
    )
    data = json.loads(cp.stdout)

    fmt = data.get("format", {}) or {}
    size_bytes = int(fmt.get("size", 0))
    container = fmt.get("format_name")

    vstream = None
    astream = None
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and vstream is None:
            vstream = st
        elif st.get("codec_type") == "audio" and astream is None:
            astream = st

    if not vstream:
        raise RuntimeError(f"No video stream found in {path}")

    width = int(vstream.get("width", 0))
    height = int(vstream.get("height", 0))
    fps = parse_fraction(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate"))
    duration = float(vstream["duration"]) if "duration" in vstream else float(fmt["duration"]) if "duration" in fmt else None

    codec_name = vstream.get("codec_name")
    pix_fmt = vstream.get("pix_fmt")
    bits_raw = vstream.get("bits_per_raw_sample")
    bits_raw = int(bits_raw) if bits_raw and str(bits_raw).isdigit() else None

    audio = None
    if astream:
        sample_rate = int(astream["sample_rate"]) if "sample_rate" in astream else None
        channels = int(astream["channels"]) if "channels" in astream else None
        audio = AudioInfo(
            codec_name=astream.get("codec_name"),
            sample_rate=sample_rate,
            channels=channels,
        )

    return VideoProbe(
        path=path,
        container=container,
        size_bytes=size_bytes,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        codec_name=codec_name,
        pix_fmt=pix_fmt,
        bits_per_raw_sample=bits_raw,
        audio=audio,
    )
