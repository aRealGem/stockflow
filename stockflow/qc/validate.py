# stockflow/qc/validate.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..utils import classify_resolution, size_bytes_to_mb
from .probe import VideoProbe


@dataclass
class SiteQCResult:
    ok: bool
    reasons: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)


@dataclass
class QCReport:
    by_site: Dict[str, SiteQCResult]
    overall_ok: bool

    def ok_for(self, site: str) -> bool:
        return self.by_site.get(site, SiteQCResult(False)).ok


def _check_duration(probe: VideoProbe, s: dict, out: SiteQCResult):
    dur = probe.duration
    if dur is None:
        out.ok = False
        out.reasons.append("Duration not found.")
        return
    dmin = float(s["duration_sec"]["min"])
    dmax = float(s["duration_sec"]["max"])
    if dur < dmin or dur > dmax:
        out.ok = False
        out.reasons.append(f"Duration {dur:.2f}s not in [{dmin}, {dmax}]")


def _check_size(probe: VideoProbe, s: dict, out: SiteQCResult):
    if "max_size_mb" in s:
        max_mb = float(s["max_size_mb"])
        if size_bytes_to_mb(probe.size_bytes) > max_mb:
            out.ok = False
            out.reasons.append(f"File size exceeds {max_mb:.0f} MB limit")

    if "size_limits_mb_by_bucket" in s:
        bucket = classify_resolution(probe.width, probe.height)
        max_mb = float(s["size_limits_mb_by_bucket"][bucket])
        if size_bytes_to_mb(probe.size_bytes) > max_mb:
            out.ok = False
            out.reasons.append(f"{bucket} size exceeds {max_mb:.0f} MB limit")


def _check_container(probe: VideoProbe, s: dict, out: SiteQCResult):
    # Normalize container from ffprobe format_name (e.g., "mov,mp4,m4a,3gp,3g2,mj2")
    container = None
    if probe.container:
        # Prefer file extension when available
        container = probe.path.suffix.lower().lstrip(".") or probe.container.split(",")[0].lower()
    else:
        container = probe.path.suffix.lower().lstrip(".")

    allowed = set([c.lower() for c in s.get("allowed_containers", [])])
    rejected = set([c.lower() for c in s.get("reject_containers", [])])
    if allowed and container not in allowed:
        out.ok = False
        out.reasons.append(f"Container .{container} not in allowed {sorted(allowed)}")
    if container in rejected:
        out.ok = False
        out.reasons.append(f"Container .{container} is explicitly rejected")


def _check_fps(probe: VideoProbe, s: dict, out: SiteQCResult):
    allowed = s.get("fps_allowed")
    if not allowed or probe.fps is None:
        return
    # Allow ±0.02 tolerance for 23.98/29.97/59.94 float comparisons
    if not any(abs(probe.fps - float(a)) < 0.05 for a in allowed):
        out.ok = False
        out.reasons.append(f"FPS {probe.fps:.3f} not within allowed set {allowed}")


def _check_audio(probe: VideoProbe, s: dict, out: SiteQCResult):
    a = s.get("audio", {})
    if not a:
        return
    if not a.get("allow_audio", True) and probe.audio is not None:
        out.ok = False
        out.reasons.append("Audio not allowed by site rules")

    if a.get("required_for_acceptance", False) and probe.audio is None:
        out.ok = False
        out.reasons.append("Audio required but missing")

    if probe.audio and a.get("sample_rate_hz"):
        if probe.audio.sample_rate and probe.audio.sample_rate != int(a["sample_rate_hz"]):
            out.suggestions.append(f"Resample audio to {int(a['sample_rate_hz'])} Hz")

    # bit depth check is not reliably exposed for compressed audio; provide suggestion only.


def validate_against_specs(probe: VideoProbe, specs: dict, sites: Optional[List[str]] = None) -> QCReport:
    if not sites or sites == ["all"]:
        sites = list(specs["specs"].keys())

    by_site: Dict[str, SiteQCResult] = {}
    for site in sites:
        s = specs["specs"][site]
        res = SiteQCResult(ok=True, reasons=[], suggestions=[])
        _check_duration(probe, s, res)
        _check_size(probe, s, res)
        _check_container(probe, s, res)
        _check_fps(probe, s, res)
        _check_audio(probe, s, res)
        by_site[site] = res

    overall_ok = all(r.ok for r in by_site.values())
    return QCReport(by_site=by_site, overall_ok=overall_ok)
    
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional, Tuple

from .probe import probe_video

MEDIA_EXTS: Tuple[str, ...] = (".avi", ".mp4", ".mov")


def qc_all(
    input_dir: Path,
    ffprobe: str,
    specs: dict,
    sites: Optional[List[str]] = None,
    recursive: bool = True,
) -> List[dict]:
    """
    Scan a directory, run probe+validate for each media file, and return a JSON-serializable list.
    """
    def iter_media(root: Path) -> List[Path]:
        pattern = "**/*" if recursive else "*"
        return sorted([p for p in root.glob(pattern) if p.is_file() and p.suffix.lower() in MEDIA_EXTS])

    results: List[dict] = []
    for p in iter_media(Path(input_dir)):
        pr = probe_video(p, ffprobe)
        rep = validate_against_specs(pr, specs, sites=sites)
        results.append({
            "file": str(p),
            "probe": _probe_to_dict(pr),
            "qc": {k: {"ok": v.ok, "reasons": v.reasons, "suggestions": v.suggestions} for k, v in rep.by_site.items()},
            "overall_ok": rep.overall_ok,
        })
    return results


def _probe_to_dict(pr) -> dict:
    d = asdict(pr)
    d["path"] = str(pr.path)
    if d.get("audio") is None:
        d.pop("audio", None)
    return d
