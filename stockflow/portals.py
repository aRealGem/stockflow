# stockflow/portals.py
from __future__ import annotations
from .config import Config
from .utils import open_browser
def open_portals(cfg: Config, which=("adobe","shutterstock","pond5")) -> None:
    for w in which:
        open_browser(getattr(cfg.portals, w))
