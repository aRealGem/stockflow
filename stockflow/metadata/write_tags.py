# stockflow/metadata/write_tags.py
from __future__ import annotations

import shlex
from pathlib import Path
from typing import Iterable, List, Optional

from ..config import Config
from ..utils import run


def write_xmp_quicktime_tags(
    path: Path,
    title: Optional[str],
    description: Optional[str],
    keywords: Iterable[str],
    cfg: Config,
    dry_run: bool = False,
) -> None:
    """
    Write common XMP Dublin Core tags to MOV/MP4 using ExifTool.
    ExifTool writes both QuickTime and XMP tags by default for video containers.
    """
    path = Path(path)
    args: List[str] = [cfg.encode.exiftool, "-overwrite_original"]
    if title:
        args += ["-XMP-dc:Title=" + title]
    if description:
        args += ["-XMP-dc:Description=" + description]
    kw = ",".join([k.strip() for k in keywords if k and k.strip()])
    if kw:
        args += ["-XMP-dc:Subject=" + kw]
    args += [str(path)]

    if dry_run:
        print(" ".join(shlex.quote(a) for a in args))
        return

    run(args)
