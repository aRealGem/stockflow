# stockflow/metadata/embed.py  (only the parts that change)
from __future__ import annotations

from pathlib import Path
from typing import List, Dict

from stockflow.config import Config
from stockflow.qc.probe import probe_video
from stockflow.metadata.generate import generate_texts
from stockflow.metadata.llm import generate_texts_for_path, make_tracker
from stockflow.metadata.cache import load_master, upsert_master
from stockflow.metadata.generate import ClipText
from stockflow.utils import run

def embed_for_file(path: Path, cfg: Config, texts: ClipText) -> None:
    et = cfg.encode.exiftool or "exiftool"
    args = [et] + _exiftool_args_for(texts) + [str(path)]
    run(args)

def embed_in_dir(folder: Path, cfg: Config, recursive: bool = False, use_llm: bool = False) -> List[Path]:
    pattern = "**/*" if recursive else "*"
    from stockflow.cli import MEDIA_EXTS
    cache = load_master(cfg)
    tracker = make_tracker(cfg)
    changed: Dict[str, ClipText] = {}
    done: List[Path] = []

    files = [p for p in sorted(folder.glob(pattern)) if p.is_file() and p.suffix.lower() in MEDIA_EXTS]
    for i, p in enumerate(files, 1):
        fn = p.name
        # Lookup cache first
        if fn in cache:
            texts = ClipText(cache[fn].title, cache[fn].description, list(cache[fn].keywords))
        else:
            # generate (LLM or heuristic), normalize is inside generate_texts_for_path
            texts = generate_texts_for_path(p, cfg, use_llm=use_llm, cost=tracker)
            changed[fn] = texts
        embed_for_file(p, cfg, texts)
        done.append(p)

    # Upsert master CSV for any new rows
    if changed:
        upsert_master(cfg, changed)

    # Print + persist LLM usage (if any calls)
    if tracker.calls > 0:
        from rich import print as rprint
        rprint(f"[cyan]{tracker.summary_str()}[/]")
        tracker.append_run_log(cfg)

    return done

VIDEO_EXTS = {".mp4", ".mov"}

def _exiftool_args_for(texts) -> List[str]:
    """
    Build ExifTool args for Title/Description/Keywords using XMP-dc and QuickTime ItemList.
    - XMP-dc:Title, XMP-dc:Description, XMP-dc:Subject (bag of keywords)
    - QuickTime ItemList:Title, ItemList:Comment (common viewers)
    """
    args: List[str] = [
        "-overwrite_original",
        "-P",  # preserve file times
        f"-XMP-dc:Title={texts.title}",
        f"-XMP-dc:Description={texts.description}",
        f"-ItemList:Title={texts.title}",
        f"-ItemList:Comment={texts.description}",
    ]
    # Keywords as repeated bag values
    for kw in texts.keywords:
        args.append(f"-XMP-dc:Subject+={kw}")
    return args
