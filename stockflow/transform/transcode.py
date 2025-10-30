# stockflow/transform/transcode.py
from __future__ import annotations
from pathlib import Path
from typing import Optional
from ..config import Config
from ..utils import classify_resolution
from ..qc.probe import VideoProbe
from ..utils import run
from .bandhide import apply_bandhide

def _mp4_video_args(cfg: Config, width: int | None = None, height: int | None = None) -> list[str]:
    # Support CRF (default) and CBR (for Adobe stock bitrates)
    if (cfg.encode.mp4_bitrate_mode or "crf").lower() == "cbr":
        # Choose target bitrate by bucket
        bucket = classify_resolution(width or 1920, height or 1080)
        mbps = cfg.encode.mp4_bitrate_hd_mbps if bucket == "HD" else cfg.encode.mp4_bitrate_uhd_mbps
        # Use x264 VBV to approximate CBR and include HRD for strict CBR signalling
        # scale Mbps -> kbits
        kbps = int(mbps * 1000)
        return [
            "-c:v", "libx264",
            "-pix_fmt", cfg.encode.mp4_pix_fmt,
            "-preset", cfg.encode.mp4_preset,
            # HRD/CBR style constraints
            "-b:v", f"{kbps}k",
            "-minrate", f"{kbps}k",
            "-maxrate", f"{kbps}k",
            "-bufsize", f"{2*kbps}k",
            "-x264-params", "nal-hrd=cbr",
        ]
    # Default CRF path
    return [
        "-c:v", "libx264",
        "-crf", str(cfg.encode.mp4_crf),
        "-preset", cfg.encode.mp4_preset,
        "-pix_fmt", cfg.encode.mp4_pix_fmt,
    ]

def _prores_video_args(cfg: Config) -> list[str]:
    return ["-c:v", "prores_ks", "-profile:v", str(cfg.encode.prores_profile), "-pix_fmt", cfg.encode.prores_pix_fmt]

def _audio_args_mp4(cfg: Config) -> list[str]:
    if not cfg.encode.keep_audio: return []
    return ["-c:a", "aac", "-b:a", "192k"]

def _audio_args_mov(cfg: Config) -> list[str]:
    if not cfg.encode.keep_audio: return []
    if cfg.encode.adobe_pcm_audio: return ["-c:a", "pcm_s16le", "-ar", "48000"]
    return ["-c:a", "aac", "-b:a", "192k"]

def _maybe_force_cfr(vargs: list[str], target_fps: Optional[float]) -> list[str]:
    if target_fps:
        # Force the output container/encoder to CFR at target_fps.
        return vargs + ["-r", f"{target_fps:g}", "-vsync", "cfr"]
    return vargs

def transcode_mp4(probe: VideoProbe, src: Path, dst: Path, cfg: Config, hide_band: bool = True, target_fps: Optional[float] = None) -> None:
    vargs = _maybe_force_cfr(_mp4_video_args(cfg, probe.width, probe.height), target_fps)
    aargs = _audio_args_mp4(cfg)
    if hide_band:
        apply_bandhide(probe, src, dst, cfg, video_args=vargs, audio_args=aargs if aargs else None, target_fps=target_fps)
    else:
        cmd = [cfg.encode.ffmpeg, "-y", "-i", str(src), *vargs]
        if aargs: cmd += aargs
        else: cmd += ["-an"]
        if cfg.encode.mp4_faststart: cmd += ["-movflags", "+faststart"]
        cmd += [str(dst)]
        run(cmd)

def transcode_prores(probe: VideoProbe, src: Path, dst: Path, cfg: Config, hide_band: bool = True, target_fps: Optional[float] = None) -> None:
    vargs = _maybe_force_cfr(_prores_video_args(cfg), target_fps)
    aargs = _audio_args_mov(cfg)
    if hide_band:
        apply_bandhide(probe, src, dst, cfg, video_args=vargs, audio_args=aargs if aargs else None, target_fps=target_fps)
    else:
        cmd = [cfg.encode.ffmpeg, "-y", "-i", str(src), *vargs]
        if aargs: cmd += aargs
        else: cmd += ["-an"]
        cmd += [str(dst)]
        run(cmd)
