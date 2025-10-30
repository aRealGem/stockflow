# stockflow/metadata/parse_name.py
from __future__ import annotations

import re
from pathlib import Path
from typing import Tuple


DIGIT_NEAR_END = re.compile(r"(?:[_\-\s]*\d.*)$")


def split_subject_and_suffix(stem: str) -> Tuple[str, str]:
    """
    Split filename stem into a leading subject part and trailing numeric suffix.
    Heuristic: find the first digit from the left **of the trailing numeric block**.
    e.g., "BlackBear_family_river_20240812_001" -> ("BlackBear_family_river", "_20240812_001")
    If no digits: (stem, "")
    """
    m = DIGIT_NEAR_END.search(stem)
    if not m:
        return stem, ""
    start = m.start()
    return stem[:start], stem[start:]


def normalize_subject(s: str) -> str:
    s = s.replace("_", " ").replace("-", " ")
    s = re.sub(r"\s+", " ", s).strip()
    # Title-case but keep acronyms looking reasonable
    return s.title()


def subject_from_path(path: Path) -> str:
    stem = Path(path).stem
    lead, _ = split_subject_and_suffix(stem)
    if not lead:
        lead = stem
    return normalize_subject(lead)
