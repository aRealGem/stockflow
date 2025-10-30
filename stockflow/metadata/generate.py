# stockflow/metadata/generate.py
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from ..qc.probe import VideoProbe
from .parse_name import subject_from_path


@dataclass
class ClipText:
    title: str
    description: str
    keywords: List[str]


def _truncate(s: str, limit: int) -> str:
    return s if len(s) <= limit else s[: max(0, limit - 1)].rstrip() + "…"


def generate_texts(
    probe: VideoProbe,
    max_title: int = 80,
    max_desc: int = 200,
    base_keywords: Optional[List[str]] = None,
) -> ClipText:
    """
    Simple, deterministic generator based on filename-derived subject.
    Customize/extend as needed (taxonomy, behavior detection, etc.).
    """
    subject = subject_from_path(probe.path)
    # Title
    title = subject
    title = _truncate(title, max_title)

    # Description
    h, w = probe.height, probe.width
    desc = f"Nature camera footage of {subject.lower()}."
    # Add resolution/fps if present (kept short)
    if probe.fps:
        desc += f" Approx. {int(round(probe.fps))} fps."
    desc = _truncate(desc, max_desc)

    # Keywords
    kws = set()
    for token in subject.split():
        if token and token.lower() not in {"the", "a", "an", "of"}:
            kws.add(token.lower())
    for x in ("wildlife", "nature", "trail camera", "motion-sensing", "outdoors"):
        kws.add(x)
    if base_keywords:
        for k in base_keywords:
            if k:
                kws.add(k.lower())
    keywords = sorted(kws)

    return ClipText(title=title, description=desc, keywords=keywords)
