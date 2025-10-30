# stockflow/decide/richness.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional, Tuple

from ..config import Config
from ..utils import PixelInfo, parse_pix_fmt
from ..qc.probe import VideoProbe


TargetKind = Literal["mp4", "mov"]


@dataclass
class Decision:
    target: TargetKind
    reason: str
    pix: PixelInfo


def decide_container(probe: VideoProbe, cfg: Config) -> Decision:
    """
    Decide output container/codec class based on pixel format (bit depth + chroma).
    Policy extracted from Adobe guidance:
      - Prefer MOV/ProRes for 10-bit 4:2:2 or better.
      - Prefer MP4/H.264 for 8-bit 4:2:0 (no quality gained by wrapping in 10-bit ProRes).
    """
    pix = parse_pix_fmt(probe.pix_fmt)
    min_bit = cfg.decision.prefer_prores_min_bit_depth
    min_chroma = cfg.decision.prefer_prores_min_chroma

    # map chroma rank
    rank = {"420": 0, "422": 1, "444": 2, None: -1}
    pix_rank = rank.get(pix.chroma, -1)
    min_rank = rank.get(min_chroma, 1)

    if pix.bit_depth is not None and pix.bit_depth >= min_bit and pix_rank >= min_rank:
        return Decision(target="mov", reason=f"{pix.bit_depth}-bit {pix.chroma} ≥ threshold → ProRes MOV", pix=pix)

    if cfg.decision.force_mp4_for_8bit_420 and pix.bit_depth == 8 and pix.chroma == "420":
        return Decision(target="mp4", reason="8-bit 4:2:0 → H.264 MP4", pix=pix)

    # Fallback: MP4 unless user overrides
    return Decision(target="mp4", reason="Default to MP4 (no strong ProRes signal)", pix=pix)
