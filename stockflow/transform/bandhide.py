# stockflow/transform/bandhide.py
from __future__ import annotations
from pathlib import Path
from typing import Optional
from ..config import Config
from ..qc.probe import VideoProbe
from ..utils import run

def compute_bh(height: int, cfg: Config) -> int:
    return max(1, int(round(cfg.encode.bh_ratio * height)))

def build_bandhide_filter(BH: int, PAD: int, sigma: float, steps: int, target_fps: Optional[float] = None) -> str:
    # NOTE: we no longer append ",fps=..." here. CFR is enforced with output options (-r ... -vsync cfr).
    return (
        f"[0:v]split=2[base][tmp];"
        f"[tmp]crop=iw:{BH}:0:ih-2*{BH}-{PAD},vflip,gblur=sigma={sigma}:steps={steps}[patch];"
        f"[base][patch]overlay=0:main_h-{BH}"
    )

def apply_bandhide(
    probe: VideoProbe, src: Path, dst: Path, cfg: Config,
    video_args: list[str], audio_args: Optional[list[str]] = None,
    target_fps: Optional[float] = None,  # kept for signature compatibility
) -> None:
    BH = compute_bh(probe.height, cfg)
    PAD = cfg.encode.pad
    filtergraph = build_bandhide_filter(BH, PAD, cfg.encode.gblur_sigma, cfg.encode.gblur_steps, target_fps=None)
    cmd = [cfg.encode.ffmpeg, "-y", "-i", str(src), "-filter_complex", filtergraph, *video_args]
    if audio_args: cmd += audio_args
    else: cmd += ["-an"]
    if dst.suffix.lower() == ".mp4" and cfg.encode.mp4_faststart:
        cmd += ["-movflags", "+faststart"]
    cmd += [str(dst)]
    run(cmd)
