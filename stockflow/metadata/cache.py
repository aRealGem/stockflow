# stockflow/metadata/cache.py
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from stockflow.config import Config
from stockflow.metadata.generate import ClipText

MASTER_BASENAME = "master.csv"  # canonical metadata cache for all sites

def master_path(cfg: Config) -> Path:
    root = Path(cfg.paths.csv_root)
    root.mkdir(parents=True, exist_ok=True)
    return root / MASTER_BASENAME

@dataclass
class CachedRow:
    title: str
    description: str
    keywords: List[str]

def _normalize_filename(fn: str) -> str:
    return Path(fn).name.strip()

def load_master(cfg: Config) -> Dict[str, CachedRow]:
    p = master_path(cfg)
    if not p.exists():
        return {}
    out: Dict[str, CachedRow] = {}
    with p.open("r", newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            fn = _normalize_filename(row.get("Filename", ""))
            if not fn:
                continue
            kw = [k.strip() for k in (row.get("Keywords", "")).split(",") if k.strip()]
            out[fn] = CachedRow(
                title=row.get("Title", "").strip(),
                description=row.get("Description", "").strip(),
                keywords=kw,
            )
    return out

def upsert_master(cfg: Config, updates: Dict[str, ClipText]) -> None:
    """
    Merge/overwrite rows by Filename; write whole file atomically.
    """
    # load existing
    cur = load_master(cfg)
    # apply updates
    for fn, ct in updates.items():
        cur[_normalize_filename(fn)] = CachedRow(ct.title, ct.description, list(ct.keywords))
    # write
    p = master_path(cfg)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Filename", "Title", "Description", "Keywords"])
        for fn in sorted(cur.keys()):
            row = cur[fn]
            w.writerow([fn, row.title, row.description, ",".join(row.keywords)])
