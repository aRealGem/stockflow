# stockflow/qc/preflight.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from ..config import Config
from .probe import VideoProbe


@dataclass
class PreflightResult:
    ok: bool
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "reasons": list(self.reasons)}


def _common_duration_bounds(specs: dict, sites=("adobe", "shutterstock", "pond5")) -> Tuple[float, float]:
    """Intersect duration bounds shared by sites in specs.yaml."""
    mins, maxs = [], []
    for s in sites:
        d = specs["specs"][s]["duration_sec"]
        mins.append(float(d["min"]))
        maxs.append(float(d["max"]))
    return max(mins), min(maxs)


def _meets_resolution(w: int, h: int, min_w: int, min_h: int) -> bool:
    """
    Accept either orientation:
    - landscape:  w>=min_w and h>=min_h
    - portrait:   h>=min_w and w>=min_h
    """
    return (w >= min_w and h >= min_h) or (h >= min_w and w >= min_h)


def preflight_check(probe: VideoProbe, cfg: Config, specs: dict) -> PreflightResult:
    """
    Pre-flight QC (run before transcode):
      - Enforce common duration 5–60s (per site quotes embedded in specs.yaml)
      - Enforce user-configurable resolution floor (NOT a site rule)
      - Ignore container/FPS/size/audio at this stage
    """
    out = PreflightResult(ok=True)
    # Duration
    dmin, dmax = _common_duration_bounds(specs)
    if probe.duration is None:
        out.ok = False
        out.reasons.append("Duration not found")
    else:
        if not (dmin <= probe.duration <= dmax):
            out.ok = False
            out.reasons.append(f"Duration {probe.duration:.2f}s not in [{dmin},{dmax}]")

    # Resolution floor (user policy)
    if cfg.preflight.enforce_resolution:
        w, h = probe.width, probe.height
        if not _meets_resolution(w, h, cfg.preflight.min_width, cfg.preflight.min_height):
            out.ok = False
            out.reasons.append(
                f"Resolution {w}x{h} below configured floor "
                f"({cfg.preflight.min_width}x{cfg.preflight.min_height} accepting either orientation)"
            )

    return out
